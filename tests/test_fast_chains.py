"""ADR-118: long outline chains are judged in numpy and thinned at the source, with the same result as fit_chain."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'SRDrawing'))
from vieweng import xq  # noqa: E402


def _circle(n=400, r=5.0):
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.c_[r * np.cos(t), r * np.sin(t)]


def test_closed_circle_stays_a_circle():
    run = np.vstack([_circle(), _circle()[:1]])
    item = xq._fit_chain_fast(run, 'vis', False, True, 100.0, px=0.1)
    assert item['kind'] == 'circle' and abs(item['r'] - 5.0) < 1e-6


def test_arc_stays_an_arc():
    t = np.linspace(0.2, 2.0, 400)
    run = np.c_[8 * np.cos(t), 8 * np.sin(t)]
    item = xq._fit_chain_fast(run, 'vis', False, True, 100.0, px=0.1)
    assert item['kind'] == 'arc'


def test_dense_wiggle_becomes_thin_polyline():
    x = np.linspace(0, 40, 3000)
    run = np.c_[x, 0.3 * np.sin(x * 3)]
    item = xq._fit_chain_fast(run, 'vis', False, True, 100.0, px=0.1)
    assert item['kind'] == 'poly' and len(item['pts']) < len(run) // 5


def test_tiny_chain_is_dropped_but_flagged_ok_when_kept():
    x = np.linspace(0, 0.05, 300)
    assert xq._fit_chain_fast(np.c_[x, x * 0], 'vis', False, True, 100.0, px=0.1) is None
    x = np.linspace(0, 40, 300)
    assert xq._fit_chain_fast(np.c_[x, x * 0], 'vis', False, True, 100.0, px=0.1)['_ok']
