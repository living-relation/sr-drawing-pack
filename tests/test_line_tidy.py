"""Line tidy pass (ADR-122): lines that run out and back are drawn once, ends that belong together meet, touching
polylines become one, laser outlines close, and a fitted arc never runs the wrong way round."""
import math

import pytest


@pytest.fixture
def tidy():
    pytest.importorskip('numpy')
    from vieweng import tidy as mod
    return mod


@pytest.fixture
def xq():
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    from vieweng import xq as mod
    return mod


def _poly(pts, style='vis', closed=False):
    return {'kind': 'poly', 'pts': [tuple(p) for p in pts], 'style': style, 'closed': closed}


def _arc(c, r, a0, a1, style='vis'):
    return {'kind': 'arc', 'c': c, 'r': r, 'a0': a0, 'a1': a1, 'style': style}


def _ends(lines):
    from vieweng.tidy import _end
    return [_end(ln, s) for ln in lines if ln['kind'] in ('poly', 'arc') and not ln.get('closed') for s in (0, 1)]


# --- lines that run back over themselves ------------------------------------------------------------------------

def test_a_line_that_runs_out_and_back_is_drawn_once(tidy, xq):
    px = 0.01
    there_and_back = _poly([(0, 0), (10, 0), (0, 0.002)])
    out = tidy.join_ends(xq._clean_lines(tidy.drop_retraces([there_and_back], px), px), px)
    drawn = sum(math.dist(p, q) for ln in out for p, q in zip(ln['pts'], ln['pts'][1:]))
    assert drawn == pytest.approx(10.0, abs=0.1)


def test_a_loop_traced_twice_is_drawn_once(tidy, xq):
    px = 0.01
    ring = [(5 * math.cos(a), 5 * math.sin(a)) for a in [i * 2 * math.pi / 200 for i in range(201)]]
    twice = _poly(ring + ring[1:])
    out = tidy.join_ends(xq._clean_lines(tidy.drop_retraces([twice], px), px), px)
    drawn = sum(math.dist(p, q) for ln in out for p, q in zip(ln['pts'], ln['pts'][1:]))
    assert drawn == pytest.approx(2 * math.pi * 5, rel=0.02)


def test_a_short_edge_traced_back_and_forth_ends_at_its_turn_with_no_hook(tidy, xq):
    # A short edge between two arcs, traced out, back, out and back (seen on RTR V2). The kept pass must end at the
    # turn: a hook turning back from there leaves its end off the arc it meets, and the edge was lost as a speck.
    px = 0.38
    edge = [(0, 4.26 - k * 0.33) for k in range(14)]
    edge[-1] = (0, 0.0)
    four = _poly(edge + edge[-2::-1] + edge[1:] + edge[-2::-1])
    kept = [ln for ln in tidy.drop_retraces([four], px)]
    assert len(kept) == 1
    ends = sorted(p[1] for p in (kept[0]['pts'][0], kept[0]['pts'][-1]))
    assert ends == [pytest.approx(0.0, abs=1e-6), pytest.approx(4.26, abs=1e-6)]
    upper = _arc((-2.5, 4.26), 2.5, 0.0, 0.8)
    lower = _arc((1.0, 0.0), 1.0, math.pi, 1.5 * math.pi)
    out = tidy.join_ends(xq._clean_lines(kept + [upper, lower], px), px)
    assert len([ln for ln in out if ln['kind'] == 'poly']) == 1


def test_a_narrow_real_stroke_keeps_both_sides(tidy):
    px = 0.01
    # An engraved letter's stroke: up one side, a sharp turn, down the other 1.5 px away. Not a retrace.
    stroke = _poly([(0, 0), (0, 5), (0.015, 5), (0.015, 0)])
    out = tidy.drop_retraces([stroke], px)
    assert out == [stroke]


# --- ends that belong together ----------------------------------------------------------------------------------

def test_two_pieces_with_a_tiny_gap_become_one_line(tidy):
    px = 0.01
    a = _poly([(0, 0), (5, 0)])
    b = _poly([(5.02, 0), (10, 0)])  # 2 px short
    out = tidy.join_ends([a, b], px)
    assert len(out) == 1
    assert out[0]['pts'][0] == (0.0, 0.0) and out[0]['pts'][-1] == (10.0, 0.0)


def test_a_square_in_four_pieces_with_gaps_closes(tidy):
    px = 0.01
    sides = [_poly([(0, 0), (10, 0)]), _poly([(10.02, 0.01), (10, 10)]), _poly([(10, 10.03), (0, 10)]),
             _poly([(0.01, 9.99), (0, 0.02)])]
    out = tidy.join_ends(sides, px)
    assert len(out) == 1 and out[0]['closed'] is True
    assert out[0]['pts'][0] == out[0]['pts'][-1]


def test_a_polyline_end_moves_onto_an_arc_end_and_the_arc_stays(tidy):
    px = 0.01
    arc = _arc((0.0, 0.0), 5.0, 0.0, math.pi / 2)
    line = _poly([(5.0, -10.0), (5.02, -0.01)])
    out = tidy.join_ends([arc, dict(line)], px)
    assert out[0] == arc
    assert out[1]['pts'][-1] == pytest.approx((5.0, 0.0))


def test_a_polyline_end_short_of_a_wall_is_extended_onto_it(tidy):
    px = 0.01
    wall = _poly([(0, -5), (0, 5)])
    line = _poly([(10, 1), (0.025, 1)])  # stops 2.5 px short of the wall
    out = tidy.join_ends([wall, line], px)
    assert out[0]['pts'] == wall['pts']
    assert out[1]['pts'][-1][0] == pytest.approx(0.0, abs=1e-9)


def test_ends_further_apart_than_the_join_distance_stay(tidy):
    px = 0.01
    a = _poly([(0, 0), (5, 0)])
    b = _poly([(5.2, 0), (10, 0)])  # 20 px: a real gap
    out = tidy.join_ends([a, b], px)
    assert out == [a, b]


def test_two_styles_meet_but_stay_two_lines(tidy):
    px = 0.01
    out = tidy.join_ends([_poly([(0, 0), (5, 0)]), _poly([(5.02, 0), (10, 0)], style='thin')], px)
    assert len(out) == 2
    assert out[0]['pts'][-1] == out[1]['pts'][0]


def test_a_line_ending_on_another_ones_side_does_not_join_through(tidy):
    px = 0.01
    # A T: the stem must not join the two halves of the bar into its own line.
    left = _poly([(-5, 0), (0, 0)])
    right = _poly([(0, 0), (5, 0)])
    stem = _poly([(0, 5), (0, 0.02)])
    out = tidy.join_ends([left, right, stem], px)
    assert len(out) == 3 or (len(out) == 2 and any(len(ln['pts']) == 3 and ln['pts'][1] == (0.0, 0.0) for ln in out))


# --- wrong-way arcs and repeated curves -------------------------------------------------------------------------

def test_an_arc_that_runs_the_long_way_round_is_not_kept(tidy, xq):
    chain = [(10 * math.cos(a), 10 * math.sin(a)) for a in [i * 0.05 for i in range(21)]]  # 0 to 1 rad
    good = _arc((0.0, 0.0), 10.0, 0.0, 1.0)
    wrong = _arc((0.0, 0.0), 10.0, 0.0, 1.0 - 2 * math.pi)  # same ends, same radius, the other way
    assert tidy.arc_goes_the_chain_way(good, chain, 0.01)
    assert not tidy.arc_goes_the_chain_way(wrong, chain, 0.01)
    assert xq._true_fit(wrong, chain, 'vis', 0.01, 0.01)['kind'] == 'poly'
    assert xq._true_fit(good, chain, 'vis', 0.01, 0.01)['kind'] == 'arc'


def test_a_tangent_arc_on_a_drawn_edge_is_dropped(xq):
    px = 0.01
    edge = _arc((0.0, 0.0), 10.0, 0.0, 0.5)
    tangent = _arc((0.0, 0.0), 10.004, 0.05, 0.45, style='thin')  # 0.4 px off, inside the edge's sweep
    assert xq._clean_lines([edge, tangent], px) == [edge]


def test_a_fitted_copy_of_a_ring_is_dropped_but_a_counterbore_keeps_both(xq):
    px = 0.01
    exact = {'kind': 'circle', 'c': (0.0, 0.0), 'r': 4.0, 'style': 'vis'}
    fitted = {'kind': 'circle', 'c': (0.002, 0.0), 'r': 4.003, 'style': 'vis'}  # 0.2 px and 0.3 px off
    assert len(xq._clean_lines([exact, fitted], px)) == 1
    counterbore = {'kind': 'circle', 'c': (0.0, 0.0), 'r': 4.008, 'style': 'vis'}  # 0.8 px apart
    assert len(xq._clean_lines([exact, counterbore], px)) == 2


def test_half_a_ring_drawn_twice_keeps_one_full_ring(xq):
    px = 0.01
    top = _arc((0.0, 0.0), 4.0, 0.0, math.pi)
    over = _arc((0.0, 0.0), 4.0, math.pi / 2, 3 * math.pi / 2)  # overlaps the top half by a quarter
    out = xq._clean_lines([top, over], px)
    span = sum(abs(ln['a1'] - ln['a0']) for ln in out)
    assert span == pytest.approx(1.5 * math.pi, rel=0.02)


# --- a laser plate's top view closes ---------------------------------------------------------------------------

def _laser_plate(path):
    """A 3 mm plate with rounded corners, round holes and a slot: a laser-cut part."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    plate = BRepPrimAPI_MakeBox(80.0, 50.0, 3.0).Shape()
    fillet = BRepFilletAPI_MakeFillet(plate)
    exp = TopExp_Explorer(plate, TopAbs_EDGE)
    while exp.More():
        edge = (getattr(TopoDS, 'Edge_s', None) or TopoDS.Edge)(exp.Current())
        c = BRepAdaptor_Curve(edge)
        p, q = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p.X() - q.X()) < 1e-6 and abs(p.Y() - q.Y()) < 1e-6:  # an upright corner edge
            fillet.Add(5.0, edge)
        exp.Next()
    shape = fillet.Shape()

    def cyl(x, y, r):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -1.0), gp_Dir(0, 0, 1)), r, 5.0).Shape()

    for x, y, r in ((10, 10, 3.0), (70, 10, 3.0), (10, 40, 3.0), (70, 40, 3.0), (40, 25, 8.0)):
        shape = BRepAlgoAPI_Cut(shape, cyl(x, y, r)).Shape()
    slot = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(cyl(25, 40, 2.5), cyl(55, 40, 2.5)).Shape(),
                            BRepPrimAPI_MakeBox(gp_Pnt(25, 37.5, -1.0), 30.0, 5.0, 5.0).Shape()).Shape()
    shape = BRepAlgoAPI_Cut(shape, slot).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


def test_a_laser_plate_top_view_has_no_loose_ends(tmp_path, monkeypatch, xq):
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setattr(xq, '_BUILD_MEMO', {})
    step = _laser_plate(tmp_path / 'plate.step')
    views, _t = xq.XqEngine().project_views(('top',), step=step)
    cut = [ln for ln in views['top']['lines'] if ln.get('style') == 'vis']
    ends = _ends(cut)
    loose = [p for p in ends if sum(1 for q in ends if math.dist(p, q) <= 0.001) < 2]
    assert not loose, '%d loose ends in the cut outline' % len(loose)


# --- slivers, staples, rungs and sharp tips ---------------------------------------------------------------------

def test_a_staple_on_a_line_is_dropped_but_a_rung_across_a_loop_stays(tidy):
    px = 0.01
    side = _poly([(0, 0), (10, 0)])
    staple = _poly([(5.0, 0.0), (5.0, -0.02), (5.04, -0.02), (5.04, 0.0)])  # 8 px, both ends on the same side
    assert tidy.join_ends([side, staple], px) == [side]
    loop = _poly([(0, 0), (0.12, 0), (0.12, 0.1), (0, 0.1), (0, 0)], closed=True)  # 12 x 10 px box
    rung = _poly([(0.06, 0.0), (0.06, 0.1)])  # 10 px across it: a real edge
    assert len(tidy.join_ends([loop, rung], px)) == 2


def test_a_sharp_tip_closes_at_its_point(tidy):
    px = 0.01
    slant = _poly([(0.0, 1.0), (0.2, 0.0)])  # runs down to the tip at (0.2, 0)
    upright = _poly([(0.2, 1.0), (0.2, 0.09)])  # stops 9 px short of the tip, 1.8 px beside the slant
    out = tidy.join_ends([slant, upright], px)
    tips = [p for ln in out for p in (ln['pts'][0], ln['pts'][-1]) if math.dist(p, (0.2, 0.0)) < 1e-9]
    assert len(out) == 1 or len(tips) == 2


# --- a corner the tracing cut off -------------------------------------------------------------------------------

@pytest.mark.parametrize('closed', [False, True])
def test_a_corner_cut_off_by_a_pixel_is_sharp_again(tidy, closed):
    """The top edge of a 125.00 part began 0.014 in, so a size picked on it printed 124.99 (work Fusion, 2026-12-24; ADR-277)."""
    pts = [(0, 90), (0, 93.9907), (0.0139, 94), (125, 94), (125, 90)]
    for turn in range(len(pts) if closed else 1):
        line, = tidy.sharp_corners([_poly(pts[turn:] + pts[:turn], closed=closed)], 0.0153)
        corners = {tuple(round(c, 9) for c in p) for p in line['pts']}
        assert corners == {(0, 90), (0, 94), (125, 94), (125, 90)} and (line['pts'][0] == line['pts'][-1]) == closed


def test_a_real_small_chamfer_and_a_curve_keep_their_points(tidy):
    chamfer = _poly([(0, 0), (0, 9.95), (0.05, 10), (10, 10)])
    ring = _poly([(math.cos(a / 100), math.sin(a / 100)) for a in range(100)])
    assert tidy.sharp_corners([chamfer, ring], 0.0153) == [chamfer, ring]


def test_every_corner_of_a_bent_part_seen_from_the_side_is_sharp(xq, tmp_path):
    from test_unfold import _step
    import bent_parts as B
    view = xq._render(_step(tmp_path, B.strip([90, 90, 45, 90, 25], w=125.0)), ['front'], workers=1)[0]['front']
    px = 1.0 / view['px_per_model_mm']
    for line in view['lines']:
        if line['kind'] == 'poly':
            assert not [1 for p, q in zip(line['pts'], line['pts'][1:]) if 0 < math.dist(p, q) < 2 * px]
