"""Every overall size on a drawing is the model's own (ADR-256). FH-204, 62.93 wide, printed 63.79 in one view and nobody saw it:
nothing compared the two. Each part here has a round face or an edge that a view shows on a slant, near its outside."""
import json
import math

import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism,
                             BRepPrimAPI_MakeSphere, BRepPrimAPI_MakeTorus)
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

VIEWS = {'front': (0, 2), 'back': (0, 2), 'top': (0, 1), 'bottom': (0, 1), 'left': (1, 2), 'right': (1, 2)}
OFF = 0.006         # mm: a size prints in hundredths


def _turned(shape, *turns):
    for degrees, axis in turns:
        move = gp_Trsf()
        move.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*axis)), math.radians(degrees))
        shape = BRepBuilderAPI_Transform(shape, move, True).Shape()
    return shape


def _cyl(at, along, r, length):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*at), gp_Dir(*along)), r, length).Shape()


def _foot():
    """FH-204's fault: a slanted end face with a hole square to it, close to the part's outermost corner."""
    lean = math.radians(25)
    outline = BRepBuilderAPI_MakePolygon()
    for x, y in ((0, 0), (62.93, 0), (62.93, 30), (30 * math.tan(lean), 30)):
        outline.Add(gp_Pnt(x, y, 0))
    outline.Close()
    bar = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(outline.Wire()).Face(), gp_Vec(0, 0, 12)).Shape()
    start = (3.0 * math.tan(lean) - 5 * math.cos(lean), 3.0 + 5 * math.sin(lean), 6)
    return BRepAlgoAPI_Cut(bar, _cyl(start, (math.cos(lean), -math.sin(lean), 0), 2.35, 20.0)).Shape()


def _screw():
    """Lying at an angle, as the hanger's screws do: every ring on it is an oval."""
    body = BRepAlgoAPI_Fuse(_cyl((0, 0, 0), (1, 0, 0), 3.5, 4.0), _cyl((4, 0, 0), (1, 0, 0), 2.0, 14.0)).Shape()
    return _turned(body, (35, (0, 0, 1)), (20, (0, 1, 0)))


def _leaning_box():
    box = BRepPrimAPI_MakeBox(40.0, 25.0, 9.15).Shape()
    return _turned(BRepAlgoAPI_Cut(box, _cyl((4, 4, -1), (0, 0, 1), 3.0, 12.0)).Shape(), (30, (1, 0, 0)), (15, (0, 1, 0)))


def _round_edge():
    """A lid with a half round bottom edge along its side (the AOI enclosure printed 91.45 high, not 91.5)."""
    return BRepAlgoAPI_Fuse(BRepPrimAPI_MakeBox(353.0, 60.0, 90.0).Shape(), _cyl((0, 0, 0), (0, 1, 0), 1.5, 60.0)).Shape()


PARTS = {'foot': _foot, 'screw': _screw, 'leaning box': _leaning_box, 'round edge': _round_edge,
         'cone': lambda: _turned(BRepPrimAPI_MakeCone(9.0, 4.0, 15.0).Shape(), (40, (1, 0, 0)), (25, (0, 0, 1))),
         'ball': lambda: BRepPrimAPI_MakeSphere(12.55).Shape(),
         'ring': lambda: _turned(BRepPrimAPI_MakeTorus(15.0, 3.05).Shape(), (30, (1, 0, 0)), (20, (0, 1, 0)))}


def _size(shape):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    a, b = box.CornerMin(), box.CornerMax()
    return b.X() - a.X(), b.Y() - a.Y(), b.Z() - a.Z()


def _step(shape, path):
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(path)) == 1
    return str(path)


@pytest.mark.parametrize('name', sorted(PARTS))
def test_every_flat_view_is_as_big_as_the_model(name, tmp_path):
    from sheet2d.engines import get_engine
    shape = PARTS[name]()
    size = _size(shape)
    views, _timing = get_engine('xq').project_views(tuple(VIEWS), step=_step(shape, tmp_path / 'part.step'), mode='exact')
    wrong = {}
    for view, axes in VIEWS.items():
        u0, u1, v0, v1 = views[view]['extent']
        for got, axis in ((u1 - u0, axes[0]), (v1 - v0, axes[1])):
            if abs(got - size[axis]) > OFF:
                wrong[view, 'XYZ'[axis]] = (round(got, 3), round(size[axis], 3))
    assert not wrong


@pytest.mark.parametrize('name', ['foot', 'screw', 'leaning box'])
def test_every_overall_size_printed_on_the_drawing_is_the_models(name, tmp_path):
    """The whole way: the drawing as the button makes it, both the sizes on sheet 1 and the END sizes of the Dimensions sheet."""
    from generate_sheet import build_drawing
    from sheet2d import partdims as P
    from sheet2d.model import DrawingDocument
    from srdp_lifecycle.flow import write_work
    shape = PARTS[name]()
    size, work = _size(shape), str(tmp_path)
    (tmp_path / 'occurrences.json').write_text(json.dumps({
        'document': 'Part', 'length_units': 'mm', 'bodies': [{'key': 'a', 'name': 'Part'}], 'parts': [],
        'placements': [{'key': 'a', 'occ': ''}]}))
    write_work(work, {'step': _step(shape, tmp_path / 'part.step'), 'records': [{'name': 'Part', 'has_children': False}],
                      'render_mode': 'Exact Lines'})
    doc = DrawingDocument.from_dict(build_drawing(work))
    printed = []
    for el in doc.sheets[0]['elements']:
        if el.get('type') == 'dim' and str(el.get('id')).startswith('ad-'):
            view = str(el['view']).split('_')[1]
            half = .5 / 10 ** len(el['value'].partition('.')[2])        # a size with no exact number prints one place (ADR-326)
            printed.append((float(el['value']), size[VIEWS[view][1 if el['orient'] == 'v' else 0]], half + .001))
    for sheet in P.dims_sheets(doc):
        parts = P._sheet_parts(doc, sheet)
        for (ident, way), rows in P.ordinates(parts).items():
            view = next(v['id'] for e, v, _p, _w in parts if e['id'] == ident).split('_')[1]
            printed += [(float(r['value']), size[VIEWS[view]['uv'.index(way)]], .011) for r in rows if r['name'] in ('END', 'TOP')]
    assert len(printed) >= 3
    assert [p for p in printed if abs(p[0] - p[1]) > p[2]] == []
