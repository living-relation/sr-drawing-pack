"""Every annotation type has its own shape (Daniel 2026-12-19, ADR-154): item balloon = circle, rev marker =
triangle, note flag = flag pentagon (SOLIDWORKS "Flag Pentagon" note border)."""
from sheet2d.canvas import note_flag_box, note_flag_shape
from sheet2d.revmarks import triangle


def test_note_flag_is_a_pentagon_not_the_rev_triangle():
    pts, tip, centre = note_flag_shape(100, 50, 3, ax=130)
    assert len(pts) == 5 and len(triangle(100, 50, 'B')) == 3
    assert tip == (max(p[0] for p in pts), 50)          # the point faces a leader to the right
    assert centre[0] < 100 < tip[0]                      # the number sits in the box, behind the point


def test_note_flag_points_toward_its_leader_and_grows_with_the_number():
    _pts, tip, _c = note_flag_shape(100, 50, 3, ax=60)
    assert tip[0] < 100                                  # leader to the left: point on the left
    small, big = note_flag_box(0, 0, 3), note_flag_box(0, 0, 123)
    assert big[2] - big[0] > small[2] - small[0]
