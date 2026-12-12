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
import threading
import time

from sheet2d.commands import execute

from . import links

NO_MODEL, NO_PLANNER, BUILDING, READY, FAILED = 'no_model', 'no_planner', 'building', 'ready', 'failed'
PLANNER_FILE = 'explode-planner.js'
COPY_TAG = 'x1'


PLANNER_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', PLANNER_FILE)
EDITOR_SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'explode-editor.js')


def planner_path():
    """The explode planner script the page runs: SRDP_EXPLODE_PLANNER, else the copy shipped with the editor.
    None when that file is missing (a broken install)."""
    path = os.environ.get('SRDP_EXPLODE_PLANNER') or PLANNER_SHIPPED
    return path if os.path.isfile(path) else None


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
        self._run = 0
        self._thread = None
        self._proc = None

    # ---- the view copy, in the background ----
    def start(self, wait=False):
        self._run += 1
        run = self._run
        self._stop_process()
        self.error = self.seconds = self.copy = self.plan = None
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
                self.error = '%s: %s' % (type(exc).__name__, exc)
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
        self.plan = plan
        self.version += 1
        return self.summary(self.session.doc)

    def variant(self, vid):
        for v in (self.plan or {}).get('variants') or []:
            if v.get('id') == vid:
                return v
        raise ValueError('no exploded view %r (plan the model first)' % (vid,))

    # ---- what the page shows ----
    def summary(self, doc):
        placed = set()
        stale = []
        relines = []
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') == 'exploded':
                    ex = el.get('explode') or {}
                    placed.add(ex.get('variant'))
                    if self._behind(ex):
                        stale.append(el['id'])
                    elif ex.get('lines_stale'):
                        relines.append(el['id'])
        return {
            'state': self.state, 'error': self.error, 'seconds': self.seconds, 'version': self.version,
            'model': self.session.step is not None, 'parts': (self.copy or {}).get('parts'),
            'hardware': (self.copy or {}).get('hardware') or [], 'planned': self.plan is not None,
            'plan_seconds': (self.plan or {}).get('seconds'), 'stale': stale, 'relines': relines,
            'views': [{'id': v['id'], 'label': v.get('label') or v['id'], 'parts': len(v.get('paths') or []),
                       'on_sheet': v['id'] in placed} for v in (self.plan or {}).get('variants') or []],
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
        at the sheet scale, drawn from the model. Returns (drawing, {'id', 'label'})."""
        from sheet2d.exploded import DEFAULT_VIEW
        from sheet2d.viewsheet import refresh_exploded
        if self.session.step is None:
            raise ValueError('open the editor with the model to add an exploded view')
        ex = self._explode(a.get('variant'))
        sheet_id = a.get('sheet') or self.session.sheet_id
        try:
            cx, cy = float(a['x']), float(a['y'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('x and y (sheet mm) are where the view goes')
        out = execute(doc, 'place_view', {'sheet': sheet_id, 'kind': 'exploded', 'x': cx, 'y': cy, 'w': 1.0,
                                          'h': 1.0, 'view': a.get('view') or DEFAULT_VIEW, 'explode': ex,
                                          'label': ex['label'], 'explode_lines': a.get('lines') or 'simple'})
        doc = out['document']
        refresh_exploded(doc, self.session.step)
        sheet, el = links.find_view(doc, out['result']['id'])
        el['link'] = dict(links.FREE)
        links._resize(doc, sheet, el)
        el['x'] = round(cx - float(el['w']) / 2.0, 4)
        el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, {'id': el['id'], 'label': el.get('label')}

    def replan(self, doc):
        """Exploded views planned for another version of the model or by another planner version take this plan's
        moves and lines for the same variant and are drawn again; hand-drawn sketch lines stay, and so do the steps
        and line picks the engineer made in the 3D explode window (ADR-108, ADR-129: matched by part name; edited
        parts that are gone are listed for review). Returns (drawing, {'updated', 'missing', 'gone': {view id:
        [part names]}})."""
        from sheet2d.exploded import carry_edits
        from sheet2d.viewsheet import refresh_exploded
        updated, missing, gone = [], [], {}
        names = (self.copy or {}).get('names') or []
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                ex = el.get('explode') or {}
                if el.get('kind') != 'exploded' or not self._behind(ex):
                    continue
                try:
                    new = self._explode(ex.get('variant'))
                except ValueError:
                    missing.append(el['id'])
                    continue
                lost = carry_edits(ex, new, names)
                if lost:
                    gone[el['id']] = lost
                el['explode'] = new
                updated.append(el['id'])
        if updated:
            refresh_exploded(doc, self.session.step)
        return doc, {'updated': updated, 'missing': missing, 'gone': gone}

    # ---- the 3D explode window (ADR-129) ----
    def editor_data(self, doc, vid):
        """What the 3D explode window needs for one placed exploded view: its steps, parts shown, line rule input,
        picks and edits, plus the planner's own steps for "Back to planner steps" when the page has planned this
        model. The model copy itself comes from /api/explode/copy.glb."""
        from sheet2d.exploded import paths_of
        _sheet, el = links.find_view(doc, vid)
        if el.get('kind') != 'exploded':
            raise ValueError('the 3D explode window is for exploded views')
        if self.state != READY:
            raise ValueError('the model copy for exploded views is not ready yet')
        ex = el.get('explode') or {}
        if self._behind(ex):
            raise ValueError('this exploded view was planned for another version of the model: re-plan it first')
        planned = {}
        try:
            planned = {str(i): st for i, st in paths_of(self.variant(ex.get('variant')).get('paths') or []).items()}
        except ValueError:
            pass
        return {'id': vid, 'label': el.get('label') or ex.get('label'), 'paths': ex.get('paths') or {},
                'planned': planned, 'shown': ex.get('shown'), 'holds': ex.get('holds') or [],
                'blocks': ex.get('blocks') or [], 'picks': ex.get('picks') or {},
                'pick_names': ex.get('pick_names') or {}, 'edited': ex.get('edited') or {},
                'line_mode': el.get('explode_lines') or 'simple', 'version': self.version}

    def set_steps(self, doc, a):
        """set_explode_steps: the 3D explode window's result on one exploded view (steps, picks, edits, smart
        lines); the view is drawn again from the model. Returns (drawing, {'id'})."""
        from sheet2d.exploded import set_steps
        from sheet2d.viewsheet import refresh_exploded
        _sheet, el = links.find_view(doc, a['id'])
        if el.get('kind') != 'exploded':
            raise ValueError('explode steps are for exploded views')
        lines = a.get('lines')
        if not isinstance(lines, dict):
            raise ValueError('lines: the smart lines for these steps ({simple, all})')
        set_steps(el['explode'], a.get('paths'), a.get('picks'), a.get('edited'), lines, a.get('pick_names'))
        if self.session.step is not None:
            refresh_exploded(doc, self.session.step)
        return doc, {'id': a['id']}


def _copy_job(step, sha, glb, meta):
    """The background process: write the view copy and its facts (or the error) beside it."""
    try:
        from vieweng.explode_copy import write_view_copy
        got = write_view_copy(step, glb, sha)
        info = {'parts': got['parts'], 'hardware': got['hardware'], 'bytes': got['bytes'], 'names': got['names']}
    except Exception as exc:  # noqa: BLE001 - reported in the panel
        info = {'error': '%s: %s' % (type(exc).__name__, exc)}
    tmp = meta + '.%d.tmp' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump(info, handle)
    os.replace(tmp, meta)
