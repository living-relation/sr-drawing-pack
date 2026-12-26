"""Exploded views in the editor's Model views panel (ADR-123, ADR-108 Phase 3).

When the editor opens with the model, the engine writes its view copy of the STEP (vieweng.explode_copy: one glTF
node per engine solid) in a background process, kept in the engine cache by the STEP's fingerprint. The page then
runs sparkCAD's own explode planner (static/explode-planner.js, built by tools/explode_bundle) on that copy in a Web Worker and
sends back every exploded view the model offers. Those show as cards in the Model views panel; dragging one onto
the sheet places an exploded view (`place_exploded_view`), drawn by the engine from the model with the parts
moved (sheet2d.exploded). Nothing here changes the drawing until a view is placed.

The planner script is sparkCAD's code, built unchanged into one script and shipped with the editor (W4a: Daniel
2026-12-12, the planner is not private). Its banner names the sparkCAD commit and file sha256s it was built from; the
IAP deploy refuses an engine release whose copy differs from sparkCAD's planner, so the drawing and the sparkCAD viewer
explode the same way. SRDP_EXPLODE_PLANNER points the editor at another build (tests, a newer sparkCAD planner).
"""
import json
import os
import re
import threading
import time

from sheet2d.commands import execute

from . import links
from .freeplace import free_centre

NO_MODEL, NO_PLANNER, BUILDING, READY, FAILED = 'no_model', 'no_planner', 'building', 'ready', 'failed'
PLANNER_FILE = 'explode-planner.js'
COPY_TAG = 'x1'
GROUP = 'Exploded: '            # before the name of a sub-assembly, in the title of its own view
ENDING = re.compile(r'(, \d+ of \d+|, other parts)+$')      # what first_explode adds to a title
LABEL = 'Exploded view'         # the caption of the view a new assembly drawing gets by itself (first_explode)


PLANNER_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', PLANNER_FILE)
EDITOR_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'explode-editor.js')


def planner_path():
    """The explode planner script the page runs: SRDP_EXPLODE_PLANNER, else the copy shipped with the editor.
    None when that file is missing (a broken install)."""
    path = os.environ.get('SRDP_EXPLODE_PLANNER') or PLANNER_SHIPPED
    return path if os.path.isfile(path) else None


def plain(exc):
    """What the panel says about a failure: never a file path or an error's class name for a file that was in use."""
    if isinstance(exc, OSError):
        return 'a work file of this model could not be read or saved. Close this drawing page and open it again to retry.'
    return str(exc) or type(exc).__name__


class ExplodeViews(object):
    def __init__(self, session):
        self.session = session
        self.state = NO_MODEL
        self.error = None
        self.seconds = None
        self.version = 0
        self.sha = None
        self.copy = None       # {'glb': path, 'parts', 'hardware'}
        self.plan = None       # the planner's answer for this copy, from the page
        self._whole = (None, [])
        self._run = 0
        self._thread = None
        self._proc = None

    # ---- the view copy, in the background ----
    def start(self, wait=False):
        self._run += 1
        run = self._run
        self._stop_process()
        self.error = self.seconds = self.copy = self.plan = self.sha = None
        self.version += 1
        if self.session.step is None:
            self.state = NO_MODEL
            return
        if planner_path() is None:
            self.state = NO_PLANNER
            return
        self.state = BUILDING
        if wait:
            self._build(run)
            return
        self._thread = threading.Thread(target=self._build, args=(run,), name='explode-copy', daemon=True)
        self._thread.start()

    def stop(self):
        self._run += 1
        self._stop_process()

    def wait(self, timeout=None):
        if self._thread is not None:
            self._thread.join(timeout)

    def _stop_process(self):
        proc, self._proc = self._proc, None
        if proc is not None and proc.is_alive():
            proc.terminate()

    def _paths(self, sha):
        from vieweng.xq import cache_dir
        base = os.path.join(cache_dir(), '%s.%s' % (sha, COPY_TAG))
        return base + '.glb', base + '.json'

    def _build(self, run):
        t0 = time.perf_counter()
        try:
            from vieweng.xq import _hash
            sha = _hash(self.session.step)
            glb, meta = self._paths(sha)
            if not (os.path.isfile(glb) and os.path.isfile(meta)):
                # Its own process: the CAD kernel never runs on two threads of the editor at once (ADR-120).
                import multiprocessing as mp
                proc = mp.get_context('spawn').Process(target=_copy_job, args=(self.session.step, sha, glb, meta),
                                                       name='explode-copy')
                proc.start()
                if run == self._run:
                    self._proc = proc
                proc.join()
                if not os.path.isfile(meta):
                    raise RuntimeError('the view copy process stopped (exit code %s)' % proc.exitcode)
            with open(meta, encoding='utf-8') as handle:
                info = json.load(handle)
            if info.get('error'):
                os.remove(meta)
                raise RuntimeError(info['error'])
            if run == self._run:
                self.sha = sha
                self.copy = {'glb': glb, 'parts': info['parts'], 'hardware': info.get('hardware') or [],
                             'names': info.get('names') or []}
                self.state = READY
                self.seconds = round(time.perf_counter() - t0, 2)
        except Exception as exc:  # noqa: BLE001 - shown in the panel; the drawing is untouched
            if run == self._run:
                self.state = FAILED
                self.error = plain(exc)
        finally:
            if run == self._run:
                self.version += 1

    def copy_bytes(self):
        """The view copy for the page's planner, or None while it is not ready."""
        if self.state != READY or not self.copy:
            return None
        with open(self.copy['glb'], 'rb') as handle:
            return handle.read()

    # ---- the plan, from the page ----
    def set_plan(self, plan):
        """Keep the planner's answer (tools/explode_bundle/drawing.ts DrawingExplode, without its 'file') for the
        model the copy was made from. Returns the summary."""
        if self.state != READY:
            raise ValueError('the model copy for exploded views is not ready')
        if not isinstance(plan, dict) or not isinstance(plan.get('variants'), list):
            raise ValueError('plan must be the explode planner answer')
        if plan.get('parts') is not None and self.copy and len(plan['variants']) and \
                int(plan['parts']) < int(self.copy['parts']):
            raise ValueError('the plan has fewer parts than the model copy')
        plan = dict(plan)
        plan.pop('file', None)
        self.version += 1
        if plan.get('whole', self.whole()) != self.whole():
            return self.summary(self.session.doc)       # the parts list changed meanwhile: the page plans again
        self.plan = plan
        self._name_groups()
        from sheet2d.exploded import names_now
        for ex in [st['explode'] for st in states_of(self.session.doc)] + \
                [el['explode'] for sheet in self.session.doc.get('sheets') or [] for el in links.views(sheet) if el.get('explode')]:
            if ex.get('step') == self.sha:
                names_now(ex, (self.copy or {}).get('names') or [])
        if not self.session.view_only():
            self._titles(self.session.doc)
        return self.summary(self.session.doc)

    def _name_groups(self):
        """A sub-assembly's view is titled by its description in the parts list; `file_label` keeps the planner's title, by
        the file's or component's name."""
        desc = {str((row.get('names') or [''])[0] or '').strip().lower(): row.get('desc') for row in self.session.doc.get('bom') or [] if row.get('sub')}
        from sheet2d.exploded import _clean_label
        for v in self.plan['variants']:
            if str(v.get('id')).startswith('g:'):
                v['file_label'] = _clean_label(v.get('label') or '')
                known = desc.get(v['file_label'][len(GROUP):].strip().lower()) if v['file_label'].startswith(GROUP) else None
                v['label'] = GROUP + known if known else v['file_label']

    def _titles(self, doc):
        """The program's own title of a sub-assembly's view follows a sub-assembly that is called something else in the model
        now. One the engineer typed stays, and so does one whose sub-assembly has the name it had: a new SR Tools version
        changes no words (ADR-330)."""
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                ex, label = el.get('explode') or {}, str(el.get('label') or '')
                v = next((v for v in (self.plan or {}).get('variants') or [] if v.get('id') == ex.get('variant')), None)
                if v is None or 'file_label' not in v or ex.get('step') != self.sha or ex.get('state') or not label.startswith(GROUP):
                    continue
                was = ENDING.sub('', label)
                if was == ENDING.sub('', str(ex.get('label') or '')) and was not in (v['file_label'], v['label']):
                    el['label'] = ex['label'] = v['label'] + label[len(was):]
                    self.session.dirty = True

    def planned(self):
        """True when the page's plan is there and keeps the sub-assemblies of the parts list as it is now in one piece."""
        return self.plan is not None and self.plan.get('whole', self.whole()) == self.whole()

    def plan_failed(self, error):
        """The page could not plan this model: nothing waits for its exploded view any more."""
        self.state, self.error = FAILED, str(error)[:300]
        self.version += 1
        return self.summary(self.session.doc)

    def whole(self):
        """The sub-assemblies that move in one piece (ADR-317): [{'id', 'parts': ['p<solid>', ...]}], one for each time a
        sub-assembly that is one row of the parts list is placed. A drawing that still lists every part has those of the list
        it can take."""
        waits = self.session._list_waits()
        rows = self.session.new_list if waits else self.session.doc.get('bom')
        subs = {str((row.get('names') or [row.get('component_name') or row.get('name')])[0] or '').strip().lower()
                for row in rows or [] if row.get('sub')} - {''}
        if not subs or self.state != READY or not self.sha:
            return []
        want = (self.sha, sorted(subs))
        if self._whole[0] != want:
            from vieweng.explode_copy import cached_tree
            self._whole = (want, one_piece(cached_tree(self.session.step, self.sha), subs))
        return self._whole[1]

    def variant(self, vid):
        for v in (self.plan or {}).get('variants') or []:
            if v.get('id') == vid:
                return v
        raise ValueError('no exploded view %r (plan the model first)' % (vid,))

    # ---- what the page shows ----
    def summary(self, doc):
        placed = set()
        on_states = set()
        stale = []
        relines = []
        taken = not self.session._list_waits()
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') == 'exploded':
                    ex = el.get('explode') or {}
                    placed.add(ex.get('variant'))
                    if ex.get('state'):
                        on_states.add(ex['state'])
                    if self._behind(ex) or taken and self._apart(el):
                        stale.append(el['id'])
                    elif ex.get('lines_stale'):
                        relines.append(el['id'])
        return {
            'state': self.state, 'error': self.error, 'seconds': self.seconds, 'version': self.version,
            'model': self.session.step is not None, 'parts': (self.copy or {}).get('parts'),
            'hardware': (self.copy or {}).get('hardware') or [], 'whole': self.whole(), 'planned': self.planned(),
            'plan_seconds': (self.plan or {}).get('seconds'), 'stale': stale, 'relines': relines,
            'views': [{'id': v['id'], 'label': v.get('label') or v['id'], 'parts': len(v.get('paths') or []),
                       'on_sheet': v['id'] in placed} for v in (self.plan or {}).get('variants') or []],
            'states': [{'id': s['id'], 'name': s['name'], 'hidden': len(s['explode'].get('hidden') or []),
                        'edited': len(s['explode'].get('edited') or {}), 'on_sheet': s['id'] in on_states,
                        'behind': self._behind(s['explode'])} for s in states_of(doc)],
        }

    # ---- placing and planning again ----
    def _behind(self, ex):
        """True when a placed view's plan is for another version of the model, or (once the page has planned) from
        another version of sparkCAD's planner than the one this editor ships (W4a: same math as sparkCAD)."""
        if self.sha and ex.get('step') != self.sha:
            return True
        return self.plan is not None and ex.get('planner') != self.plan.get('version')

    def _explode(self, vid):
        from sheet2d.exploded import element_explode
        plan = self.plan or {}
        return element_explode(self.variant(vid), plan.get('version'), plan.get('model'), self.sha)

    def place(self, doc, a):
        """place_exploded_view: exploded view `variant` on the open sheet (or `sheet`) centred at sheet mm (x, y),
        or without them in the free place nearest the middle (ADR-192), with the drawing's New view settings, drawn from the model. Returns (drawing, {'id', 'label'})."""
        from sheet2d.exploded import DEFAULT_VIEW, hide_solids
        from vieweng.explode_copy import solid_boxes
        if self.session.step is None:
            raise ValueError('open the editor with the model to add an exploded view')
        lines = a.get('lines') or 'simple'
        if a.get('state'):
            st = state_of(doc, a['state'])
            ex = _view_explode(st)
            lines = st.get('line_mode') or lines
        else:
            ex = self._explode(a.get('variant'))
            if a.get('hide'):           # {solid: name}: a view of a stretch of the machine (ADR-205)
                hide_solids(ex, a['hide'], solid_boxes(self.copy['glb']))
        sheet_id = a.get('sheet') or self.session.sheet_id
        free = a.get('x') is None and a.get('y') is None
        try:
            cx, cy = (0.0, 0.0) if free else (float(a['x']), float(a['y']))
        except (KeyError, TypeError, ValueError):
            raise ValueError('x and y (sheet mm) are where the view goes; leave both out for the nearest free place')
        from sheet2d.engines import new_view_display
        style, quality = new_view_display(doc.get('properties'))
        out = execute(doc, 'place_view', {'sheet': sheet_id, 'kind': 'exploded', 'style': style, 'quality': quality,
                                          'scale': doc['properties'].get('new_view_scale') or '', 'x': cx, 'y': cy, 'w': 1.0,
                                          'h': 1.0, 'view': a.get('view') or DEFAULT_VIEW, 'explode': ex,
                                          'label': ex['label'], 'explode_lines': lines})
        doc = out['document']
        self.session.views.linked(doc)
        sheet, el = links.find_view(doc, out['result']['id'])
        el['link'] = dict(links.FREE)
        links._resize(doc, sheet, el)
        if free:
            cx, cy = free_centre(self.session, doc, el)
            self.session.to_place[el['id']] = (cx, cy)      # its size is known once its lines land
        el['x'] = round(cx - float(el['w']) / 2.0, 4)
        el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, {'id': el['id'], 'label': el.get('label')}

    def _variant_for(self, ex, label):
        """The exploded view a placed one is now (ADR-317). A drawing that still lists every part keeps the view with every part
        apart; once its list goes by sub-assemblies, the view it got by itself (LABEL) keeps each of them in one piece."""
        vid = ex.get('variant')
        if vid in ('all', 'parts') and self.whole():
            if self.session._list_waits():
                return vid if ex.get('blocks') else 'parts'
            if label == LABEL:
                return 'all'
        return vid

    def by_list(self, doc):
        """The parts list now goes by sub-assemblies: the view the drawing got by itself keeps each of them in one piece. One
        whose steps or parts the engineer changed stays as it is."""
        if not self.planned():
            return doc
        views = [el for sheet in doc.get('sheets') or [] for el in links.views(sheet) if self._apart(el)]
        for el in views:
            el['explode'] = dict(self._explode('all'), label=el['explode'].get('label'))
        if views:
            self.session.views.linked(doc)
        return doc

    def _apart(self, el):
        """True for the view the drawing got by itself when it does not keep the list's sub-assemblies in one piece as the plan
        does: "Use the new list" was clicked before the page had planned again."""
        ex = el.get('explode') or {}
        if el.get('kind') != 'exploded' or el.get('label') != LABEL or ex.get('variant') not in ('all', 'parts') or \
                not self.whole() or not self.planned() or self._behind(ex) or \
                any(ex.get(k) for k in ('state', 'edited', 'hidden', 'picks')):
            return False
        def pieces(blocks):
            return [(str(b['id']), [str(p) for p in b.get('partIds') or []]) for b in blocks or []]
        want = pieces(self.variant('all').get('blocks'))
        return bool(want) and want != pieces(ex.get('blocks'))

    def _again(self, old, label=None):
        """The new plan for a view planned before. A sub-assembly's view is found by its id, then its name, then the most parts
        in common; the whole model's view is there with and without sub-assemblies. ValueError when the plan has none."""
        from sheet2d.exploded import _clean_label
        vid, variants = self._variant_for(old, label), (self.plan or {}).get('variants') or []
        if any(v.get('id') == vid for v in variants):
            return self._explode(vid)
        if not str(vid).startswith('g:'):
            return self._explode('all')
        own = [self._explode(v['id']) for v in variants if str(v['id']).startswith('g:')]
        same = [ex for ex in own if ex['label'] == _clean_label(old.get('label') or '')]
        if len(same) == 1:
            return same[0]
        had = set(old.get('shown') or [])

        def common(ex):
            return len(had & set(ex['shown'] or [])) / float(len(had | set(ex['shown'] or [])) or 1)
        best = max(own, key=common, default=None)
        if best is None or common(best) < 0.5:
            raise ValueError('no exploded view of this sub-assembly in the new plan')
        return best

    def replan(self, doc):
        """Exploded views planned for another version of the model or by another planner version take this plan's
        moves and lines for the same variant and are drawn again, and so does one that no longer fits the parts list (`_apart`); hand-drawn sketch lines stay, and so do the steps
        and line picks the engineer made in the 3D explode window (ADR-108, ADR-129: matched by part name; edited
        parts that are gone are listed for review). Returns (drawing, {'updated', 'missing', 'gone': {view id:
        [part names]}})."""
        from sheet2d.exploded import carry_edits
        updated, missing, gone = [], [], {}
        names = (self.copy or {}).get('names') or []
        redo, taken = set(), not self.session._list_waits()
        for st in states_of(doc):
            if not self._behind(st['explode']):
                continue
            try:
                new = self._again(st['explode'])
            except ValueError:
                missing.append(st['id'])
                continue
            lost = carry_edits(st['explode'], new, names)
            if lost:
                gone[st['id']] = lost
            new['label'] = st['name']
            st['explode'] = new
            updated.extend(self._push(doc, st['id']))
            redo.add(st['id'])
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                ex = el.get('explode') or {}
                if el.get('kind') != 'exploded' or not (self._behind(ex) or taken and self._apart(el)) or ex.get('state') in redo:
                    continue
                try:
                    new = self._again(ex, el.get('label'))
                except ValueError:
                    missing.append(el['id'])
                    continue
                lost = carry_edits(ex, new, names)
                if lost:
                    gone[el['id']] = lost
                el['explode'] = dict(new, label=ex.get('label') or new['label'])
                updated.append(el['id'])
        self._titles(doc)
        if updated:
            self.session.views.linked(doc)
        return doc, {'updated': updated, 'missing': missing, 'gone': gone}

    # ---- the 3D explode window (ADR-129) ----
    def editor_data(self, doc, vid, sid=None):
        """What the 3D explode window needs for one placed exploded view, or for a saved explode state (`sid`, no
        view): its steps, parts shown, hidden parts, line rule input, picks and edits, plus the planner's own steps
        for "Back to planner steps" when the page has planned this model. The model copy itself comes from
        /api/explode/copy.glb."""
        from sheet2d.exploded import paths_of
        if self.state != READY:
            raise ValueError('the model copy for exploded views is not ready yet')
        el = None
        if sid:
            st = state_of(doc, sid)
            ex, label, mode = st['explode'], st['name'], st.get('line_mode') or 'simple'
        else:
            _sheet, el = links.find_view(doc, vid)
            if el.get('kind') != 'exploded':
                raise ValueError('the 3D explode window is for exploded views')
            ex = el.get('explode') or {}
            label, mode = el.get('label') or ex.get('label'), el.get('explode_lines') or 'simple'
            sid = ex.get('state')
        if self._behind(ex):
            raise ValueError('this exploded view was planned for another version of the model: re-plan it first')
        planned = {}
        try:
            planned = {str(i): st for i, st in paths_of(self.variant(ex.get('variant')).get('paths') or []).items()}
        except ValueError:
            pass
        st = next((s for s in states_of(doc) if s['id'] == sid), None) if sid else None
        return {'id': vid, 'label': label, 'paths': ex.get('paths') or {},
                'planned': planned, 'shown': ex.get('shown'), 'holds': ex.get('holds') or [],
                'blocks': ex.get('blocks') or [], 'picks': ex.get('picks') or {},
                'pick_names': ex.get('pick_names') or {}, 'edited': ex.get('edited') or {},
                'hidden': ex.get('hidden') or [], 'hidden_names': ex.get('hidden_names') or {},
                'view': el.get('view') if el is not None else None,
                'state': {'id': st['id'], 'name': st['name']} if st else None,
                'states': [{'id': s['id'], 'name': s['name']} for s in states_of(doc)],
                'line_mode': mode, 'version': self.version}

    def set_steps(self, doc, a):
        """set_explode_steps: the 3D explode window's result (steps, picks, edits, hidden parts, smart lines) on one
        exploded view (`id`) or one saved explode state (`state`, X4a). A view that belongs to a state changes the
        state, and every view of that state is drawn again from the model. `new_state` (a name) saves the result as
        a new state and puts the view in it. Returns (drawing, {'id', 'state', 'views'})."""
        from sheet2d.exploded import set_steps
        lines = a.get('lines')
        if not isinstance(lines, dict):
            raise ValueError('lines: the smart lines for these steps ({simple, all})')
        args = (a.get('paths'), a.get('picks'), a.get('edited'), lines, a.get('pick_names'),
                a.get('hidden'), a.get('hidden_names'))
        count = len((self.copy or {}).get('names') or [])
        if count and any(int(i) >= count for i in list(a.get('hidden') or []) + list((a.get('paths') or {}).keys())):
            raise ValueError('a part is not in this model')
        sid = a.get('state')
        el = None
        if a.get('id'):
            _sheet, el = links.find_view(doc, a['id'])
            if el.get('kind') != 'exploded':
                raise ValueError('explode steps are for exploded views')
            set_steps(el['explode'], *args)
            if a.get('line_mode') in ('simple', 'all', 'off'):
                el['explode_lines'] = a['line_mode']
            sid = sid or el['explode'].get('state')
        name = (a.get('new_state') or '').strip()
        if name:
            if el is None:
                raise ValueError('save a new explode state from an exploded view')
            sid = add_state(doc, name, el['explode'], el.get('explode_lines') or 'simple')
            el['explode']['state'] = sid
            el['explode']['label'] = name
            el['label'] = name
        elif sid:
            st = state_of(doc, sid)
            if el is not None:
                st['explode'] = _state_explode(el['explode'], st['name'])
                st['line_mode'] = el.get('explode_lines') or st.get('line_mode') or 'simple'
            else:
                set_steps(st['explode'], *args)
                if a.get('line_mode') in ('simple', 'all', 'off'):
                    st['line_mode'] = a['line_mode']
        views = self._push(doc, sid) if sid else []
        if self.session.step is not None:
            self.session.views.linked(doc)
        return doc, {'id': a.get('id'), 'state': sid, 'views': views}

    # ---- saved explode states (X4a, ADR-131) ----
    def _push(self, doc, sid):
        """Every exploded view of state `sid` takes the state's steps, hidden parts, picks, lines and line mode.
        Returns their ids."""
        st = state_of(doc, sid)
        out = []
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') == 'exploded' and (el.get('explode') or {}).get('state') == sid:
                    el['explode'] = _view_explode(st)
                    el['label'] = st['name']
                    el['explode_lines'] = st.get('line_mode') or 'simple'
                    out.append(el['id'])
        return out

    def rename_state(self, doc, a):
        name = (a.get('name') or '').strip()
        if not name:
            raise ValueError('a state needs a name')
        if any(s['name'] == name and s['id'] != a.get('state') for s in states_of(doc)):
            raise ValueError('there is already an explode state named %r' % name)
        st = state_of(doc, a.get('state'))
        st['name'] = name
        st['explode']['label'] = name
        return doc, {'state': st['id'], 'views': self._push(doc, st['id'])}

    def delete_state(self, doc, a):
        """The state goes; its views stay on the sheet as they are, as plain exploded views."""
        st = state_of(doc, a.get('state'))
        states_of(doc).remove(st)
        kept = []
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                ex = el.get('explode') or {}
                if el.get('kind') == 'exploded' and ex.get('state') == st['id']:
                    ex.pop('state', None)
                    kept.append(el['id'])
        return doc, {'state': st['id'], 'views': kept}


def one_piece(tree, subs):
    """[{'id', 'parts'}]: the solids of each placed sub-assembly whose description is in `subs` (small letters), the outermost
    one. tree: the assembly path of every solid (vieweng.explode_copy.cached_tree)."""
    from sheet2d.partpick import clean_name
    out = {}
    for solid, path in enumerate(tree):
        for key, name in path:
            name = clean_name(name).lower()
            if name in subs or re.sub(r' v\d+$', '', name) in subs:      # Fusion can write a file's version behind its name
                out.setdefault(key, []).append('p%d' % solid)
                break
    return [{'id': 'one:' + key, 'parts': parts} for key, parts in out.items()]


STATES = 'explode_states'


def states_of(doc):
    """The drawing's saved explode states (X4a, ADR-131), kept in its properties so they go to the vault with it:
    [{'id', 'name', 'line_mode', 'explode': the same record an exploded view keeps}]."""
    props = doc.setdefault('properties', {})
    states = props.get(STATES)
    if not isinstance(states, list):
        states = props[STATES] = []
    return states


def state_of(doc, sid):
    for st in states_of(doc):
        if st.get('id') == sid:
            return st
    raise ValueError('no explode state %r' % (sid,))


def _state_explode(ex, name):
    import copy
    out = copy.deepcopy(ex)
    out.pop('state', None)
    out['label'] = name
    return out


def _view_explode(st):
    import copy
    out = copy.deepcopy(st['explode'])
    out['state'] = st['id']
    out['label'] = st['name']
    return out


def add_state(doc, name, ex, line_mode):
    """A new saved explode state from an 'explode' record. Returns its id."""
    if any(s['name'] == name for s in states_of(doc)):
        raise ValueError('there is already an explode state named %r' % name)
    n = 1 + max([int(s['id'][2:]) for s in states_of(doc) if str(s.get('id', '')).startswith('st') and
                 s['id'][2:].isdigit()] or [0])
    sid = 'st%d' % n
    states_of(doc).append({'id': sid, 'name': name, 'line_mode': line_mode, 'explode': _state_explode(ex, name)})
    return sid


def _copy_job(step, sha, glb, meta):
    """The background process: write the view copy and its facts (or the error) beside it."""
    try:
        from vieweng.explode_copy import write_view_copy
        got = write_view_copy(step, glb, sha)
        info = {'parts': got['parts'], 'hardware': got['hardware'], 'bytes': got['bytes'], 'names': got['names']}
    except Exception as exc:  # noqa: BLE001 - reported in the panel
        info = {'error': plain(exc)}
    tmp = meta + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(info, handle)
    os.replace(tmp, meta)
