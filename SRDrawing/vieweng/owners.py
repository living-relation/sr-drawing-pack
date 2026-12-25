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


def on_a_part(ids, extent, u, v, r):
    """True when a circle of radius r around (u, v), all in the view's model mm, covers any of a part in the picture."""
    h, w = ids.shape
    u0, u1, v0, v1 = extent
    px, py = w / (u1 - u0), h / (v1 - v0)
    cols = np.arange(max(int((u - r - u0) * px), 0), min(int((u + r - u0) * px) + 1, w))
    rows = np.arange(max(int((v1 - v - r) * py), 0), min(int((v1 - v + r) * py) + 1, h))
    if not len(cols) or not len(rows):
        return False
    away = ((cols + 0.5) / px + u0 - u) ** 2 + ((v1 - (rows + 0.5) / py - v) ** 2)[:, None]
    return bool(((ids[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1] >= 0) & (away < r * r)).any())


def part_picture(tris, owner, count, moves, shown, toward, right, up, res, cut=None, window=None):
    """The flat-colour part picture of a drawing view (ADR-131): `tris` / `owner` from `_owned_mesh`, each solid in
    `moves` ({index: (x, y, z) mm}) shifted first, only the solids in `shown` (None: all). `cut` ({'planes', 'along', 'whole'}, sheet2d.partpick) takes away what a
    section view cuts off; `window` (u0, u1, v0, v1) draws only that much of the view, at full size. Returns `_id_picture`'s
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
    if not cut:
        return _id_picture(tris, owner, toward, right, up, float(np.ptp(pts @ right)), float(np.ptp(pts @ up)), res,
                           window)
    window = window or tuple(float(c) for c in (*_ends(pts @ right), *_ends(pts @ up)))
    whole = np.isin(owner, cut['whole'])
    nearest = max(float(np.dot(p, toward)) for p, _a, _b in cut['planes'])
    behind = np.full(count, np.inf)
    np.minimum.at(behind, owner, (tris @ toward).min(1))
    keep = behind[owner] < nearest          # a part wholly on the side taken away is not in the section
    tris, owner, whole = tris[keep], owner[keep], whole[keep]
    if not len(tris):
        return None
    out = None
    for point, low, high in cut['planes']:
        ids, extent = _id_picture(tris, owner, toward, right, up, 0.0, 0.0, res, window, point, whole)
        if out is None:
            out = ids
        else:                               # each leg of a stepped cut shows its own stretch of the view
            h, w = ids.shape
            u = extent[0] + (np.arange(w) + 0.5) / w * (extent[1] - extent[0])
            v = extent[3] - (np.arange(h) + 0.5) / h * (extent[3] - extent[2])
            along = np.asarray(cut['along'], float)
            at = u[None, :] * float(along @ right) + v[:, None] * float(along @ up)
            out = np.where(at >= low, ids, out)
    return out, extent


def _ends(values):
    return values.min(), values.max()


def _colour_actor(tris, owner):
    """The triangles drawn flat, each in the colour that stands for its solid's index."""
    import vtk
    from vtk.util import numpy_support as ns
    pts = tris.reshape(-1, 3)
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
    return actor


def _id_picture(tris, owner, toward, right, up, ext_r, ext_u, res, window=None, plane=None, whole=None):
    """(solid index per pixel, top row first, -1 for background; extent (u0, u1, v0, v1) of the picture).
    window (u0, u1, v0, v1): only that much of the view. plane: a point on a cutting plane square to `toward`; what is
    nearer than it is taken away, except the triangles in `whole`. A cut part's face shows as that part: the ray enters
    the part at the plane, so the first wall it meets is the part's own."""
    import vtk
    from vtk.util import numpy_support as ns
    from .xq import _buffer_size
    from .window import _draw_depth, _offscreen_window
    pts = tris.reshape(-1, 3)
    center = (pts.min(0) + pts.max(0)) / 2.0
    radius = float(np.linalg.norm(pts.max(0) - pts.min(0)) / 2.0 + 1e-6)
    if window:
        ext_r, ext_u = window[1] - window[0], window[3] - window[2]
    # the middle of what shows, which is not the middle of the box round parts pulled apart along a slanted line
    u0, u1, v0, v1 = window or (*_ends(pts @ right), *_ends(pts @ up))
    center = center + ((u0 + u1) / 2.0 - center @ right) * right + ((v0 + v1) / 2.0 - center @ up) * up
    radius += float(np.linalg.norm(center - (pts.min(0) + pts.max(0)) / 2.0))
    ren = vtk.vtkRenderer()
    for keep in ([None] if plane is None else [whole, ~whole]):
        actor = _colour_actor(tris if keep is None else tris[keep], owner if keep is None else owner[keep])
        if plane is not None and keep is not whole:
            side = vtk.vtkPlane()
            side.SetOrigin(*(float(c) for c in plane))
            side.SetNormal(*(-toward))
            actor.GetMapper().AddClippingPlane(side)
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


def _tips(ids, extent, names, min_px, item=None):
    """One record per part that shows. item: the parts list row of each solid, whose parts do not count as others' (ADR-317)."""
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
    edges, clear = _edge_points(ids, extent, item=item)
    for part in out:
        part['edge'], part['clear'] = edges.get(part['index'], []), part['index'] in clear
    out.sort(key=lambda part: -part['px'])
    return out


EDGE_POINTS = 240  # most edge points kept per part
CLEAR_PX = 12      # about 1 mm on paper: an edge point this far from any other part is clearly its own part's
CLEAR_POINTS = 12  # such points a part needs before only they are used


def _clear_of_others(ids, flag):
    """The pixels of `flag` with no other item (`ids`: -1 for none) on the rings of 6 and 12 pixels round them."""
    rows, cols = np.nonzero(flag)
    own, ok = ids[rows, cols], np.ones(len(rows), dtype=bool)
    for ring in (CLEAR_PX // 2, CLEAR_PX):
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7)):
            there = ids[np.clip(rows + round(dy * ring), 0, ids.shape[0] - 1), np.clip(cols + round(dx * ring), 0, ids.shape[1] - 1)]
            ok &= (there < 0) | (there == own)
    out = np.zeros_like(flag)
    out[rows[ok], cols[ok]] = True
    return out


def _edge_points(ids, extent, keep=EDGE_POINTS, item=None):
    """({solid index: [(u, v), ...]}, the solids whose points are clear of every other part): pixels on the rim of each
    part's colour, in model (u, v) mm. A rim pixel next to the background lies on the part's own outline, a drawn line
    no other part shares (handbuilt-cad DRAWING-RULES 24, `asm.visible_candidates`); those come first, and of those the
    ones with no other part within CLEAR_PX, so a leader never ends in the gap between two parts. A part with none (it
    sits wholly in front of other parts) keeps its rim against its neighbours. At most `keep` points per part, spread
    evenly round the rim."""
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
    bare &= rim
    clear = _clear_of_others(ids if item is None else np.where(ids < 0, -1, np.asarray(item)[ids]), bare)
    u0, u1, v0, v1 = extent
    out, sure = {}, set()
    for flag, least in ((clear, CLEAR_POINTS), (bare, 1), (rim, 1)):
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
            if index in out or b - a < least:
                continue
            pick = np.linspace(a, b - 1, min(keep, b - a)).astype(int)
            out[index] = [(float(u0 + (cols[i] + 0.5) / w * (u1 - u0)), float(v1 - (rows[i] + 0.5) / h * (v1 - v0)))
                          for i in pick]
        if flag is clear:
            sure = set(out)
    return out, sure
