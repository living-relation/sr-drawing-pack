"""Which parts show in a view, and a point on each one (ADR-085: balloons only on visible parts).

A flat-colour picture of the view is drawn with one colour per solid, from the same camera the shaded picture uses
(xq._Depth.shade). Each solid's colour count is how much of it shows; its leader tip is a pixel well inside its own
colour, so the tip lands on the part. Points come back in the view's model (u, v) millimetres, the frame the view's
lines use.
"""
import numpy as np

PICTURE_PX = 1400
MIN_PX = 12
INSET_PX = 3


def visible_parts(step, name, res=PICTURE_PX, min_px=MIN_PX):
    """[{'index', 'name', 'px', 'u', 'v'}] for every solid with at least min_px pixels showing in view `name`,
    largest first. None when the mesh cannot be tied to its solids."""
    from sheet2d.project import _basis
    from .xq import _corners, _hash, _mesh, _solid_list, _solids, load_shape
    shape, _s, _f, names = load_shape(step, _hash(step))
    shape = _solids(shape)
    solids = _solid_list(shape)
    if not solids:
        return []
    verts, owner = _owned_mesh(shape, solids, _mesh)
    if verts is None:
        return None
    toward, right, up = (np.array(v, float) for v in _basis(name))
    lo, hi = verts.reshape(-1, 3).min(0), verts.reshape(-1, 3).max(0)
    corners = _corners(lo, hi)
    ext_r = float(np.ptp(corners @ right))
    ext_u = float(np.ptp(corners @ up))
    ids, extent = _id_picture(verts, owner, toward, right, up, ext_r, ext_u, res)
    names = list(names or []) + [''] * max(0, len(solids) - len(names or []))
    return _tips(ids, extent, names, min_px)


def _owned_mesh(shape, solids, mesh):
    """(triangle corners (n, 3, 3), solid index per triangle) from one STL of the shape. The STL writer walks the
    faces in the same order as a face explorer, so per-face triangle counts give each triangle's solid."""
    import os
    import tempfile
    from OCP.BRep import BRep_Tool
    from OCP.StlAPI import StlAPI_Writer
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    from .xq import _bbox, _cast
    lo, hi = _bbox(shape)
    mesh(shape, max(float(np.linalg.norm(np.array(hi) - np.array(lo))) / 400.0, 1e-3))
    counts = []
    for solid in solids:
        n = 0
        explorer = TopExp_Explorer(solid, TopAbs_FACE)
        while explorer.More():
            tri = BRep_Tool.Triangulation_s(_cast(TopoDS, 'Face')(explorer.Current()), TopLoc_Location())
            if tri is not None:
                n += tri.NbTriangles()
            explorer.Next()
        counts.append(n)
    path = os.path.join(tempfile.gettempdir(), 'xq_owner_%d.stl' % os.getpid())
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    writer.Write(shape, path)
    dt = np.dtype([('n', '<f4', 3), ('v', '<f4', (3, 3)), ('a', '<u2')])
    try:
        with open(path, 'rb') as handle:
            handle.seek(80)
            total = int(np.frombuffer(handle.read(4), '<u4')[0])
            rec = np.frombuffer(handle.read(total * 50), dt)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if total != sum(counts):
        return None, None
    owner = np.repeat(np.arange(len(solids), dtype=np.int64), counts)
    return np.ascontiguousarray(rec['v']).astype(np.float64), owner


def part_picture(tris, owner, count, moves, shown, toward, right, up, res):
    """The flat-colour part picture of a drawing view (ADR-131): `tris` / `owner` from `_owned_mesh`, each solid in
    `moves` ({index: (x, y, z) mm}) shifted first, only the solids in `shown` (None: all). Returns `_id_picture`'s
    (ids, extent), or None when no part is left to draw."""
    if shown is not None:
        keep = np.isin(owner, sorted(shown))
        tris, owner = tris[keep], owner[keep]
    if moves:
        shift = np.zeros((count, 3))
        for i, d in moves.items():
            if 0 <= int(i) < count:
                shift[int(i)] = d
        tris = tris + shift[owner][:, None, :]
    if not len(tris):
        return None
    toward, right, up = (np.array(v, float) for v in (toward, right, up))
    pts = tris.reshape(-1, 3)
    return _id_picture(tris, owner, toward, right, up, float(np.ptp(pts @ right)), float(np.ptp(pts @ up)), res)


def _id_picture(tris, owner, toward, right, up, ext_r, ext_u, res):
    """(solid index per pixel, top row first, -1 for background; extent (u0, u1, v0, v1) of the picture)."""
    import vtk
    from vtk.util import numpy_support as ns
    from .xq import _buffer_size
    from .window import _draw_depth, _offscreen_window
    pts = tris.reshape(-1, 3)
    center = (pts.min(0) + pts.max(0)) / 2.0
    radius = float(np.linalg.norm(pts.max(0) - pts.min(0)) / 2.0 + 1e-6)
    points = vtk.vtkPoints()
    points.SetData(ns.numpy_to_vtk(pts.astype(np.float32), deep=True))
    cells = vtk.vtkCellArray()
    offsets = np.arange(0, len(pts) + 1, 3, dtype=np.int64)
    cells.SetData(ns.numpy_to_vtkIdTypeArray(offsets, deep=True),
                  ns.numpy_to_vtkIdTypeArray(np.arange(len(pts), dtype=np.int64), deep=True))
    code = owner + 1
    rgb = np.stack([code & 255, (code >> 8) & 255, (code >> 16) & 255], axis=1).astype(np.uint8)
    colours = ns.numpy_to_vtk(rgb, deep=True)
    colours.SetName('owner')
    data = vtk.vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(cells)
    data.GetCellData().SetScalars(colours)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(data)
    mapper.SetScalarModeToUseCellData()
    mapper.SetColorModeToDirectScalars()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().LightingOff()
    actor.GetProperty().SetInterpolationToFlat()
    ren = vtk.vtkRenderer()
    ren.AddActor(actor)
    ren.SetBackground(0.0, 0.0, 0.0)
    win = _offscreen_window()
    try:
        win.SetMultiSamples(0)
    except Exception:
        pass
    win.AddRenderer(ren)
    width, height = _buffer_size(ext_r, ext_u, res)
    scale = max(ext_u, ext_r * height / max(width, 1)) / 2 * 1.04
    win.SetSize(int(width), int(height))
    cam = ren.GetActiveCamera()
    cam.ParallelProjectionOn()
    cam.SetFocalPoint(*center)
    cam.SetPosition(*(center + toward * 4 * radius))
    cam.SetViewUp(*up)
    cam.SetParallelScale(scale)
    cam.SetClippingRange(2 * radius, 6 * radius)
    _draw_depth(win)
    buf = vtk.vtkUnsignedCharArray()
    win.GetRGBACharPixelData(0, 0, int(width) - 1, int(height) - 1, 0, buf)
    px = np.array(ns.vtk_to_numpy(buf), copy=True).reshape(int(height), int(width), 4)[::-1, :, :3].astype(np.int64)
    ids = px[:, :, 0] + (px[:, :, 1] << 8) + (px[:, :, 2] << 16) - 1
    win.Finalize()
    cu, cv = float(center @ right), float(center @ up)
    half_u = scale
    half_r = scale * width / float(height)
    return ids, (cu - half_r, cu + half_r, cv - half_u, cv + half_u)


def _tips(ids, extent, names, min_px):
    h, w = ids.shape
    k = INSET_PX
    inner = ids.copy()
    same = np.ones_like(ids, dtype=bool)
    for dy, dx in ((k, 0), (-k, 0), (0, k), (0, -k)):
        shifted = np.full_like(ids, -2)
        ys = slice(max(dy, 0), h + min(dy, 0))
        yd = slice(max(-dy, 0), h + min(-dy, 0))
        xs = slice(max(dx, 0), w + min(dx, 0))
        xd = slice(max(-dx, 0), w + min(-dx, 0))
        shifted[yd, xd] = ids[ys, xs]
        same &= shifted == ids
    inner[~same] = -1
    flat = ids.ravel()
    seen = flat >= 0
    if not seen.any():
        return []
    count = np.bincount(flat[seen])
    rows, cols = np.divmod(np.arange(flat.size), w)
    u0, u1, v0, v1 = extent
    out = []
    for index in np.nonzero(count >= min_px)[0]:
        pick = np.nonzero(inner.ravel() == index)[0]
        if not len(pick):
            pick = np.nonzero(flat == index)[0]
        cy, cx = rows[pick].mean(), cols[pick].mean()
        best = pick[np.argmin((rows[pick] - cy) ** 2 + (cols[pick] - cx) ** 2)]
        r, c = rows[best], cols[best]
        out.append({
            'index': int(index),
            'name': names[index] if index < len(names) else '',
            'px': int(count[index]),
            'u': u0 + (c + 0.5) / w * (u1 - u0),
            'v': v1 - (r + 0.5) / h * (v1 - v0),
        })
    edges = _edge_points(ids, extent)
    for part in out:
        part['edge'] = edges.get(part['index'], [])
    out.sort(key=lambda part: -part['px'])
    return out


EDGE_POINTS = 240  # most edge points kept per part


def _edge_points(ids, extent, keep=EDGE_POINTS):
    """{solid index: [(u, v), ...]}: pixels on the rim of each part's colour, in model (u, v) mm. A rim pixel next to
    the background lies on the part's own outline, a drawn line no other part shares (handbuilt-cad DRAWING-RULES
    24, `asm.visible_candidates`); those come first. A part with none (it sits wholly in front of other parts) keeps
    its rim against its neighbours. At most `keep` points per part, spread evenly round the rim."""
    h, w = ids.shape
    rim = np.zeros_like(ids, dtype=bool)
    bare = np.zeros_like(ids, dtype=bool)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        shifted = np.full_like(ids, -1)
        ys = slice(max(dy, 0), h + min(dy, 0))
        yd = slice(max(-dy, 0), h + min(-dy, 0))
        xs = slice(max(dx, 0), w + min(dx, 0))
        xd = slice(max(-dx, 0), w + min(-dx, 0))
        shifted[yd, xd] = ids[ys, xs]
        rim |= shifted != ids
        bare |= shifted < 0
    rim &= ids >= 0
    u0, u1, v0, v1 = extent
    out = {}
    for flag in (rim & bare, rim):
        rows, cols = np.nonzero(flag)
        if not len(rows):
            continue
        owner = ids[rows, cols]
        order = np.argsort(owner, kind='stable')
        owner, rows, cols = owner[order], rows[order], cols[order]
        starts = np.flatnonzero(np.r_[True, owner[1:] != owner[:-1]])
        ends = np.r_[starts[1:], len(owner)]
        for a, b in zip(starts, ends):
            index = int(owner[a])
            if index in out:
                continue
            pick = np.linspace(a, b - 1, min(keep, b - a)).astype(int)
            out[index] = [(float(u0 + (cols[i] + 0.5) / w * (u1 - u0)), float(v1 - (rows[i] + 0.5) / h * (v1 - v0)))
                          for i in pick]
    return out
