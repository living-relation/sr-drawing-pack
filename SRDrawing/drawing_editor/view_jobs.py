"""Views drawn from the model in the background, so the editor stays usable while a big assembly is drawn (ADR-176).

Placing or changing a section, exploded or detail view, or a view's display, changes the drawing at once; its lines are
drawn by one worker process and land when they are ready. The worker is spawned (the CAD kernel and VTK never run on two
threads of the editor) and stays alive with the model loaded, so the next view starts quickly. One view is drawn at a
time, always from the drawing as it is at that moment; lines that no longer fit what the engineer asked for are dropped.

Only the running editor turns this on (`start`, with the server's lock). Sessions used by scripts, tests and agent
batches draw at once, as before.
"""
import copy
import json
import pickle
import threading

from sheet2d.model import DrawingDocument, find_element
from sheet2d.viewsheet import (geometry_pct, mark_view_stale, project_display, refresh_linked, register_view_geometry,
                               view_geometry, view_stale)

from . import first_explode, links


IDLE_S = 600.0      # a worker nobody needs for this long ends: a big model takes 3 GB in it


class ViewJobs(object):
    def __init__(self, session):
        self.session = session
        self.lock = None        # the server's lock while drawing in the background; None: draw at once
        self.version = 0
        self.failed = {}        # view id -> (what was asked, message)
        self.now = None         # the view being drawn
        self.updating = False   # Rebuild: every view is being drawn again from a changed model
        self.report = None      # what the last one did, for the page
        self._asked = set()     # lines keys of standard views whose display changed
        self._thread = None
        self._proc = None
        self._pipe = None
        self._step = None
        self._stopped = False
        self._idle = None

    def start(self, lock):
        self.lock = lock
        self.kick()

    def on(self):
        return self.lock is not None and self.session.step is not None and not self.session.in_batch

    # ---- what has to be drawn ----
    def linked_due(self, doc):
        """Section, exploded and detail views whose lines are missing or made for something else, in drawing order."""
        from sheet2d.viewsheet import linked_due
        return linked_due(doc, self.session.step, self._made_from())

    def _made_from(self):
        """The fingerprint of the model the drawing's views go by: an earlier one once a Rebuild is undone."""
        return (self.session.source or {}).get('step_sha256')

    def due(self, doc=None):
        doc = DrawingDocument.from_dict(doc if doc is not None else self.session.doc)
        out = []
        for sheet in doc.sheets:
            for el in sheet.get('elements') or []:
                if el.get('type') == 'view' and el.get('geom') in self._asked and not self._shows(doc, el):
                    out.append(el)
        return [el for el in out + self.linked_due(doc) if self._failed(doc, el) is None]

    @staticmethod
    def _shows(doc, el):
        """True when a standard view's lines match its display and small-part cutoff."""
        from sheet2d.engines import display_of, small_part_pct
        geom = view_geometry(el.get('geom'))
        return geom is None or (display_of(geom) == display_of(el) and not view_stale(el.get('geom'))
                                and geometry_pct(geom) == small_part_pct(doc.properties.get('small_part_pct')))

    @staticmethod
    def _wish(doc, el):
        """What the view's lines are asked to show, as text (its place on the sheet is no part of it): lines made for
        another wish are dropped, and a failed view is tried again only once this changes."""
        from sheet2d.detailview import detail_signature
        from sheet2d.engines import display_of
        from sheet2d.exploded import explode_signature
        from sheet2d.section import cut_signature
        from sheet2d import auxview
        sign = {'section': cut_signature, 'exploded': explode_signature, 'detail': detail_signature, 'auxiliary': auxview.is_aux(el) and auxview.signature}.get(el.get('kind'))
        return json.dumps([el.get('kind'), sign(doc, el) if sign else None, list(display_of(el)),
                           doc.properties.get('small_part_pct')], default=str)

    def _failed(self, doc, el):
        got = self.failed.get(el['id'])
        return got[1] if got and got[0] == self._wish(doc, el) else None

    # ---- from the session ----
    def linked(self, doc):
        """Make the linked views of `doc` right: now, or (in the background) as soon as this edit is in. Returns the ids
        drawn. Their old lines are kept for undo."""
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') == 'detail' and not el.get('geom'):
                    el['geom'] = 'detail:%s' % el['id']
        for el in self.linked_due(DrawingDocument.from_dict(doc)):
            if view_geometry(el.get('geom')) is not None:
                self.session.old_lines[el['geom']] = view_geometry(el['geom'])
        if self.on():
            return []
        done = refresh_linked(doc, self.session.step, made_from=self._made_from())
        for vid in done:
            _s, el = links.find_view(doc, vid)
            found = balloons_of(self.session.step, doc, vid, el['geom'], view_geometry(el['geom']))
            if found:
                doc.update(self.session.balloons_back(doc, vid, found))
        return done

    def display(self, el, name, pct):
        """Draw standard view `el` again for its display, now or in the background (old lines stay until then)."""
        key = el['geom']
        # Out of date until the new lines are in: a linked detail view draws blank, never old lines.
        mark_view_stale(key)
        if self.on():
            self._asked.add(key)
        else:
            register_view_geometry(key, project_display(self.session.step, name, el, pct))

    def update(self):
        """Every view again in the background: the drawing can be looked at meanwhile, not changed."""
        self.updating, self.report = True, None

    def kick(self):
        """Start drawing if something is waiting. Called after every command, with the server's lock held."""
        if not self.on() or self._stopped or (self._thread is not None and self._thread.is_alive()):
            return
        if self.updating or self.due():
            if self._idle is not None:
                self._idle.cancel()
            self._thread = threading.Thread(target=self._run, name='view-jobs', daemon=True)
            self._thread.start()

    def busy(self):
        """Labels of the views still being drawn."""
        if self.updating:
            return ['every view again']
        if not self.on():
            return []
        return [el.get('label') or el['id'] for el in self.due()] + first_explode.waiting(self.session)

    def summary(self):
        if not self.on():
            return {'version': self.version, 'waiting': [], 'now': None, 'failed': {}, 'updating': False,
                    'report': None}
        doc = DrawingDocument.from_dict(self.session.doc)
        failed = {}
        for vid in self.failed:
            _s, el = find_element(doc, vid)
            text = self._failed(doc, el) if el else None
            if text:
                failed[vid] = text
        return {'version': self.version, 'waiting': [el['id'] for el in self.due()], 'now': self.now, 'failed': failed,
                'updating': self.updating, 'report': self.report}

    def stop(self):
        self._stopped = True
        if self._idle is not None:
            self._idle.cancel()
        self._end_worker()

    # ---- the background thread ----
    def _run(self):
        while True:
            if self.updating:
                self._update()
            with self.lock:
                if self.updating and self.on() and not self._stopped:
                    continue            # Rebuild was clicked since the look above: this thread draws it, `kick` started no other
                todo = self.due() if self.on() and not self._stopped else []
                if not todo:
                    self.now, self._thread = None, None
                    self.version += 1
                    self._idle = threading.Timer(IDLE_S, self._end_idle)
                    self._idle.daemon = True
                    self._idle.start()
                    return
                self.now = todo[0]['id']
                step, doc = self.session.step, self.session.doc
                drawing = DrawingDocument.from_dict(doc)
                _s, el = find_element(drawing, self.now)
                wish = self._wish(drawing, el)
                job = pickle.dumps({'doc': doc, 'id': self.now, 'lines': lines_of(doc)})
            got = self._ask(step, job)
            with self.lock:
                if self._stopped or step != self.session.step:
                    continue
                if 'error' in got:
                    self.failed[el['id']] = (wish, got['error'])
                else:
                    self.failed.pop(el['id'], None)
                    self._land(el['id'], got['key'], got['lines'], wish, got.get('parts'), got.get('balloons'))
                self.version += 1

    def _update(self):
        with self.lock:
            step, doc = self.session.step, self.session.doc
            job = pickle.dumps({'doc': doc, 'update': True, 'features': self.session.model_features(),
                                'lines': lines_of(doc)})
        got = self._ask(step, job)
        with self.lock:
            self.updating = False
            if step != self.session.step or doc is not self.session.doc:
                got = {'error': 'the model or the drawing changed meanwhile. Click Rebuild again.'}
            if 'error' not in got and not self._stopped:
                self.session.views_updated(got['document'], got['result'], got['lines'])
            self.session.join = False
            self.report = got.get('result') or got
            self.version += 1

    def _land(self, vid, key, lines, wish, parts=None, balloons=None):
        """Put new lines on the drawing. Not an edit of its own: undo goes back past it."""
        doc = copy.deepcopy(self.session.doc)
        drawing = DrawingDocument.from_dict(doc)
        _s, now = find_element(drawing, vid)
        if now is None or self._wish(drawing, now) != wish:
            return              # deleted or changed meanwhile: what it needs now is drawn next
        register_view_geometry(key, lines)
        self._asked.discard(key)
        _s, el = links.find_view(doc, vid)
        el['geom'] = key
        self.session.lines_landed(doc, el, parts, balloons)

    # ---- the worker process ----
    def _ask(self, step, job):
        import multiprocessing as mp
        try:
            if self._proc is None or not self._proc.is_alive() or self._step != step:
                self._end_worker()
                ctx = mp.get_context('spawn')
                self._pipe, theirs = ctx.Pipe()
                self._proc = ctx.Process(target=_worker, args=(step, theirs), name='view-jobs')
                self._proc.start()
                self._step = step
                theirs.close()
            self._pipe.send_bytes(job)
            return pickle.loads(self._pipe.recv_bytes())
        except (EOFError, OSError) as exc:
            self._end_worker()
            return {'error': 'the drawing process stopped (%s)' % (str(exc) or type(exc).__name__)}

    def _end_idle(self):
        with self.lock:
            if self._thread is None:
                self._end_worker()

    def _end_worker(self):
        proc, self._proc = self._proc, None
        if proc is not None and proc.is_alive():
            proc.terminate()


def lines_of(doc):
    keys = {v.get('geom') for s in doc.get('sheets') or [] for v in links.views(s)}
    return {k: view_geometry(k) for k in keys if view_geometry(k) is not None}


def draw(step, doc, vid):
    """Draw view `vid` of `doc` (a drawing dict; the lines it needs are registered). Returns (key, lines)."""
    from sheet2d.detailview import project_detail
    from sheet2d.engines import small_part_pct
    from sheet2d.exploded import project_exploded
    from sheet2d.section import project_section
    doc = DrawingDocument.from_dict(doc)
    _s, el = find_element(doc, vid)
    from sheet2d import auxview
    make = {'section': project_section, 'exploded': project_exploded, 'detail': project_detail, 'auxiliary': auxview.is_aux(el) and auxview.project}.get(el.get('kind'))
    if make is not None:
        key = make(step, doc, el)
        return key, view_geometry(key)
    pct = small_part_pct(doc.properties.get('small_part_pct'))
    return el['geom'], project_display(step, view_geometry(el['geom']).get('name'), el, pct)


def balloons_of(step, doc, vid, key, lines):
    """The balloons that have to go back onto their part in an exploded, section or detail view's new lines (partpick.rejoin). One
    that waits for its first balloons has none."""
    from sheet2d.partpick import rejoin
    doc = DrawingDocument.from_dict(doc)
    _s, el = find_element(doc, vid)
    if el.get('kind') not in ('section', 'exploded', 'detail') or el.get(first_explode.MARK):
        return {}
    register_view_geometry(key, lines)
    el['geom'] = key
    return rejoin(step, doc, vid)


def _worker(step, pipe):
    while True:
        try:
            job = pickle.loads(pipe.recv_bytes())
        except (EOFError, OSError):
            return
        try:
            for key, lines in job['lines'].items():
                register_view_geometry(key, lines)
            if job.get('update'):
                from sheet2d.commands import execute
                out = execute(job['doc'], 'update_views', {'step': step, 'features': job['features']})
                doc = out['document']
                answer = {'document': doc, 'result': out['result'],
                          'lines': {k: v for k, v in lines_of(doc).items() if not view_stale(k)}}
            else:
                key, lines = draw(step, job['doc'], job['id'])
                answer = {'key': key, 'lines': lines, 'parts': first_explode.parts_of(step, job['doc'], job['id'], lines),
                          'balloons': balloons_of(step, job['doc'], job['id'], key, lines)}
        except Exception as exc:  # noqa: BLE001 - shown on the view; the drawing is untouched
            answer = {'error': str(exc) or type(exc).__name__}
        pipe.send_bytes(pickle.dumps(answer))
