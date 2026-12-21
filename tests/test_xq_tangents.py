"""Tangent edges are always shown, in every view and mode (ADR-164)."""
import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

from sheet2d.engines import VIEW_STYLES, get_engine


def test_every_mode_draws_the_fillet_edges(tmp_path):
    box = BRepPrimAPI_MakeBox(30.0, 20.0, 16.0).Shape()
    fillet = BRepFilletAPI_MakeFillet(box)
    edge = TopoDS.Edge(TopExp_Explorer(box, TopAbs_EDGE).Current())
    fillet.Add(2.0, edge)
    shape = fillet.Shape()
    step = tmp_path / 'fillet.step'
    writer = STEPControl_Writer()
    writer.Transfer(shape, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    engine = get_engine('xq')
    for mode in VIEW_STYLES:
        views, _t = engine.project_views(('front', 'top', 'trimetric'), step=str(step), mode='quick',
                                         styles=dict.fromkeys(('front', 'top', 'trimetric'), mode))
        assert any(ln['style'] == 'thin' for v in views.values() for ln in v['lines']), mode
