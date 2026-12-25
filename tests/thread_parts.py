"""Small test solids with a modeled (helical) thread: a screw and a block with a tapped hole (ADR-114 tests and
the research/render-tests/thread_proof.py renders). Needs OCP."""
import math


def _thread_solid(r0, r1, pitch, length, z0=0.0, half=0.45):
    """A V-thread ring swept along a helix on a cylinder of radius r0, from z0 up `length`; half: its half width there, in
    pitches."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire
    from OCP.BRepLib import BRepLib
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakePipeShell
    from OCP.Geom import Geom_CylindricalSurface
    from OCP.Geom2d import Geom2d_Line
    from OCP.gp import gp_Ax3, gp_Dir, gp_Dir2d, gp_Pnt, gp_Pnt2d
    surface = Geom_CylindricalSurface(gp_Ax3(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)), r0)
    turns = length / pitch - 1.0
    line = Geom2d_Line(gp_Pnt2d(0, 0.5 * pitch), gp_Dir2d(2 * math.pi, pitch))
    edge = BRepBuilderAPI_MakeEdge(line, surface, 0.0, turns * math.hypot(2 * math.pi, pitch)).Edge()
    BRepLib.BuildCurves3d_s(edge)
    spine = BRepBuilderAPI_MakeWire(edge).Wire()
    z = z0 + 0.5 * pitch
    profile = BRepBuilderAPI_MakePolygon(
        gp_Pnt(r0 - 0.05, 0, z - half * pitch), gp_Pnt(r1, 0, z - 0.02 * pitch),
        gp_Pnt(r1, 0, z + 0.02 * pitch), gp_Pnt(r0 - 0.05, 0, z + half * pitch), True).Wire()
    pipe = BRepOffsetAPI_MakePipeShell(spine)
    pipe.SetMode(gp_Dir(0, 0, 1))
    pipe.Add(profile)
    pipe.Build()
    pipe.MakeSolid()
    return pipe.Shape()


def screw(major=6.0, pitch=1.0, length=16.0, head_d=10.0, head_h=6.0):
    """An M6-like screw standing on its head: head from z=-head_h to 0, threaded shank from 0 to length."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    r1 = major / 2.0
    r0 = r1 - 0.6134 * pitch
    head = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, -head_h), gp_Dir(0, 0, 1)), head_d / 2.0, head_h).Shape()
    core = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, -0.1), gp_Dir(0, 0, 1)), r0, length + 0.1).Shape()
    body = BRepAlgoAPI_Fuse(head, core).Shape()
    return BRepAlgoAPI_Fuse(body, _thread_solid(r0, r1, pitch, length - 1.0, 1.0)).Shape()


def tapped_block(major=6.0, pitch=1.0, depth=12.0, size=30.0, height=20.0, short=2.0):
    """A block with one blind tapped hole from its top face (z=height) down `depth`; its thread is `short` mm shorter."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    r1 = major / 2.0
    r0 = r1 - 0.5413 * pitch
    block = BRepPrimAPI_MakeBox(gp_Pnt(-size / 2, -size / 2, 0), gp_Pnt(size / 2, size / 2, height)).Shape()
    bore = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, height - depth), gp_Dir(0, 0, 1)), r0, depth + 1).Shape()
    cutter = BRepAlgoAPI_Fuse(bore, _thread_solid(r0, r1, pitch, depth - short, height - depth + 1.0)).Shape()
    return BRepAlgoAPI_Cut(block, cutter).Shape()


def write_step(path, parts):
    """parts: [(shape, name)] -> a named STEP."""
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    app = XCAFApp_Application.GetApplication_s()
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    app.NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    for shape, name in parts:
        TDataStd_Name.Set_s(tool.AddShape(shape, False), TCollection_ExtendedString(name))
    writer = STEPCAFControl_Writer()
    writer.Transfer(doc, STEPControl_AsIs)
    assert writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def write_tree(path, tree):
    """tree: [(name, shape or a list like this one)] under one top assembly -> a STEP with that assembly tree, each piece
    named as Fusion does ('Frame:1')."""
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_AsIs
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_DocumentTool
    doc = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    XCAFApp_Application.GetApplication_s().NewDocument(TCollection_ExtendedString('MDTV-XCAF'), doc)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())

    def name(label, text):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(text))
        return label

    def fill(top, branch):
        seen = {}
        for text, what in branch:
            seen[text] = seen.get(text, 0) + 1
            part = name(tool.NewShape() if isinstance(what, list) else tool.AddShape(what, False), text)
            if isinstance(what, list):
                fill(part, what)
            name(tool.AddComponent(top, part, TopLoc_Location()), '%s:%d' % (text, seen[text]))
    fill(name(tool.NewShape(), 'Machine'), tree)
    tool.UpdateAssemblies()
    writer = STEPCAFControl_Writer()
    writer.Transfer(doc, STEPControl_AsIs)
    assert writer.Write(path) == IFSelect_ReturnStatus.IFSelect_RetDone


def moved(shape, dx=0.0, dy=0.0, dz=0.0):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Trsf, gp_Vec
    trsf = gp_Trsf()
    trsf.SetTranslation(gp_Vec(dx, dy, dz))
    return BRepBuilderAPI_Transform(shape, trsf, True).Shape()


def mouth_tapped_block(major=6.0, height=20.0, turn=30.0, **size):
    """tapped_block with what a thread leaves when it runs out through the top face, as Fusion cuts it: a short arc at the
    major diameter on the mouth (ADR-235)."""
    return with_run_out(tapped_block(major=major, height=height, short=1.0, **size), major, height, turn)


def with_run_out(shape, major=6.0, height=20.0, turn=30.0, middle=-90.0):
    """The short arc at the major diameter that a thread's last turn leaves on the mouth of a bore on the Z axis."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    a = math.radians(middle - turn / 2.0)
    axes = gp_Ax2(gp_Pnt(0, 0, height - 0.4), gp_Dir(0, 0, 1), gp_Dir(math.cos(a), math.sin(a), 0))
    crest = BRepPrimAPI_MakeCylinder(axes, major / 2.0, 1.0, math.radians(turn)).Shape()
    return BRepAlgoAPI_Cut(shape, crest).Shape()


def through_tapped_block(major=6.0, pitch=1.0, size=30.0, height=20.0):
    """A block tapped right through, as Fusion cuts it: the thread runs out through both faces and leaves only a part of
    the bore's rim on each (ADR-243)."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    r1 = major / 2.0
    r0 = r1 - 0.5413 * pitch
    block = BRepPrimAPI_MakeBox(gp_Pnt(-size / 2, -size / 2, 0), gp_Pnt(size / 2, size / 2, height)).Shape()
    bore = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, -3), gp_Dir(0, 0, 1)), r0, height + 6).Shape()
    cutter = BRepAlgoAPI_Fuse(bore, _thread_solid(r0, r1, pitch, height + 5, -2.5, half=0.36)).Shape()
    return BRepAlgoAPI_Cut(block, cutter).Shape()


TAP = {'dia': 5.035, 'major': 6.0, 'designation': 'M6x1', 'class': '6H'}


def fusion_test_plate():
    """(shape, Fusion's tapped holes): the 100 x 50 x 20 plate tried in work Fusion on 2026-12-23 (ADR-245). Four M6x1 bores
    right through: in front (y 12) one marked over its whole length and one with a cut thread; behind (y 38) two marked
    8 mm deep, one from the top and one from the bottom, each in line with a front one."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    r = TAP['dia'] / 2.0

    def bore(x, y):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, -3), gp_Dir(0, 0, 1)), r, 26.0).Shape()
    shape = BRepPrimAPI_MakeBox(100.0, 50.0, 20.0).Shape()
    for x, y in ((25, 12), (25, 38), (75, 38)):
        shape = BRepAlgoAPI_Cut(shape, bore(x, y)).Shape()
    thread = moved(_thread_solid(r, TAP['major'] / 2.0, 1.0, 25.0, -2.5, half=0.36), 75, 12)
    shape = BRepAlgoAPI_Cut(shape, BRepAlgoAPI_Fuse(bore(75, 12), thread).Shape()).Shape()
    taps = [dict(TAP, a=[25, 12, 0], b=[25, 12, 20], length=None), dict(TAP, a=[75, 12, 0], b=[75, 12, 20], length=None),
            dict(TAP, a=[25, 38, 20], b=[25, 38, 0], length=8.0, starts='a'),
            dict(TAP, a=[75, 38, 0], b=[75, 38, 20], length=8.0, starts='a')]
    return shape, taps
