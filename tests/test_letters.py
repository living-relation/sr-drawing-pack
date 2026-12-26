"""Letters cut into a part get no sizes, and what is no letter keeps its own (ADR-341)."""
import json
import os

import pytest

pytest.importorskip('OCP')

from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import bent_parts as B  # noqa: E402
import thread_parts as tp  # noqa: E402
from sheet2d import letters, partdims  # noqa: E402
from sheet2d.commands import execute  # noqa: E402
from sheet2d.model import DrawingDocument  # noqa: E402
from sheet2d.tapped import with_threads  # noqa: E402
from vieweng.features3d import model_features  # noqa: E402
from vieweng.holes import step_faces_of  # noqa: E402

needs_screen = pytest.mark.skipif(os.name != 'nt' and not os.environ.get('DISPLAY'), reason='needs a display')
# "LI." 0.8 deep in the top of a 100 x 60 x 12 plate: an L of two strokes, an I and a round dot
TEXT = [[30, 30, 11.2, 40, 42, 12], [44, 30, 11.2, 46.5, 42, 12], [49, 30, 11.2, 52, 33, 12]]


def cyl(x, y, z, r, h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(0, 0, 1)), r, h).Shape()


def plate(tmp_path):
    """The plate with its text, a pocket 4 deep from x = 70 on, and two holes."""
    step = str(tmp_path / 'plate.step')
    shape = B.cut(B.box(0, 0, 0, 100, 60, 12), B.box(30, 30, 11.2, 2.5, 12, 2), B.box(30, 30, 11.2, 10, 2.5, 2), B.box(44, 30, 11.2, 2.5, 12, 2),
                  cyl(50.5, 31.5, 11.2, 1.5, 2), B.box(70, 20, 8, 31, 20, 5), cyl(15, 15, -1, 3.3, 14), cyl(15, 45, -1, 3.3, 14))
    tp.write_step(step, [(shape, 'plate')])
    return step


def test_a_letters_faces_and_rings_are_left_out_of_what_the_model_gives(tmp_path):
    step = plate(tmp_path)
    before, after = step_faces_of(step), step_faces_of(step, letters=TEXT)
    gone = [tuple(s) for s in before if s not in after]
    assert {(0, 30.0), (0, 32.5), (0, 40.0), (0, 44.0), (0, 46.5), (1, 30.0), (1, 32.5), (1, 42.0), (2, 11.2)} == set(gone)
    assert [0, 70.0] in after and [2, 8.0] in after and [2, 12.0] in after
    read = model_features(step)
    assert sorted(round(h['dia'], 2) for h in read['holes']) == [3.0, 6.6, 6.6]
    kept = with_threads(read, {'letters': TEXT})
    assert [round(h['dia'], 2) for h in kept['holes']] == [6.6, 6.6] and len(kept['bores']) == 2
    assert with_threads(read, {}) is read


def test_a_hole_drilled_inside_a_letter_is_still_a_hole():
    hole = {'dir': [0, 0, 1], 'dia': 2.0}
    read = {'holes': [hole], 'bores': [[[35, 36, 0], [35, 36, 12]]]}
    assert letters.without(read, {'letters': [[30, 30, 11.2, 40, 42, 12]]}) is read


def ordinates(doc):
    out = {}
    for (el, axis), rows in partdims.ordinates(partdims._all_parts(DrawingDocument.from_dict(doc))).items():
        out[axis] = out.get(axis, set()) | {round(r['at'], 2) for r in rows if not r['hidden']}
    return out


@needs_screen
def test_the_dimensions_sheet_sizes_the_part_and_not_its_text(tmp_path):
    from sheet2d.viewsheet import build_step_sheet
    step = plate(tmp_path)
    doc, _report = build_step_sheet(step, 'PLATE')
    plain = execute(doc, 'part_dimensions', {'step': step})['document']
    doc['properties']['letters'] = TEXT
    said = execute(doc, 'part_dimensions', {'step': step})['document']
    before, after = ordinates(plain), ordinates(said)
    assert {30.0, 44.0, 46.5} & before['u'] and not {30.0, 32.5, 40.0, 44.0, 46.5} & after['u'] and 70.0 in after['u']
    assert not {42.0, 32.5, 11.2} & after['v'] and 8.0 in after['v']
    d = DrawingDocument.from_dict(said)
    assert not partdims.missing_sizes(d)                                            # and Checks asks for none of them
    assert ordinates(json.loads(json.dumps(said))) == after
