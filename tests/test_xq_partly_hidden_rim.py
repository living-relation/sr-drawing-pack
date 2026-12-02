"""A round edge partly behind another part is not drawn as a whole circle (Daniel's Dec 2 mark on the FH-200
fuel hanger: a stray arc where the bracket foot meets the base plate)."""
import pytest

pytest.importorskip('OCP')
pytest.importorskip('vtk')

from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: F401  (OCP import check)
from OCP.BRep import BRep_Builder
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
from OCP.TopoDS import TopoDS_Compound
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

from sheet2d.engines import get_engine
from vieweng.xq import _close_small_gaps


def test_small_depth_gaps_close_but_real_covers_stay():
    on, off = True, False
    assert list(_close_small_gaps([on, off, on, on], 3)) == [on, on, on, on]
    assert list(_close_small_gaps([on] + [off] * 5 + [on], 3)) == [on] + [off] * 5 + [on]
    # Open edge: a gap that touches an end is not a gap between two visible runs.
    assert list(_close_small_gaps([off, on, on], 3)) == [off, on, on]
    # Closed edge: a hidden run that wraps round the end counts as one run.
    assert list(_close_small_gaps([off, on, on, on, off], 3, closed=True)) == [on] * 5


def _disc_under_a_block(tmp_path):
    """A disc (r 10) with a block above it covering about 18% of its rim in the top view."""
    disc = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 10.0, 2.0).Shape()
    block = BRepPrimAPI_MakeBox(gp_Pnt(8.5, -15.0, 5.0), gp_Pnt(20.0, 15.0, 10.0)).Shape()
    comp = TopoDS_Compound()
    builder = BRep_Builder()
    builder.MakeCompound(comp)
    builder.Add(comp, disc)
    builder.Add(comp, block)
    step = tmp_path / 'disc_block.step'
    writer = STEPControl_Writer()
    writer.Transfer(comp, STEPControl_AsIs)
    assert writer.Write(str(step)) == 1
    return str(step)


def test_a_partly_covered_rim_is_not_a_whole_circle(tmp_path):
    step = _disc_under_a_block(tmp_path)
    views, _t = get_engine('xq').project_views(('top',), step=step, mode='exact')
    lines = views['top']['lines']
    assert lines
    circles = [ln for ln in lines if ln.get('kind') == 'circle' and abs(float(ln.get('r', 0)) - 10.0) < 0.2]
    assert not circles, 'the rim under the block must be cut, not drawn whole'


def test_fastener_names_dec_2():
    """Part numbers like FH-201 are parts, not screws; SHCS_ and SFHCS names are screws (Dec 1 FH-200 renders)."""
    from sheet2d.meshparts import is_hardware
    assert not is_hardware('FH-201_Flange')
    assert not is_hardware('FH-200 Fuel Hanger')
    assert is_hardware('SHCS_M4x12')
    assert is_hardware('SFHCS M5x16')
    assert is_hardware('FHCS-M4x10')
    assert is_hardware('SHCS-M3x8')
