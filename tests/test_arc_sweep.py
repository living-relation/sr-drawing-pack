"""Arc direction from the unwrapped angle extent (the sum of wrapped steps), not from one middle sample.

IAP's Soft Goods pilot (2026-12-09) found 9 of 62 arcs in a laser DXF and the PDF top view sweeping the wrong way:
the old fit took the turn direction from the chain's middle sample, and a chain that zigzags back and forth put
that sample on the wrong side."""
import math

from sheet2d.engines.curves import fit_arc, sweep_of, unwrapped


def _on_circle(degrees, r=20.0, c=(5.0, -3.0)):
    return [(c[0] + r * math.cos(math.radians(a)), c[1] + r * math.sin(math.radians(a))) for a in degrees]


def _turn(arc):
    return math.degrees(arc['a1'] - arc['a0'])


def test_unwrapped_extent_is_the_sum_of_wrapped_steps():
    run = unwrapped([math.radians(a) for a in (170, -170, -150, 170)])   # across the +-180 seam and back
    assert [round(math.degrees(a)) for a in run] == [170, 190, 210, 170]


def test_a_zigzag_chain_turns_the_way_it_goes_overall():
    # Back and forth along the arc, but on the whole counter-clockwise from 0 to 120 degrees.
    pts = _on_circle([0, 8, 4, 15, 10, 30, 22, 60, 50, 90, 80, 110, 105, 120])
    arc = fit_arc(pts, 0.05)
    assert arc is not None
    assert abs(_turn(arc) - 120.0) < 0.5


def test_a_clockwise_chain_stays_clockwise():
    arc = fit_arc(_on_circle(range(90, -91, -10)), 0.05)
    assert abs(_turn(arc) + 180.0) < 0.5


def test_a_back_and_forth_ring_is_never_drawn_as_the_long_way_round():
    """Out along the arc and back again (a top face edge joined to the bottom face edge right under it): the middle
    sample sits at the far end, behind the start, and the old fit drew a 240 degree arc the wrong way. It is not one
    arc, so it stays the points it was."""
    back = [-a for a in range(0, 26)]                    # 0 down to -25 degrees, densely
    pts = _on_circle(back + list(range(-20, 121, 10)))   # then up to 120: the middle sample is at -20
    assert sweep_of([math.atan2(p[1] + 3.0, p[0] - 5.0) for p in pts]) is None
    assert fit_arc(pts, 0.05) is None
    out_and_back = _on_circle(list(range(0, 121, 10)) + list(range(115, 4, -10)))
    assert fit_arc(out_and_back, 0.05) is None


def test_the_seam_at_180_degrees_does_not_flip_an_arc():
    arc = fit_arc(_on_circle(range(150, 211, 5)), 0.05)
    assert abs(_turn(arc) - 60.0) < 0.5
