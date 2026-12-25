"""XQ exact lines: real STEP edges, visibility from a GPU depth buffer.

Ported from sr-drawing-pack research/render-tests/xq_render.py (ADR-051, ADR-052).
Needs OCP, VTK and numpy. Without them the engine reports that it cannot run.

Each view has a display mode (ADR-074, styles={'right': 'wireframe'}):
hidden lines removed ('visible', the default: visible edges, short breaks in a
visible run closed), hidden lines visible ('hidden_dashed': the hidden edges
added as dashed 'hid' lines, except where a visible line covers them),
wireframe (every edge and silhouette, solid) or shaded with edges ('shaded':
the visible edges plus a shaded picture from the same camera). A quality per
view (qualities={'top': 'draft'}): draft is Quick Look, high is Exact Lines.
Tangent edges per view: visible (thin solid), hidden or dashed. Trimetric
round edges that are ellipses are fitted as ellipses. A STEP file is read
once and cached by its hash.
"""
import json
import math
import os
import threading
import time

from sheet2d.engines import SHADED, VIEW_STYLES, small_part_pct
from sheet2d.engines.curves import analytic_curve, bridge_gaps, fit_chain
from vieweng.window import _draw_depth, _offscreen_window
from vieweng import tidy as _tidy

PAPER_PX = 0.02
OVER_PX = 6.0  # a line drawn on to meet its neighbour may pass the model by up to this many pixels; it is cut back
REACH_MAX = 200  # faces measured exactly, at most, to find how far a model goes to one side
PAPER_DEFL = 0.02
SMOOTH_DEG = 30.0
# One depth picture never asks the graphics driver for more than this on a side.
# A larger view is drawn in tiles and stitched. 16384 in one buffer crashed a driver.
TILE = 4096
MAX_RES = 8192
# The shaded picture of a shaded-with-edges view: at most this many pixels on its long side.
SHADE_PX = 1600


class XqEngine(object):
    name = 'xq'
    label = 'XQ exact lines'

    def available(self):
        missing = [name for name in ('numpy', 'vtk', 'OCP') if not _imports(name)]
        if missing:
            return False, 'XQ needs %s' % ', '.join(missing)
        return True, ''

    def project_view(self, name, parts=None, step=None, **opts):
        views, _timing = self.project_views((name,), step=step, **opts)
        return views[name]

    def project_views(self, names, parts=None, step=None, **opts):
        ok, why = self.available()
        if not ok:
            raise RuntimeError(why)
        if not step:
            raise ValueError('the XQ engine reads a STEP file')
        mode = opts.get('mode') or 'exact'
        if mode not in ('exact', 'quick'):
            raise ValueError('XQ mode must be exact or quick')
        return _render(step, tuple(names), workers=opts.get('workers'), mode=mode,
                       styles=opts.get('styles'), qualities=opts.get('qualities'), small_pct=opts.get('small_pct'))


def _imports(name):
    try:
        __import__(name)
        return True
    except Exception:
        return False


def cache_dir():
    folder = os.environ.get('SRDP_CACHE') or os.path.join(
        os.path.expanduser('~'), '.cache', 'sr-drawing-pdf', 'xq')
    os.makedirs(folder, exist_ok=True)
    return folder


def scratch(path):
    """A name of its own to write `path` under: the editor draws in more than one thread and more than one process."""
    return '%s.%d.%d.tmp' % (path, os.getpid(), threading.get_ident())


def put(tmp, path, tries=6):
    """Move a finished file to its place. Windows refuses while another view has the old one open, so try again for about
    a second. True when it is there. The cache only saves time, so a file that cannot be moved is dropped."""
    for turn in range(tries):
        try:
            os.replace(tmp, path)
            return True
        except OSError:
            time.sleep(0.03 * 2 ** turn if turn < tries - 1 else 0)
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


_HASH_MEMO = {}


def _hash(path):
    """The STEP cache key: the same sha256 fingerprint the drawing file records (ADR-053, ADR-060). Kept per file,
    size and change time, so the editor's next view does not read a big STEP again just to fingerprint it."""
    from sheet2d.drawingfile import step_fingerprint
    try:
        st = os.stat(path)
        stamp = (os.path.realpath(path), st.st_size, st.st_mtime_ns)
    except OSError:
        return step_fingerprint(path)
    sha = _HASH_MEMO.get(stamp)
    if sha is None:
        sha = step_fingerprint(path)
        if len(_HASH_MEMO) > 64:
            _HASH_MEMO.clear()
        _HASH_MEMO[stamp] = sha
    return sha


def load_shape(step, sha=None):
    """(shape, seconds, from_step, names). The second call reads the cached brep.

    names is one string per solid, in the same order. The brep cache does not
    keep names, so they are stored beside it. An old cache has no names.
    sha: the STEP's fingerprint when the caller already has it.
    """
    import time
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    t0 = time.perf_counter()
    # r2: the cached shape keeps each part's assembly position. Older caches do not.
    # r3: names skip type names such as COMPOUND (GENERIC_NAMES); r2 names may hold them.
    cache = os.path.join(cache_dir(), (sha or _hash(step)) + '.r3.brep')
    names_path = cache + '.names.json'
    if os.path.isfile(cache):
        shape = TopoDS_Shape()
        BinTools.Read_s(shape, cache)
        names = []
        if os.path.isfile(names_path):
            try:
                with open(names_path, encoding='utf-8') as handle:
                    names = json.load(handle)
            except (OSError, ValueError):
                names = []
        return shape, time.perf_counter() - t0, False, names
    shape, names = _read_step(step)
    names_tmp = scratch(names_path)
    with open(names_tmp, 'w', encoding='utf-8') as handle:
        json.dump(list(names), handle)
    if put(names_tmp, names_path):          # the names first: a cached shape without them would lose them for good
        tmp = scratch(cache)
        BinTools.Write_s(shape, tmp)
        put(tmp, cache)
    return shape, time.perf_counter() - t0, True, names


# The triangles and sampled edges of one STEP, kept by its fingerprint and the two sizes they were made at
# (ADR-053 caches the read; this keeps what comes after it). In memory for the editor's later views, on disk
# for the next SR Drawing click. b1: the layout of the saved tuple; a new layout needs a new tag.
# A big assembly's build is hundreds of MB (the AOI: 473 MB), so the disk keeps only the newest few.
GENERIC_NAMES = frozenset(('COMPOUND', 'COMPSOLID', 'SOLID', 'SHELL', 'FACE', 'BODY', 'PART', 'SHAPE'))


def _generic(name):
    """True for a type name a STEP writer gives an unnamed shape (COMPOUND, COMPOUND:1, SOLID (2)...)."""
    import re
    if name.strip().startswith('=>['):  # OCC's own label path for an unnamed shape
        return True
    base = re.sub(r'(\s*\(\d+\))?(:\d+)?$', '', name.strip())
    return base.upper() in GENERIC_NAMES

BUILD_TAG = 'b6'  # b6: curves sampled to defl at quarter points too; b5: smooth bodies carry no edges; b4: threads carry pitch and ends; small parts by size (ADR-114)
BUILD_MEMO_SIZE = 2
BUILD_DISK_KEEP = 3
_BUILD_MEMO = {}


def _build_key(sha, defl, step_len, small_pct=None):
    return '%s.%.6g.%.6g.s%.4g' % (sha, defl, step_len, small_part_pct(small_pct))


def _build_path(key):
    return os.path.join(cache_dir(), '%s.%s.pkl' % (key, BUILD_TAG))


def _load_build(key):
    """The saved build for this key, or None. A damaged file counts as missing."""
    import pickle
    if key in _BUILD_MEMO:
        return _BUILD_MEMO[key]
    path = _build_path(key)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, 'rb') as handle:
            build = pickle.load(handle)
    except Exception:
        return None
    try:
        os.utime(path)  # newest use, so the trim keeps it
    except OSError:
        pass
    _remember_build(key, build)
    return build


def _remember_build(key, build):
    _BUILD_MEMO.pop(key, None)
    _BUILD_MEMO[key] = build
    while len(_BUILD_MEMO) > BUILD_MEMO_SIZE:
        _BUILD_MEMO.pop(next(iter(_BUILD_MEMO)))


def _save_build(key, build):
    """Keep the build in memory and on disk. The hardware solids are dropped first: the views use only their
    edges and triangles."""
    import pickle
    V, F, CN, points, counts, tangent, analytic, hardware, unique_solids, faceted, threads = build
    build = (V, F, CN, points, counts, tangent, analytic,
             [(None, edges, tris) for _solid, edges, tris in hardware], unique_solids, faceted, threads)
    _remember_build(key, build)
    path = _build_path(key)
    tmp = scratch(path)
    try:
        with open(tmp, 'wb') as handle:
            pickle.dump(build, handle, protocol=4)
        put(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
    _trim_builds()
    return build


def _trim_builds(keep=None):
    """Delete all but the `keep` most recently used saved builds, and any build saved in an older layout."""
    keep = BUILD_DISK_KEEP if keep is None else keep
    folder = cache_dir()
    try:
        names = [n for n in os.listdir(folder) if n.endswith('.pkl')]
    except OSError:
        return
    current, stale = [], []
    for name in names:
        (current if name.endswith('.%s.pkl' % BUILD_TAG) else stale).append(os.path.join(folder, name))

    def used(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return 0.0
    current.sort(key=used, reverse=True)
    for path in stale + current[keep:]:
        try:
            os.remove(path)
        except OSError:
            pass


# What a view needs from the model once its build is saved: the box of its solids. Kept beside the brep, so a view
# drawn from a saved build does not read the model's shape at all (the AOI: 1.6 s per editor view).
FACTS_TAG = 'f1'
_FACTS_MEMO = {}


def _facts_path(sha):
    return os.path.join(cache_dir(), '%s.%s.facts.json' % (sha, FACTS_TAG))


def _load_facts(sha):
    """(lo, hi) of the model's solids, or None when not saved yet. Exact: JSON keeps every float64 bit."""
    import numpy as np
    if (cache_dir(), sha) in _FACTS_MEMO:
        return _FACTS_MEMO[(cache_dir(), sha)]
    try:
        with open(_facts_path(sha), 'r', encoding='utf-8') as handle:
            raw = json.load(handle)
        if raw.get('code') != _code_stamp():
            return None  # made by other engine code: read the model again
        facts = (np.array(raw['lo'], dtype=float), np.array(raw['hi'], dtype=float))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    _FACTS_MEMO[(cache_dir(), sha)] = facts
    return facts


def _save_facts(sha, lo, hi):
    import numpy as np
    facts = (np.array(lo, dtype=float), np.array(hi, dtype=float))
    _FACTS_MEMO[(cache_dir(), sha)] = facts
    path = _facts_path(sha)
    tmp = scratch(path)
    try:
        with open(tmp, 'w', encoding='utf-8') as handle:
            json.dump({'lo': facts[0].tolist(), 'hi': facts[1].tolist(), 'code': _code_stamp()}, handle)
        put(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return facts


# Finished views, kept by everything that decides their lines: the saved build's key, the view's name, display mode,
# quality and depth size, and the engine's own code. Changing one view's display, adding a view the
# drawing had before, undo, reopening the drawing or the next SR Drawing click on the same model takes the other views
# from here instead of drawing them again: the same lines, because they are the lines that were drawn. In memory for
# the editor; on disk (newest VIEW_DISK_KEEP) for the next session. VIEW_TAG: a new layout of the stored view.
VIEW_TAG = 'v5'  # SRDP_VIEW_REUSE=0 draws every view again (tests that compare two ways of drawing)
VIEW_MEMO_SIZE = 24
VIEW_DISK_KEEP = 64
_VIEW_MEMO = {}
_CODE_STAMP = []


def _code_stamp():
    """A fingerprint of the engine code a view is drawn with (every .py in vieweng and sheet2d) and the numpy and VTK
    versions: any change to them draws views again instead of reusing old ones."""
    if not _CODE_STAMP:
        import hashlib
        import numpy as np
        digest = hashlib.sha256()
        here = os.path.dirname(os.path.abspath(__file__))
        for top in (here, os.path.join(os.path.dirname(here), 'sheet2d')):
            for folder, dirs, files in os.walk(top):
                dirs.sort()
                for name in sorted(files):
                    if name.endswith('.py'):
                        digest.update(name.encode('utf-8'))
                        with open(os.path.join(folder, name), 'rb') as handle:
                            digest.update(handle.read())
        try:
            import vtk
            vtk_version = vtk.vtkVersion.GetVTKVersion()
        except Exception:
            vtk_version = '?'
        digest.update(('%s|%s' % (np.__version__, vtk_version)).encode('utf-8'))
        _CODE_STAMP.append(digest.hexdigest()[:16])
    return _CODE_STAMP[0]


def _view_key(build_key, name, style, quality, res):
    import hashlib
    text = '%s|%s|%s|%s|%s|%s|%d|%s|%s' % (build_key, BUILD_TAG, VIEW_TAG, name, style, quality, res,
                                           _code_stamp(), cache_dir())
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:32]


def _views_dir():
    folder = os.path.join(cache_dir(), 'views')
    os.makedirs(folder, exist_ok=True)
    return folder


def _load_view(key):
    """A stored view (a fresh copy the caller may change), or None."""
    import pickle
    data = _VIEW_MEMO.get(key)
    if data is None:
        path = os.path.join(_views_dir(), key + '.pkl')
        try:
            with open(path, 'rb') as handle:
                data = handle.read()
            os.utime(path)
        except OSError:
            return None
        _remember_view(key, data)
    try:
        return pickle.loads(data)
    except Exception:
        _VIEW_MEMO.pop(key, None)
        return None


def _remember_view(key, data):
    _VIEW_MEMO.pop(key, None)
    _VIEW_MEMO[key] = data
    while len(_VIEW_MEMO) > VIEW_MEMO_SIZE:
        _VIEW_MEMO.pop(next(iter(_VIEW_MEMO)))


def _save_view(key, view):
    import pickle
    data = pickle.dumps(view, protocol=4)
    _remember_view(key, data)
    folder = _views_dir()
    path = os.path.join(folder, key + '.pkl')
    tmp = scratch(path)
    try:
        with open(tmp, 'wb') as handle:
            handle.write(data)
        put(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return
    try:
        names = [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith('.pkl')]
    except OSError:
        return
    if len(names) > VIEW_DISK_KEEP:
        def used(path):
            try:
                return os.path.getmtime(path)
            except OSError:
                return 0.0
        names.sort(key=used, reverse=True)
        for old in names[VIEW_DISK_KEEP:]:
            try:
                os.remove(old)
            except OSError:
                pass


def _read_step(path):
    """(shape, names). Names are read from the STEP file. A plain brep has none."""
    try:
        shape, names = _read_xcaf(path)
        if shape is not None:
            return shape, names
    except Exception:
        pass
    from OCP.STEPControl import STEPControl_Reader
    reader = STEPControl_Reader()
    reader.ReadFile(path)
    reader.TransferRoots()
    return reader.OneShape(), []


def _read_xcaf(path):
    """Solids in explorer order, each with the product name and its real position.

    A reference (an instance) carries a location. Nested assemblies multiply
    those locations. The shape that is stored on the part is only the prototype,
    so it has to be moved by the whole chain.
    """
    from OCP.BRep import BRep_Builder
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDF import TDF_Label
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS_Compound
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
    from OCP.collections import Sequence_TDF_Label

    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    if reader.ReadFile(path) != IFSelect_ReturnStatus.IFSelect_RetDone:
        return None, []
    reader.Transfer(doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    solids = []
    names = []

    def label_name(label):
        attr = TDataStd_Name()
        if label.FindAttribute(TDataStd_Name.GetID_s(), attr):
            return attr.Get().ToExtString()
        return ''

    def add_shape(shape, name):
        if shape is None or shape.IsNull():
            return
        explorer = TopExp_Explorer(shape, TopAbs_SOLID)
        while explorer.More():
            solids.append(explorer.Current())
            names.append(name or '')
            explorer.Next()

    def walk(label, parent, inherited):
        own = label_name(label)
        # STEP writers name unnamed shapes after their type (COMPOUND, SOLID...): keep the
        # instance or parent name then, as handbuilt-cad does, so the BOM never shows a type.
        name = next((n for n in (own, inherited) if n and not _generic(n)), None)
        if name is None:  # nothing better: a type name reads better than OCC's '=>[0:1:1:2]' label path
            name = next((n for n in (own, inherited) if n and not n.startswith('=>[')), '')
        if XCAFDoc_ShapeTool.IsReference_s(label):
            referred = TDF_Label()
            if XCAFDoc_ShapeTool.GetReferredShape_s(label, referred):
                inst = XCAFDoc_ShapeTool.GetLocation_s(label)
                walk(referred, parent.Multiplied(inst), name)
            return
        kids = Sequence_TDF_Label()
        if XCAFDoc_ShapeTool.GetComponents_s(label, kids, False) and kids.Length():
            for index in range(1, kids.Length() + 1):
                walk(kids.Value(index), parent, name)
            return
        shape = tool.GetShape_s(label)
        if shape is None or shape.IsNull():
            return
        add_shape(shape.Located(parent), name)

    free = Sequence_TDF_Label()
    tool.GetFreeShapes(free)
    origin = TopLoc_Location()
    for index in range(1, free.Length() + 1):
        walk(free.Value(index), origin, '')
    if not solids:
        return None, []
    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    return compound, names


def _view_quality(name, qualities, mode):
    """'draft' (Quick Look) or 'high' (Exact Lines) for this view; mode sets the default."""
    from sheet2d.engines import QUALITIES
    default = 'draft' if mode == 'quick' else 'high'
    value = qualities.get(name) if isinstance(qualities, dict) else qualities
    value = value or default
    if value not in QUALITIES:
        raise ValueError('view quality must be one of %s' % ', '.join(QUALITIES))
    return value


def _view_style(name, styles):
    """The view's display mode (sheet2d.engines.VIEW_STYLES, ADR-074); 'visible' (hidden lines removed)
    unless the view asks for another.

    styles is None, one style for every view, or a map of view name to style.
    """
    if styles is None:
        value = 'visible'
    elif isinstance(styles, str):
        value = styles
    elif isinstance(styles, dict):
        value = styles.get(name) or 'visible'
    else:
        raise ValueError('styles must be a style name or a map of view name to style')
    if value not in VIEW_STYLES:
        raise ValueError('view style must be one of %s' % ', '.join(VIEW_STYLES))
    return value


# Views drawn side by side, each in its own worker process, once the model's build is saved: the same lines as one
# after another (every worker reads the same saved build), in about the time of the slowest view. A small model
# draws faster in one process (a worker needs about 2 s to start), so it is used from PARALLEL_MIN_TRIS triangles.
# SRDP_VIEW_WORKERS=1 turns it off.
PARALLEL_MIN_TRIS = 50000
# Memory one view takes while it is drawn: measured 3.4 to 3.9 GB for the AOI (2.4 million triangles) and 1.9 GB for
# FH-200 (0.18 million), 2026-12-22. Only as many views as fit in the free memory are drawn at once, with some left for
# Fusion and the editor (ADR-186).
VIEW_BASE_MB = 1600
VIEW_MB_PER_MTRI = 950
MEMORY_KEPT_MB = 2048


def _free_memory_mb():
    """Memory free for new programs now, in MB; None when the system does not say."""
    try:
        if os.name == 'nt':
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_uint32), ('dwMemoryLoad', ctypes.c_uint32)] + [
                    (name, ctypes.c_uint64) for name in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile',
                                                         'ullAvailPageFile', 'ullTotalVirtual', 'ullAvailVirtual',
                                                         'ullAvailExtendedVirtual')]
            status = Status()
            status.dwLength = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return status.ullAvailPhys // (1 << 20)
        with open('/proc/meminfo') as handle:
            for line in handle:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, AttributeError):
        pass
    return None


def _views_that_fit(tris):
    """How many views of a model with `tris` triangles fit in the free memory at once (at least one)."""
    free = _free_memory_mb()
    if free is None:
        return 2
    return max(1, int((free - MEMORY_KEPT_MB) // (VIEW_BASE_MB + VIEW_MB_PER_MTRI * tris / 1e6)))


def _view_workers(names, workers, tris):
    try:
        wanted = int(os.environ.get('SRDP_VIEW_WORKERS') or 0)
    except ValueError:
        wanted = 0
    if wanted == 1 or len(names) < 2 or tris < PARALLEL_MIN_TRIS:
        return 1
    # The caller only waits while its views are drawn, so every core can draw one.
    return min(_cpu_workers(wanted or workers or (os.cpu_count() or 2), len(names)), _views_that_fit(tris))


def _view_job(args):
    """Worker: one view from the saved build. facts (sha, lo, hi) spare it fingerprinting and reading the model."""
    step, name, opts, facts = args
    views, timing = _render(step, (name,), _in_worker=True, _facts=facts, **opts)
    return name, views[name], timing


def _render(step, names, workers=None, mode='exact', styles=None, qualities=None, small_pct=None,
            given=None, _in_worker=False, _facts=None):
    """given (section views, ADR-117): {'shape', 'key', 'bases': {name: (toward, right, up)}, 'threads',
    'cutoff'} draws an already cut shape from its own directions instead of reading `step`."""
    import time
    import numpy as np
    from sheet2d.project import VIEW_NAMES, _basis as _named_basis
    bases = (given or {}).get('bases') or {}

    def _basis(name):
        return bases[name] if name in bases else _named_basis(name)

    t0 = time.perf_counter()
    view_styles = {name: _view_style(name, styles) for name in names}
    view_qualities = {name: _view_quality(name, qualities, mode) for name in names}
    if given:
        sha = given['key']
        shape, read_s, from_step, part_names = given['shape'], 0.0, False, list(given.get('names') or [])
        # A loose sheet face is not part of a solid. It must not stretch the view.
        shape = _solids(shape)
        lo, hi = _bbox(shape)
    else:
        sha = _facts[0] if _facts else _hash(step)
        facts = _facts[1:] if _facts else _load_facts(sha)
        shape, read_s, from_step, part_names = None, 0.0, False, []
        if facts is None:
            shape, read_s, from_step, part_names = load_shape(step, sha)
            shape = _solids(shape)  # a loose sheet face is not part of a solid; it must not stretch the view
            facts = _save_facts(sha, *_bbox(shape))
        lo, hi = facts
    small_pct = small_part_pct(small_pct)
    cutoff = small_pct / 100.0 * float(np.max(hi - lo))
    if given and given.get('cutoff') is not None:
        cutoff = given['cutoff']  # the whole model's, not the cut half's
    # Depth pixels follow the sheet scale the mesh views would pick, about 0.02 mm on paper.
    # The build (triangles + sampled edges) is sized from the model alone: the standard views and full quality,
    # whatever views this call asks for. So one view added in the editor, or a draft view, reuses the build the
    # sheet made instead of meshing the whole model again (AOI: 61 s -> 14 s for one added view).
    sized = names if given else tuple(VIEW_NAMES) + tuple(n for n in names if n not in VIEW_NAMES)
    # A detail view (ADR-165) draws only its window, at its own scale: the mesh, edge samples and depth pixels are
    # sized for the detail's paper (the same 0.02 mm every view gets), not the parent's.
    window = (given or {}).get('window')
    scale = float(window['scale']) if window else _rough_scale(lo, hi, sized, bases)
    defl = PAPER_DEFL / max(scale, 1e-6)
    size = float(max(window['ext'])) if window else float(np.linalg.norm(hi - lo))
    full_res = int(min(MAX_RES, max(512, (size * scale) / PAPER_PX)))
    # Draft quality is Quick Look: a 2048 px depth picture and no arc fitting (ADR-052).
    view_res = {name: (min(full_res, 2048) if view_qualities[name] == 'draft' else full_res) for name in names}
    res = max(view_res.values()) if given and view_res else full_res
    step_len = 0.7 * size / res
    t_mesh = time.perf_counter()
    key = _build_key(sha, defl, step_len, small_pct)
    build = _load_build(key)
    if build is not None:
        V, F, CN, points, counts, tangent, analytic, hardware, unique_solids, faceted, threads = build
        mesh_s = time.perf_counter() - t_mesh
        edge_s = 0.0
    else:
        if shape is None:  # the box was known; the build is not saved (a new size, or trimmed): read the model now
            shape, read_s, from_step, part_names = load_shape(step, sha)
            shape = _solids(shape)
        # A detail view samples only the edges that come near its window (ADR-175).
        near = _near_rects(shape, *_basis(names[0])[1:], window, WINDOW_PAD_PX * size / res) if window else None
        # A cut shape (section) has no repeats; moved whole solids (exploded view, ADR-123) still do.
        repeated = None if given and not given.get('repeat') else \
            _repeated_build(shape, defl, step_len, part_names, workers, cutoff, near)
        if repeated is None:
            V, F, CN = _mesh_arrays(shape, defl)
            mesh_s = time.perf_counter() - t_mesh
            t_edge = time.perf_counter()
            plain, plain_names, faceted = _facet_split(shape, part_names, step_len)
            plain = _drop_smooth(plain) if plain is not None else None
            plain, hardware = _small_split(plain, cutoff) if plain is not None else (None, [])
            if hardware or plain is None:
                if plain is None:
                    points, counts, tangent, analytic = _empty_edges()
                else:
                    points, counts, tangent, analytic = _edges(plain, defl, step_len, workers, near)
                hardware = [(solid, _edges(solid, defl, step_len, 1), _solid_triangles(solid)) for solid in hardware]
            else:
                points, counts, tangent, analytic = _edges(plain, defl, step_len, workers, near)
            threads = _find_threads(plain) if plain is not None else []
            edge_s = time.perf_counter() - t_edge
            unique_solids = None
        else:
            V, F, CN, points, counts, tangent, analytic, hardware, unique_solids, faceted, threads, mesh_s, edge_s = \
                repeated
        V, F, CN, points, counts, tangent, analytic, hardware, unique_solids, faceted, threads = _save_build(
            key, (V, F, CN, points, counts, tangent, analytic, hardware, unique_solids, faceted, threads))
    if given and given.get('threads') is not None:
        threads = given['threads']
    # Views drawn before from this build with the same display come back as they were drawn (_VIEW_MEMO).
    stored = {}
    view_keys = {}
    if not (given or _in_worker) and os.environ.get('SRDP_VIEW_REUSE', '1') != '0':
        for name in names:
            view_keys[name] = _view_key(key, name, view_styles[name], view_qualities[name], view_res[name])
            tv = time.perf_counter()
            view = _load_view(view_keys[name])
            if view is not None:
                view['seconds'] = time.perf_counter() - tv
                stored[name] = view
    todo = [name for name in names if name not in stored]
    width = 1 if (given or _in_worker) else _view_workers(todo, workers, len(F))
    if width > 1:
        opts = {'mode': mode, 'styles': styles, 'qualities': qualities, 'small_pct': small_pct,
                'workers': 1}
        t_views = time.perf_counter()
        with _process_pool(width) as pool:
            done = list(pool.map(_view_job, [(step, name, opts, (sha, lo, hi)) for name in todo], chunksize=1))
        drawn = {name: view for name, view, _t in done}
        for name in todo:
            if name in view_keys:
                _save_view(view_keys[name], drawn[name])
        drawn.update(stored)
        views = {name: drawn[name] for name in names}
        timing = {
            'engine': 'xq', 'read_s': round(read_s, 3), 'from_step': from_step, 'build_cached': build is not None,
            'mesh_s': round(mesh_s, 3), 'edges_s': round(edge_s, 3),
            'views_s': round(time.perf_counter() - t_views, 3), 'total_s': round(time.perf_counter() - t0, 3),
            'per_view': {name: round(view['seconds'], 3) for name, view in views.items()},
            'res': res, 'unique_solids': unique_solids, 'view_workers': width, 'views_reused': sorted(stored),
            'faceted': sorted({name or 'unnamed body' for name, _data in faceted}),
        }
        return views, timing
    depth = _Depth(V, F) if todo else None
    home = depth.center.copy() if depth is not None else None
    exact_box = []  # made on the first view that needs it (draft views never do)
    views = {}
    per = {}
    corners = _corners(lo, hi)
    for name in names:
        if name in stored:
            views[name] = stored[name]
            per[name] = round(stored[name]['seconds'], 3)
            continue
        tv = time.perf_counter()
        toward, right, up = _basis(name)
        c = np.array(toward, float)
        r = np.array(right, float)
        u = np.array(up, float)
        ext_r = float(np.ptp(corners @ r))
        ext_u = float(np.ptp(corners @ u))
        if window:
            # The depth picture covers the window only, centred on it (orthographic: nothing outside the window on
            # paper can hide anything inside it).
            ext_r, ext_u = (float(e) for e in window['ext'])
            depth.center = float(window['center'][0]) * r + float(window['center'][1]) * u + float(home @ c) * c
        style = view_styles[name]
        zb, to_win, dz, px, shade = depth.render(c, r, u, ext_r, ext_u, view_res[name], shaded=style in SHADED)
        use_points, use_counts, use_tangent, use_analytic, masks = _with_hardware_outline(
            points, counts, tangent, analytic, hardware, r, u)
        use_points, use_counts, use_tangent, use_analytic = _with_facet_outline(
            use_points, use_counts, use_tangent, use_analytic, faceted, c)
        sides = [i for i, th in enumerate(threads) if abs(float(np.asarray(th[1], float) @ c)) < THREAD_SIDE_COS]
        everyone = list(range(len(threads)))
        if view_qualities[name] == 'high' and not window and not exact_box and shape is None:
            # a saved build (ADR-124) skips reading the model; the exact re-check (ADR-125) needs it: read it once now
            shape, read_s, from_step, part_names = load_shape(step, sha)
            shape = _solids(shape)
        t_thr = time.perf_counter()
        thread_lines, thread_infos = _thread_lines(threads, c, r, u, zb, to_win, dz, px, defl,
                                                   wire=style == 'wireframe', analytic=analytic,
                                                   hidden=style == 'hidden_dashed')
        thread_s = time.perf_counter() - t_thr
        lines = _view_lines(
            V, F, CN, use_points, use_counts, use_tangent, use_analytic,
            c, r, u, zb, to_win, dz, px, defl, name, view_qualities[name] == 'high',
            masks=masks, span=max(ext_r, ext_u), wire=style == 'wireframe', hidden=style == 'hidden_dashed',
            thread_sides=(threads, sides), thread_teeth=(threads, everyone),
            whole_rims={line.get('thread') for line in thread_lines if line['thread_part'] == 'rim'},
            # A detail's depth pixels are already sized for its paper, so the exact re-check (ADR-125), costly on
            # curved faces at that fine a mesh, is left out there (ADR-165).
            exact=_exact_for(exact_box, shape, defl) if view_qualities[name] == 'high' and not window else None)
        lines = _without_rim_pieces(lines, thread_lines)
        lines.extend(thread_lines)
        start = None
        if window:
            boxes = _line_boxes(lines)
            start = _clean_start(lines, boxes, px)
            lines = _near_window(lines, boxes, window, WINDOW_PAD_PX * px)
        if style != 'wireframe':
            # One line per edge, ends that meet, loops that close (ADR-122).
            lines = _tidy.join_ends(_clean_lines(_tidy.drop_retraces(lines, px), px, start), px)
        lines = _thin_polylines(lines, SIMPLIFY_PX * px)
        if style != 'wireframe':
            lines = _tidy.sharp_corners(lines, px)
        true_edges = {}
        if exact_box and not window:
            lines, true_edges = _to_true_edge(lines, exact_box[0], r, u, max(2.0 * defl, 2.0 * px), OVER_PX * px)
        us = [p[0] for line in lines for p in _pts_of(line)]
        vs = [p[1] for line in lines for p in _pts_of(line)]
        if window:
            cu, cv = (float(x) for x in window['center'])
            us, vs = [cu - ext_r / 2.0, cu + ext_r / 2.0], [cv - ext_u / 2.0, cv + ext_u / 2.0]
        elif not us:
            us = list(corners @ r)
            vs = list(corners @ u)
        extent = [min(us), max(us), min(vs), max(vs)]
        for side, true in true_edges.items():
            extent[side] = true
        views[name] = {
            'name': name,
            'style': style,
            'quality': view_qualities[name],
            'shade': shade,
            'px_per_model_mm': 1.0 / px if px else None,
            'faceted': sorted({body or 'unnamed body' for body, _data in faceted}),
            'threads': thread_infos,
            'thread_s': round(thread_s, 4),
            'small_pct': small_pct,
            'lines': lines,
            'extent': tuple(extent),
            'seconds': time.perf_counter() - tv,
        }
        if exact_box:
            views[name]['exact_checked'], views[name]['exact_hidden'] = exact_box[0].checked, exact_box[0].hidden
            exact_box[0].checked = exact_box[0].hidden = 0
        _NEAR.clear()  # the depth picture's block maximum goes with the picture
        if name in view_keys:
            _save_view(view_keys[name], views[name])
        per[name] = round(views[name]['seconds'], 3)
    timing = {
        'engine': 'xq',
        'read_s': round(read_s, 3),
        'from_step': from_step,
        'build_cached': build is not None,
        'mesh_s': round(mesh_s, 3),
        'edges_s': round(edge_s, 3),
        'views_s': round(sum(v['seconds'] for v in views.values()), 3),
        'total_s': round(time.perf_counter() - t0, 3),
        'per_view': per,
        'res': res,
        'unique_solids': unique_solids,
        'faceted': sorted({name or 'unnamed body' for name, _data in faceted}),
        'views_reused': sorted(stored),
    }
    return views, timing


SIMPLIFY_PX = 0.25  # a polyline point closer than this many depth pixels to its chain adds nothing

# Clean-up of a view's lines (no line is moved; only repeats and loose specks go):
# - a stretch of a line drawn on top of a line already kept (within DUP_PX depth pixels for DUP_RUN_PX or more)
#   is dropped: one edge seen from two parts, a tangent edge under a sharp one. Visible lines win over tangent
#   lines; true curves are kept before sampled ones.
# - a short open line (under SPECK_PX, about 0.3 mm on paper) whose two ends touch nothing is a speck, not an edge.
DUP_PX = 1.0
DUP_RUN_PX = 6.0
SPECK_PX = 15.0
CLEAN_STYLES = ('vis', 'thin')
DEFLECT_SPLITS = 6  # a chord that misses its curve is halved at most this many times
SAME_RING_PX = 0.35  # a circle or arc is a repeat only when it sits on a kept one this closely (centre and radius;
# a fitted copy of an exact ring is off by up to 0.3 px; a counterbore's rings are 0.8 px apart or more on RTR V2)


def _line_samples(line, step):
    """(n, 2) samples along a line, about `step` apart."""
    import numpy as np
    from sheet2d.engines.curves import arc_points
    kind = line.get('kind')
    if kind == 'poly':
        pts = np.asarray(line.get('pts') or [], float).reshape(-1, 2)
    elif kind in ('circle', 'ellipse'):
        cx, cy = line['c']
        rx, ry = (line['r'], line['r']) if kind == 'circle' else (line['rx'], line['ry'])
        rot = line.get('rot') or 0.0
        n = int(min(20000, max(16, np.ceil(2 * np.pi * max(rx, ry) / step))))
        t = np.linspace(0.0, 2 * np.pi, n + 1)
        c, s = np.cos(rot), np.sin(rot)
        lx, ly = rx * np.cos(t), ry * np.sin(t)
        return np.column_stack((cx + c * lx - s * ly, cy + s * lx + c * ly))
    elif kind == 'arc':
        n = int(min(20000, max(4, np.ceil(abs(line['a1'] - line['a0']) * line['r'] / step))))
        pts = np.asarray(arc_points(line, n), float)
    else:
        return np.zeros((0, 2))
    if len(pts) < 2:
        return pts
    seg = np.hypot(*np.diff(pts, axis=0).T)
    pieces = np.maximum(1, np.ceil(seg / step).astype(int))
    index = np.repeat(np.arange(len(seg)), pieces)
    k = np.arange(pieces.sum()) - np.repeat(np.cumsum(pieces) - pieces, pieces)
    frac = (k / pieces[index])[:, None]
    return np.vstack([pts[index] + (pts[index + 1] - pts[index]) * frac, pts[-1:]])


class _Grid(object):
    """A bitmap of `cell`-sized squares over the view: which squares kept lines pass through."""

    def __init__(self, lo, hi, cell):
        import numpy as np
        self.np = np
        self.cell = cell
        self.lo = np.asarray(lo, float) - 4 * cell
        size = np.ceil((np.asarray(hi, float) + 4 * cell - self.lo) / cell).astype(int) + 1
        self.bits = np.zeros((int(size[1]), int(size[0])), dtype=bool)

    def cells(self, pts):
        ij = self.np.floor((pts - self.lo) / self.cell).astype(int)
        return ij[:, 0], ij[:, 1]

    def add(self, pts):
        if len(pts):
            i, j = self.cells(pts)
            self.bits[j, i] = True

    def near(self, pts, reach, own=None):
        """True per point when a kept square lies within `reach` squares; squares in `own` (a set of (i, j)) do
        not count."""
        np = self.np
        out = np.zeros(len(pts), dtype=bool)
        if not len(pts):
            return out
        i, j = self.cells(pts)
        h, w = self.bits.shape
        rows = [np.clip(j + dy, 0, h - 1) for dy in range(-reach, reach + 1)]
        for dx in range(-reach, reach + 1):
            ii = np.clip(i + dx, 0, w - 1)
            for jj in rows:
                hit = self.bits[jj, ii]
                if own is not None and hit.any():
                    for k in np.nonzero(hit)[0]:
                        if (int(ii[k]), int(jj[k])) in own:
                            hit[k] = False
                out |= hit
        return out


def _same_ring(line, rings, tol):
    """True when a circle or arc lies on a kept circle or arc (same centre and radius within tol). Two rings a
    pixel apart (a counterbore, a chamfer) are both real and both stay; an ellipse is never dropped."""
    if line.get('kind') not in ('circle', 'arc') or not rings:
        return False
    cx, cy = line['c']
    r = line['r']
    return any(abs(r - rr) <= tol and math.hypot(cx - x, cy - y) <= tol for x, y, rr in rings)


def _clean_lines(lines, px, start=None):
    """The view's lines with repeated stretches and loose specks taken out (see DUP_PX, SPECK_PX). start: where the
    squares begin, when lines are only some of the view's (_clean_start)."""
    import numpy as np
    if not lines or not px:
        return lines
    step = 0.5 * px
    others = [ln for ln in lines if ln.get('style') not in CLEAN_STYLES]
    mine = [ln for ln in lines if ln.get('style') in CLEAN_STYLES]
    samples = [_line_samples(ln, step) for ln in mine]
    length = [float(np.hypot(*np.diff(pts, axis=0).T).sum()) if len(pts) > 1 else 0.0 for pts in samples]
    order = sorted(range(len(mine)), key=lambda i: (
        mine[i].get('style') != 'vis', mine[i].get('kind') == 'poly', -length[i]))
    filled = [pts for pts in samples if len(pts)]
    if not filled:
        return lines
    every = np.concatenate(filled)
    grid = _Grid(every.min(axis=0) if start is None else start, every.max(axis=0), DUP_PX * px)
    kept = []
    rings = []
    for i in order:
        line, pts = mine[i], samples[i]
        if len(pts) < 2:
            continue
        covered = grid.near(pts, 1)
        if covered.any():
            if line.get('kind') != 'poly':
                # A curve already drawn: the same ring again, or a tangent edge on a drawn line (ADR-122).
                same = _same_ring(line, rings, SAME_RING_PX * px)
                if covered.mean() >= 0.95 and (line.get('style') == 'thin' or same):
                    continue
                if same and line.get('kind') in ('circle', 'arc'):
                    # Part of the ring is drawn already (a hole's two rims, half hidden each): keep the rest.
                    pieces = [(_arc_piece(line, run), run) for run in _bool_runs(~covered, pts, DUP_RUN_PX * px, step)]
                else:
                    pieces = [(line, pts)]
            elif covered.all():
                continue  # a short piece lying on drawn lines along its whole length (ADR-122)
            else:
                pieces = []
                for run in _bool_runs(~covered, pts, DUP_RUN_PX * px, step):
                    pieces.append((dict(line, pts=list(map(tuple, run.tolist())), closed=False), run))
        else:
            pieces = [(line, pts)]
        for piece, run in pieces:
            grid.add(run)
            kept.append((piece, run))
            if piece.get('kind') in ('circle', 'arc'):
                rings.append((piece['c'][0], piece['c'][1], piece['r']))
    # Specks and stubs: short open lines with an end touching nothing. A drawn line always ends on another line
    # (an edge meets edges, a hidden stretch starts at an outline), so a short one with a free end is an edge
    # seen end-on or a scrap left by the depth test.
    out = []
    for ident, (line, run) in enumerate(kept):
        if line.get('kind') in ('poly', 'arc') and not line.get('closed'):
            size = float(np.hypot(*np.diff(run, axis=0).T).sum())
            if size < SPECK_PX * px:
                ends = np.array([run[0], run[-1]])
                i, j = grid.cells(run)
                touch = grid.near(ends, 3, own=set(zip(i.tolist(), j.tolist())))
                if not touch.all():
                    continue
        out.append(line)
    return out + others


def _arc_piece(line, run):
    """The stretch of a circle or arc that its samples `run` cover, as an arc turning the same way."""
    cx, cy = line['c']
    if line.get('kind') == 'circle':
        base, sign = 0.0, 1.0
    else:
        base, sign = line['a0'], (1.0 if line['a1'] >= line['a0'] else -1.0)
    twopi = 2.0 * math.pi

    def rel(p):
        return ((math.atan2(p[1] - cy, p[0] - cx) - base) * sign) % twopi

    s, e = rel(run[0]), rel(run[-1])
    if e <= s:
        e += twopi
    return {'kind': 'arc', 'c': (cx, cy), 'r': line['r'], 'a0': base + sign * s, 'a1': base + sign * e,
            'style': line.get('style')}


def _bool_runs(keep, pts, min_gap, step):
    """Stretches of pts where keep is True; a False stretch shorter than min_gap is kept too (a crossing, not a
    repeat)."""
    import numpy as np
    keep = np.array(keep, dtype=bool)
    n = len(keep)
    i = 0
    while i < n:
        if keep[i]:
            i += 1
            continue
        j = i
        while j < n and not keep[j]:
            j += 1
        if (j - i) * step < min_gap:
            keep[i:j] = True
        i = j
    runs = []
    i = 0
    while i < n:
        if not keep[i]:
            i += 1
            continue
        j = i
        while j < n and keep[j]:
            j += 1
        if j - i >= 2:
            runs.append(pts[i:j])
        i = j
    return runs


def _simplify(pts, tol):
    """Douglas-Peucker: the fewest points that stay within tol of every sampled point. Ends are kept."""
    n = len(pts)
    if n < 3 or tol <= 0:
        return list(pts)
    return [pts[i] for i in _simplify_keep(pts, tol)]


def _simplify_keep(pts, tol):
    """Indices _simplify keeps (pts: a list of points or an (n, 2) array)."""
    import numpy as np
    n = len(pts)
    if n < 3 or tol <= 0:
        return np.arange(n)
    arr = np.asarray(pts, dtype=float)
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        p, q = arr[a], arr[b]
        seg = arr[a + 1:b]
        d = q - p
        length2 = float(d @ d)
        if length2 <= 1e-24:
            dist = np.hypot(seg[:, 0] - p[0], seg[:, 1] - p[1])
        else:
            # minimum(maximum()) is np.clip without its slow Python wrapper (same values, NaN included)
            t = np.minimum(np.maximum(((seg - p) @ d) / length2, 0.0), 1.0)
            near = p + t[:, None] * d
            dist = np.hypot(seg[:, 0] - near[:, 0], seg[:, 1] - near[:, 1])
        i = int(np.argmax(dist))
        if dist[i] > tol:
            m = a + 1 + i
            keep[m] = True
            stack.append((a, m))
            stack.append((m, b))
    return np.nonzero(keep)[0]


def _simplify_many(runs, tol):
    """_simplify for many point arrays. Runs that are straight within tol are settled in one numpy pass."""
    import numpy as np
    out = list(runs)
    idx = [i for i, run in enumerate(runs) if len(run) >= 3]
    if not idx or tol <= 0:
        return out
    lens = np.array([len(runs[i]) for i in idx])
    cat = np.concatenate([np.asarray(runs[i], dtype=float) for i in idx])
    starts = np.r_[0, np.cumsum(lens)[:-1]]
    p = np.repeat(cat[starts], lens, axis=0)
    d = np.repeat(cat[starts + lens - 1], lens, axis=0) - p
    length2 = (d * d).sum(axis=1)
    t = np.clip(((cat - p) * d).sum(axis=1) / np.where(length2 > 0, length2, 1.0), 0.0, 1.0)
    t = np.where(length2 > 0, t, 0.0)
    gap = cat - (p + t[:, None] * d)
    worst = np.maximum.reduceat(np.hypot(gap[:, 0], gap[:, 1]), starts)
    for k, i in enumerate(idx):
        run = runs[i]
        out[i] = [run[0], run[-1]] if worst[k] <= tol else _simplify(run, tol)
    return out


def _thin_polylines(lines, tol):
    """Polylines with the points that add nothing dropped. Curves are left as they are."""
    out = []
    for line in lines:
        if line.get('kind') == 'poly' and len(line.get('pts') or ()) > 2:
            line = dict(line, pts=_simplify(line['pts'], tol))
        out.append(line)
    return out


def _pts_of(line):
    if line['kind'] == 'poly':
        return line['pts']
    if line['kind'] == 'circle':
        c, r = line['c'], line['r']
        return [(c[0] - r, c[1] - r), (c[0] + r, c[1] + r)]
    if line['kind'] == 'ellipse':
        # A turned ellipse's box is not its rx and ry: a tilted hole's oval stuck out past the part (ADR-256).
        c, rot = line['c'], line.get('rot') or 0.0
        half_u = math.hypot(line['rx'] * math.cos(rot), line['ry'] * math.sin(rot))
        half_v = math.hypot(line['rx'] * math.sin(rot), line['ry'] * math.cos(rot))
        return [(c[0] - half_u, c[1] - half_v), (c[0] + half_u, c[1] + half_v)]
    if line['kind'] == 'arc':
        from sheet2d.engines.curves import arc_box
        x0, y0, x1, y1 = arc_box(line)
        return [(x0, y0), (x1, y1)]
    return []


def _buffer_size(ext_r, ext_u, res):
    """Pixel size of the depth picture. The long side stays within MAX_RES."""
    longest = max(ext_r, ext_u, 1e-6)
    width = max(32, int(res * min(1.0, ext_r / longest)))
    height = max(32, int(res * min(1.0, ext_u / longest)))
    long_side = max(width, height)
    if long_side > MAX_RES:
        shrink = MAX_RES / float(long_side)
        width = max(32, int(width * shrink))
        height = max(32, int(height * shrink))
    return width, height


def _solids(shape):
    """The solids in a file. Loose faces are left out when any solid exists."""
    from OCP.BRep import BRep_Builder
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS_Compound
    found = []
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    if not found:
        return shape
    if len(found) == 1 and shape.ShapeType() == TopAbs_SOLID:
        return shape
    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    for solid in found:
        builder.Add(compound, solid)
    return compound


def _bbox(shape):
    import numpy as np
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    box = Bnd_Box()
    BRepBndLib.Add_s(shape, box, True)
    p, q = box.CornerMin(), box.CornerMax()
    return np.array([p.X(), p.Y(), p.Z()]), np.array([q.X(), q.Y(), q.Z()])


def _corners(lo, hi):
    import numpy as np
    return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])


def _rough_scale(lo, hi, names, bases=None):
    """A sheet-like scale so the depth buffer is about 0.02 mm on paper. Not the sheet layout."""
    import numpy as np
    from sheet2d.project import _basis
    corners = _corners(lo, hi)
    span = 1.0
    for name in names:
        _c, right, up = (bases or {}).get(name) or _basis(name)
        r = np.array(right, float)
        u = np.array(up, float)
        span = max(span, float(np.ptp(corners @ r)), float(np.ptp(corners @ u)))
    # Size B has about 380 mm of width for the views.
    return min(1.0, 380.0 / span)


def _mesh(shape, defl):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    BRepMesh_IncrementalMesh(shape, defl, False, 0.25, True)


def _mesh_tris(shape, defl):
    """(n, 3, 3) triangles of the shape meshed at defl (binary STL read back in one go)."""
    import os
    import tempfile
    import numpy as np
    from OCP.StlAPI import StlAPI_Writer
    _mesh(shape, defl)
    path = os.path.join(tempfile.gettempdir(), 'xq_face_%d.stl' % os.getpid())
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    if not writer.Write(shape, path):
        return np.zeros((0, 3, 3))
    dt = np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    with open(path, 'rb') as handle:
        handle.seek(80)
        n = int(np.frombuffer(handle.read(4), '<u4')[0])
        rec = np.frombuffer(handle.read(n * 50), dt)
    try:
        os.remove(path)
    except OSError:
        pass
    return np.asarray(rec['v'], float)


def _mesh_arrays(shape, defl):
    import os
    import tempfile
    import numpy as np
    from OCP.StlAPI import StlAPI_Writer
    _mesh(shape, defl)
    path = os.path.join(tempfile.gettempdir(), 'xq_%d.stl' % os.getpid())
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    writer.Write(shape, path)
    dt = np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    with open(path, 'rb') as handle:
        handle.seek(80)
        n = int(np.frombuffer(handle.read(4), '<u4')[0])
        rec = np.frombuffer(handle.read(n * 50), dt)
    try:
        os.remove(path)
    except OSError:
        pass
    tri = np.ascontiguousarray(rec['v'])
    V = tri.reshape(-1, 3)
    key = np.ascontiguousarray(V).view(np.dtype((np.void, 12))).ravel()
    _uniq, first, inv = np.unique(key, return_index=True, return_inverse=True)
    verts = V[first]
    faces = inv.reshape(-1, 3)
    raw = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]).astype(np.float64)
    return verts, faces, _corner_normals(faces, raw)


def _repeated_build(shape, defl, step, part_names=None, workers=None, cutoff=0.0, near=None):
    """Mesh and sample each repeated solid once, then place the copies.

    Returns None when almost every solid is unique, so that path stays the
    single mesh of the whole file.
    """
    import numpy as np
    solids = _solid_list(shape)
    if len(solids) < 2:
        return None
    groups = {}
    order = []
    part_names = list(part_names or [])
    if len(part_names) < len(solids):
        part_names += [''] * (len(solids) - len(part_names))
    # Only a solid whose box size and face count repeat can be a copy; the face-by-face key (slow: one OCC call per
    # face, 19 s on the AOI) is made for those alone. Same grouping as keying all of them (ADR-118).
    boxes = [_bbox(solid) for solid in solids]
    rough = [(tuple(round(float(h[i] - l[i]), 3) for i in range(3)), _face_count(solid))
             for solid, (l, h) in zip(solids, boxes)]
    seen_rough = {}
    for r in rough:
        seen_rough[r] = seen_rough.get(r, 0) + 1
    for index, solid in enumerate(solids):
        key = _repeat_key(solid) if seen_rough[rough[index]] > 1 else ('solo', index)
        if key not in groups:
            groups[key] = []
            order.append(key)
        lo, hi = boxes[index]
        groups[key].append((solid, (lo + hi) * 0.5, part_names[index]))
    if len(order) == len(solids):
        return None
    import time
    verts_all, faces_all, cn_all = [], [], []
    plain_pts, plain_counts, plain_tan, plain_an = [], [], [], []
    hardware = []
    faceted = []
    threads = []
    vcount = 0
    mesh_s = edge_s = 0.0
    protos = [groups[key][0][0] for key in order]
    t_edge = time.perf_counter()
    nears = None
    if near:        # a small part keeps every edge: its outline is found from all of them
        nears = [None if _is_small(groups[key][0][0], cutoff) else
                 _seen_from(near, [center - groups[key][0][1] for _s, center, _n in groups[key]]) for key in order]
    built = _build_prototypes(protos, defl, step, workers, nears)
    edge_s += time.perf_counter() - t_edge
    for key, (edges, (verts, faces, cn), facets, proto_threads, worker_mesh_s) in zip(order, built):
        proto, origin, proto_name = groups[key][0]
        mesh_s += worker_mesh_s
        fastener = facets is None and _is_small(proto, cutoff)
        if facets is None and _is_smooth_body(proto):
            edges = _empty_edges()
            proto_threads = []
        for _solid, center, _name in groups[key]:
            delta = center - origin
            moved = verts + delta
            verts_all.append(moved)
            faces_all.append(faces + vcount)
            cn_all.append(cn)
            vcount += len(moved)
            if facets is not None:
                fp, fc, ft, fa, normals, crease = facets
                faceted.append((_name, (fp + delta, fc, ft, fa, normals, crease)))
                continue
            threads.extend((o + delta,) + tuple(rest) for o, *rest in proto_threads)
            shifted = _shift_edges(edges, delta)
            if fastener:
                hardware.append((_solid, shifted, moved[faces]))
            else:
                hp, hc, ht, ha = shifted
                if len(hc):
                    plain_pts.append(hp)
                    plain_counts.append(hc)
                    plain_tan.append(ht)
                    plain_an.extend(ha)
    if not verts_all:
        return None
    if plain_pts:
        points = np.concatenate(plain_pts)
        counts = np.concatenate(plain_counts).astype(int)
        tangent = np.concatenate(plain_tan).astype(bool)
        analytic = plain_an
    else:
        points, counts, tangent, analytic = _empty_edges()
    return (np.concatenate(verts_all), np.concatenate(faces_all), np.concatenate(cn_all),
            points, counts, tangent, analytic, hardware, len(order), faceted, threads, mesh_s, edge_s)


def _shift_edges(edges, delta):
    points, counts, tangent, analytic = edges
    if len(points) == 0:
        return points, counts, tangent, list(analytic)
    moved = points + delta
    shifted = []
    for info in analytic:
        if not info:
            shifted.append(None)
            continue
        copy = dict(info)
        ox, oy, oz = info['o']
        copy['o'] = (ox + float(delta[0]), oy + float(delta[1]), oz + float(delta[2]))
        shifted.append(copy)
    return moved, counts, tangent, shifted


def _face_count(solid):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    n = 0
    while explorer.More():
        n += 1
        explorer.Next()
    return n


def _repeat_key(solid):
    """Same key for copies that differ only by where they sit.

    Each face adds its type, its area and where its center sits inside the
    part's box. A copy that is turned or mirrored moves those centers, so it
    gets its own key and is drawn as it really sits, never as a moved copy of
    another turn.
    """
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    lo, hi = _bbox(solid)
    size = tuple(round(float(hi[i] - lo[i]), 3) for i in range(3))
    mid = (lo + hi) * 0.5
    marks = []
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        face = _cast(TopoDS, 'Face')(explorer.Current())
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(face, props)
        c = props.CentreOfMass()
        where = tuple(_snap(v) for v in (c.X() - mid[0], c.Y() - mid[1], c.Z() - mid[2]))
        marks.append((int(BRepAdaptor_Surface(face).GetType()), round(float(props.Mass()), 2), where))
        explorer.Next()
    return (size, tuple(sorted(marks)))


def _snap(value, grid=0.05):
    """Round to a 0.05 mm grid, with -0.0 kept equal to 0.0."""
    return round(round(float(value) / grid) * grid, 3) + 0.0


def _corner_normals(faces, raw):
    import numpy as np
    unit = raw / (np.linalg.norm(raw, axis=1, keepdims=True) + 1e-30)
    corners = faces.ravel()
    tri = np.repeat(np.arange(len(faces)), 3)
    order = np.argsort(corners, kind='stable')
    corners, tri = corners[order], tri[order]
    starts = np.r_[0, np.nonzero(corners[1:] != corners[:-1])[0] + 1]
    out = np.zeros((len(corners), 3))
    cos_t = np.cos(np.radians(SMOOTH_DEG))
    for begin, end in zip(starts, np.r_[starts[1:], len(corners)]):
        ids = tri[begin:end]
        normals = unit[ids]
        weights = raw[ids]
        near = normals @ normals.T > cos_t
        out[begin:end] = near.astype(float) @ weights
    out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-30
    cn = np.zeros((len(faces), 3, 3))
    slot = np.tile(np.arange(3), len(faces))[order]
    cn[tri, slot] = out
    return cn


# Small parts draw as their outline by SIZE (ADR-114, _is_small): under sheet2d.engines.SMALL_PART_PCT percent of the model's
# longest box side, a drawing setting (small_part_pct). Names never decide how a part is drawn; the one hardware name
# rule is sheet2d.meshparts.is_hardware (BOM, part numbers, the explode planner's hardware, ADR-123).


def _empty_edges():
    import numpy as np
    return np.zeros((0, 3)), np.zeros(0, int), np.zeros(0, bool), []


def _solid_list(shape):
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    found = []
    explorer = TopExp_Explorer(shape, TopAbs_SOLID)
    while explorer.More():
        found.append(explorer.Current())
        explorer.Next()
    return found


# A body made only of curved faces that meet at small angles (an o-ring built from 252 cylinders and 252 spheres
# with up to 10 degree kinks, a ball, a smooth hose or cable) is one rounded surface split into pieces by its modeler.
# Its joins drawn as lines pile up into black "ribs" (FH-200's o-ring). Such a body draws as its outline (silhouettes)
# only, like a faceted body (ADR-096). A body with one flat face, or two faces meeting at CREASE_DEG or more, keeps
# every edge and tangent edge (ADR-084).
SMOOTH_MIN_FACES = 8  # a smooth body made of this many patches or more (a segmented o-ring) draws as outline


def _edge_angle(edge, faces):
    """Angle in degrees between the two faces' normals at the middle of the edge, or None."""
    import math
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepLProp import BRepLProp_SLProps
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    from OCP.TopAbs import TopAbs_REVERSED
    try:
        curve = BRepAdaptor_Curve(edge)
        point = curve.Value(0.5 * (curve.FirstParameter() + curve.LastParameter()))
        normals = []
        for face in faces[:2]:
            proj = GeomAPI_ProjectPointOnSurf(point, BRep_Tool.Surface_s(face))
            u, v = proj.LowerDistanceParameters()
            props = BRepLProp_SLProps(BRepAdaptor_Surface(face), u, v, 1, 1e-6)
            if not props.IsNormalDefined():
                return None
            n = props.Normal()
            sign = -1.0 if face.Orientation() == TopAbs_REVERSED else 1.0
            normals.append(sign * np.array([n.X(), n.Y(), n.Z()]))
    except Exception:
        return None
    cos = float(np.clip(normals[0] @ normals[1], -1.0, 1.0))
    return math.degrees(math.acos(cos))


def _is_smooth_body(solid):
    """True for a solid of two or more curved faces whose every edge is a seam or a join under CREASE_DEG."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as Map,
    )
    faces = 0
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        faces += 1
        try:
            if BRepAdaptor_Surface(_cast(TopoDS, 'Face')(explorer.Current())).GetType() == GeomAbs_Plane:
                return False
        except Exception:
            return False
        explorer.Next()
    if faces < SMOOTH_MIN_FACES:
        return False
    mapped = Map()
    TopExp.MapShapesAndAncestors_s(solid, TopAbs_EDGE, TopAbs_FACE, mapped)
    for index in range(1, mapped.Extent() + 1):
        edge = _cast(TopoDS, 'Edge')(mapped.FindKey(index))
        if BRep_Tool.Degenerated_s(edge):
            continue
        pair = _edge_faces(mapped, index)
        if len(pair) < 2:
            if len(pair) == 1 and BRep_Tool.IsClosed_s(edge, pair[0]):
                continue  # a seam
            return False
        if pair[0].IsSame(pair[1]):
            continue
        angle = _edge_angle(edge, pair)
        if angle is None or angle >= CREASE_DEG:
            return False
    return True


def _drop_smooth(shape):
    """shape without its smooth bodies (their edges are not drawn; their silhouettes still are), or None."""
    solids = _solid_list(shape)
    keep = [solid for solid in solids if not _is_smooth_body(solid)]
    if len(keep) == len(solids):
        return shape
    return _compound(keep) if keep else None


def _small_split(shape, cutoff):
    """(other solids as one shape or None, small solids). A solid whose largest box side is under `cutoff` (model
    units) is small and draws as its outline only, no inner edges (ADR-114: by size, never by name)."""
    solids = _solid_list(shape)
    if not solids or cutoff <= 0:
        return shape, []
    hard = []
    rest = []
    for solid in solids:
        (hard if _is_small(solid, cutoff) else rest).append(solid)
    if not hard:
        return shape, []
    if not rest:
        return None, hard
    return _compound(rest), hard


def _is_small(solid, cutoff):
    """True when the solid's largest box side is under cutoff (model units)."""
    if cutoff <= 0:
        return False
    lo, hi = _bbox(solid)
    return float(max(hi - lo)) < cutoff


def _compound(solids):
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    builder = BRep_Builder()
    compound = TopoDS_Compound()
    builder.MakeCompound(compound)
    for solid in solids:
        builder.Add(compound, solid)
    return compound


# A modeled thread (helical faces) draws as the standard thread symbol (ASME Y14.6 simplified): the helix
# edges are left out, and a thin circle marks the thread's other diameter. In the end view that circle is a 3/4
# arc; in a side view it is two thin lines along the thread, hidden inside a tapped hole like any edge.
HELIX_MIN_TURN = 1.5 * 3.141592653589793
THREAD_SIDE_COS = 0.3
THREAD_END_COS = 0.98
THREAD_MIN_POLES = 12
_THREAD_FACES = {}


def _helix(points):
    """(point on axis, axis, radius, axial start, axial end, pitch) when the points follow a helix, else None."""
    import numpy as np
    pts = np.asarray(points, float)
    if len(pts) < 12:
        return None
    d2 = np.gradient(np.gradient(pts, axis=0), axis=0)
    if not np.isfinite(d2).all() or np.abs(d2).max() < 1e-12:
        return None
    axis = np.linalg.svd(d2, full_matrices=False)[2][-1]
    mid = pts.mean(0)
    rel = pts - mid
    along = rel @ axis
    flat = rel - along[:, None] * axis
    reach = np.linalg.norm(flat, axis=1)
    if reach.max() < 1e-6:
        return None
    e1 = flat[int(np.argmax(reach))] / reach.max()
    e2 = np.cross(axis, e1)
    x, y = flat @ e1, flat @ e2
    a = np.c_[2 * x, 2 * y, np.ones_like(x)]
    cx, cy, c = np.linalg.lstsq(a, x * x + y * y, rcond=None)[0]
    r = float(np.sqrt(max(c + cx * cx + cy * cy, 0.0)))
    if r < 1e-6 or np.abs(np.hypot(x - cx, y - cy) - r).max() > 0.03 * r:
        return None
    turn = np.unwrap(np.arctan2(y - cy, x - cx))
    if abs(float(turn[-1] - turn[0])) < HELIX_MIN_TURN or np.ptp(along) < 0.05 * r:
        return None
    origin = mid + cx * e1 + cy * e2
    z = (pts - origin) @ axis
    pitch = 2.0 * np.pi * float(abs(z[-1] - z[0])) / abs(float(turn[-1] - turn[0]))
    return origin, axis, r, float(z.min()), float(z.max()), pitch


def _edge_points(edge, n=64):
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    curve = BRepAdaptor_Curve(edge)
    params = np.linspace(curve.FirstParameter(), curve.LastParameter(), n)
    out = np.zeros((n, 3))
    for i, t in enumerate(params):
        p = curve.Value(float(t))
        out[i] = (p.X(), p.Y(), p.Z())
    return out


def _thread_face(face):
    """The thread a helical face belongs to, as (origin, axis, r_min, r_max, z0, z1, internal, pitch), or None.
    Only a free-form face with a helix edge counts. Kept per process: every edge of the face asks."""
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_BSplineSurface, GeomAbs_Line, GeomAbs_Circle
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    key = hash(face)
    for known, value in _THREAD_FACES.get(key, ()):
        if known.IsSame(face):
            return value
    try:
        surface = BRepAdaptor_Surface(face)
        free_form = surface.GetType() == GeomAbs_BSplineSurface
        if free_form:
            # A thread face winds at least most of a turn, so it has many poles one way. Most free-form faces
            # (blends, fillets) have few, and skip the slower helix test.
            spline = surface.BSpline()
            free_form = max(spline.NbUPoles(), spline.NbVPoles()) >= THREAD_MIN_POLES
    except Exception:
        free_form = False
    if not free_form:
        _THREAD_FACES.setdefault(key, []).append((face, None))
        return None
    helices = []
    explorer = TopExp_Explorer(face, TopAbs_EDGE)
    while explorer.More():
        edge = _cast(TopoDS, 'Edge')(explorer.Current())
        try:
            if BRepAdaptor_Curve(edge).GetType() not in (GeomAbs_Line, GeomAbs_Circle):
                found = _helix(_edge_points(edge))
                if found is not None:
                    helices.append(found)
        except Exception:
            pass
        explorer.Next()
    value = None
    if helices:
        origin, axis = helices[0][0], helices[0][1]
        radii = [h[2] for h in helices]
        z = []
        for h in helices:
            shift = float((h[0] - origin) @ axis)
            z.extend([h[3] + shift, h[4] + shift])
        pitch = float(np.median([h[5] for h in helices]))
        value = (origin, axis, min(radii), max(radii), min(z), max(z), _faces_axis(face, origin, axis), pitch)
    _THREAD_FACES.setdefault(key, []).append((face, value))
    if len(_THREAD_FACES) > 500000:
        _THREAD_FACES.clear()
    return value


def _faces_axis(face, origin, axis):
    """True when the face looks toward the thread axis: a tapped hole, not a screw."""
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepLProp import BRepLProp_SLProps
    from OCP.TopAbs import TopAbs_REVERSED
    surface = BRepAdaptor_Surface(face)
    u0, u1 = surface.FirstUParameter(), surface.LastUParameter()
    v0, v1 = surface.FirstVParameter(), surface.LastVParameter()
    votes = 0
    for fu in (0.25, 0.5, 0.75):
        for fv in (0.25, 0.5, 0.75):
            props = BRepLProp_SLProps(surface, u0 + fu * (u1 - u0), v0 + fv * (v1 - v0), 1, 1e-6)
            if not props.IsNormalDefined():
                continue
            n = props.Normal()
            normal = np.array([n.X(), n.Y(), n.Z()])
            if face.Orientation() == TopAbs_REVERSED:
                normal = -normal
            p = props.Value()
            rel = np.array([p.X(), p.Y(), p.Z()]) - origin
            radial = rel - (rel @ axis) * axis
            votes += 1 if float(normal @ radial) < 0 else -1
    return votes > 0


def _find_threads(shape):
    """Every modeled thread in the shape, one per axis:
    (origin, axis, r_min, r_max, z0, z1, internal, pitch, ends). ends says, for z0 and z1, whether the thread
    stops against material there (a thread-end line, ADR-114) or runs out into the air (a screw tip, a hole
    mouth)."""
    import numpy as np
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    found = []
    for solid in (_solid_list(shape) or [shape]):
        explorer = TopExp_Explorer(solid, TopAbs_FACE)
        while explorer.More():
            thread = _thread_face(_cast(TopoDS, 'Face')(explorer.Current()))
            if thread is not None:
                found.append((thread, solid))
            explorer.Next()
    from .inside import Inside
    merged, asked = [], {}

    def walled(o, a, spans, solids):
        """Solid metal across the axis between two pieces of thread: two holes tapped toward each other, not one (ADR-288)."""
        lo, hi = min(s[1] for s in spans), max(s[0] for s in spans)
        for solid in solids if hi > lo else ():
            if id(solid) not in asked:
                asked[id(solid)] = Inside(solid, 1e-6)
            if asked[id(solid)].metal(tuple(map(float, o)), tuple(map(float, a)), float(lo), float(hi)):
                return True
        return False
    for (origin, axis, r0, r1, z0, z1, internal, pitch), solid in found:
        for i, ((o, a, mr0, mr1, mz0, mz1, inside, mpitch), msolid) in enumerate(merged):
            rel = origin - o
            off = np.linalg.norm(rel - (rel @ a) * a)
            if abs(float(axis @ a)) > 0.999 and off < 0.05 * max(r1, mr1):
                sign = 1.0 if float(axis @ a) > 0 else -1.0
                shift = float(rel @ a)
                zs = [shift + sign * z0, shift + sign * z1]
                if internal and inside and walled(o, a, [(mz0, mz1), (min(zs), max(zs))], [solid] if solid is msolid else [solid, msolid]):
                    continue
                merged[i] = ((o, a, min(mr0, r0), max(mr1, r1), min(mz0, *zs), max(mz1, *zs), inside, mpitch),
                             msolid)
                break
        else:
            merged.append(((origin, axis, r0, r1, z0, z1, internal, pitch), solid))
    out, last, inside = [], None, None
    for thread, solid in merged:
        if solid is not last:
            last, inside = solid, Inside(solid, 1e-6)
        out.append(thread + (_thread_ends(inside, *thread),))
    return out


def _thread_ends(within, origin, axis, r0, r1, z0, z1, internal, pitch):
    """(z0 stops in material, z1 stops in material). Probed just past each end: inside a hole at 1.2 x the major
    radius (material past the bottom, air past the mouth), on a screw at half the minor radius (the shank past
    the thread's end, air past the tip)."""
    import numpy as np
    a = np.asarray(axis, float)
    o = np.asarray(origin, float)
    side = np.cross(a, [1.0, 0.0, 0.0])
    if np.linalg.norm(side) < 1e-6:
        side = np.cross(a, [0.0, 1.0, 0.0])
    side /= np.linalg.norm(side)
    reach = 1.2 * r1 if internal else 0.5 * r0
    step = max(0.5 * (pitch or 0.0), 0.05 * r1)
    out = []
    for end, sign in ((z0, -1.0), (z1, 1.0)):
        inside = False
        for turn in (1.0, -1.0):
            p = o + (end + sign * step) * a + turn * reach * side
            try:
                inside = inside or within(tuple(map(float, p)))
            except Exception:
                pass
        if internal and not inside:         # a thin floor right past its end
            middle = (z0 + z1) / 2.0
            inside = within.metal(tuple(map(float, o + 0.5 * r0 * side)), tuple(map(float, sign * a)), sign * middle, sign * end + step, air=True)
        out.append(inside)
    return tuple(out)


def _thread_lines(threads, toward, right, up, image, to_win, dz, px, defl, wire=False, analytic=(), hidden=False):
    """The thread symbol of one view (ISO 6410 / ASME Y14.6 simplified, ADR-114) and the 2D facts a detail view
    needs to draw the real thread instead: (lines, infos).

    Side view: external = thick major diameter, thin minor diameter over the thread length, thick thread-end
    lines; internal = thick minor, thin major. Hidden parts are left out, or dashed ('hid') when the view shows
    hidden lines. End view: a thin 3/4 arc at the other diameter, as before (ADR-096); no end circle where the
    model already has a round edge of that size (a chamfer to the thread diameter).
    Every line carries 'thread' (its index in `threads`) and 'thread_part' (major, minor, end or arc)."""
    import numpy as np
    lines = []
    infos = []
    rims = [(np.asarray(i['o'], float), float(i['r']), abs(i.get('u1', 2.0 * np.pi) - i.get('u0', 0.0))) for i in analytic if i and i.get('r')]
    t = np.asarray(toward, float)
    rt = np.asarray(right, float)
    ut = np.asarray(up, float)
    tol = dz * (2.5 * px + defl)

    def rim_at(o, a, r, near):
        """The model has a round edge of this size on the axis. Together its pieces go at least half way round: a
        thread that runs out through a hole's mouth leaves a short arc there, which is no rim (ADR-235)."""
        return sum(turn for c, rr, turn in rims
                   if abs(rr - r) < near * r and np.linalg.norm((c - o) - ((c - o) @ a) * a) < 0.08 * r) >= np.pi

    def broken_rim(o, a, r):
        """The model has pieces of a round edge of this size on the axis, and at no height do they go all the way round."""
        turns = {}
        for c, rr, turn in rims:
            along = float((c - o) @ a)
            if abs(rr - r) < 0.04 * r and np.linalg.norm((c - o) - along * a) < 0.04 * r:
                turns[round(along, 2)] = turns.get(round(along, 2), 0.0) + turn
        return bool(turns) and max(turns.values()) < 1.95 * np.pi

    def emit(run, style, index, part, vis=None, min_len=0.0):
        dense = _densify(run, max(px, 1e-6))
        if vis is None:
            vis = np.ones(len(dense), bool) if wire else _visible(dense, image, to_win, tol)
        elif len(vis) != len(dense):
            vis = np.interp(np.linspace(0, 1, len(dense)), np.linspace(0, 1, len(vis)), vis.astype(float)) > 0.5
        if part == 'end' and not wire:
            vis = _close_gaps(vis, 0.3)
        flat = np.c_[dense @ rt, dense @ ut]
        for keep, sty in ((vis, style), (~vis if hidden and not wire else None, 'hid')):
            if keep is None:
                continue
            start = None
            for i in range(len(dense) + 1):
                on = i < len(dense) and keep[i]
                if on and start is None:
                    start = i
                elif not on and start is not None:
                    piece = flat[start:i]
                    if i - start >= 2 and np.linalg.norm(np.diff(piece, axis=0), axis=1).sum() >= min_len:
                        lines.append({'kind': 'poly', 'style': sty, 'thread': index, 'thread_part': part,
                                      'pts': [(float(x), float(y)) for x, y in piece]})
                    start = None
        return vis

    for index, (origin, axis, r0, r1, z0, z1, internal, pitch, ends) in enumerate(threads):
        o = np.asarray(origin, float)
        a = np.asarray(axis, float)
        if r1 - r0 < 1e-3:
            continue
        cos = abs(float(a @ t))
        if cos < THREAD_SIDE_COS:
            w = np.cross(a, t)
            w /= np.linalg.norm(w)
            z = np.linspace(z0, z1, 2)
            # Thick at the diameter that meets the air (major outside, minor inside a hole); its sight decides the
            # thin one too, which sits inside the crests and would flicker on its own.
            thick, thin = (r0, r1) if internal else (r1, r0)
            for side in (1.0, -1.0):
                vis = emit(o + z[:, None] * a + side * thick * w, 'vis', index, 'minor' if internal else 'major',
                           min_len=0.5 * r0)
                emit(o + z[:, None] * a + side * thin * w, 'thr', index, 'major' if internal else 'minor', vis=vis,
                     min_len=0.5 * r0)
            across = np.linspace(-r1, r1, 25)
            # A screw's end line runs through its core: each point is tested where the core's front face is.
            lift = np.zeros_like(across) if internal else 0.98 * np.sqrt(np.maximum(r0 * r0 - across ** 2, 0.0))
            for end, stops in zip((z0, z1), ends):
                # A thread that stops in material gets its thread-end line; a screw's thread that runs out at
                # the tip gets the tip's outline across its major diameter, so the end is closed.
                if stops or not internal:
                    run = o + end * a + across[:, None] * w
                    seen = None if wire else _visible(_densify(run + lift[:, None] * t, max(px, 1e-6)), image,
                                                      to_win, tol)
                    emit(run, 'vis', index, 'end', vis=seen, min_len=0.25 * r1)
            p0 = o + z0 * a
            p1 = o + z1 * a
            infos.append({'thread': index, 'internal': bool(internal), 'r0': float(r0), 'r1': float(r1),
                          'pitch': float(pitch) if pitch else None, 'ends': [bool(e) for e in ends],
                          'p0': (float(p0 @ rt), float(p0 @ ut)), 'p1': (float(p1 @ rt), float(p1 @ ut)),
                          'n': (float(w @ rt), float(w @ ut))})
            continue
        if not internal:
            # The teeth's silhouettes are gone in every view (ADR-114): the screw's outline is drawn at its major
            # diameter instead, two lines along it in a slanted view, a circle in the end view.
            if cos < THREAD_END_COS:
                w = np.cross(a, t)
                w /= np.linalg.norm(w)
                z = np.linspace(z0, z1, 2)
                for side in (1.0, -1.0):
                    emit(o + z[:, None] * a + side * r1 * w, 'vis', index, 'major', min_len=0.5 * r0)
                # Each end at the major diameter: the visible part of its ellipse (the tip's outline, or the
                # thread-end line where the thread stops on the shank).
                e1 = w
                e2 = np.cross(a, e1)
                th = np.linspace(0.0, 2.0 * np.pi, 97)
                ring = r1 * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2)
                for end in (z0, z1):
                    emit(o + end * a + ring, 'vis', index, 'end', min_len=0.25 * r1)
            elif not rim_at(o, a, r1, 0.04):
                e1 = rt - (rt @ a) * a
                e1 /= np.linalg.norm(e1)
                e2 = np.cross(a, e1)
                th = np.linspace(0.0, 2.0 * np.pi, 97)
                ring = r1 * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2)
                best = None
                for end in (z0, z1):
                    run = o + end * a + ring
                    seen = np.ones(len(run), bool) if wire else _visible(run, image, to_win, tol)
                    if best is None or seen.mean() > best[0]:
                        best = (float(seen.mean()), run)
                emit(best[1], 'vis', index, 'major', min_len=0.5 * r0)
        r = r1 if internal else r0
        if rim_at(o, a, r, 0.08):
            continue
        e1 = rt - (rt @ a) * a
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(a, e1)
        if float(e2 @ ut) < 0:
            e2 = -e2
        sweep = (0.5 * np.pi, 2.0 * np.pi) if cos >= THREAD_END_COS else (0.0, 2.0 * np.pi)
        th = np.linspace(sweep[0], sweep[1], 96)
        ring = r * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2)
        # The open end of the thread is the one the viewer sees more of. A hole that meets a slanted face
        # has its mouth where the circle comes out of the part, so each point moves out along the axis
        # until it is in sight.
        best = None
        for end, out in ((z0, -1.0), (z1, 1.0)):
            run = o + end * a + ring
            if wire:
                seen = np.ones(len(run), bool)
            else:
                seen = np.zeros(len(run), bool)
                for step in np.linspace(0.0, 2.0 * r, 41):
                    moved = run + (out * step) * a
                    hit = ~seen & _visible(moved, image, to_win, tol)
                    run[hit] = moved[hit]
                    seen |= hit
                    if seen.all():
                        break
            if best is None or seen.mean() > best[0] + 1e-9:
                best = (float(seen.mean()), run, seen)
        if best[0] > 0:
            dense = _densify(best[1], max(px, 1e-6))
            vis = np.ones(len(dense), bool) if wire else _visible(dense, image, to_win, tol)
            vis = _close_gaps(vis, 0.03)     # a run-out at the mouth nicks the arc
            before = len(lines)
            emit(best[1], 'thr', index, 'arc', vis=vis, min_len=0.5 * r)
            if internal and vis.mean() > 0.9 and broken_rim(o, a, r0):
                # The run-out cut most of the bore's rim away: the view shows the whole circle (ISO 6410, ADR-243).
                if cos >= THREAD_END_COS:
                    lines.append({'kind': 'circle', 'style': 'vis', 'c': (float(o @ rt), float(o @ ut)), 'r': float(r0),
                                  'thread_part': 'rim'})
                else:       # slanted: the same circle round the thread's own, at the mouth the viewer sees
                    emit(best[1] + (r0 / r - 1.0) * ring, 'vis', index, 'rim', min_len=0.5 * r)
            if not hidden:
                continue
            # An end arc is never dashed: it is the end view's own mark.
            lines[before:] = [line for line in lines[before:] if line['style'] != 'hid']
    return lines, infos


def _without_rim_pieces(lines, thread_lines):
    """The view's lines without the pieces of a tapped bore's rim that its thread symbol draws as a whole circle."""
    rims = [(rim['c'], rim['r']) for rim in thread_lines if rim['thread_part'] == 'rim' and rim['kind'] == 'circle']
    if not rims:
        return lines
    return [line for line in lines if line['kind'] != 'arc' or not any(
        abs(line['r'] - r) < 0.04 * r and math.dist(line['c'], c) < 0.04 * r for c, r in rims)]


def _close_gaps(vis, share):
    """Fill the sight gaps shorter than `share` of a line that are seen on both sides: an end line crosses the
    thread's own teeth, so the depth test flickers along it."""
    import numpy as np
    vis = np.asarray(vis, bool).copy()
    on = np.nonzero(vis)[0]
    if len(on) < 2:
        return vis
    limit = max(1, int(share * len(vis)))
    for a, b in zip(on[:-1], on[1:]):
        if 1 < b - a <= limit + 1:
            vis[a:b] = True
    return vis


def _end_circle(pts, threads, sides):
    """True when an edge's points lie in one plane square to a side thread's axis, at one radius from it."""
    import numpy as np
    if len(pts) < 3:
        return False
    for index in sides:
        origin, axis, r0, r1 = threads[index][:4]
        a = np.asarray(axis, float)
        rel = pts - np.asarray(origin, float)
        z = rel @ a
        rad = np.linalg.norm(rel - z[:, None] * a, axis=1)
        if np.ptp(z) < 0.02 * r1 and np.ptp(rad) < 0.05 * r1 and rad.mean() > 0.5 * r0:
            return True
    return False


def _mouth_scrap(pts, threads, index):
    """True when an edge is a scrap of a cut thread at its hole's mouth: where the last turn runs out through
    the face it leaves a short arc at the major diameter, with a short line at each end of it. The bore's own
    rim, and any round edge that goes a quarter turn or more, is no scrap (ADR-235)."""
    import numpy as np
    origin, axis, r0, r1 = threads[index][:4]
    a = np.asarray(axis, float)
    rel = pts - np.asarray(origin, float)
    flat = rel - (rel @ a)[:, None] * a
    if np.linalg.norm(flat, axis=1).max() < r0 + 0.3 * (r1 - r0):
        return False
    u = flat / np.maximum(np.linalg.norm(flat, axis=1), 1e-9)[:, None]
    step = np.arccos(np.clip((u[1:] * u[:-1]).sum(axis=1), -1.0, 1.0))
    return float(step.sum()) < 0.5 * np.pi


def _near_boxes(pts, los, his, cells=48):
    """The indexes of the points that may lie in one of the boxes: a coarse grid over all the boxes marks the cells
    a box touches, so most of a big assembly's points are left out with one lookup. Never leaves out a point in a box."""
    import numpy as np
    lo, hi = los.min(0), his.max(0)
    size = np.maximum(hi - lo, 1e-9) / cells
    marked = np.zeros((cells, cells, cells), bool)
    first = np.clip(np.floor((los - lo) / size).astype(int) - 1, 0, cells - 1)     # one cell spare for rounding
    last = np.clip(np.floor((his - lo) / size).astype(int) + 1, 0, cells - 1)
    for (x0, y0, z0), (x1, y1, z1) in zip(first, last):
        marked[x0:x1 + 1, y0:y1 + 1, z0:z1 + 1] = True
    inside = np.nonzero(np.all((pts >= lo) & (pts <= hi), axis=1))[0]
    at = np.minimum(((pts[inside] - lo) / size).astype(int), cells - 1)
    return inside[marked[at[:, 0], at[:, 1], at[:, 2]]]


def _thread_zone(segments, threads, sides):
    """True for each 3D segment that lies on a modeled thread: its silhouette or leftover edge is the thread's
    teeth, which the symbol replaces (ADR-114). Only points near a thread are looked at, sorted along x once, so each
    thread tests the few inside its own box (a big assembly has millions of points and dozens of threads)."""
    import numpy as np
    drop = np.zeros(len(segments), bool)
    if not len(segments) or not len(sides):
        return drop
    mids = segments.mean(axis=1)
    zones = []
    for index in sides:
        origin, axis, r0, r1, z0, z1 = threads[index][:6]
        o = np.asarray(origin, float)
        a = np.asarray(axis, float)
        pad = 0.04 * r1
        ends = np.array([o + (z0 - pad) * a, o + (z1 + pad) * a])
        reach = (r1 + pad) * np.sqrt(np.maximum(1.0 - a * a, 0.0)) + 1e-9
        lo = ends.min(axis=0) - reach
        hi = ends.max(axis=0) + reach
        zones.append((o, a, r0, r1, z0, z1, pad, lo, hi))
    around = _near_boxes(mids, np.array([z[7] for z in zones]), np.array([z[8] for z in zones]))
    order = around[np.argsort(mids[around, 0], kind='stable')]
    xs = mids[order, 0]
    for o, a, r0, r1, z0, z1, pad, lo, hi in zones:
        i0, i1 = np.searchsorted(xs, [lo[0], hi[0]])
        if i0 >= i1:
            continue
        cand = order[i0:i1]
        pts = mids[cand]
        box = np.all((pts >= lo) & (pts <= hi), axis=1)
        cand = cand[box]
        if not len(cand):
            continue
        rel = mids[cand] - o
        z = rel @ a
        rad = np.linalg.norm(rel - z[:, None] * a, axis=1)
        hit = (z >= z0 - pad) & (z <= z1 + pad) & (rad >= r0 - pad) & (rad <= r1 + pad)
        drop[cand[hit]] = True
    return drop


def _edges_in_zone(points, counts, threads, sides):
    """True for each edge whose every sample lies on a modeled thread. Only an edge that starts there is looked at whole:
    the AOI's top view has 33 threads and millions of samples."""
    import numpy as np
    counts = np.asarray(counts)
    starts = np.cumsum(np.r_[0, counts[:-1]])
    whole = _thread_zone(points[starts][:, None, :], threads, sides)
    if whole.any():
        inside = _thread_zone(points[np.repeat(whole, counts)][:, None, :], threads, sides)
        size = counts[whole]
        whole[whole] = np.add.reduceat(inside.astype(int), np.cumsum(np.r_[0, size[:-1]])) == size
    return whole


# A body made of many small flat faces (a mesh turned into a solid, often a bought part) draws as its outline:
# the sharp edges always, and a smooth facet edge only where it is the body's silhouette in that view. Every
# other facet edge would fill the body with lines.
FACET_MIN_FACES = 40
FACET_PLANAR_SHARE = 0.9
FACET_SMOOTH_SHARE = 0.25
CREASE_DEG = 30.0


def _facet_edges(solid, step):
    """Edge data for a faceted body, or None when the body is a real solid.

    Returns (points, counts, tangent, analytic, normals, crease). normals holds each edge's two outward face
    normals; crease is True for an edge between faces that meet at CREASE_DEG or more, or on a curved face.
    """
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as Map,
    )
    mapped = Map()
    TopExp.MapShapesAndAncestors_s(solid, TopAbs_EDGE, TopAbs_FACE, mapped)
    n_faces = n_planar = 0
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    normal_of = {}  # face hash -> [(face, normal)]; asking OCC again per edge was 40 s on a 2,460-face part (ADR-118)
    while explorer.More():
        n_faces += 1
        face = _cast(TopoDS, 'Face')(explorer.Current())
        normal = _plane_normal(face)
        normal_of.setdefault(hash(face), []).append((face, normal))
        n_planar += normal is not None
        explorer.Next()
    if n_faces < FACET_MIN_FACES or n_planar < FACET_PLANAR_SHARE * n_faces:
        return None
    cos_crease = np.cos(np.radians(CREASE_DEG))
    pts, counts, normals, crease = [], [], [], []
    smooth = total = 0
    for index in range(1, mapped.Extent() + 1):
        edge = _cast(TopoDS, 'Edge')(mapped.FindKey(index))
        if BRep_Tool.Degenerated_s(edge):
            continue
        faces = _edge_faces(mapped, index)
        pair = [_cached_normal(normal_of, face) for face in faces[:2]]
        total += 1
        if len(faces) >= 2 and pair[0] is not None and pair[1] is not None:
            is_crease = float(np.dot(pair[0], pair[1])) <= cos_crease
            pair_n = np.stack(pair)
        else:
            is_crease = True
            pair_n = np.full((2, 3), np.nan)
        smooth += 0 if is_crease else 1
        try:
            curve = BRepAdaptor_Curve(edge)
            if curve.GetType() == GeomAbs_Line:
                p = curve.Value(curve.FirstParameter())
                q = curve.Value(curve.LastParameter())
                sampled = np.array([[p.X(), p.Y(), p.Z()], [q.X(), q.Y(), q.Z()]])
            else:
                sampled = _deflect_points(curve, step)
                if sampled is None:
                    continue
        except Exception:
            continue
        pts.append(sampled)
        counts.append(len(sampled))
        normals.append(pair_n)
        crease.append(is_crease)
    if not total or smooth < FACET_SMOOTH_SHARE * total or not pts:
        return None
    dense, new_counts = _densify_many(pts, step)
    k = len(new_counts)
    return (dense, np.asarray(new_counts, int), np.zeros(k, bool), [None] * k,
            np.stack(normals), np.asarray(crease, bool))


def _cached_normal(normal_of, face):
    """The flat-face normal found while counting faces; asks OCC only for a face that was not counted."""
    for other, normal in normal_of.get(hash(face), ()):
        if other.IsSame(face):
            return normal
    return _plane_normal(face)


def _plane_normal(face):
    """Outward normal of a flat face, or None for a curved one."""
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_REVERSED
    try:
        surface = BRepAdaptor_Surface(face)
        if surface.GetType() != GeomAbs_Plane:
            return None
        position = surface.Plane().Position()
        d = position.Direction()
        direct = position.Direct()
    except Exception:
        return None
    n = np.array([d.X(), d.Y(), d.Z()]) * (1.0 if direct else -1.0)
    return -n if face.Orientation() == TopAbs_REVERSED else n


def _facet_split(shape, part_names, step):
    """(other solids as one shape or None, their names, faceted bodies as (name, facet edge data))."""
    solids = _solid_list(shape)
    if not solids:
        return shape, list(part_names or []), []
    names = list(part_names or [])
    if len(names) < len(solids):
        names += [''] * (len(solids) - len(names))
    rest, rest_names, faceted = [], [], []
    for solid, name in zip(solids, names):
        data = _facet_edges(solid, step)
        if data is None:
            rest.append(solid)
            rest_names.append(name)
        else:
            faceted.append((name, data))
    if not faceted:
        return shape, names, []
    return (_compound(rest) if rest else None), rest_names, faceted


def _with_facet_outline(points, counts, tangent, analytic, faceted, toward):
    """Add each faceted body's sharp edges and the facet edges on its silhouette in this view."""
    import numpy as np
    chunks = [(points, counts, tangent, list(analytic))]
    t = np.asarray(toward, float)
    for _name, (fp, fc, ft, fa, normals, crease) in faceted:
        if not len(fc):
            continue
        d = np.nan_to_num(normals @ t)
        keep = crease | ((d[:, 0] > 1e-9) != (d[:, 1] > 1e-9))
        if keep.any():
            kept = np.nonzero(keep)[0]
            chunks.append((_take_edges(fp, fc, keep), fc[keep], ft[keep], [fa[i] for i in kept]))
    if len(chunks) == 1:
        return points, counts, tangent, analytic
    chunks = [c for c in chunks if len(c[1])]
    analytic_out = []
    for c in chunks:
        analytic_out.extend(c[3])
    return (np.concatenate([c[0] for c in chunks]), np.concatenate([c[1] for c in chunks]).astype(int),
            np.concatenate([c[2] for c in chunks]).astype(bool), analytic_out)


def _solid_triangles(solid):
    """Triangles written onto the solid when the whole file was meshed."""
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    tris = []
    explorer = TopExp_Explorer(solid, TopAbs_FACE)
    while explorer.More():
        face = _cast(TopoDS, 'Face')(explorer.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face, loc)
        if tri is not None and tri.NbTriangles() > 0:
            tr = loc.Transformation()
            nodes = np.zeros((tri.NbNodes(), 3))
            for i in range(1, tri.NbNodes() + 1):
                point = tri.Node(i).Transformed(tr)
                nodes[i - 1] = (point.X(), point.Y(), point.Z())
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                tris.append(nodes[[a - 1, b - 1, c - 1]])
        explorer.Next()
    if not tris:
        return np.zeros((0, 3, 3))
    return np.stack(tris)


def _with_hardware_outline(points, counts, tangent, analytic, hardware, right, up):
    """Add fastener edges, minus socket, chamfer, and cone lines inside the outline.

    Also returns the filled masks, each with how near and far its fastener is, so a silhouette inside a fastener can be
    dropped the same way. Quick and Exact share that test.
    """
    import numpy as np
    chunks = [(points, counts, tangent, list(analytic))]
    masks = []
    toward = np.cross(right, up)
    for _solid, edges, tris in hardware:
        hp, hc, ht, ha = edges
        if len(hc) == 0 or len(tris) == 0:
            chunks.append((hp, hc, ht, list(ha)))
            continue
        flat = np.c_[hp @ right, hp @ up]
        tri2 = np.stack([tris @ right, tris @ up], axis=-1)
        mask = _fill_mask(tri2)
        if mask is not None:
            deep = tris @ toward
            masks.append(mask + (float(deep.min()), float(deep.max())))
        keep = _outline_edges(flat, hc, tri2, list(ha), right, up, mask)
        if not keep.any():
            continue
        kept = np.nonzero(keep)[0]
        chunks.append((_take_edges(hp, hc, keep), hc[keep], ht[keep], [ha[i] for i in kept]))
    chunks = [c for c in chunks if len(c[1])]
    if not chunks:
        return _empty_edges() + (masks,)
    analytic_out = []
    for _p, _c, _t, ha in chunks:
        analytic_out.extend(ha)
    return (np.concatenate([c[0] for c in chunks]),
            np.concatenate([c[1] for c in chunks]).astype(int),
            np.concatenate([c[2] for c in chunks]).astype(bool),
            analytic_out, masks)


def _take_edges(points, counts, keep):
    import numpy as np
    spans = np.cumsum(np.r_[0, counts])
    return np.concatenate([points[spans[i]:spans[i + 1]] for i in np.nonzero(keep)[0]])


def _outline_edges(flat, counts, tri2, analytic=None, right=None, up=None, mask=None):
    """True for edges that sit on the part outline. An inside edge has the part on both sides.

    A round edge uses its real center, so a coarse Quick sample still finds the socket.
    """
    import numpy as np
    if mask is None:
        mask = _fill_mask(tri2)
    if mask is None:
        return np.ones(len(counts), dtype=bool)
    origin, cell, grid = mask
    spans = np.cumsum(np.r_[0, counts])
    keep = np.ones(len(counts), dtype=bool)
    n = grid.shape[0]
    probe = 0.75 * cell

    def inside(point):
        ix = int((point[0] - origin[0]) / cell)
        iy = int((point[1] - origin[1]) / cell)
        return 0 <= ix < n and 0 <= iy < n and grid[iy, ix] == 1

    def both_sides(mid, normal):
        return inside(mid + normal) and inside(mid - normal)

    for i, (a, b) in enumerate(zip(spans[:-1], spans[1:])):
        info = analytic[i] if analytic and i < len(analytic) else None
        mid = flat[min(max(a, (a + b) // 2), b - 1)]
        normal = None
        if info and info.get('o') is not None and right is not None and info.get('r'):
            center = np.array(info['o'], float)
            c2 = np.array([float(center @ right), float(center @ up)])
            radial = mid - c2
            reach = float(np.hypot(radial[0], radial[1]))
            if reach > 0.25 * float(info['r']):
                normal = radial / reach * probe
        if normal is None:
            if b - a < 2:
                continue
            mid_i = (a + b) // 2
            step_i = min(b - 1, mid_i + max(1, (b - a) // 16))
            chord = flat[step_i] - flat[mid_i]
            length = float(np.hypot(chord[0], chord[1]))
            if length < 1e-9:
                continue
            normal = np.array([-chord[1], chord[0]]) / length * probe
            mid = flat[mid_i]
        if both_sides(mid, normal):
            keep[i] = False
    if analytic:
        _keep_outer_silhouette(keep, flat, counts, analytic)
    return keep


def _outer_silhouettes(segs, masks, deep=None):
    """True for silhouette pieces on the outside of a fastener, not in the head.

    One lookup for every piece. A piece with the head on both sides is the
    recess. A piece with air on one side is the outline, including a handle bar
    that is not a fastener at all. deep: how near each piece's two ends are. A piece in front of or behind a
    fastener is another part's outline: a handle in front of a screw inside the box lost a third of its edge (ADR-196).
    """
    import numpy as np
    keep = np.ones(len(segs), dtype=bool)
    if not len(segs) or not masks:
        return keep
    mids = (segs[:, 0] + segs[:, 1]) * 0.5
    chords = segs[:, 1] - segs[:, 0]
    length = np.hypot(chords[:, 0], chords[:, 1])
    scale = np.maximum(length, 1e-12)
    normal = np.stack([-chords[:, 1] / scale, chords[:, 0] / scale], axis=1)
    usable = length > 1e-9
    for origin, cell, grid, *reach in masks:
        probe = 0.75 * cell
        side_a = _mask_hits(mids + normal * probe, origin, cell, grid)
        side_b = _mask_hits(mids - normal * probe, origin, cell, grid)
        inside = usable & side_a & side_b
        if deep is not None and reach:
            inside &= (deep.min(1) >= reach[0] - cell) & (deep.max(1) <= reach[1] + cell)
        keep &= ~inside
    return keep


def _keep_outer_silhouette(keep, flat, counts, analytic):
    """The largest rim and a long edge stay. A smaller cone circle is a chamfer."""
    import numpy as np
    radii = [float(info['r']) for info in analytic if info and info.get('r')]
    outer = max(radii) if radii else 0.0
    spans = np.cumsum(np.r_[0, counts])
    for i, info in enumerate(analytic):
        a, b = int(spans[i]), int(spans[i + 1])
        if b - a >= 2:
            length = float(np.linalg.norm(np.diff(flat[a:b], axis=0), axis=1).sum())
        else:
            length = 0.0
        if info and info.get('r') and outer and float(info['r']) >= 0.92 * outer:
            keep[i] = True
        elif info and info.get('cone') and info.get('r') and outer and float(info['r']) < 0.92 * outer:
            keep[i] = False
        elif not info and length >= max(outer, 1.0) * 2.0:
            keep[i] = True


def _fill_mask(tri2, n=64):
    """Which cells the part covers.

    Each triangle is tested only against the cells inside its own box, all
    triangles at once, so a screw with a thousand small triangles costs about
    a thousand small tests instead of a thousand times every cell.
    """
    import numpy as np
    if len(tri2) == 0:
        return None
    tri2 = np.asarray(tri2, float)
    flat = tri2.reshape(-1, 2)
    lo = flat.min(0)
    hi = flat.max(0)
    span = float(max(hi[0] - lo[0], hi[1] - lo[1], 1e-6))
    cell = span / n
    v0 = tri2[:, 2] - tri2[:, 0]
    v1 = tri2[:, 1] - tri2[:, 0]
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    ok = np.abs(den) >= 1e-12
    covered = np.zeros(n * n, np.uint8)
    if ok.any():
        tris, v0, v1, den = tri2[ok], v0[ok], v1[ok], den[ok]
        # Cell centers sit at lo + (i + 0.5) * cell. Cells whose center can fall in the triangle box:
        tlo = (tris.min(1) - lo) / cell - 0.5
        thi = (tris.max(1) - lo) / cell - 0.5
        ix0 = np.clip(np.ceil(tlo[:, 0] - 1e-9), 0, n - 1).astype(np.int64)
        iy0 = np.clip(np.ceil(tlo[:, 1] - 1e-9), 0, n - 1).astype(np.int64)
        ix1 = np.clip(np.floor(thi[:, 0] + 1e-9), 0, n - 1).astype(np.int64)
        iy1 = np.clip(np.floor(thi[:, 1] + 1e-9), 0, n - 1).astype(np.int64)
        w = np.maximum(ix1 - ix0 + 1, 0)
        h = np.maximum(iy1 - iy0 + 1, 0)
        w[ix1 < ix0] = 0
        h[iy1 < iy0] = 0
        size = w * h
        for start in range(0, len(tris), 4096):
            sl = slice(start, start + 4096)
            sz = size[sl]
            total = int(sz.sum())
            if total == 0:
                continue
            owner = np.repeat(np.arange(len(sz)), sz)
            first = np.repeat(np.cumsum(np.r_[0, sz[:-1]]), sz)
            local = np.arange(total) - first
            ww = w[sl][owner]
            cx = ix0[sl][owner] + local % np.maximum(ww, 1)
            cy = iy0[sl][owner] + local // np.maximum(ww, 1)
            px = lo[0] + (cx + 0.5) * cell
            py = lo[1] + (cy + 0.5) * cell
            t0 = tris[sl][owner, 0]
            rx = px - t0[:, 0]
            ry = py - t0[:, 1]
            a0 = v0[sl][owner]
            a1 = v1[sl][owner]
            d = den[sl][owner]
            alpha = (rx * a1[:, 1] - a1[:, 0] * ry) / d
            beta = (a0[:, 0] * ry - rx * a0[:, 1]) / d
            inside = (alpha >= -1e-6) & (beta >= -1e-6) & (alpha + beta <= 1.0 + 1e-6)
            covered[cy[inside] * n + cx[inside]] = 1
    grid = covered.reshape(n, n)
    return lo, cell, _fill_holes(grid)


def _fill_holes(grid):
    """Fill across each row. A socket hole then counts as inside the head."""
    import numpy as np
    width = grid.shape[1]
    index = np.arange(width)
    present = grid.astype(bool)
    last = np.where(present, index, -1).max(1)
    first = np.where(present, index, width).min(1)
    cols = index[None, :]
    span = (cols >= first[:, None]) & (cols <= last[:, None]) & (last[:, None] >= 0)
    return np.where(span, np.uint8(1), grid)


def _mask_hits(points, origin, cell, grid):
    """Which points land on a filled mask cell. Vectorized."""
    import numpy as np
    n = grid.shape[0]
    ix = np.floor((points[:, 0] - origin[0]) / cell).astype(int)
    iy = np.floor((points[:, 1] - origin[1]) / cell).astype(int)
    ok = (ix >= 0) & (ix < n) & (iy >= 0) & (iy < n)
    inside = np.zeros(len(points), dtype=bool)
    inside[ok] = grid[iy[ok], ix[ok]] == 1
    return inside


def _cpu_workers(requested, jobs):
    """How many processes to use. The default is one less than the machine."""
    if not requested:
        requested = max(1, (os.cpu_count() or 2) - 1)
    return max(1, min(int(requested), max(1, jobs)))


def _process_pool(width):
    """Workers start clean. They import this module; they do not re-run the caller's script.

    Fusion launches a script as the main file. The default pool on Windows
    would start that script again. Spawn starts from this module instead.
    """
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    return ProcessPoolExecutor(max_workers=width, mp_context=mp.get_context('spawn'))


def _worker_ping(value):
    """Used to prove a spawned worker can import this module."""
    return value + 1


def _near_rects(shape, right, up, window, pad):
    """(right, up, rects) for a detail view's edges: the window, and the box on paper of every edge that comes near it,
    each grown by pad. An edge outside all of them is not drawn in the detail, and no line in the detail ends on it. The
    outermost edges (lowest u, lowest v) stay too: _clean_start measures from them."""
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_VERTEX
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    right, up = np.asarray(right, float), np.asarray(up, float)
    corners = []
    explorer = TopExp_Explorer(shape, TopAbs_VERTEX)
    while explorer.More():
        p = BRep_Tool.Pnt_s(_cast(TopoDS, 'Vertex')(explorer.Current()))
        corners.append((p.X(), p.Y(), p.Z()))
        explorer.Next()
    corners = np.array(corners, float).reshape(-1, 3)
    rects = []
    explorer = TopExp_Explorer(shape, TopAbs_EDGE)
    while explorer.More():
        rects.append(_flat_box(_bbox(explorer.Current()), right, up))
        explorer.Next()
    mid, half = np.asarray(window['center'], float), np.asarray(window['ext'], float) / 2.0
    first = np.r_[mid - half, mid + half]
    rects = np.array(rects, float).reshape(-1, 4)
    near = rects[_rects_meet(rects, first[None] + (-pad, -pad, pad, pad))]
    # A curved edge's box is roomy, so the lowest corner point says how low an edge's box must reach to matter.
    far = np.inf
    edge = [(-far, -far, float((corners @ right).min()), far), (-far, -far, far, float((corners @ up).min()))] if len(corners) else []
    return right, up, np.unique(np.vstack([first[None], near] + ([edge] if edge else [])), axis=0) + (-pad, -pad, pad, pad)


def _flat_box(box, right, up):
    """The box on paper (u0, v0, u1, v1) of a model box."""
    import numpy as np
    corners = _corners(*box)
    u, v = corners @ right, corners @ up
    return np.array([u.min(), v.min(), u.max(), v.max()])


def _rects_meet(rects, others):
    """True per rect that overlaps any of the others."""
    import numpy as np
    out = np.zeros(len(rects), dtype=bool)
    if not len(rects) or not len(others):
        return out
    # Only the others that reach the rects at all, largest first; a rect that has met one is not asked again (ADR-189).
    others = others[(others[:, 2] >= rects[:, 0].min()) & (others[:, 0] <= rects[:, 2].max())
                    & (others[:, 3] >= rects[:, 1].min()) & (others[:, 1] <= rects[:, 3].max())]
    order = np.argsort(-(others[:, 2] - others[:, 0]) * (others[:, 3] - others[:, 1]), kind='stable')
    left = np.arange(len(rects))
    for o in others[order]:
        r = rects[left]
        met = (r[:, 2] >= o[0]) & (r[:, 0] <= o[2]) & (r[:, 3] >= o[1]) & (r[:, 1] <= o[3])
        if met.any():
            out[left[met]] = True
            left = left[~met]
            if not len(left):
                break
    return out


def _seen_from(near, shifts):
    """near for the first copy of a repeated part, whose other copies sit `shifts` away: an edge any copy needs."""
    import numpy as np
    right, up, rects = near
    moves = [np.array([np.dot(d, right), np.dot(d, up)] * 2) for d in shifts]
    return right, up, np.vstack([rects - m for m in moves])


def _proto_job(args):
    """Worker: everything one repeated solid needs once: its sampled edges, mesh, faceted edges and threads."""
    import time
    from OCP.BinTools import BinTools
    from OCP.TopoDS import TopoDS_Shape
    path, defl, step, near = args
    edges = _sample_edges((path, 0, 10 ** 12, defl, step, near))
    shape = TopoDS_Shape()
    BinTools.Read_s(shape, path)
    t0 = time.perf_counter()
    mesh = _mesh_arrays(shape, defl)
    mesh_s = time.perf_counter() - t0
    facets = _facet_edges(shape, step)
    threads = [] if facets is not None else _find_threads(shape)
    return edges, mesh, facets, threads, mesh_s


def _build_prototypes(shapes, defl, step, workers, nears=None):
    """_proto_job for every prototype, several at once when the machine has more than one core (ADR-118)."""
    paths = [_write_temp_brep(shape, i) for i, shape in enumerate(shapes)]
    jobs = [(path, defl, step, near) for path, near in zip(paths, nears or [None] * len(paths))]
    width = _cpu_workers(workers, len(jobs))
    try:
        if width > 1 and len(jobs) > 1:
            pool = _process_pool(width)
            parts = list(pool.map(_proto_job, jobs, chunksize=1))
            pool.shutdown()
        else:
            parts = [_proto_job(job) for job in jobs]
    finally:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass
    return parts


def _sample_prototypes(shapes, defl, step, workers):
    """Sample every prototype. Several at once when the machine has more than one core."""
    paths = [_write_temp_brep(shape, i) for i, shape in enumerate(shapes)]
    jobs = [(path, 0, 10 ** 12, defl, step) for path in paths]
    width = _cpu_workers(workers, len(jobs))
    try:
        if width > 1 and len(jobs) > 1:
            pool = _process_pool(width)
            parts = list(pool.map(_sample_edges, jobs))
            pool.shutdown()
        else:
            parts = [_sample_edges(job) for job in jobs]
    finally:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass
    return parts


def _edges(shape, defl, step, workers, near=None):
    """near: only the edges a detail view needs (_near_rects)."""
    import numpy as np
    count = _edge_count(shape)
    cache = _write_temp_brep(shape)
    workers = _cpu_workers(workers, max(1, count // 400))
    bounds = [int(v) for v in np.linspace(0, count, workers + 1)]
    jobs = [(cache, bounds[i], bounds[i + 1], defl, step, near) for i in range(workers)]
    if workers > 1:
        pool = _process_pool(workers)
        parts = list(pool.map(_sample_edges, jobs))
        pool.shutdown()
    else:
        parts = [_sample_edges(job) for job in jobs]
    try:
        os.remove(cache)
    except OSError:
        pass
    if not parts or all(len(p[1]) == 0 for p in parts):
        return np.zeros((0, 3)), np.zeros(0, int), np.zeros(0, bool), []
    analytic = []
    for part in parts:
        analytic.extend(part[3])
    return (np.concatenate([p[0] for p in parts]),
            np.concatenate([p[1] for p in parts]).astype(int),
            np.concatenate([p[2] for p in parts]).astype(bool),
            analytic)


def _write_temp_brep(shape, slot=0):
    import tempfile
    from OCP.BinTools import BinTools
    path = os.path.join(tempfile.gettempdir(), 'xq_edges_%d_%d.brep' % (os.getpid(), slot))
    BinTools.Write_s(shape, path)
    return path


def _edge_count(shape):
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as Map,
    )
    mapped = Map()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, mapped)
    return mapped.Extent()


def _cast(mod, name):
    return getattr(mod, name + '_s', None) or getattr(mod, name)


def _edge_faces(mapped, index):
    """The faces of edge `index` in an edge-to-faces map. Stepping through OCCT's own list from Python takes 0.35 ms an
    edge, most of the time on a part with thousands of edges; its two ends give the same faces in 0.003 ms (ADR-189)."""
    from OCP.TopoDS import TopoDS
    face = _cast(TopoDS, 'Face')
    found = mapped.FindFromIndex(index)
    n = found.Size()
    if n > 2:
        return [face(f) for f in found]
    return [face(found.First()), face(found.Last())][:n] if n else []


def _deflect_points(curve, defl, first=None, last=None):
    """Points along a curve, every chord within defl of it. OCCT's quasi-uniform sampler only checks each chord's
    middle, so on an S-bend (a wavy groove, a blend) it can skip the whole bend and leave a straight shortcut. Each
    chord is checked at its quarter points too and split until it holds. None when the curve gives no points."""
    import numpy as np
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    if first is None:
        first, last = curve.FirstParameter(), curve.LastParameter()
    sampler = GCPnts_QuasiUniformDeflection(curve, defl, first, last)
    if not sampler.IsDone() or sampler.NbPoints() < 2:
        return None
    params = [sampler.Parameter(j) for j in range(1, sampler.NbPoints() + 1)]

    def at(u):
        q = curve.Value(u)
        return np.array([q.X(), q.Y(), q.Z()])

    def off(a, b, q):
        d = b - a
        n = float(d @ d)
        t = 0.0 if n == 0 else min(1.0, max(0.0, float((q - a) @ d) / n))
        return float(np.linalg.norm(q - (a + t * d)))

    out = [at(params[0])]
    for u0, u1 in zip(params[:-1], params[1:]):
        stack = [(u0, out[-1], u1, at(u1), 0)]
        while stack:
            a_u, a, b_u, b, depth = stack.pop()
            mids = [a_u + (b_u - a_u) * k / 4.0 for k in (1, 2, 3)]
            pts = [at(u) for u in mids]
            if depth >= DEFLECT_SPLITS or max(off(a, b, q) for q in pts) <= defl:
                out.append(b)
                continue
            # Split at the middle; the second half goes on the stack first so the first half comes out first.
            stack.append((mids[1], pts[1], b_u, b, depth + 1))
            stack.append((a_u, a, mids[1], pts[1], depth + 1))
    return np.array(out)


def _sample_edges(args):
    """Worker: sample edges [i0, i1). Tangent edges are flagged, not dashed."""
    import numpy as np
    cache, i0, i1, defl, step = args[:5]
    near = args[5] if len(args) > 5 else None
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepLib import BRepLib
    from OCP.BinTools import BinTools
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cone, GeomAbs_G1, GeomAbs_Line
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopoDS import TopoDS, TopoDS_Shape
    from OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as Map,
    )
    shape = TopoDS_Shape()
    BinTools.Read_s(shape, cache)
    mapped = Map()
    TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, mapped)
    pts, counts, tangent, analytic = [], [], [], []
    wanted = [(index, _cast(TopoDS, 'Edge')(mapped.FindKey(index)))
              for index in range(i0 + 1, min(i1, mapped.Extent()) + 1)]
    wanted = [(index, edge) for index, edge in wanted if not BRep_Tool.Degenerated_s(edge)]
    if near is not None and wanted:
        boxes = np.array([_flat_box(_bbox(edge), *near[:2]) for _index, edge in wanted])
        wanted = [pair for pair, meets in zip(wanted, _rects_meet(boxes, near[2])) if meets]
    for index, edge in wanted:
        faces = _edge_faces(mapped, index)
        if len(faces) == 1 and BRep_Tool.IsClosed_s(edge, faces[0]):
            continue
        if any(_thread_face(face) is not None for face in faces):
            continue
        is_tan = False
        if len(faces) >= 2:
            if faces[0].IsSame(faces[1]) and BRep_Tool.IsClosed_s(edge, faces[0]):
                continue
            try:
                BRepLib.EncodeRegularity_s(edge, faces[0], faces[1], 0.01)
                is_tan = int(BRep_Tool.Continuity_s(edge, faces[0], faces[1])) >= int(GeomAbs_G1)
            except Exception:
                is_tan = False
        try:
            curve = BRepAdaptor_Curve(edge)
            kind = curve.GetType()
            curve_info = None
            if kind == GeomAbs_Line:
                p = curve.Value(curve.FirstParameter())
                q = curve.Value(curve.LastParameter())
                sampled = np.array([[p.X(), p.Y(), p.Z()], [q.X(), q.Y(), q.Z()]])
            elif kind == GeomAbs_Circle:
                circle = curve.Circle()
                ax = circle.Position()
                origin = np.array([ax.Location().X(), ax.Location().Y(), ax.Location().Z()])
                xd = np.array([ax.XDirection().X(), ax.XDirection().Y(), ax.XDirection().Z()])
                yd = np.array([ax.YDirection().X(), ax.YDirection().Y(), ax.YDirection().Z()])
                radius = circle.Radius()
                u0, u1 = curve.FirstParameter(), curve.LastParameter()
                da = 2 * np.arccos(max(-1.0, 1 - defl / max(radius, 1e-9))) if radius > defl else np.pi / 4
                params = np.linspace(u0, u1, max(3, int(np.ceil(abs(u1 - u0) / max(da, 1e-3))) + 1))
                sampled = origin + radius * (np.cos(params)[:, None] * xd + np.sin(params)[:, None] * yd)
                on_cone = False
                for face in faces:
                    try:
                        if BRepAdaptor_Surface(face).GetType() == GeomAbs_Cone:
                            on_cone = True
                    except Exception:
                        pass
                curve_info = {
                    'u0': float(u0), 'u1': float(u1), 'r': float(radius),
                    'o': (float(origin[0]), float(origin[1]), float(origin[2])),
                    'x': (float(xd[0]), float(xd[1]), float(xd[2])),
                    'y': (float(yd[0]), float(yd[1]), float(yd[2])),
                    'cone': on_cone,
                }
            else:
                sampled = _deflect_points(curve, defl)
                if sampled is None:
                    continue
        except Exception:
            continue
        pts.append(sampled)
        counts.append(len(sampled))
        tangent.append(is_tan)
        analytic.append(curve_info)
    if not pts:
        return np.zeros((0, 3)), np.zeros(0, int), np.zeros(0, bool), []
    dense, new_counts = _densify_many(pts, step)
    return dense, new_counts, np.array(tangent), analytic


def _densify_many(chunks, step):
    """Densify every edge at once. The points match densifying each edge alone."""
    import numpy as np
    counts = np.array([len(chunk) for chunk in chunks], int)
    if counts.sum() == 0:
        return np.zeros((0, 3)), counts
    points = np.concatenate(chunks)
    if len(points) < 2:
        return points, counts
    edge_id = np.repeat(np.arange(len(counts)), counts)
    same = edge_id[1:] == edge_id[:-1]
    delta = np.linalg.norm(np.diff(points, axis=0), axis=1)
    pieces = np.where(same, np.maximum(1, np.ceil(delta / max(step, 1e-9)).astype(int)), 1)
    if pieces.max() == 1:
        return points, counts
    index = np.repeat(np.arange(len(pieces)), pieces)
    k = np.arange(pieces.sum()) - np.repeat(np.cumsum(pieces) - pieces, pieces) + 1
    frac = np.where(same[index], k / pieces[index], 1.0)
    dense = np.vstack([points[:1], points[index] + (points[index + 1] - points[index]) * frac[:, None]])
    owners = np.r_[edge_id[0], edge_id[index + 1]]
    return dense, np.bincount(owners, minlength=len(counts)).astype(int)


def _densify_chains(chains, step):
    """[_densify(chain, step) for chain in chains] in a few numpy passes over all of them (a big assembly's
    silhouettes are thousands of chains). Each point is worked out by the same sums as _densify's."""
    import numpy as np
    if len(chains) < 2:
        return [_densify(chain, step) for chain in chains]
    sizes = np.array([len(c) for c in chains])
    if sizes.min() < 2:
        return [_densify(chain, step) for chain in chains]
    allp = np.concatenate(chains)
    starts = np.r_[0, np.cumsum(sizes)[:-1]]
    delta = np.linalg.norm(np.diff(allp, axis=0), axis=1)  # the steps between chains are never read
    pieces_all = np.maximum(1, np.ceil(delta / max(step, 1e-9)).astype(int))
    out = []
    for c, chain in enumerate(chains):
        a = starts[c]
        b = a + sizes[c] - 1
        pieces = pieces_all[a:b]
        if pieces.max() == 1:
            out.append(chain)
            continue
        index = np.repeat(np.arange(len(pieces)), pieces)
        k = np.arange(pieces.sum()) - np.repeat(np.cumsum(pieces) - pieces, pieces) + 1
        frac = (k / pieces[index])[:, None]
        out.append(np.vstack([chain[:1], chain[index] + (chain[index + 1] - chain[index]) * frac]))
    return out


def _densify(points, step):
    import numpy as np
    if len(points) < 2:
        return points
    delta = np.linalg.norm(np.diff(points, axis=0), axis=1)
    pieces = np.maximum(1, np.ceil(delta / max(step, 1e-9)).astype(int))
    if pieces.max() == 1:
        return points
    index = np.repeat(np.arange(len(pieces)), pieces)
    k = np.arange(pieces.sum()) - np.repeat(np.cumsum(pieces) - pieces, pieces) + 1
    frac = (k / pieces[index])[:, None]
    return np.vstack([points[:1], points[index] + (points[index + 1] - points[index]) * frac])


class _Depth(object):
    def __init__(self, verts, faces):
        import numpy as np
        import vtk
        from vtk.util import numpy_support as ns
        self.vtk = vtk
        self.np = np
        points = vtk.vtkPoints()
        points.SetData(ns.numpy_to_vtk(verts.astype(np.float32), deep=True))
        cells = vtk.vtkCellArray()
        offsets = np.arange(0, 3 * len(faces) + 1, 3, dtype=np.int64)
        cells.SetData(ns.numpy_to_vtkIdTypeArray(offsets, deep=True),
                      ns.numpy_to_vtkIdTypeArray(faces.astype(np.int64).ravel(), deep=True))
        data = vtk.vtkPolyData()
        data.SetPoints(points)
        data.SetPolys(cells)
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputData(data)
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        # Only the shaded-with-edges picture uses the colour; the depth picture does not.
        from sheet2d.picture import BASE, FLOOR
        prop = actor.GetProperty()
        prop.SetColor(*BASE)
        prop.SetAmbient(FLOOR)
        prop.SetDiffuse(1.0 - FLOOR)
        prop.SetSpecular(0.0)
        self.ren = vtk.vtkRenderer()
        self.ren.AddActor(actor)
        self.win = _offscreen_window()
        self.win.AddRenderer(self.ren)
        self.center = (verts.min(0) + verts.max(0)) / 2
        self.radius = float(np.linalg.norm(verts.max(0) - verts.min(0)) / 2 + 1e-6)

    def render(self, toward, right, up, ext_r, ext_u, res, shaded=False):
        """(depth image, to_win, dz, px, shaded picture or None)."""
        import numpy as np
        width, height = _buffer_size(ext_r, ext_u, res)
        toward = np.array(toward, float)
        right = np.array(right, float)
        up = np.array(up, float)
        if width <= TILE and height <= TILE:
            image = self._tile(toward, right, up, ext_r, ext_u, width, height, 0, 0, width, height)
        else:
            image = np.ones((height, width), np.float32)
            for y0 in range(0, height, TILE):
                for x0 in range(0, width, TILE):
                    tw = min(TILE, width - x0)
                    th = min(TILE, height - y0)
                    image[y0:y0 + th, x0:x0 + tw] = self._tile(
                        toward, right, up, ext_r, ext_u, width, height, x0, y0, tw, th)
        picture = self.shade(toward, right, up, ext_r, ext_u, width, height) if shaded else None
        self.win.Finalize()     # its memory is not held while the lines are made; the next view opens it again (ADR-186)
        return (image, *self._mapper(toward, right, up, ext_r, ext_u, width, height), picture)

    def shade(self, toward, right, up, ext_r, ext_u, width, height):
        """The shaded picture of the view (sheet2d.picture), at most SHADE_PX on its long side: the same
        camera as the depth picture, lit by a light at the viewer."""
        import math
        import numpy as np
        from vtk.util import numpy_support as ns
        k = max(1, int(math.ceil(max(width, height) / float(SHADE_PX))))
        sw, sh = max(1, width // k), max(1, height // k)
        scale = max(ext_u, ext_r * height / max(width, 1)) / 2 * 1.04
        self.win.SetSize(int(sw), int(sh))
        cam = self.ren.GetActiveCamera()
        cam.ParallelProjectionOn()
        cam.SetFocalPoint(*self.center)
        cam.SetPosition(*(self.center + toward * 4 * self.radius))
        cam.SetViewUp(*up)
        cam.SetParallelScale(scale)
        cam.SetClippingRange(2 * self.radius, 6 * self.radius)
        self.ren.SetBackground(1.0, 1.0, 1.0)
        _draw_depth(self.win)
        rgba = self.vtk.vtkUnsignedCharArray()
        self.win.GetRGBACharPixelData(0, 0, int(sw) - 1, int(sh) - 1, 0, rgba)
        zbuf = self.vtk.vtkFloatArray()
        self.win.GetZbufferData(0, 0, int(sw) - 1, int(sh) - 1, zbuf)
        rgba = np.array(ns.vtk_to_numpy(rgba), copy=True).reshape(int(sh), int(sw), 4)[::-1]
        depth = np.array(ns.vtk_to_numpy(zbuf), copy=True).reshape(int(sh), int(sw))[::-1]
        alpha = np.where(depth < 1.0, 255, 0).astype(np.uint8)
        cu = float(self.center @ right)
        cv = float(self.center @ up)
        half_u = scale
        half_r = scale * sw / float(sh)
        return {'w': int(sw), 'h': int(sh), 'rgb': np.ascontiguousarray(rgba[:, :, :3]).tobytes(),
                'alpha': alpha.tobytes(), 'extent': (cu - half_r, cu + half_r, cv - half_u, cv + half_u)}

    def _tile(self, toward, right, up, ext_r, ext_u, width, height, x0, y0, tw, th):
        """One depth tile. x0, y0 are pixels from the bottom left of the full view."""
        import numpy as np
        vtk = self.vtk
        scale = max(ext_u, ext_r * height / max(width, 1)) / 2 * 1.04
        half_u = scale
        half_r = scale * width / max(height, 1)
        mid_r = -half_r + (x0 + tw / 2.0) / width * (2 * half_r)
        mid_u = -half_u + (y0 + th / 2.0) / height * (2 * half_u)
        focal = self.center + right * mid_r + up * mid_u
        self.win.SetSize(int(tw), int(th))
        cam = self.ren.GetActiveCamera()
        cam.ParallelProjectionOn()
        cam.SetFocalPoint(*focal)
        cam.SetPosition(*(focal + toward * 4 * self.radius))
        cam.SetViewUp(*up)
        cam.SetParallelScale(scale * th / max(height, 1))
        cam.SetClippingRange(2 * self.radius, 6 * self.radius)
        _draw_depth(self.win)
        zbuf = vtk.vtkFloatArray()
        self.win.GetZbufferData(0, 0, int(tw) - 1, int(th) - 1, zbuf)
        from vtk.util import numpy_support as ns
        return np.array(ns.vtk_to_numpy(zbuf), copy=True).reshape(int(th), int(tw))

    def _mapper(self, toward, right, up, ext_r, ext_u, width, height):
        import numpy as np
        vtk = self.vtk
        scale = max(ext_u, ext_r * height / max(width, 1)) / 2 * 1.04
        cam = vtk.vtkCamera()
        cam.ParallelProjectionOn()
        cam.SetFocalPoint(*self.center)
        cam.SetPosition(*(self.center + toward * 4 * self.radius))
        cam.SetViewUp(*up)
        cam.SetParallelScale(scale)
        cam.SetClippingRange(2 * self.radius, 6 * self.radius)
        matrix = cam.GetCompositeProjectionTransformMatrix(width / float(height), -1, 1)
        M = np.array([[matrix.GetElement(i, j) for j in range(4)] for i in range(4)])

        def part(pts):
            ext = np.empty((len(pts), 4))  # the same array np.c_[pts, ones] makes, without its slow indexing
            ext[:, :3] = pts
            ext[:, 3] = 1.0
            hom = ext @ M.T
            ndc = hom[:, :3] / hom[:, 3:4]
            return ((ndc[:, 0] + 1) / 2 * width - 0.5,
                    (ndc[:, 1] + 1) / 2 * height - 0.5,
                    (ndc[:, 2] + 1) / 2)

        def to_win(pts):
            if len(pts) <= SAMPLES_AT_ONCE:
                return part(pts)
            return tuple(np.concatenate(axis) for axis in zip(*(part(pts[s]) for s in _slices(len(pts)))))

        dz = 1.0 / (4 * self.radius)
        px = 2 * scale / height
        return to_win, dz, px


SAMPLES_AT_ONCE = 1000000   # the front view of a real machine has 14 million: tested in one go they took 1.6 GB (2026-12-24)


# The nearest depth in each pixel's 3 x 3 block, made once per depth picture when enough samples are tested against
# it (cheaper than 9 lookups per sample from then on). Same values as the 9 lookups: max is exact. The entry holds
# the picture itself, so its id cannot be reused while the entry is here; _render clears it after each view.
_NEAR = {}
NEAR_MAX_SHARE = 8  # make the block picture once the samples tested reach 1/8 of its pixels


def _near_max(image, count):
    """The 3 x 3 block maximum of `image` (edges repeat, as clipped lookups do), or None while too few samples
    have been tested against it to pay for it."""
    import numpy as np
    entry = _NEAR.get(id(image))
    if entry is None or entry[0] is not image:
        _NEAR.clear()
        entry = _NEAR[id(image)] = [image, None, 0]
    if entry[1] is None:
        entry[2] += count
        if entry[2] * NEAR_MAX_SHARE < image.size:
            return None
        rows = image.copy()
        np.maximum(rows[:, 1:], image[:, :-1], out=rows[:, 1:])
        np.maximum(rows[:, :-1], image[:, 1:], out=rows[:, :-1])
        block = rows.copy()
        np.maximum(block[1:], rows[:-1], out=block[1:])
        np.maximum(block[:-1], rows[1:], out=block[:-1])
        np.maximum(block, 0, out=block)
        entry[1] = block
    return entry[1]


def _slices(count):
    """Slices of at most SAMPLES_AT_ONCE that cover `count` samples."""
    return [slice(i, i + SAMPLES_AT_ONCE) for i in range(0, count, SAMPLES_AT_ONCE)]


def _visible(points, image, to_win, tol, win=None):
    """True per sample in front of (or on) the depth picture. win: to_win(points) when the caller has it."""
    import numpy as np
    if len(points) > SAMPLES_AT_ONCE:       # each sample is judged by itself, so the answer is the same (ADR-186)
        return np.concatenate([_visible(points[s], image, to_win, tol, win=win and tuple(w[s] for w in win))
                               for s in _slices(len(points))])
    height, width = image.shape
    x, y, z = win if win is not None else to_win(points)
    xi = np.clip(np.rint(x).astype(int), 0, width - 1)
    yi = np.clip(np.rint(y).astype(int), 0, height - 1)
    block = _near_max(image, len(points))
    if block is not None:
        best = block[yi, xi].astype(np.float64)
    else:
        best = np.zeros(len(points))
        cols = [np.clip(xi + dx, 0, width - 1) for dx in (-1, 0, 1)]
        for dy in (-1, 0, 1):
            row = np.clip(yi + dy, 0, height - 1) * width
            for col in cols:
                best = np.maximum(best, image.ravel()[row + col])
    return z <= best + tol


OUTLINE_REACH_PX = 4   # a silhouette sample looks at most this many depth pixels past its own block for the part's edge
OUTLINE_RUN = 20       # a stretch won back that joins nothing is at least this many samples (about a pixel each)
OUTLINE_LAG = 25.0     # ... and only when what hides it there is within this many depth tolerances: its own facet, bending


def _outline_visible(points, image, to_win, tol, off_px, cuts, win=None):
    """_visible for silhouette samples. They lie on the mesh's facets, up to the mesh deflection (`off_px` depth pixels)
    inside the outline the picture shows, and there the facet itself bends in front of them within a pixel: whether the
    3 x 3 block reached past the outline hung on the graphics card's rounding, and a round boss could lose part of its
    side (ADR-193). A sample hidden only by a hair is asked again that far out, in the eight directions; what lies
    behind something else stays hidden. A stretch won back counts when it joins two seen ones or is OUTLINE_RUN samples
    long, so no scraps come with it. cuts: where one chain of samples ends and the next starts."""
    import numpy as np
    win = win if win is not None else to_win(points)
    first = _visible(points, image, to_win, tol, win=win)
    seen = first.copy()
    reach = min(OUTLINE_REACH_PX, int(np.ceil(off_px)))
    left = np.nonzero(~seen & _visible(points, image, to_win, OUTLINE_LAG * tol, win=win))[0]
    for dx in (-reach, 0, reach):
        for dy in (-reach, 0, reach):
            if (dx or dy) and len(left):
                x, y, z = (w[left] for w in win)
                ok = _visible(points[left], image, to_win, tol, win=(x + dx, y + dy, z))
                seen[left[ok]] = True
                left = left[~ok]
    back = seen & ~first
    if back.any():
        edge = np.diff(np.r_[0, back.astype(np.int8), 0])
        new_chain = np.zeros(len(points) + 1, dtype=bool)
        new_chain[np.r_[0, np.asarray(cuts, int), len(points)]] = True
        for a, b in zip(np.nonzero(edge == 1)[0], np.nonzero(edge == -1)[0]):
            joins = not new_chain[a:b + 1].any() and first[a - 1] and first[b]
            if b - a < OUTLINE_RUN and not joins:
                seen[a:b] = False
    return seen


# Exact re-check (ADR-125). The depth picture is a mesh: a line a hair behind a face (FH-200's screw-head rims, a
# pixel under the head's own round) passes the depth test. Only the edge samples the picture is unsure of are
# re-checked, by a ray from the sample toward the viewer against the true B-rep faces; most of a view never is.
# A sample is unsure when it passed only thanks to the depth slack: it sits behind every surface drawn around it
# (its pixel and the 8 next to it) by more than DOUBT_PX. A line on a face, a crease or an outline never does.
DOUBT_PX = 0.25
EXACT_MAX = 3000       # unsure samples re-checked a view, and again samples walked (time cap); the rest keep the depth answer
EXACT_CELLS = 64       # the faces over a view are bucketed on a grid at most this many cells across
EXACT_TOL = 1e-4       # face boundary tolerance of the ray test, model mm
EXACT_ON_PLANE = 1e-4  # a sample this close to a flat face's plane starts on it (model mm)
SHIFT_PX = 1.5         # a hidden sample this close (depth pixels) to what hides it stays: it draws that outline
GRAZE_COS = 0.1        # a ray meeting a face at under this cosine (about 84 degrees off its normal) only grazes it
GRAZE_SLOPE = 9.95     # the same on a triangle: depth slope tan(84 degrees)
EXACT_FINE = 0.25      # a curved face's own sharp mesh, as a share of the view's mesh deflection
EXACT_AHEAD = 6.0      # a curved face hides a sample only when this many sharp-mesh deflections in front
EXACT_CURVED_PX = 2.5  # a curved face this many depth pixels in front hides a sample outright; a thinner sliver
                       # hides it unless it is a contact line (EXACT_TOUCH_PX)
EXACT_SLIVER_RUN_PX = 20.0  # a stretch hidden only by curved slivers goes only when at least this long (pixels)
EXACT_SLIVER_GAP_PX = 6.0   # sliver-hidden stretches this close along a line count as one
EXACT_TOUCH_PX = 1.0   # a sample this close (in depth pixels) to a flat face's plane sits on it: that face does
                       # not hide it, and a sliver of curved face does not either (a pin seated in a bracket)
EXACT_MESH_AFTER = 0.5  # seconds of true-face tests on one curved face before it is meshed (meshing costs more)
WALK_MAX_STRIDE = 32   # the walk along a hidden edge leaps at most this many samples at a time


class _Sheet(object):
    """Triangles of a mesh seen in one view, ready to ask what lies over a point. says() answers 'hit' (a triangle
    well in front, the point well inside it), 'miss' (nothing over the point can be in front by `hide`) or None (too
    close to call). The mesh is within `merr` of the true surface, and a point within `err` of the sample can be
    `slope * err` nearer or farther, so a triangle is clear of the sample when even its nearest such point stays
    under the hide depth."""

    def __init__(self, tris, view, pad):
        import numpy as np
        self.np = np
        toward, right, up = view
        t2 = np.stack([tris @ right, tris @ up], axis=-1)
        ts = tris @ toward
        a, b, c = t2[:, 0], t2[:, 1], t2[:, 2]
        det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
        ok = np.abs(det) > 1e-18
        self.empty = not ok.any()
        if self.empty:
            return
        t2, ts, det = t2[ok], ts[ok], det[ok]
        a, b, c = t2[:, 0], t2[:, 1], t2[:, 2]
        self.longest = np.max(np.stack([np.hypot(*(b - c).T), np.hypot(*(c - a).T), np.hypot(*(a - b).T)]), 0)
        # depth = s0 + gx * r + gy * u over the triangle: its slope on paper
        ds1, ds2 = ts[:, 1] - ts[:, 0], ts[:, 2] - ts[:, 0]
        gx = (ds1 * (c[:, 1] - a[:, 1]) - ds2 * (b[:, 1] - a[:, 1])) / det
        gy = (ds2 * (b[:, 0] - a[:, 0]) - ds1 * (c[:, 0] - a[:, 0])) / det
        self.slope = np.hypot(gx, gy)
        self.t2, self.ts, self.det, self.t3 = t2, ts, det, tris[ok]
        self.lo, self.hi = t2.min(1), t2.max(1)
        self.grid = _TriGrid(self.lo, self.hi, pad)

    def says(self, r, u, s, err, merr, hide, p=None, hit_only=False):
        np = self.np
        over = self.grid.at(r, u)
        if len(over):
            lo, hi = self.lo, self.hi
            over = over[(lo[over, 0] <= r + err) & (hi[over, 0] >= r - err) & (lo[over, 1] <= u + err) &
                        (hi[over, 1] >= u - err)]
        if not len(over):
            return None if hit_only else 'miss'
        t2, d = self.t2[over], self.det[over]
        a, b, c = t2[:, 0], t2[:, 1], t2[:, 2]
        w1 = ((r - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (u - a[:, 1])) / d
        w2 = ((b[:, 0] - a[:, 0]) * (u - a[:, 1]) - (r - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
        w0 = 1.0 - w1 - w2
        # Signed distance (a bound) from the sample to the triangle's sides: + inside, - outside.
        side = np.minimum(np.minimum(w0, w1), w2) * np.abs(d) / np.maximum(self.longest[over], 1e-12)
        near = side > -err
        if not near.any():
            return None if hit_only else 'miss'
        ts = self.ts[over]
        ahead = (w0 * ts[:, 0] + w1 * ts[:, 1] + w2 * ts[:, 2] - s)[near]
        slope = self.slope[over][near]
        if ((side[near] >= err) & (ahead - merr > hide) & (slope < GRAZE_SLOPE)).any():
            return 'hit'
        if hit_only:
            return None
        if (ahead + slope * err + merr < hide).all():
            return 'miss'
        if p is not None and _near_triangles(p, self.t3[over[near]]) < err:
            # The sample lies on this face (on its own boundary edge), and no part of the face over it is in front:
            # a face does not hide its own edge unless it folds back over it, which the test above would see.
            return 'miss'
        return None


def _near_triangles(p, tris):
    """Shortest 3D distance from point p to the sides of the triangles (n, 3, 3)."""
    import numpy as np
    a = tris.reshape(-1, 3)
    b = tris[:, [1, 2, 0]].reshape(-1, 3)
    d = b - a
    t = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-30), 0.0, 1.0)
    return float(np.linalg.norm(a + t[:, None] * d - p, axis=1).min())


class _TriGrid(object):
    """Triangles bucketed on a grid by their 2D boxes (widened by pad): at(r, u) gives the few that can hold a
    point, instead of scanning a face's tens of thousands."""

    def __init__(self, lo, hi, pad, max_cells=512):
        import numpy as np
        self.np = np
        n = len(lo)
        self.lo = lo.min(0) - pad
        span = np.maximum(hi.max(0) + pad - self.lo, 1e-12)
        self.g = g = int(max(1, min(max_cells, np.sqrt(n / 2.0))))
        self.cell = span / g
        i0 = np.clip(((lo - pad - self.lo) / self.cell).astype(int), 0, g - 1)
        i1 = np.clip(((hi + pad - self.lo) / self.cell).astype(int), 0, g - 1)
        nx, ny = i1[:, 0] - i0[:, 0] + 1, i1[:, 1] - i0[:, 1] + 1
        k = nx * ny
        tri = np.repeat(np.arange(n), k)
        local = np.arange(int(k.sum())) - np.repeat(np.cumsum(k) - k, k)
        cx = np.repeat(i0[:, 0], k) + local % np.repeat(nx, k)
        cy = np.repeat(i0[:, 1], k) + local // np.repeat(nx, k)
        cell = cx * g + cy
        order = np.argsort(cell, kind='stable')
        self.tri = tri[order]
        self.start = np.searchsorted(cell[order], np.arange(g * g + 1))

    def at(self, r, u):
        np = self.np
        cx = int((r - self.lo[0]) / self.cell[0])
        cy = int((u - self.lo[1]) / self.cell[1])
        if not (0 <= cx < self.g and 0 <= cy < self.g):
            return np.zeros(0, dtype=int)
        c = cx * self.g + cy
        return self.tri[self.start[c]:self.start[c + 1]]


def _to_true_edge(lines, exact, right, up, tol, over):
    """(lines, {side: true position}), side 0 left, 1 right, 2 bottom, 3 top: the view's four outer edges moved onto
    the model's true size, which the overall size is read from. Short by up to `tol`: a round part's outline comes from
    the mesh, a hair inside the true surface (a 302.6 disc printed 302.59), and a rounded rim traced from the depth
    picture is up to a pixel or two inside (a 91.5 box with a rounded bottom edge printed 91.45). Past the model by up
    to `over`: two ends drawn on until they meet (a 16.0 part printed 16.06). A fitted arc stays as drawn; the true
    position still counts."""
    sides = {}
    for k, d in enumerate((right, up)):
        for sign in (-1.0, 1.0):
            reach = [sign * p[k] for line in lines for p in _pts_of(line)]
            if not reach:
                return lines, sides
            drawn = max(reach)
            far = exact.reach(sign * d, drawn, over)
            gap = far - drawn
            if abs(gap) <= 1e-7 or gap > tol:
                continue            # nothing to correct, or not the mesh's error: a part left out of the view
            true = sign * far
            sides[2 * k + (sign > 0)] = true
            beyond = drawn - gap if gap > 0 else far
            moved = []
            for line in lines:
                if line['kind'] == 'poly' and any(sign * p[k] > beyond for p in line['pts']):
                    line = dict(line, pts=[p if sign * p[k] <= beyond else (true, p[1]) if k == 0 else (p[0], true)
                                           for p in line['pts']])
                moved.append(line)
            lines = moved
    return lines, sides


def _exact_for(box, shape, defl):
    if not box:
        box.append(_Exact(shape, defl))
    return box[0]


class _Exact(object):
    """Ray tests against the shape's B-rep faces. One per render; a face's ray tester is made once and reused by
    every view."""

    def __init__(self, shape, defl=None):
        import numpy as np
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        from OCP.TopAbs import TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopoDS import TopoDS
        self.np = np
        self.faces = []
        boxes = []
        explorer = TopExp_Explorer(shape, TopAbs_FACE)
        to_face = _cast(TopoDS, 'Face')
        while explorer.More():
            face = to_face(explorer.Current())
            box = Bnd_Box()
            BRepBndLib.Add_s(face, box, False)
            if not box.IsVoid():
                a, b = box.CornerMin(), box.CornerMax()
                self.faces.append(face)
                boxes.append((a.X(), a.Y(), a.Z(), b.X(), b.Y(), b.Z()))
            explorer.Next()
        b = np.asarray(boxes, float).reshape(-1, 6)
        lo, hi = b[:, :3], b[:, 3:]
        self.corners = np.stack([np.where([(k >> i) & 1 for i in range(3)], hi, lo) for k in range(8)], axis=1)
        self.along = [None] * len(self.faces)
        self.defl = defl or 0.01
        self.fine = max(EXACT_FINE * self.defl, 1e-4)
        self.tris = {}       # face -> its triangles (n, 3, 3), the mesh the depth picture was made at
        self.flat_tris = {}  # face -> this view's 2D triangles and depths; emptied per view
        self.testers = {}
        self.surfaces = {}
        self.touch = EXACT_ON_PLANE  # set per view in recheck (EXACT_TOUCH_PX)
        self.exact_s = {}    # face -> seconds spent on true-face tests (it gets a sharp mesh past EXACT_MESH_AFTER)
        self.checked = 0
        self.hidden = 0
        self.true_boxes = {}

    def reach(self, d, drawn, over=0.0):
        """How far the model truly goes along d, for d along X, Y or Z; else `drawn`. A face's quick box is never too
        small, so the furthest are measured exactly until no other can go further (REACH_MAX faces at most).
        Less than `drawn` only when the model is known to stop up to `over` short of it."""
        np = self.np
        axis = int(np.argmax(np.abs(d)))
        if not len(self.faces) or abs(abs(float(d[axis])) - 1.0) > 1e-9:
            return drawn
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        quick = (self.corners @ d).max(1)
        best = low = drawn - over
        for n, i in enumerate(np.argsort(-quick, kind='stable')):
            i = int(i)
            if quick[i] <= best:
                break
            if n == REACH_MAX:
                best = max(best, drawn)
                break
            if i not in self.true_boxes:
                box = Bnd_Box()
                BRepBndLib.AddOptimal_s(self.faces[i], box, False, False)
                a, b = box.CornerMin(), box.CornerMax()
                self.true_boxes[i] = ((a.X(), a.Y(), a.Z()), (b.X(), b.Y(), b.Z()))
            lo, hi = self.true_boxes[i]
            best = max(best, hi[axis] if d[axis] > 0 else -lo[axis])
        return float(best if best > low else drawn)

    def _kind(self, i):
        """('plane', normal), ('axis', direction) for a cylinder or extrusion, or ('other', None)."""
        if self.along[i] is None:
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_SurfaceOfExtrusion
            kind = ('other', None, None)
            try:
                surface = BRepAdaptor_Surface(self.faces[i])
                t = surface.GetType()
                if t == GeomAbs_Plane:
                    ax = surface.Plane().Axis()
                    d, o = ax.Direction(), ax.Location()
                    kind = ('plane', self.np.array([d.X(), d.Y(), d.Z()]), self.np.array([o.X(), o.Y(), o.Z()]))
                elif t == GeomAbs_Cylinder:
                    d = surface.Cylinder().Axis().Direction()
                    kind = ('axis', self.np.array([d.X(), d.Y(), d.Z()]), None)
                elif t == GeomAbs_SurfaceOfExtrusion:
                    d = surface.Direction()
                    kind = ('axis', self.np.array([d.X(), d.Y(), d.Z()]), None)
            except Exception:
                pass
            self.along[i] = kind
        return self.along[i]

    def _under(self, i, p):
        """True when p lies on face i's plane (within self.touch): a straight ray from p meets that plane only at
        p, or a hair in front of p where a part sits against another part's face."""
        kind, d, o = self._kind(i)
        return kind == 'plane' and abs(float(d @ (p - o))) < self.touch

    def _edge_on(self, i, toward):
        """True for a face seen exactly edge-on (a flat face square to the paper, a hole's wall in a view down its
        axis). It covers no area, and a ray along it has no single crossing point."""
        kind, d, _o = self._kind(i)
        if kind == 'plane':
            return abs(float(d @ toward)) < 1e-6
        if kind == 'axis':
            return abs(float(d @ toward)) > 1.0 - 1e-9
        return False

    def _tester(self, i):
        tester = self.testers.get(i)
        if tester is None:
            from OCP.IntCurvesFace import IntCurvesFace_Intersector
            tester = self.testers[i] = IntCurvesFace_Intersector(self.faces[i], EXACT_TOL)
        return tester

    def _face_tris(self, i):
        """The face's triangles (n, 3, 3) from its own sharp mesh (EXACT_FINE of the view's deflection), made once
        on a copy of the face so the model's own mesh is not touched."""
        tris = self.tris.get(i)
        if tris is None:
            from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
            face = BRepBuilderAPI_Copy(self.faces[i], True, False).Shape()
            tris = _mesh_tris(face, self.fine)
            self.tris[i] = tris
        return tris

    def _mesh_says(self, i, r, u, s, p=None, ahead=None):
        """What curved face i's sharp mesh says about the ray from the sample at (r, u, depth s): 'hit', 'miss', or
        None (within the mesh's error of the call: the true face decides)."""
        sheet = self.flat_tris.get(i)
        if sheet is None:
            tris = self._face_tris(i)
            sheet = self.flat_tris[i] = _Sheet(tris, self.view, 2.0 * self.fine) if len(tris) else False
        if sheet is False or sheet.empty:
            return None
        return sheet.says(r, u, s, 2.0 * self.fine, self.fine, ahead or EXACT_AHEAD * self.fine, p)

    def _hidden(self, p, cand, along, reach, toward, curved=0.0):
        """True when a ray from p toward the viewer crosses one of the faces cand. Flat faces are tested on the
        true face (quick). A curved face is first asked on its own sharp mesh; the true face decides only when the
        sample is within that mesh's error of the call. A curved face hides the sample only when it is more than
        EXACT_AHEAD sharp-mesh deflections (and reach) in front: a line starting on a curved face is not hidden by
        that face."""
        from OCP.gp import gp_Lin, gp_Pnt
        r, u, s = float(p @ self.view[1]), float(p @ self.view[2]), float(p @ self.view[0])
        line = gp_Lin(gp_Pnt(float(p[0]), float(p[1]), float(p[2])), along)
        ahead = max(EXACT_AHEAD * self.fine, reach, curved)  # how far in front a curved face must be to hide p
        unsure = []
        for f in cand:
            f = int(f)
            if self._edge_on(f, toward) or self._under(f, p):
                continue
            if self._kind(f)[0] != 'plane':
                if f not in self.flat_tris and self.exact_s.get(f, 0.0) < EXACT_MESH_AFTER:
                    # Few tests so far: the true face answers. A face that keeps costing time gets its sharp mesh.
                    t = time.perf_counter()
                    hit = self._ray_hits(f, line, ahead)
                    self.exact_s[f] = self.exact_s.get(f, 0.0) + time.perf_counter() - t
                    if hit:
                        return True
                    continue
                said = self._mesh_says(f, r, u, s, p, ahead)
                if said == 'hit':
                    return True
                if said is None:
                    unsure.append(f)
                continue
            if self._ray_hits(f, line, reach):
                return True
        return any(self._ray_hits(f, line, ahead) for f in unsure)

    def _ray_hits(self, f, line, start):
        """True when the ray crosses face f past `start` and not at a graze. A ray that only grazes a face (meets it
        nearly side-on) passes within a hair of that face's own outline, where a sample's tiny offset from the
        true edge decides the answer; the outline is drawn there anyway, so a graze does not hide."""
        tester = self._tester(f)
        tester.Perform(line, start, 1e12)
        if not tester.IsDone() or tester.NbPnt() == 0:
            return False
        d = line.Direction()
        kind, normal, _o = self._kind(f)
        if kind == 'plane':
            return abs(normal[0] * d.X() + normal[1] * d.Y() + normal[2] * d.Z()) >= GRAZE_COS
        from OCP.BRepLProp import BRepLProp_SLProps
        surface = self.surfaces.get(f)
        if surface is None:
            from OCP.BRepAdaptor import BRepAdaptor_Surface
            surface = self.surfaces[f] = BRepAdaptor_Surface(self.faces[f])
        for k in range(1, tester.NbPnt() + 1):
            props = BRepLProp_SLProps(surface, tester.UParameter(k), tester.VParameter(k), 1, 1e-9)
            if not props.IsNormalDefined():
                return True
            n = props.Normal()
            if abs(n.X() * d.X() + n.Y() * d.Y() + n.Z() * d.Z()) >= GRAZE_COS:
                return True
        return False

    def recheck(self, points, keep, counts, image, to_win, toward, right, up, dz, px):
        """keep with the unsure samples that a true face hides set False. From each sample found hidden, the
        re-check walks along its edge both ways while the samples stay hidden: the ends of a hidden stretch sit
        right beside the line that hides them, where the depth picture cannot tell (a sunk rim's crescent tips)."""
        np = self.np
        if not len(points) or not self.faces:
            return keep
        idx = np.nonzero(keep)[0]
        if not len(idx):
            return keep
        height, width = image.shape
        x, y, z = to_win(points[idx])
        xi = np.clip(np.rint(x).astype(int), 0, width - 1)
        yi = np.clip(np.rint(y).astype(int), 0, height - 1)
        best = np.zeros(len(idx))
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                best = np.maximum(best, image[np.clip(yi + dy, 0, height - 1), np.clip(xi + dx, 0, width - 1)])
        excess = z - best
        doubt = excess > dz * DOUBT_PX * px
        # The most doubtful first (furthest behind what is drawn around them), up to EXACT_MAX a view.
        idx = idx[doubt][np.argsort(-excess[doubt], kind='stable')][:EXACT_MAX]
        if not len(idx):
            return keep
        from OCP.gp import gp_Dir
        toward = np.asarray(toward, float)
        right = np.asarray(right, float)
        up = np.asarray(up, float)
        along = gp_Dir(*toward)
        self.view = (toward, right, up)
        self.flat_tris = {}
        cr, cu, cs = self.corners @ right, self.corners @ up, self.corners @ toward
        rlo, rhi, ulo, uhi, shi = cr.min(1), cr.max(1), cu.min(1), cu.max(1), cs.max(1)
        reach = max(0.05 * px, 1e-3)  # a face must start at least this far in front of the sample to hide it
        self.touch = max(EXACT_ON_PLANE, EXACT_TOUCH_PX * px)
        curved = EXACT_CURVED_PX * px

        face_grid = _TriGrid(np.c_[rlo, ulo], np.c_[rhi, uhi], 0.0, EXACT_CELLS)

        def faces_over(r, u, s):
            f = face_grid.at(r, u)
            return f[(rlo[f] <= r) & (rhi[f] >= r) & (ulo[f] <= u) & (uhi[f] >= u) & (shi[f] > s + reach)]

        spans = np.cumsum(np.r_[0, counts]) if len(counts) else np.array([0, len(points)])
        shift = SHIFT_PX * px

        def hidden_at(q, ahead=0.0):
            r, u, s = float(q @ right), float(q @ up), float(q @ toward)
            cand = faces_over(r, u, s)
            return bool(len(cand)) and self._hidden(q, cand, along, reach, toward, ahead)

        # Drawn samples of every edge, on a grid, for the doubled-line test below.
        def touches(q):
            """q sits a hair off a flat face (between EXACT_ON_PLANE and self.touch): a part seated against
            another part's face. The edge's own flat faces pass through it exactly and do not count."""
            for f in faces_over(float(q @ right), float(q @ up), float(q @ toward)):
                kind, d, o = self._kind(int(f))
                if kind == 'plane' and EXACT_ON_PLANE <= abs(float(d @ (q - o))) < self.touch:
                    return True
            return False

        def hid(j):
            """Sample j is hidden, and still hidden SHIFT_PX to either side across its line: a line within a
            hair of the outline of what is in front of it stands for that outline and stays. A curved face only a
            sliver (under EXACT_CURVED_PX) in front still hides the sample (FH-200's screw-head rims, a pixel
            under the head's own round), except on a line where the part sits against another part's flat face:
            that contact line is drawn (FH-200 front: pin ends seated in the bracket)."""
            q = points[j]
            firm = hidden_at(q, curved)
            if not firm and not (hidden_at(q) and not touches(q)):
                return False
            e = int(np.searchsorted(spans, j, side='right') - 1)
            a, b = max(j - 1, spans[e]), min(j + 1, spans[e + 1] - 1)
            d = points[b] - points[a]
            d2 = np.array([float(d @ right), float(d @ up)])
            n = float(np.hypot(*d2))
            if n == 0:
                firm_mark[j] = firm
                return True
            across = (-d2[1] * right + d2[0] * up) / n * shift
            if not (hidden_at(q + across) and hidden_at(q - across)):
                return False
            firm_mark[j] = firm
            return True

        firm_mark = np.zeros(len(points), dtype=bool)  # hidden by a plane, or a curved face EXACT_CURVED_PX ahead
        blocked = np.array([hid(j) for j in idx], dtype=bool)
        kept_before = int(keep.sum())
        keep_in = keep
        keep = keep.copy()
        hidden = idx[blocked]
        keep[hidden] = False
        walked = 0
        if len(hidden) and len(counts):
            edge = np.searchsorted(spans, hidden, side='right') - 1
            hid_mark = np.zeros(len(keep), dtype=bool)
            hid_mark[hidden] = True

            for i, e in zip(hidden, edge):
                for step in (-1, 1):
                    # Gallop out (1, 2, 4, ... samples) while the samples stay hidden, then halve back to where the
                    # stretch ends. A sample the depth test already dropped counts as hidden without a test, so the
                    # walk crosses the breaks in a hidden stretch.
                    last, gap = i, 1
                    end = None
                    if spans[e] <= i + step < spans[e + 1] and hid_mark[i + step]:
                        continue  # that side is walked from its own start
                    while walked < EXACT_MAX:
                        j = last + step * gap
                        if not (spans[e] <= j < spans[e + 1]):
                            end = j
                            break
                        if not keep[j]:
                            last, gap = j, min(2 * gap, WALK_MAX_STRIDE)
                            continue
                        walked += 1
                        if not hid(j):
                            end = j
                            break
                        last, gap = j, min(2 * gap, WALK_MAX_STRIDE)
                    if end is None:
                        continue
                    lo_j, hi_j = last, end  # lo_j hidden, hi_j not (or outside)
                    while abs(hi_j - lo_j) > 1 and spans[e] <= hi_j < spans[e + 1]:
                        mid = (lo_j + hi_j) // 2
                        walked += 1
                        if not keep[mid] or hid(mid):
                            lo_j = mid
                        else:
                            hi_j = mid
                    a_j, b_j = sorted((i, lo_j))
                    keep[a_j:b_j + 1] = False
                    hid_mark[a_j:b_j + 1] = True
        # A stretch hidden only by slivers of curved face (no firm sample) and shorter than EXACT_SLIVER_RUN_PX is a
        # line passing just behind a round's outline (a fillet's tangent edge meeting its plane, FH-201): it stays.
        # A long one is a rim tucked under a round (FH-200's screw heads) and goes.
        gone = keep_in & ~keep
        if gone.any():
            flat = np.c_[points @ right, points @ up]
            for e in np.unique(np.searchsorted(spans, np.nonzero(gone)[0], side='right') - 1):
                a, b = spans[e], spans[e + 1]
                off = ~keep[a:b]
                starts = list(np.nonzero(off & ~np.r_[False, off[:-1]])[0] + a)
                ends = list(np.nonzero(off & ~np.r_[off[1:], False])[0] + a + 1)
                # Stretches split by a few drawn samples are one stretch (a long rim's tips stay with it).
                k = 1
                while k < len(starts):
                    if np.hypot(*(flat[starts[k]] - flat[ends[k - 1] - 1])) < EXACT_SLIVER_GAP_PX * px:
                        ends[k - 1] = ends.pop(k)
                        starts.pop(k)
                    else:
                        k += 1
                for s0, s1 in zip(starts, ends):
                    if not gone[s0:s1].any() or firm_mark[s0:s1].any():
                        continue
                    seg = flat[max(s0 - 1, a):min(s1 + 1, b)]
                    if np.hypot(*np.diff(seg, axis=0).T).sum() < EXACT_SLIVER_RUN_PX * px:
                        keep[s0:s1] = keep_in[s0:s1]
        self.checked += len(idx) + walked
        self.hidden += int(kept_before - keep.sum())
        return keep


def _runs(points2d, keep, counts):
    """Visible runs. Hidden gaps of up to 8 samples are closed so a line does not break into dashes."""
    import numpy as np
    if not len(counts):
        return []
    edge = np.repeat(np.arange(len(counts)), counts)
    keep = keep.copy()
    change = np.r_[True, (keep[1:] != keep[:-1]) | (edge[1:] != edge[:-1])]
    starts = np.nonzero(change)[0]
    ends = np.r_[starts[1:], len(keep)]
    length = ends - starts
    value = keep[starts]
    which = edge[starts]
    prev_ok = np.r_[False, value[:-1] & (which[:-1] == which[1:])]
    next_ok = np.r_[value[1:] & (which[1:] == which[:-1]), False]
    fill = ~value & (length <= 8) & prev_ok & next_ok
    for a, b in zip(starts[fill], ends[fill]):
        keep[a:b] = True
    change = np.r_[True, (keep[1:] != keep[:-1]) | (edge[1:] != edge[:-1])]
    starts = np.nonzero(change)[0]
    ends = np.r_[starts[1:], len(keep)]
    out = []
    for a, b in zip(starts, ends):
        if keep[a] and b - a >= 2:
            out.append(points2d[a:b])
    return out


def _edge_lines(flat, keep, counts, tangent, analytic, right, up, px, span, name, fit, wire):
    """Lines of the B-rep edge samples kept in `keep` (curves first, then the sampled runs). keep is changed."""
    import numpy as np
    lines = list(_analytic_lines(flat, keep, counts, tangent, analytic, right, up, px, span))
    for flag, style in ((False, 'vis'), (True, 'thin')):
        mask = tangent == flag
        if not mask.any():
            continue
        index = np.nonzero(np.repeat(mask, counts))[0]
        runs = _runs(flat[index], keep[index], counts[mask])
        if wire:
            # Nothing is hidden, so there are no breaks to close: each edge stays its own line,
            # thinned before it becomes Python points (a wireframe holds every sample of every edge).
            bridged = [list(map(tuple, np.asarray(run, float).tolist()))
                       for run in _simplify_many(runs, SIMPLIFY_PX * px)]
        else:
            # Close breaks of about two pixels. Edges not in `keep` stay out.
            bridged = bridge_gaps([list(map(tuple, np.asarray(run, float).tolist())) for run in runs], 2.0 * px)
        for poly in bridged:
            if len(poly) < 2:
                continue
            ellipses = fit and name == 'trimetric' and style == 'vis'
            if fit and len(poly) >= ARC_QUICK_MIN:
                item = _fit_chain_fast(np.asarray(poly, float), style, ellipses, fit, span, px=px)
            else:
                item = fit_chain(poly, style, ellipses=ellipses, curves=fit, max_r=span)
            item = _true_fit(item, poly, style, EDGE_FIT_PX * px, px)
            if item and (item.pop('_ok', False) or _length(item) >= 1.5 * px):
                lines.append(item)
    return lines


def _as_hidden(lines):
    """Hidden edges drawn dashed ('hid'); a hidden tangent edge keeps tangent=True."""
    return [dict(ln, style='hid', tangent=True) if ln.get('style') == 'thin' else dict(ln, style='hid')
            for ln in lines]


class _Cover(object):
    """Depth-picture pixels a visible line passes through, one pixel wide each side. A hidden edge under a
    visible line is not drawn: seen in real life, the visible edge is in front of it."""

    def __init__(self, image, to_win):
        import numpy as np
        self.np = np
        self.to_win = to_win
        self.grid = np.zeros(image.shape, dtype=bool)

    def _pixels(self, pts):
        np = self.np
        height, width = self.grid.shape
        x, y, _z = self.to_win(pts)
        xi = np.rint(x).astype(int)
        yi = np.rint(y).astype(int)
        inside = (xi >= 0) & (yi >= 0) & (xi < width) & (yi < height)
        return xi, yi, inside

    def pixels(self, win):
        """(xi, yi) pixel of each sample from its to_win (x, y, z): worked out once, used by add and hidden."""
        np = self.np
        return np.rint(win[0]).astype(int), np.rint(win[1]).astype(int)

    def _inside(self, xi, yi):
        height, width = self.grid.shape
        return (xi >= 0) & (yi >= 0) & (xi < width) & (yi < height)

    def add(self, pts, px=None):
        """Mark the samples' pixels. px: their (xi, yi) from pixels() instead of projecting pts again."""
        if not len(pts if px is None else px[0]):
            return
        np = self.np
        height, width = self.grid.shape
        if px is None:
            xi, yi, inside = self._pixels(pts)
        else:
            xi, yi = px
            inside = self._inside(xi, yi)
        xs = [np.clip(xi[inside] + dx, 0, width - 1) for dx in (-1, 0, 1)]
        for dy in (-1, 0, 1):
            row = np.clip(yi[inside] + dy, 0, height - 1)
            for col in xs:
                self.grid[row, col] = True

    def hidden(self, pts, seen, px=None):
        """Samples that are hidden: on the picture, not seen, and not under a visible line."""
        if not len(pts if px is None else px[0]):
            return self.np.zeros(0, dtype=bool)
        if px is None:
            xi, yi, inside = self._pixels(pts)
        else:
            xi, yi = px
            inside = self._inside(xi, yi)
        out = inside & ~seen
        out[out] = ~self.grid[yi[out], xi[out]]
        return out


OUTLINE_OFF_PX = 3.0      # how far beside a tangent edge the picture is asked whether the part ends there
OUTLINE_SHARE = 0.8       # a tangent edge with this much of its visible length on the outline is drawn as outline


def _tangent_on_outline(points, keep, counts, tangent, image, to_win):
    """tangent with the edges that lie on the part's own outline set False: seen edge-on, the flat side of a rounded box
    ends in a tangent edge, and SOLIDWORKS draws the outline heavy there (ADR-181)."""
    import numpy as np
    empty = 1.0         # the depth picture where no part is drawn
    if not tangent.any():
        return tangent
    if not tangent.all():       # only the tangent edges can change, so only their points are looked at
        counts = np.asarray(counts)
        own = np.repeat(tangent, counts)
        out = tangent.copy()
        out[tangent] = _tangent_on_outline(points[own], keep[own], counts[tangent], tangent[tangent], image, to_win)
        return out
    height, width = image.shape
    x, y, _z = to_win(points)
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    edge = np.repeat(np.arange(len(counts)), counts)
    dx, dy = np.gradient(x) if len(x) > 1 else np.zeros(1), np.gradient(y) if len(y) > 1 else np.zeros(1)
    for ends, step in ((starts, 1), (starts + counts - 1, -1)):     # no direction from one edge into the next
        ok = counts > 1
        i = ends[ok]
        dx[i], dy[i] = step * (x[i + step] - x[i]), step * (y[i + step] - y[i])
    size = np.hypot(dx, dy)
    good = keep & (size > 1e-9)
    size = np.where(size > 1e-9, size, 1.0)
    nx, ny = -dy / size * OUTLINE_OFF_PX, dx / size * OUTLINE_OFF_PX

    def bare(side):
        xi, yi = np.rint(x + side * nx).astype(int), np.rint(y + side * ny).astype(int)
        inside = (xi >= 0) & (yi >= 0) & (xi < width) & (yi < height)
        out = ~inside
        out[inside] = image[yi[inside], xi[inside]] == empty
        return out
    on = good & (bare(1.0) != bare(-1.0))
    total = np.bincount(edge, weights=good, minlength=len(counts))
    share = np.bincount(edge, weights=on, minlength=len(counts)) / np.maximum(total, 1.0)
    return tangent & ~((total > 2) & (share >= OUTLINE_SHARE))


RIM_NEAR = 0.28         # radians: how far from the place where a round body turns away its own side can swallow the rim
RIM_LOOK = 0.55         # radians: the stretch that shows on which side of that place the rim is in view


def _mend_rims(keep, points, counts, analytic, image, to_win, toward, dz, px, defl):
    """Turn back on the rim samples a round body's own side swallowed (ADR-265). Where the body turns away from the
    viewer its side is nearly in line with the view, so one pixel aside the picture is far nearer, and the rim broke just
    where it meets the outline. Only samples hidden by less than that count; another part in front lies further ahead.
    A hole's far rim stays hidden: its plate really is in front. keep is changed."""
    import numpy as np
    if not analytic:
        return
    spans = np.cumsum(np.r_[0, counts])
    height, width = image.shape
    toward = np.asarray(toward, float)

    def ahead(at, most):
        """True where what the picture shows at these points is at most this much nearer."""
        x, y, z = to_win(at)
        xi, yi = np.rint(x).astype(int), np.rint(y).astype(int)
        ok = (xi >= 0) & (yi >= 0) & (xi < width) & (yi < height)
        ok[ok] = z[ok] - image[yi[ok], xi[ok]] <= most
        return ok

    for i, info in enumerate(analytic):
        if not info:
            continue
        a, b = int(spans[i]), int(spans[i + 1])
        seen = keep[a:b]
        if b - a < 8 or seen.all() or not seen.any():
            continue
        across, along = float(np.dot(info['x'], toward)), float(np.dot(info['y'], toward))
        if np.hypot(across, along) < 0.1:
            continue        # seen from its end: the rim does not turn away
        turn = np.arctan2(-across, along)           # the radius there is square to the view
        u = np.linspace(info['u0'], info['u1'], b - a)
        slack = dz * (2.0 * np.sqrt(2.0 * info['r'] * (2.0 * px + defl)) + 3.0 * px)
        for limb in (turn, turn + np.pi):
            off = (u - limb + np.pi) % (2.0 * np.pi) - np.pi
            for side in (off, -off):
                look = (side >= 0) & (side <= RIM_LOOK)
                back = (side < 0) & (side >= -RIM_LOOK)
                if look.sum() < 4 or seen[look].mean() < 0.5 or (back.any() and seen[back].mean() > 0.25):
                    continue
                gap = np.nonzero((side >= 0) & (side <= RIM_NEAR) & ~seen)[0]
                if not len(gap):
                    continue
                # Just past the outline a round body shows what is behind it; a hole shows its own plate, nearer.
                out = np.cos(limb) * np.asarray(info['x'], float) + np.sin(limb) * np.asarray(info['y'], float)
                past = points[a + gap] + (info['r'] * (1.0 - np.cos(side[gap])) + 3.0 * px)[:, None] * out
                keep[a + gap[ahead(points[a + gap], slack) & ahead(past, dz * 3.0 * px)]] = True


def _on_true_curves(points, counts, analytic):
    """points with every circular edge's samples moved out onto its true circle, for the true-face test. The samples
    lie on the mesh's straight steps, a hair inside a round body, whose own true face then hides them near its outline:
    the edge around a boss's foot broke there (ADR-194)."""
    import numpy as np
    known = [i for i, info in enumerate(analytic or ()) if info]
    if not known:
        return points
    counts = np.asarray(counts)
    starts = np.cumsum(np.r_[0, counts])
    size = counts[known]
    at = np.repeat(starts[known], size) + np.arange(int(size.sum())) - np.repeat(np.cumsum(size) - size, size)
    o, x, y = (np.repeat(np.array([analytic[i][k] for i in known], float), size, axis=0) for k in 'oxy')
    r = np.repeat(np.array([analytic[i]['r'] for i in known], float), size)
    off = points[at] - o
    a, b = (off * x).sum(1), (off * y).sum(1)
    n = np.hypot(a, b)
    ok = n > 0.5 * r
    out = np.array(points, float)
    out[at[ok]] = (o + (r / np.where(ok, n, 1.0))[:, None] * (a[:, None] * x + b[:, None] * y))[ok]
    return out


def _view_lines(verts, faces, corners, points, counts, tangent, analytic, toward, right, up, image, to_win, dz, px, defl, name, fit, masks=None, span=None, wire=False, hidden=False, thread_sides=None, thread_teeth=None, whole_rims=(), exact=None):
    """A view's lines. wire=True is the wireframe style: every edge and silhouette, nothing hidden.
    hidden=True (hidden lines visible) adds the hidden edges and silhouettes as dashed 'hid' lines.
    thread_sides=(threads, indexes): edges left from those threads' modeling (seen from the side) are dropped;
    thread_teeth=(threads, indexes): those threads' tooth silhouettes are dropped in every view. The thread symbol
    replaces them (ADR-114).
    exact: an _Exact for the shape; the samples the depth picture is unsure of are re-checked on the true faces."""
    import numpy as np
    lines = []
    cover = _Cover(image, to_win) if hidden and not wire else None
    seen_edges = None
    if thread_sides and thread_sides[1] and len(counts):
        # Edges left over from the thread's modeling (the core's seam under the teeth) go with the teeth.
        spans = np.cumsum(np.r_[0, counts])
        whole = _edges_in_zone(points, counts, *thread_sides)
        if whole.any():
            # A round edge square to a thread's axis is a real end (the screw's tip, the shank under the head):
            # it stays. Only the modeling's leftovers along the thread go.
            for e in np.nonzero(whole)[0]:
                if _end_circle(points[spans[e]:spans[e + 1]], *thread_sides):
                    whole[e] = False
        if whole.any():
            keep_edge = ~whole
            kept = np.nonzero(keep_edge)[0]
            points = _take_edges(points, counts, keep_edge) if len(kept) else np.zeros((0, 3))
            counts = counts[keep_edge]
            tangent = tangent[keep_edge]
            analytic = [analytic[i] for i in kept]
    if thread_teeth and len(counts):
        # Seen from the end, what the last turn of a cut thread leaves at a hole's mouth goes with the teeth. At a slant
        # it stays as part of the mouth's outline, unless the thread's symbol draws the whole rim there (whole_rims).
        spans = np.cumsum(np.r_[0, counts])
        scrap = np.zeros(len(counts), bool)
        for i, th in enumerate(thread_teeth[0]):
            if not th[6] or (i not in whole_rims
                             and abs(float(np.asarray(th[1], float) @ np.asarray(toward, float))) < THREAD_END_COS):
                continue
            # The helix ends within a turn of the mouth.
            z0, z1 = (z + (0.0 if stops else way * (th[7] or 0.0)) for z, stops, way in zip(th[4:6], th[8], (-1.0, 1.0)))
            whole = _edges_in_zone(points, counts, [th[:4] + (z0, z1)], [0])
            for e in np.nonzero(whole)[0]:
                scrap[e] |= _mouth_scrap(points[spans[e]:spans[e + 1]], thread_teeth[0], i)
        if scrap.any():
            keep_edge = ~scrap
            points = _take_edges(points, counts, keep_edge) if keep_edge.any() else np.zeros((0, 3))
            counts = counts[keep_edge]
            tangent = tangent[keep_edge]
            analytic = [a for a, k in zip(analytic, keep_edge) if k]
    edge_px = None
    if len(counts):
        tol = dz * (2.5 * px + defl)
        # Hidden lines visible: each sample is projected once, for the depth test and for the cover.
        win = to_win(points) if cover is not None else None
        keep = np.ones(len(points), dtype=bool) if wire else _visible(points, image, to_win, tol, win=win)
        if exact is not None and not wire:
            keep = exact.recheck(_on_true_curves(points, counts, analytic), keep, counts, image, to_win, toward,
                                 right, up, dz, px)
        if not wire:
            _mend_rims(keep, points, counts, analytic, image, to_win, toward, dz, px, defl)
        flat = np.column_stack((points @ right, points @ up))
        if not wire:
            tangent = _tangent_on_outline(points, keep, counts, np.asarray(tangent, bool), image, to_win)
        if cover is not None:
            seen_edges = keep.copy()
            edge_px = cover.pixels(win)
            cover.add(None, px=(edge_px[0][keep], edge_px[1][keep]))
        lines.extend(_edge_lines(flat, keep, counts, tangent, analytic, right, up, px, span,
                                 name, fit, wire))
    sil_hidden = []
    sil = _silhouettes(verts, faces, corners, toward)
    if len(sil):
        projected = np.stack([sil @ right, sil @ up], axis=-1)
        keep_len = np.linalg.norm(projected[:, 1] - projected[:, 0], axis=1) > 0.5 * px
        sil = sil[keep_len]
        projected = projected[keep_len]
        if thread_teeth and thread_teeth[1] and len(sil):
            off = ~_thread_zone(sil, *thread_teeth)
            sil = sil[off]
            projected = projected[off]
        if masks and len(sil):
            outer = _outer_silhouettes(projected, masks, sil @ toward)
            sil = sil[outer]
            projected = projected[outer]
    if len(sil):
        chains = _densify_chains([np.array(chain) for chain in _chain(projected, sil, 0.6 * px) if len(chain) >= 2],
                                 max(px, 1e-6))
        # One depth test for every silhouette sample at once (the AOI trimetric made 8,000 calls of it).
        sil_px = None
        if chains and not wire:
            cuts = np.cumsum([len(dense) for dense in chains])[:-1]
            every = np.concatenate(chains)
            win = to_win(every) if cover is not None else None
            seen_cat = _outline_visible(every, image, to_win, dz * (2.5 * px + defl), defl / px, cuts, win=win)
            seen_all = np.split(seen_cat, cuts)
            if cover is not None:
                sx, sy = cover.pixels(win)
                cover.add(None, px=(sx[seen_cat], sy[seen_cat]))  # every chain's visible samples (order-free)
                sil_px = list(zip(np.split(sx, cuts), np.split(sy, cuts)))
        else:
            seen_all = [np.ones(len(dense), dtype=bool) for dense in chains]
        for c, (dense, vis) in enumerate(zip(chains, seen_all)):
            flat = np.column_stack((dense @ right, dense @ up))
            lines.extend(_silhouette_lines(flat, vis, name, fit, span, px))
            if cover is not None:
                if sil_px is None:
                    cover.add(dense[vis])
                sil_hidden.append((dense, flat, vis, sil_px[c] if sil_px is not None else None))
    if cover is not None:
        # Hidden edges and silhouettes, after every visible line is in the cover. A large assembly has many
        # (130 000 on the AOI test assembly), so they are thinned polylines, as in a wireframe: model circles
        # and arcs stay true curves, nothing else is fitted (ADR-051 keeps the view inside 2 minutes).
        if seen_edges is not None:
            hid = cover.hidden(points, seen_edges, px=edge_px)
            lines.extend(_as_hidden(_edge_lines(np.c_[points @ right, points @ up], hid, counts, tangent, analytic,
                                                right, up, px, span, name, False, True)))
        for dense, flat, vis, dense_px in sil_hidden:
            lines.extend(_as_hidden(_silhouette_lines(flat, cover.hidden(dense, vis, px=dense_px), name, False, span,
                                                      px)))
    return lines


ARC_QUICK_MIN = 200  # an open chain this long is first judged in one numpy pass

# A fitted circle, arc or ellipse replaces the sampled chain only when it stays this close (depth pixels, about
# 0.02 mm on paper each) to every sample and every chord middle. The fitters' own limits grow with the curve's size
# (11% of the radius), so a wavy groove came out a circle and a trimetric rim's ellipse came out an arc that left the
# outline and ran past its ends. Edges are sampled from the true curve; silhouettes come from the mesh, so they get
# a little more room. Past the limit the chain stays the polyline it really is.
EDGE_FIT_PX = 1.0
SIL_FIT_PX = 2.0


def _curve_dev(item, pts):
    """Largest distance from the (n, 2) points to the fitted curve, and from the chain's ends to the curve's ends."""
    import numpy as np
    kind = item.get('kind')
    cx, cy = item['c']
    if kind in ('circle', 'arc'):
        r = item['r']
        dev = float(np.abs(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) - r).max())
        if kind == 'arc':
            ends = np.array([[cx + r * np.cos(item['a0']), cy + r * np.sin(item['a0'])],
                             [cx + r * np.cos(item['a1']), cy + r * np.sin(item['a1'])]])
            dev = max(dev, float(np.hypot(*(ends[0] - pts[0]))), float(np.hypot(*(ends[1] - pts[-1]))))
        return dev
    if kind == 'ellipse':
        rx, ry, rot = item['rx'], item['ry'], item.get('rot') or 0.0
        t = np.linspace(0.0, 2.0 * np.pi, 1440, endpoint=False)
        c, s = np.cos(rot), np.sin(rot)
        lx, ly = rx * np.cos(t), ry * np.sin(t)
        ring = np.c_[cx + c * lx - s * ly, cy + s * lx + c * ly]
        worst = 0.0
        for a in range(0, len(pts), 512):
            chunk = pts[a:a + 512]
            d = np.hypot(chunk[:, None, 0] - ring[None, :, 0], chunk[:, None, 1] - ring[None, :, 1]).min(axis=1)
            worst = max(worst, float(d.max()))
        return worst
    return 0.0


def _true_fit(item, chain, style, max_dev, px):
    """item when its curve stays within max_dev of the chain (samples and chord middles), else the chain as a
    thinned polyline. A curve never moves a line (no bent arcs, no tails past the real ends)."""
    import numpy as np
    if not item or item.get('kind') not in ('circle', 'arc', 'ellipse'):
        return item
    pts = np.asarray(chain, float)
    if len(pts) < 2:
        return item
    test = np.vstack([pts, (pts[:-1] + pts[1:]) / 2.0])
    if item['kind'] == 'arc':
        test = np.vstack([pts[:1], test[1:-1] if len(test) > 2 else test, pts[-1:]])
        # the end test needs the chain's own ends in order
        dev = max(_curve_dev(item, pts), _curve_dev(dict(item, kind='circle'), test))
    else:
        dev = _curve_dev(item, test)
    if dev <= max_dev and (item['kind'] != 'arc' or _tidy.arc_goes_the_chain_way(item, pts, max_dev)):
        return item
    norm = 'thin' if style in ('tan', 'thin') else 'ctr' if style == 'ctr' else 'vis'
    closed = len(pts) > 2 and float(np.hypot(*(pts[0] - pts[-1]))) <= 0.05
    out = _poly(pts, norm, closed, px)
    return out


def _kasa(xy):
    """(cx, cy, r) of the Kasa circle fit of an (n, 2) array, or None (the same fit as curves._circle)."""
    import numpy as np
    from sheet2d.engines.curves import _solve3
    mx, my = xy[:, 0].mean(), xy[:, 1].mean()
    x, y = xy[:, 0] - mx, xy[:, 1] - my
    xx, yy = x * x, y * y
    zz = xx + yy
    sxy = (x * y).sum()
    sol = _solve3(((xx.sum(), sxy, x.sum()), (sxy, yy.sum(), y.sum()), (x.sum(), y.sum(), float(len(xy)))),
                  (-(x * zz).sum(), -(y * zz).sum(), -zz.sum()))
    if not sol:
        return None
    cx, cy = -sol[0] / 2.0, -sol[1] / 2.0
    r2 = cx * cx + cy * cy - sol[2]
    if r2 <= 1e-8:
        return None
    return float(cx + mx), float(cy + my), float(np.sqrt(r2))


def _fit_chain_fast(run, style, ellipses, fit, span, tol=0.05, px=None):
    """fit_chain for a chain given as an (n, 2) array. A long chain that is neither a circle nor an arc is judged
    in a few vectorized passes instead of fit_circle's and fit_arc's plain-Python loops over every point (RTR V2
    front view: about 420 chains of 500 to 11,000 points cost 20 s there, 2 of them were arcs; ADR-118). The same
    circle, size, residual and sagitta tests as sheet2d.engines.curves; a chain not turned away here goes through
    fit_chain unchanged, so every result is the same. A polyline settled here is also thinned here (the same
    Douglas-Peucker _thin_polylines runs later, on the array, not on a million tuples) and dropped when shorter
    than 1.5 px, as its caller would. An arc or circle bigger than the view is no real edge
    (_fits_view), and these long dense chains are mostly that: near-straight rails fitted as huge arcs."""
    import numpy as np
    n = len(run)
    closed = n > 2 and abs(run[0, 0] - run[-1, 0]) <= tol and abs(run[0, 1] - run[-1, 1]) <= tol

    def full(**skip):
        return fit_chain(list(map(tuple, run.tolist())), style, ellipses=ellipses, curves=fit, max_r=span, **skip)

    if not fit or n < ARC_QUICK_MIN:
        return full()
    norm = 'thin' if style in ('tan', 'thin') else 'ctr' if style == 'ctr' else 'vis'
    if closed:
        ring = run[:-1]
        got = _kasa(ring)
        not_circle = got is None or not (1e-3 <= got[2] <= 1e6) or bool(span and got[2] > span)  # _fits_view
        if not not_circle:
            cx, cy, r = got
            limit = max(tol, 0.11 * r)
            nxt = np.roll(ring, -1, axis=0)
            mid = (ring + nxt) / 2.0
            not_circle = bool(np.abs(np.hypot(ring[:, 0] - cx, ring[:, 1] - cy) - r).max() > limit
                              or np.abs(np.hypot(mid[:, 0] - cx, mid[:, 1] - cy) - r).max() > limit)
        if not not_circle:
            return full()
        if ellipses:
            return full(not_circle=True, not_arc=True)
        return _poly(run, norm, True, px)
    got = _kasa(run)
    hopeless = got is None
    if not hopeless:
        cx, cy, r = got
        diag = float(np.hypot(run[:, 0] - run[0, 0], run[:, 1] - run[0, 1]).max())
        hopeless = r < 1e-3 or r > max(50.0, 8.0 * max(diag, 1e-6)) or bool(span and r > span) or \
            float(np.abs(np.hypot(run[:, 0] - cx, run[:, 1] - cy) - r).max()) > max(tol, 0.02 * max(diag, 1e-6))
    if not hopeless:
        # fit_arc's later tests, vectorized: sagitta, one way round, sweep.
        head = run[:-1]
        limit = max(tol, 0.11 * r)
        mid = (head + run[1:]) / 2.0
        hopeless = bool(np.abs(np.hypot(mid[:, 0] - cx, mid[:, 1] - cy) - r).max() > limit
                        or np.abs(np.hypot(head[:, 0] - cx, head[:, 1] - cy) - r).max() > limit)
    if not hopeless:
        ang = np.arctan2(run[:, 1] - cy, run[:, 0] - cx)
        step = (np.diff(ang) + np.pi) % (2.0 * np.pi) - np.pi
        turn, total = float(step.sum()), float(np.abs(step).sum())
        hopeless = not (total <= 1e-9 or abs(turn) >= 0.9 * total)
    if not hopeless:
        twopi = 2.0 * np.pi
        a0, a1, am = ang[0], ang[-1], ang[n // 2]
        sweep = (a1 - a0) % twopi if (am - a0) % twopi <= (a1 - a0) % twopi + 1e-9 else (a0 - a1) % twopi
        hopeless = bool(sweep < 1e-3 or sweep > twopi - 0.05)
    if hopeless:
        return _poly(run, norm, False, px)
    return full(not_circle=True)


def _poly(run, style, closed, px):
    """A polyline dict from an (n, 2) array. With px: thinned like _thin_polylines will and None when under 1.5 px
    long (the caller drops those)."""
    import numpy as np
    if px:
        if np.hypot(*np.diff(run, axis=0).T).sum() < 1.5 * px:
            return None
        run = run[_simplify_keep(run, SIMPLIFY_PX * px)]
    return {'kind': 'poly', 'pts': list(map(tuple, run.tolist())), 'style': style, 'closed': closed, '_ok': True}


def _silhouette_lines(flat, keep, name, fit, span, px):
    import numpy as np
    out = []
    for run in _runs(flat, keep, np.array([len(flat)])):
        item = _fit_chain_fast(run, 'vis', (fit and name == 'trimetric'), fit, span, px=px)
        item = _true_fit(item, run, 'vis', SIL_FIT_PX * px, px)
        if item and (item.pop('_ok', False) or _length(item) >= 1.5 * px):
            out.append(item)
    return out


def _curve_too_wide(item, span):
    """True when a circle, arc, or ellipse is bigger than the view."""
    if not item or not span:
        return False
    if item.get('kind') in ('circle', 'arc'):
        return item['r'] > span
    if item.get('kind') == 'ellipse':
        return max(item['rx'], item['ry']) > span
    return False


def _analytic_lines(flat, keep, counts, tangent, analytic, right, up, px, span=None):
    """Circles and ellipses from the real edge. Those edges are then not fitted from samples."""
    import numpy as np
    if not analytic:
        return []
    spans = np.cumsum(np.r_[0, counts])
    out = []
    for i, info in enumerate(analytic):
        if not info:
            continue
        a, b = int(spans[i]), int(spans[i + 1])
        visible = keep[a:b]
        if visible.size < 2 or float(visible.mean()) < 0.45:
            continue
        # Depth noise can hide a sample or two of a line that is in view: close those small gaps first.
        closed = abs(info['u1'] - info['u0']) >= 2.0 * np.pi - 0.25
        visible = _close_small_gaps(visible, RIM_GAP_SAMPLES, closed)
        runs = _param_runs(visible)
        if not runs:
            continue
        # A full rim stays a whole circle or ellipse only when no part of it is behind something.
        full = closed and bool(visible.all())
        spans_u = [(info['u0'], info['u1'])] if full else [
            _param_span(info['u0'], info['u1'], b - a, run) for run in runs]
        style = 'thin' if tangent[i] else 'vis'
        for u0, u1 in spans_u:
            item = analytic_curve(info['o'], info['x'], info['y'], info['r'], u0, u1, right, up, style, partial=not full)
            if _curve_too_wide(item, span):
                item = None
            if item and _length(item) >= 1.5 * px:
                out.append(item)
        keep[a:b] = False
    return out


RIM_GAP_SAMPLES = 3


def _close_small_gaps(visible, n, closed=False):
    """visible with hidden runs of n samples or fewer turned back on (depth noise, not a real cover).
    On a closed edge a run that wraps round the end counts as one run; on an open edge the ends stay as
    they are."""
    import numpy as np
    out = np.array(visible, dtype=bool)
    if out.all() or not out.any():
        return out
    size = len(out)
    if not closed:
        i = 0
        while i < size:
            if out[i]:
                i += 1
                continue
            k = i
            while k < size and not out[k]:
                k += 1
            if 0 < i and k < size and k - i <= n:
                out[i:k] = True
            i = k
        return out
    start = int(np.argmax(out))  # walk from a visible sample so a wrapping hidden run is seen whole
    i = 0
    while i < size:
        j = (start + i) % size
        if not out[j]:
            k = i
            while k < size and not out[(start + k) % size]:
                k += 1
            if k - i <= n:
                for m in range(i, k):
                    out[(start + m) % size] = True
            i = k
        else:
            i += 1
    return out


def _param_runs(visible):
    """Inclusive index pairs of contiguous visible samples."""
    import numpy as np
    runs = []
    start = None
    for i, flag in enumerate(visible):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if i - start >= 2:
                runs.append((start, i - 1))
            start = None
    if start is not None and len(visible) - start >= 2:
        runs.append((start, len(visible) - 1))
    return runs


def _param_span(u0, u1, count, run):
    if count <= 1:
        return u0, u1
    a = u0 + (u1 - u0) * run[0] / (count - 1)
    b = u0 + (u1 - u0) * run[1] / (count - 1)
    return a, b


def _length(line):
    import math
    if line['kind'] == 'circle':
        return 2 * math.pi * line['r']
    if line['kind'] == 'ellipse':
        return 2 * math.pi * max(line['rx'], line['ry'])
    if line['kind'] == 'arc':
        return abs(line['a1'] - line['a0']) * line['r']
    pts = line['pts']
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def _silhouettes(verts, faces, corners, toward):
    import numpy as np
    g = corners @ toward
    g = np.where(np.abs(g) < 1e-5, 1e-12, g)
    sign = g > 0
    cross = (sign.any(1) & ~sign.all(1)) & (np.abs(g).max(1) > 5e-4)
    if not cross.any():
        return np.zeros((0, 2, 3))
    ft, gt = faces[cross], g[cross]
    pieces = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        ga, gb = gt[:, a], gt[:, b]
        ok = (ga > 0) != (gb > 0)
        va, vb = ft[:, a], ft[:, b]
        swap = va > vb
        lo = np.where(swap, vb, va)
        hi = np.where(swap, va, vb)
        glo = np.where(swap, gb, ga)
        ghi = np.where(swap, ga, gb)
        t = glo / np.where(ok, glo - ghi, 1.0)
        point = verts[lo].astype(float) + t[:, None] * (verts[hi].astype(float) - verts[lo].astype(float))
        pieces.append((ok, point))
    (o0, p0), (o1, p1), (o2, p2) = pieces
    a = np.where(o0[:, None], p0, p1)
    b = np.where(o0[:, None] & o1[:, None], p1, p2)
    seg = np.stack([a, b], axis=1)
    seg = seg[np.linalg.norm(a - b, axis=1) > 1e-9]
    return seg


CHAIN_DEEP = 4.0  # ends that meet on paper are one point only when this near in the model (times the paper tolerance)


def _chain(projected, segs, tol):
    """Join 3-D silhouette segments whose 2-D ends are within tol. Returns 3-D polylines. Every end keeps its own place
    in the model: of two handles, one behind the other, a piece of the near one was pulled back to the far one and
    then counted as hidden (ADR-198)."""
    if not len(segs):
        return []
    import numpy as np
    flat = np.concatenate([np.asarray(projected, float), np.asarray(segs, float)], axis=2).tolist()
    polylines = bridge_gaps([[tuple(a), tuple(b)] for a, b in flat], tol, deep=CHAIN_DEEP * tol)
    return [[np.array(point[2:]) for point in poly] for poly in polylines]


# Section views (ADR-117): the model cut by the section plane, seen square to it, with the cut faces hatched.
DETAIL_TAG = 'detail-4'  # bump when a detail view's lines change for the same window (ADR-165)
SECTION_TAG = 'sec4'


def section_basis(toward, up_hint):
    """(toward, right, up) of a view that looks along -toward, with up as close to up_hint as it can be."""
    import numpy as np
    t = np.asarray(toward, float)
    t = t / np.linalg.norm(t)
    hint = np.asarray(up_hint, float)
    hint = hint - (hint @ t) * t
    if np.linalg.norm(hint) < 1e-6:
        hint = np.array([0.0, 0.0, 1.0]) if abs(t[2]) < 0.85 else np.array([0.0, 1.0, 0.0])
        hint = hint - (hint @ t) * t
    up = hint / np.linalg.norm(hint)
    right = np.cross(up, t)
    return tuple(t), tuple(right / np.linalg.norm(right)), tuple(up)


def _section_key(sha, origin, toward, up, real_threads, pct, profile=None, window=None):
    import hashlib
    text = '%s|%s|%s|%s|%s|%s|%s' % (sha, SECTION_TAG, ['%.4f' % v for v in origin], ['%.6f' % v for v in toward],
                                     ['%.6f' % v for v in up], bool(real_threads), pct)
    if profile is not None and len(profile) > 2:
        text += '|' + ';'.join(','.join('%.4f' % c for c in p) for p in profile)
    key = hashlib.sha256(text.encode()).hexdigest()
    return _window_key(key, window) if window else key


WINDOW_PAD_PX = 64.0    # what lies this far outside a detail's window (depth pixels) cannot change a line in it: the
# clean-up joins ends up to 30 px apart and looks at pieces up to 15 px long


def _line_boxes(lines):
    """The box (u0, v0, u1, v1) of every line, one row each."""
    import numpy as np
    boxes = np.empty((len(lines), 4))
    for i, line in enumerate(lines):
        if line.get('kind') in ('circle', 'arc', 'ellipse'):
            r = max(line['rx'], line['ry']) if line['kind'] == 'ellipse' else line['r']
            (u, v) = line['c']
            boxes[i] = u - r, v - r, u + r, v + r
        else:
            pts = np.asarray(line.get('pts') or [(np.inf, np.inf)], float).reshape(-1, 2)
            boxes[i, :2], boxes[i, 2:] = pts.min(axis=0), pts.max(axis=0)
    return boxes


def _clean_start(lines, boxes, px):
    """The lowest u and v of the samples _clean_lines takes of all these lines, found from the outermost few: its
    squares then fall where they would with every line there, so not one line end comes out different."""
    import numpy as np
    start = np.full(2, np.inf)
    mine = [i for i, line in enumerate(lines) if line.get('style') in CLEAN_STYLES]
    for k in (0, 1):
        for i in sorted(mine, key=lambda i: boxes[i, k]):
            if boxes[i, k] >= start[k]:
                break
            pts = _line_samples(lines[i], 0.5 * px)
            if len(pts):
                start[k] = min(start[k], float(pts[:, k].min()))
    return start if np.isfinite(start).all() else None


def _near_window(lines, boxes, window, pad):
    """The lines of a detail view that come near its window, and those one of them may end on or run along. The rest
    are cut off by its boundary anyway; tidying a long part's every edge at the detail's fine step took most of
    the time (ADR-175)."""
    import numpy as np
    if not lines:
        return lines
    mid, half = np.asarray(window['center'], float), np.asarray(window['ext'], float) / 2.0
    grow = np.array([-pad, -pad, pad, pad])
    near = boxes[_rects_meet(boxes, (np.r_[mid - half, mid + half] + grow)[None])]
    keep = _rects_meet(boxes, near + grow)
    return [line for line, k in zip(lines, keep) if k]


def _window_key(key, window):
    """A build key for a detail view's window (ADR-165): the solids kept and the sizes depend on it."""
    import hashlib
    text = '%s|detail|%s|%s|%.6f' % (key, ['%.4f' % float(v) for v in window['center']],
                                       ['%.4f' % float(v) for v in window['ext']], float(window['scale']))
    return hashlib.sha256(text.encode()).hexdigest()


def _in_window(solids, right, up, window, names=None):
    """The solids whose box falls on a detail view's window (ADR-165), or None when none does. With names, returns
    (solids, names). In a straight-on (orthographic) view nothing outside the window on paper can hide anything inside
    it, so the rest are not drawn again."""
    import numpy as np
    cu, cv = (float(v) for v in window['center'])
    hu, hv = (float(v) / 2.0 for v in window['ext'])
    right = np.asarray(right, float)
    up = np.asarray(up, float)
    kept, kept_names = [], []
    for i, solid in enumerate(solids):
        corners = _corners(*_bbox(solid))
        a, b = corners @ right, corners @ up
        if a.max() < cu - hu or a.min() > cu + hu or b.max() < cv - hv or b.min() > cv + hv:
            continue
        kept.append(solid)
        if names is not None:
            kept_names.append(names[i] if i < len(names) else '')
    if not kept:
        return None
    return (kept, kept_names) if names is not None else kept


def render_detail(step, basis, window, small_pct=None, style='visible', quality=None, workers=None, mode='exact'):
    """A detail view of a standard or named view (ADR-165): (view, timing). The view `basis` (toward, right, up)
    is drawn again inside `window` {'center': (u, v), 'ext': (width, height), 'scale': detail scale} at the
    detail's own scale, with the same display, tangent and small-part rules as every view. The small-part cutoff is
    the whole model's, so a screw draws the same as in its parent. The caller clips the lines to the boundary."""
    import time
    import numpy as np
    t0 = time.perf_counter()
    sha = _hash(step)
    shape, _read_s, _from_step, all_names = load_shape(step, sha)
    shape = _solids(shape)
    lo, hi = _bbox(shape)
    pct = small_part_pct(small_pct)
    cutoff = pct / 100.0 * float(np.max(hi - lo))
    toward, right, up = (np.asarray(v, float) for v in basis)
    solids = _solid_list(shape) or [shape]
    inside = _in_window(solids, right, up, window, list(all_names))
    if inside is None:
        view = {'name': 'detail', 'style': style, 'quality': quality or 'high', 'shade': None, 'lines': [],
                'threads': [], 'small_pct': pct, 'px_per_model_mm': None, 'faceted': [],
                'extent': (float(window['center'][0]) - window['ext'][0] / 2.0,
                           float(window['center'][0]) + window['ext'][0] / 2.0,
                           float(window['center'][1]) - window['ext'][1] / 2.0,
                           float(window['center'][1]) + window['ext'][1] / 2.0)}
        return view, {'detail_s': round(time.perf_counter() - t0, 3), 'solids': 0}
    placed, names = inside
    given = {'shape': _compound(placed), 'key': _window_key(sha + '|' + DETAIL_TAG, window), 'window': window,
             'bases': {'detail': (tuple(toward), tuple(right), tuple(up))}, 'threads': None, 'cutoff': cutoff,
             'repeat': True, 'names': names}
    views, timing = _render(step, ('detail',), workers=workers, mode=mode, styles={'detail': style},
                            qualities={'detail': quality} if quality else None, small_pct=pct, given=given)
    view = views['detail']
    timing['detail_s'] = round(time.perf_counter() - t0, 3)
    timing['solids'] = len(placed)
    return view, timing


def _hatch_to_outline(loops, threads, origin, toward, right, up):
    """Cut-face loops with each cut thread's teeth taken to its outline: a hole's hatch runs to the minor
    diameter, a screw's to the major (ISO 6410). The teeth's own lines are dropped like any side view's
    (ADR-114), so the hatch and the thread symbol meet on one line."""
    import numpy as np
    o = np.asarray(origin, float)
    t = np.asarray(toward, float)
    r = np.asarray(right, float)
    u = np.asarray(up, float)
    out = [np.asarray(loop, float) for loop in loops]
    for th_origin, axis, r0, r1, z0, z1, internal in (th[:7] for th in threads):
        a = np.asarray(axis, float)
        c = np.asarray(th_origin, float)
        if abs(a @ t) > 0.05 or abs((c - o) @ t) > 0.5 * r0:
            continue  # the cut does not run along this thread's axis
        p = np.array([c @ r, c @ u])
        d = np.array([a @ r, a @ u])
        d /= np.linalg.norm(d)
        n = np.array([-d[1], d[0]])
        pad = 0.04 * r1
        keep = r0 if internal else r1
        for loop in out:
            rel = loop - p
            z = rel @ d
            side = rel @ n
            hit = (z >= z0 - pad) & (z <= z1 + pad) & (np.abs(side) >= r0 - pad) & (np.abs(side) <= r1 + pad)
            loop[hit] = p + np.outer(z[hit], d) + np.outer(np.sign(side[hit]) * keep, n)
    cleaned = []
    for loop in out:
        if len(loop) < 3:
            continue
        step = np.r_[True, np.linalg.norm(np.diff(loop, axis=0), axis=1) > 1e-6]
        loop = loop[step]
        cleaned.append([(float(x), float(y)) for x, y in loop])
    return cleaned


def _cut_faces(shape, origin, toward, right, up, defl):
    """Loops (2D, view right/up) of the faces that lie in the section plane."""
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_WIRE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    cast_face = getattr(TopoDS, 'Face_s', None) or TopoDS.Face
    cast_wire = getattr(TopoDS, 'Wire_s', None) or TopoDS.Wire
    o = np.asarray(origin, float)
    t = np.asarray(toward, float)
    r = np.asarray(right, float)
    u = np.asarray(up, float)
    loops = []
    faces = TopExp_Explorer(shape, TopAbs_FACE)
    while faces.More():
        face = cast_face(faces.Current())
        faces.Next()
        surf = BRepAdaptor_Surface(face)
        if surf.GetType() != GeomAbs_Plane:
            continue
        pln = surf.Plane()
        n = pln.Axis().Direction()
        p = pln.Location()
        if abs(abs(n.X() * t[0] + n.Y() * t[1] + n.Z() * t[2]) - 1.0) > 1e-6:
            continue
        if abs((np.array([p.X(), p.Y(), p.Z()]) - o) @ t) > max(10 * defl, 1e-4):
            continue
        wires = TopExp_Explorer(face, TopAbs_WIRE)
        while wires.More():
            wire = cast_wire(wires.Current())
            wires.Next()
            pts = []
            walk = BRepTools_WireExplorer(wire, face)
            while walk.More():
                edge = walk.Current()
                curve = BRepAdaptor_Curve(edge)
                f, l = curve.FirstParameter(), curve.LastParameter()
                run = _deflect_points(curve, defl, f, l)
                if run is None:
                    run = [curve.Value(f), curve.Value(l)]
                    run = [np.array([q.X(), q.Y(), q.Z()]) for q in run]
                else:
                    run = list(run)
                if walk.Orientation() == TopAbs_REVERSED:
                    run.reverse()
                pts.extend(run if not pts else run[1:])
                walk.Next()
            if len(pts) >= 3:
                arr = np.array(pts)
                loops.append([(float(x), float(y)) for x, y in zip(arr @ r, arr @ u)])
    return loops


def render_section(step, origin, toward, up_hint, real_threads=False, small_pct=None, style='visible',
                   quality=None, workers=None, mode='exact', profile=None, sweep=None, window=None):
    """A section view (ADR-117): (view, timing). The model is cut by the plane through `origin` square to
    `toward`; the half toward the viewer is taken away. Parts under the small-part cutoff are not cut (like
    fasteners on a drawing) and draw whole. Each cut face is a hatch region: view['hatch'] = [{'part': i, 'loops':
    [...]}]. Modeled threads draw as the thread symbol, their teeth filled to the outline first, unless
    real_threads shows the real cut teeth. The cut is always of the real solid; the symbol only changes how
    it is drawn.

    A stepped (offset) section (ADR-140) passes `profile`, the cut line's corners in model space (3 or more), and
    `sweep`, the parent view's line of sight: the cutter is the cut line swept along `sweep`, so each cutting
    leg cuts on its own plane (all square to `toward`) and the jogs join them. Every leg's cut face is hatched;
    the lines where the planes step are not drawn (ASME Y14.3, ISO 128-44)."""
    import time
    import numpy as np
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    t0 = time.perf_counter()
    t, r, u = section_basis(toward, up_hint)
    sha = _hash(step)
    shape, _read_s, _from_step, _names = load_shape(step, sha)
    shape = _solids(shape)
    lo, hi = _bbox(shape)
    pct = small_part_pct(small_pct)
    cutoff = pct / 100.0 * float(np.max(hi - lo))
    size = float(np.linalg.norm(hi - lo)) + 1.0
    o = np.asarray(origin, float)
    tv, rv, uv = (np.asarray(v, float) for v in (t, r, u))
    corner = o - size * rv - size * uv
    legs = _stepped_legs(profile, tv) if profile is not None and len(profile) > 2 else None
    if legs:
        cutter = _stepped_cutter(profile, sweep, tv, size)
    else:
        cutter = BRepPrimAPI_MakeBox(gp_Ax2(gp_Pnt(*corner), gp_Dir(*tv), gp_Dir(*rv)), 2 * size, 2 * size,
                                     size).Shape()
    planes = [o + ((leg - o) @ tv) * tv for leg in legs] if legs else [o]
    defl = PAPER_DEFL / max(_rough_scale(lo, hi, ('section',), {'section': (t, r, u)}), 1e-6)
    kept = []
    threads = []
    hatch = []
    for index, solid in enumerate(_solid_list(shape) or [shape]):
        slo, shi = _bbox(solid)
        depth = _corners(slo, shi) @ tv
        near = max(p @ tv for p in planes)   # one plane, or a stepped cut's leg nearest the viewer
        far = min(p @ tv for p in planes)
        if depth.min() >= near:
            continue  # wholly on the side taken away
        small = _is_small(solid, cutoff)
        own = _find_threads(solid)
        if small or depth.max() <= far:
            kept.append(solid)
            if not real_threads:
                threads.extend(own)
            continue
        cut = BRepAlgoAPI_Cut(solid, cutter)
        if not cut.IsDone():
            kept.append(solid)
            continue
        piece = cut.Shape()
        if legs and _empty(piece):
            continue  # the stepped cut took it all
        kept.append(piece)
        if not real_threads:
            threads.extend(_threads_left(own, cutter, tv))
        loops = [loop for plane in planes for loop in _cut_faces(piece, plane, t, r, u, defl)]
        if loops and own and not real_threads:
            loops = _hatch_to_outline(loops, own, o, t, r, u)
        if loops:
            hatch.append({'part': index, 'loops': loops})
    if not kept:
        raise ValueError('the section plane leaves nothing to draw')
    if window:
        kept = _in_window(kept, r, u, window) or kept
    given = {'shape': _compound(kept), 'key': _section_key(sha, o, t, u, real_threads, pct, profile, window),
             'bases': {'section': (t, r, u)}, 'threads': threads, 'cutoff': cutoff, 'window': window}
    views, timing = _render(step, ('section',), workers=workers, mode=mode, styles={'section': style}, qualities={'section': quality} if quality else None,
                            small_pct=pct, given=given)
    view = views['section']
    if legs:
        view['lines'] = _drop_step_lines(view['lines'], profile, tv, rv, uv, legs)
    view['hatch'] = hatch
    view['section'] = {'origin': tuple(float(v) for v in o), 'toward': t, 'up': u, 'real_threads': bool(real_threads)}
    if hatch:
        us = [p[0] for h in hatch for loop in h['loops'] for p in loop]
        vs = [p[1] for h in hatch for loop in h['loops'] for p in loop]
        e = view['extent']
        view['extent'] = (min(e[0], min(us)), max(e[1], max(us)), min(e[2], min(vs)), max(e[3], max(vs)))
    timing['section_s'] = round(time.perf_counter() - t0, 3)
    return view, timing


def _threads_left(threads, cutter, toward):
    """The threads the cut leaves something of. One wholly in the half that is taken away has nothing in front of it, so
    its symbol was drawn over the hatching (ADR-245)."""
    import numpy as np
    from OCP.BRepClass3d import BRepClass3d_SolidClassifier
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_IN
    if not threads:
        return []
    side = BRepClass3d_SolidClassifier(cutter)
    left = []
    for thread in threads:
        o, a = np.asarray(thread[0], float), np.asarray(thread[1], float)
        back = (toward @ a) * a - toward        # from the axis to the thread's side farthest from the viewer
        size = float(np.linalg.norm(back))
        back = back / size * float(thread[3]) if size > 1e-6 else np.zeros(3)
        for z in np.linspace(float(thread[4]), float(thread[5]), 9):
            side.Perform(gp_Pnt(*(float(c) for c in o + z * a + back)), 1e-6)
            if side.State() != TopAbs_IN:
                left.append(thread)
                break
    return left


def _stepped_legs(profile, toward):
    """A stepped cut's cutting legs: one point on each leg that runs square to `toward` (the jogs, which run
    along it, are left out). None when fewer than one leg is found."""
    import numpy as np
    pts = [np.asarray(p, float) for p in profile]
    t = np.asarray(toward, float)
    legs = []
    for a, b in zip(pts, pts[1:]):
        d = b - a
        n = float(np.linalg.norm(d))
        if n < 1e-9:
            continue
        if abs(d @ t) / n < 0.02:   # square to the line of sight: a cutting leg
            legs.append(a)
    return legs or None


def _stepped_cutter(profile, sweep, toward, size):
    """The solid taken away by a stepped cut: the region on the viewer's side of the cut line, swept along the
    parent's line of sight. The line's ends run out past the model so the cut goes right through it."""
    import numpy as np
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec
    pts = [np.asarray(p, float) for p in profile]
    s = np.asarray(sweep, float)
    s = s / np.linalg.norm(s)
    t = np.asarray(toward, float)
    far = 4.0 * size
    first = pts[0] - (pts[1] - pts[0]) / max(np.linalg.norm(pts[1] - pts[0]), 1e-9) * far
    last = pts[-1] + (pts[-1] - pts[-2]) / max(np.linalg.norm(pts[-1] - pts[-2]), 1e-9) * far
    ring = [first] + pts + [last, last + t * far, first + t * far]
    ring = [p - s * far for p in ring]
    poly = BRepBuilderAPI_MakePolygon()
    for p in ring:
        poly.Add(gp_Pnt(*(float(c) for c in p)))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire(), True).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(*(float(c) * 2.0 * far for c in s))).Shape()


def _empty(shape):
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer
    return not TopExp_Explorer(shape, TopAbs_SOLID).More()


def _drop_step_lines(lines, profile, toward, right, up, legs, tol=1e-3):
    """Leave out the lines where a stepped cut's planes step (each jog seen edge-on): no line marks a change of
    plane in the section view (ASME Y14.3, ISO 128-44). A jog shows as a line square to the legs, so its points
    share one coordinate along the legs."""
    import numpy as np
    pts = [np.asarray(p, float) for p in profile]
    t = np.asarray(toward, float)
    r = np.asarray(right, float)
    u = np.asarray(up, float)
    jogs, leg = [], None
    for a, b in zip(pts, pts[1:]):
        d = b - a
        n = float(np.linalg.norm(d))
        if n < 1e-9:
            continue
        if abs(d @ t) / n >= 0.02:
            jogs.append(a)
        elif leg is None:
            leg = d / n
    if not jogs or leg is None or not legs:
        return lines
    axis = np.array([leg @ r, leg @ u])
    if np.linalg.norm(axis) < 1e-9:
        return lines
    axis = axis / np.linalg.norm(axis)
    marks = [float(np.array([j @ r, j @ u]) @ axis) for j in jogs]

    def on_jog(line):
        if line.get('kind') != 'poly' or len(line.get('pts') or []) < 2:
            return False
        along = [float(p[0]) * axis[0] + float(p[1]) * axis[1] for p in line['pts']]
        return any(all(abs(v - m) <= tol * max(1.0, abs(m)) for v in along) for m in marks)
    return [line for line in lines if not on_jog(line)]


EXPLODE_TAG = 'exp4'


def _explode_key(sha, moves, shown, pct):
    import hashlib
    text = '%s|%s|%s|%s|%s' % (sha, EXPLODE_TAG, sorted((int(i), ['%.4f' % c for c in d]) for i, d in moves.items()),
                               sorted(shown) if shown is not None else None, pct)
    return hashlib.sha256(text.encode()).hexdigest()


def render_exploded(step, view_name, moves, shown=None, small_pct=None, style='visible', quality=None,
                    workers=None, mode='exact', window=None):
    """An exploded view (ADR-123): (view, timing). The engine's own solids (load_shape, the solid list every view
    is drawn from) moved by `moves` {solid index: (dx, dy, dz) mm, model axes} and drawn from `view_name`'s
    direction (a standard view or a direction name, sheet2d.project.basis_of). `shown` (solid indexes) keeps only
    those solids, for a subassembly's own exploded view; None shows them all. The small-part cutoff is the whole
    model's, so a screw draws the same as in the other views. Each solid is moved by its location only: no
    geometry is copied or changed."""
    import time
    import numpy as np
    from OCP.TopLoc import TopLoc_Location
    from OCP.gp import gp_Trsf, gp_Vec
    from sheet2d.project import basis_of
    t0 = time.perf_counter()
    basis = basis_of(view_name)
    sha = _hash(step)
    shape, _read_s, _from_step, all_names = load_shape(step, sha)
    shape = _solids(shape)
    lo, hi = _bbox(shape)
    pct = small_part_pct(small_pct)
    cutoff = pct / 100.0 * float(np.max(hi - lo))
    names = []
    keep = None if shown is None else {int(i) for i in shown}
    placed = []
    for index, solid in enumerate(_solid_list(shape) or [shape]):
        if keep is not None and index not in keep:
            continue
        d = moves.get(index) or moves.get(str(index))
        if d and any(abs(float(c)) > 1e-9 for c in d):
            trsf = gp_Trsf()
            trsf.SetTranslation(gp_Vec(float(d[0]), float(d[1]), float(d[2])))
            solid = solid.Moved(TopLoc_Location(trsf))
        placed.append(solid)
        names.append(all_names[index] if index < len(all_names) else '')
    if not placed:
        raise ValueError('the exploded view shows no parts')
    clean = {int(i): tuple(float(c) for c in d) for i, d in moves.items()}
    key = _explode_key(sha, clean, keep, pct)
    if window:
        _t, right, up = (np.asarray(v, float) for v in basis)
        inside = _in_window(placed, right, up, window, names)
        if inside:
            placed, names = inside
        key = _window_key(key, window)
    given = {'shape': _compound(placed), 'key': key, 'window': window,
             'bases': {'exploded': basis}, 'threads': None, 'cutoff': cutoff, 'repeat': True, 'names': names}
    views, timing = _render(step, ('exploded',), workers=workers, mode=mode,
                            styles={'exploded': style},
                            qualities={'exploded': quality} if quality else None, small_pct=pct, given=given)
    view = views['exploded']
    view['basis'] = tuple(tuple(float(c) for c in v) for v in basis)
    timing['exploded_s'] = round(time.perf_counter() - t0, 3)
    return view, timing
