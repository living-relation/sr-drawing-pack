"""A silhouette sample just inside the outline the depth picture shows is seen; one behind another part is not (ADR-193)."""
import numpy as np

from vieweng import xq

TOL = 0.001


def _picture():
    """A part that fills columns 0 to 50 of the picture, its last two columns bending back like a round side."""
    image = np.ones((400, 100), np.float32)
    image[:, :49] = 0.400
    image[:, 49] = 0.405
    image[:, 50] = 0.408
    return image


def _ask(x, z, rows=range(10, 210), cuts=()):
    pts = np.array([[x, y, 0.0] for y in rows], float)
    z = np.broadcast_to(np.asarray(z, float), len(pts)).copy()
    return xq._outline_visible(pts, _picture(), None, TOL, 1.8, list(cuts), win=(pts[:, 0], pts[:, 1], z))


def test_a_sample_a_hair_inside_the_outline_is_seen():
    assert not xq._visible(np.zeros((1, 3)), _picture(), None, TOL, win=(np.array([49.2]), np.array([20.0]), np.array([0.412]))).any()
    assert _ask(49.2, 0.412).all()


def test_a_line_behind_another_part_stays_hidden():
    assert not _ask(49.2, 0.6).any()


def test_a_line_well_inside_stays_hidden():
    assert not _ask(30.0, 0.412).any()


def test_a_scrap_is_not_won_back_unless_it_joins_two_seen_stretches():
    assert not _ask(49.2, 0.412, rows=range(10, 18)).any()
    z = np.full(200, 0.407)
    z[50:58] = 0.412
    assert _ask(49.2, z).all()
    assert not _ask(49.2, z, cuts=[50])[50:58].any()
