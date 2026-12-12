"""Prototype (ADR-125): a detail view drawn at its own scale instead of the parent view's lines enlarged.

  python dev/detail_sharp.py --step part.step --view trimetric --center U V --radius R --scale 4 [--sheet-scale 1]

Today a detail view is the parent view's lines clipped to the circle and enlarged (sheet2d.render._detail_geometry),
so a 4:1 detail shows lines made for the parent's scale, 4 times coarser on paper. This draws only the circle's
part of the model again, with the mesh, edge samples and depth pixels sized for the detail's own scale (the same
0.02 mm on paper every view gets), then clips to the circle. It is a dev helper, not a path in the add-in: wiring
it into the editor's add-detail step would replace the enlarge path (one path per result) and needs Daniel's OK.

Prints the timing; --out writes a side-by-side PNG (enlarged parent lines | sharp detail) and a JSON of the lines.
"""
import argparse
import json
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, 'SRDrawing'))


def sharp_detail(step, view, center, radius, scale, tangents=None, use_exact=False):
    """(lines in model units inside the circle, timing). scale: the detail's scale as a number (4 for 4:1)."""
    import numpy as np
    from sheet2d.detail import clip_lines
    from sheet2d.project import _basis
    from vieweng import xq
    t0 = time.perf_counter()
    toward, right, up = [np.asarray(v, float) for v in _basis(view)]
    shape = xq._solids(xq.load_shape(step)[0])
    cu, cv = float(center[0]), float(center[1])
    pad = 0.25 * radius
    box = (cu - radius - pad, cu + radius + pad, cv - radius - pad, cv + radius + pad)

    def overlaps(lo2, hi2):
        return not (hi2[0] < box[0] or lo2[0] > box[1] or hi2[1] < box[2] or lo2[1] > box[3])

    # Only the parts whose box falls on the circle are drawn again: in a straight-on (orthographic) view nothing
    # outside the circle on paper can hide anything inside it.
    solids = []
    for solid in xq._solid_list(shape):
        corners = xq._corners(*xq._bbox(solid))
        flat = np.c_[corners @ right, corners @ up]
        if overlaps(flat.min(0), flat.max(0)):
            solids.append(solid)
    if not solids:
        return [], {'solids': 0, 'total_s': round(time.perf_counter() - t0, 3)}
    # Only the faces that reach the box are meshed and sampled: meshing a whole part at the detail's fine
    # deflection costs far more than drawing the few faces the circle shows.
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    faces = []
    for solid in solids:
        explorer = TopExp_Explorer(solid, TopAbs_FACE)
        while explorer.More():
            face = explorer.Current()
            corners = xq._corners(*xq._bbox(face))
            flat = np.c_[corners @ right, corners @ up]
            if overlaps(flat.min(0), flat.max(0)):
                faces.append(face)
            explorer.Next()
    sub = xq._compound(faces)
    defl = xq.PAPER_DEFL / scale
    px_target = xq.PAPER_PX / scale
    t_mesh = time.perf_counter()
    V, F, CN = xq._mesh_arrays(sub, defl)
    tri2 = np.stack([V[F] @ right, V[F] @ up], axis=-1)
    keep = (tri2[:, :, 0].max(1) >= box[0]) & (tri2[:, :, 0].min(1) <= box[1]) & \
        (tri2[:, :, 1].max(1) >= box[2]) & (tri2[:, :, 1].min(1) <= box[3])
    used = np.unique(F[keep])
    Vc, Fc, CNc = V[used], np.searchsorted(used, F[keep]), CN[keep]
    mesh_s = time.perf_counter() - t_mesh
    t_edges = time.perf_counter()
    points, counts, tangent, analytic = xq._edges(sub, defl, 0.7 * px_target, 1)
    if len(counts):
        flat = np.c_[points @ right, points @ up]
        inside = (flat[:, 0] >= box[0]) & (flat[:, 0] <= box[1]) & (flat[:, 1] >= box[2]) & (flat[:, 1] <= box[3])
        spans = np.cumsum(np.r_[0, counts])
        any_in = np.add.reduceat(inside.astype(int), spans[:-1]) > 0
        kept = np.nonzero(any_in)[0]
        points = xq._take_edges(points, counts, any_in) if len(kept) else np.zeros((0, 3))
        counts, tangent, analytic = counts[any_in], tangent[any_in], [analytic[i] for i in kept]
    edges_s = time.perf_counter() - t_edges
    t_view = time.perf_counter()
    depth = xq._Depth(Vc, Fc)
    # The depth picture covers only the detail's box (not the whole model), so its pixels can be detail-sized.
    depth.center = cu * right + cv * up + float(depth.center @ toward) * toward
    ext_r = box[1] - box[0]
    ext_u = box[3] - box[2]
    res = int(min(xq.MAX_RES, max(512, max(ext_r, ext_u) / px_target)))
    zb, to_win, dz, px, _shade = depth.render(toward, right, up, ext_r, ext_u, res)
    # Depth pixels here are already detail-sized, so the exact re-check is only a backstop (it is costly on big
    # curved faces at this fine a deflection); off by default.
    exact = xq._Exact(sub, defl) if use_exact else None
    lines = xq._view_lines(Vc, Fc, CNc, points, counts, tangent, analytic, toward, right, up, zb, to_win, dz, px,
                           defl, view, True, show_tangents=tangents != 'hidden', span=2 * radius, exact=exact)
    lines = xq._clean_lines(lines, px)
    lines = xq._thin_polylines(lines, xq.SIMPLIFY_PX * px)
    lines = clip_lines(lines, {'boundary': 'circle', 'center': (cu, cv), 'r': radius})
    timing = {'solids': len(solids), 'faces': len(faces), 'triangles': int(len(Fc)), 'edges': int(len(counts)), 'res': res,
              'px_mm': round(px, 5), 'mesh_s': round(mesh_s, 3), 'edges_s': round(edges_s, 3),
              'view_s': round(time.perf_counter() - t_view, 3), 'total_s': round(time.perf_counter() - t0, 3),
              'exact_checked': exact.checked if exact else 0, 'exact_hidden': exact.hidden if exact else 0}
    return lines, timing


def enlarged_detail(step, view, center, radius, sheet_scale):
    """Today's detail: the parent view's lines (made at the sheet scale) clipped to the circle."""
    from sheet2d.detail import clip_lines
    from vieweng import xq
    t0 = time.perf_counter()
    views, _timing = xq._render(step, (view,), mode='exact')
    lines = clip_lines(views[view]['lines'], {'boundary': 'circle', 'center': tuple(center), 'r': radius})
    return lines, {'total_s': round(time.perf_counter() - t0, 3),
                   'px_mm': round(1.0 / views[view]['px_per_model_mm'], 5)}


def _draw(ax, lines, title, center, radius):
    from vieweng import xq
    for line in lines:
        if line.get('style') not in ('vis', 'thin'):
            continue
        s = xq._line_samples(line, radius / 2000.0)
        if len(s) > 1:
            ax.plot(s[:, 0], s[:, 1], color='k', lw=1.0 if line['style'] == 'vis' else 0.5)
    ax.set_xlim(center[0] - radius, center[0] + radius)
    ax.set_ylim(center[1] - radius, center[1] + radius)
    ax.set_aspect('equal')
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(title, fontsize=9)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--step', required=True)
    ap.add_argument('--view', default='trimetric')
    ap.add_argument('--center', nargs=2, type=float, required=True)
    ap.add_argument('--radius', type=float, required=True)
    ap.add_argument('--scale', type=float, default=4.0, help='detail scale, 4 for 4:1')
    ap.add_argument('--sheet-scale', type=float, default=None, help='parent scale (for the title only)')
    ap.add_argument('--out', help='folder for detail.png and detail.json')
    args = ap.parse_args(argv)
    old, old_t = enlarged_detail(args.step, args.view, args.center, args.radius, args.sheet_scale)
    new, new_t = sharp_detail(args.step, args.view, args.center, args.radius, args.scale)
    print(json.dumps({'enlarged': old_t, 'sharp': new_t}))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, 2, figsize=(10, 5))
        _draw(axes[0], old, 'today: parent lines enlarged (%.3f mm px)' % old_t['px_mm'], args.center, args.radius)
        _draw(axes[1], new, 'sharp detail at %g:1 (%.4f mm px, %.1f s)' % (args.scale, new_t['px_mm'],
                                                                           new_t['total_s']), args.center, args.radius)
        plt.tight_layout()
        plt.savefig(os.path.join(args.out, 'detail.png'), dpi=150)
        with open(os.path.join(args.out, 'detail.json'), 'w') as handle:
            json.dump({'timing': {'enlarged': old_t, 'sharp': new_t}, 'lines': new}, handle)


if __name__ == '__main__':
    main()
