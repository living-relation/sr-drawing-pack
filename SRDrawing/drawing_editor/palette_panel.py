"""The editor's Model views panel (ADR-120): every view the model offers, drawn in the background, placed by drag.

Like SOLIDWORKS' View Palette: once the editor opens with the model, the eight standard views and the model's own
custom views (Fusion Named Views, kept in the drawing as `properties.model_views`) are drawn from the STEP by our
engine in one background run, so a view is ready the moment the engineer drags it onto the sheet. Views already on
the drawing with the same display are reused, not drawn again.

The run is its own process (spawned, like the engine's own workers), so the CAD kernel and VTK never run on two
threads of the editor at once and the page stays quick. It never changes the drawing: its lines come back in a
file and are registered under `palette:<view name>`. Placing a view is one command (`place_model_view`), one undo
step.
"""
import os
import pickle
import tempfile
import threading
import time

from sheet2d import palette
from sheet2d.commands import execute
from sheet2d.viewsheet import register_view_geometry, view_geometry

from . import links
from .freeplace import free_centre

NO_MODEL, BUILDING, READY, FAILED = 'no_model', 'building', 'ready', 'failed'


class ModelViews(object):
    def __init__(self, session):
        self.session = session
        self.state = NO_MODEL
        self.error = None
        self.seconds = None
        self.version = 0
        self.ready = {}        # view name -> lines key
        self._run = 0
        self._thread = None
        self._proc = None

    # ---- the background run ----
    def wanted_display(self, doc=None):
        from sheet2d.engines import new_view_display
        doc = doc if doc is not None else self.session.doc
        return new_view_display(doc.get('properties'))

    def entries(self, doc=None):
        doc = doc if doc is not None else self.session.doc
        return palette.entries(doc.get('properties'))

    def start(self, wait=False):
        """Draw the panel's views in the background (a new run replaces an older one). Nothing without the model.
        wait: run here and return when done (tests, scripts)."""
        self._run += 1
        run = self._run
        self._stop_process()
        self.ready = {}
        self.error = None
        self.seconds = None
        self.version += 1
        if self.session.step is None:
            self.state = NO_MODEL
            return
        self.state = BUILDING
        doc = self.session.doc
        display = self.wanted_display(doc)
        names = [e['view'] for e in self.entries(doc)]
        reused = self._reuse(doc, names, display)
        todo = [n for n in names if n not in reused]
        if wait:
            self._build(run, todo, display, self.session._small_pct(doc))
            return
        self._thread = threading.Thread(target=self._build, args=(run, todo, display, self.session._small_pct(doc)),
                                        name='model-views', daemon=True)
        self._thread.start()

    def _reuse(self, doc, names, display):
        """Lines of views already on the drawing with the panel's display: copied, not drawn again. None of them once
        the model changed: they show the old one."""
        if self.session.model_changed():
            return {}
        from sheet2d.engines import display_of, small_part_pct
        from sheet2d.viewsheet import geometry_pct
        pct = small_part_pct(self.session._small_pct(doc))
        done = {}
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') in ('detail', 'section', 'exploded', 'flat', 'auxiliary'):
                    continue
                geom = view_geometry(el.get('geom'))
                name = (geom or {}).get('name')
                if name in names and name not in done and display_of(geom) == display \
                        and geometry_pct(geom) == pct:
                    done[name] = self._register(name, geom)
        self.ready.update(done)
        if done:
            self.version += 1
        return done

    def _register(self, name, geom):
        key = palette.PALETTE_KEY % name
        register_view_geometry(key, dict(geom, name=name))
        return key

    def stop(self):
        """End the background run (the editor is closing)."""
        self._run += 1
        self._stop_process()

    def _stop_process(self):
        proc, self._proc = self._proc, None
        if proc is not None and proc.is_alive():
            proc.terminate()

    def _draw_elsewhere(self, run, todo, display, small_pct):
        """Draw the views in a spawned process; returns {view name: lines}. Raises RuntimeError if it fails."""
        import multiprocessing as mp
        fd, out = tempfile.mkstemp(prefix='srdp-model-views-', suffix='.pkl')
        os.close(fd)
        try:
            proc = mp.get_context('spawn').Process(target=_draw_job, args=(self.session.step, todo, display,
                                                                           small_pct, out), name='model-views')
            proc.start()
            if run == self._run:
                self._proc = proc
            proc.join()
            with open(out, 'rb') as handle:
                got = pickle.load(handle) if os.path.getsize(out) else None
        finally:
            if os.path.exists(out):
                os.remove(out)
        if got is None:
            raise RuntimeError('the view process stopped (exit code %s)' % proc.exitcode)
        if 'error' in got:
            raise RuntimeError(got['error'])
        return got['views']

    def _build(self, run, todo, display, small_pct):
        t0 = time.perf_counter()
        try:
            if todo:
                made = self._draw_elsewhere(run, todo, display, small_pct)
                if run != self._run:
                    return  # a newer run (another drawing opened) owns the panel now
                for name, geom in made.items():
                    self.ready[name] = self._register(name, geom)
            if run == self._run:
                self.state = READY
                self.seconds = round(time.perf_counter() - t0, 2)
        except Exception as exc:  # noqa: BLE001 - shown in the panel; the drawing is untouched
            if run == self._run:
                self.state = FAILED
                self.error = '%s: %s' % (type(exc).__name__, exc)
        finally:
            if run == self._run:
                self.version += 1

    def wait(self, timeout=None):
        if self._thread is not None:
            self._thread.join(timeout)

    # ---- what the page shows ----
    def _on_sheet(self, doc):
        names = set()
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('kind') not in ('detail', 'section', 'exploded', 'flat', 'auxiliary'):
                    names.add(links.view_name(el))
        return names

    def summary(self, doc):
        """For every scene: the panel's state and views, without pictures (the page asks for those with
        pictures() when `version` changes)."""
        placed = self._on_sheet(doc)
        return {
            'state': self.state, 'error': self.error, 'seconds': self.seconds, 'version': self.version,
            'model': self.session.step is not None,
            'views': [{'view': e['view'], 'label': e['label'], 'custom': e['custom'],
                       'ready': e['view'] in self.ready, 'on_sheet': e['view'] in placed}
                      for e in self.entries(doc)],
        }

    def pictures(self):
        """{view name: small picture} of every view drawn so far, and the version they belong to."""
        out = {}
        for name, key in list(self.ready.items()):
            pic = palette.thumbnail(view_geometry(key))
            if pic:
                out[name] = pic
        return {'version': self.version, 'state': self.state, 'pictures': out}

    def lines_for(self, name, display):
        """The panel's lines for view `name` when they were drawn in `display` (style, quality) with the
        drawing's small-part cutoff, else None."""
        from sheet2d.engines import display_of, small_part_pct
        from sheet2d.viewsheet import geometry_pct
        geom = view_geometry(self.ready.get(name))
        if geom is None or tuple(display_of(geom)) != tuple(display):
            return None
        if geometry_pct(geom) != small_part_pct(self.session._small_pct()):
            return None
        return geom

    # ---- placing a view ----
    def _lines(self, doc, name):
        """A lines key with this view's lines at the display a new view starts at: the panel's, else drawn now
        (needs the model)."""
        display = self.wanted_display(doc)
        if self.lines_for(name, display) is not None:
            return self.ready[name]
        if self.session.step is None:
            raise ValueError('open the editor with the model (from Fusion, or Open from vault) to add a %s view'
                             % palette.label_for(name, doc.get('properties')))
        key = palette.PALETTE_KEY % name
        el = {'w': 120.0, 'h': 90.0, 'style': display[0], 'quality': display[1]}
        from sheet2d.viewsheet import project_display
        register_view_geometry(key, project_display(self.session.step, name, el, self.session._small_pct(doc)))
        self.ready[name] = key
        self.version += 1
        return key

    def place(self, doc, a):
        """place_model_view: put panel view `view` on the open sheet (or `sheet`) centred at sheet mm (x, y), or without
        them in the free place nearest the middle (ADR-192), at the drawing's New view settings, as a free view. Returns (drawing, {'id', 'view', 'label'})."""
        name = a.get('view')
        known = {e['view']: e for e in self.entries(doc)}
        if name not in known:
            raise ValueError('no model view %r' % (name,))
        sheet_id = a.get('sheet') or self.session.sheet_id
        sheet = next((s for s in doc.get('sheets') or [] if s.get('id') == sheet_id), None)
        if sheet is None:
            raise ValueError('no sheet %r' % (sheet_id,))
        free = a.get('x') is None and a.get('y') is None
        try:
            cx, cy = (0.0, 0.0) if free else (float(a['x']), float(a['y']))
        except (KeyError, TypeError, ValueError):
            raise ValueError('x and y (sheet mm) are where the view goes; leave both out for the nearest free place')
        src = self._lines(doc, name)
        key = links._free_key(doc, name)
        register_view_geometry(key, dict(view_geometry(src)))
        out = execute(doc, 'place_view', {'sheet': sheet_id, 'x': cx, 'y': cy, 'w': 1.0, 'h': 1.0,
                                          'label': known[name]['label'], 'geom': key,
                                          'style': self.wanted_display(doc)[0],
                                          'quality': self.wanted_display(doc)[1],
                                          'scale': doc['properties'].get('new_view_scale') or ''})
        doc = out['document']
        sheet, el = links.find_view(doc, out['result']['id'])
        el['link'] = dict(links.FREE)
        links._resize(doc, sheet, el)
        if free:
            cx, cy = free_centre(self.session, doc, el)
        el['x'] = round(cx - float(el['w']) / 2.0, 4)
        el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, {'id': el['id'], 'view': name, 'label': el.get('label')}


def _draw_job(step, names, display, small_pct, out):
    """The background process: draw the views and write them to `out` (pickle), or the error."""
    try:
        made, _timing = palette.build(step, names, display, small_pct)
        got = {'views': made}
    except Exception as exc:  # noqa: BLE001 - reported in the panel
        got = {'error': '%s: %s' % (type(exc).__name__, exc)}
    with open(out, 'wb') as handle:
        pickle.dump(got, handle)
