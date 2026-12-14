"""Placement regressions that need no Fusion: component reuse skips linked designs, and the off-hole check.

Bug 2026-11-25 (RTR v2): SSH-M screws placed on holes of a linked component; the first lost its joint and a later
one shared its hole. design.allComponents also lists components inside linked designs, so _find_component()
could return a screw owned by another file. Fusion cannot add an occurrence of that here (cloud Fusion,
2026-11-30: 'add operation failed'). Reuse now only takes components this design owns.
"""
import importlib
import importlib.util
import os
import sys
import types

PKG = os.path.join(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..')), 'SRFastener')

if 'adsk' not in sys.modules:  # Fusion's API is not installed outside Fusion; the tested code does not call it
    adsk = types.ModuleType('adsk')
    adsk.core = types.ModuleType('adsk.core')
    adsk.fusion = types.ModuleType('adsk.fusion')
    sys.modules.update({'adsk': adsk, 'adsk.core': adsk.core, 'adsk.fusion': adsk.fusion})

# Load the add-in folder as its own package: other tests put SRFastener/ on sys.path, where the name
# 'SRFastener' means SRFastener.py.
if 'srf_pkg' not in sys.modules:
    _spec = importlib.util.spec_from_file_location('srf_pkg', os.path.join(PKG, '__init__.py'),
                                                   submodule_search_locations=[PKG])
    sys.modules['srf_pkg'] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules['srf_pkg'])
fp = importlib.import_module('srf_pkg.fastener_place')


class _Attr:
    def __init__(self, value):
        self.value = value


class _Attrs:
    def __init__(self, values):
        self._v = values

    def itemByName(self, group, name):
        return _Attr(self._v[name]) if group == fp.ATTR and name in self._v else None


class _Comp:
    def __init__(self, name, design, pn=None):
        self.name = name
        self.parentDesign = design
        self.attributes = _Attrs({'part_number': pn} if pn else {})


class _Design:
    def __init__(self):
        self.allComponents = []


def test_find_component_skips_linked_designs():
    here, linked = _Design(), _Design()
    pn = 'SSH-M M8 x 35 ALLOY-BO'
    in_link = _Comp('screw in linked design', linked, pn)
    here.allComponents = [in_link, _Comp('plate', linked)]
    assert fp._find_component(here, pn) is None  # make a new local component instead
    local = _Comp('local screw', here, pn)
    here.allComponents.append(local)
    assert fp._find_component(here, pn) is local


def test_find_component_keeps_own_match_first():
    here = _Design()
    a, b = _Comp('a', here, 'X'), _Comp('b', here, 'Y')
    here.allComponents = [a, b]
    assert fp._find_component(here, 'Y') is b
    assert fp._find_component(here, 'Z') is None


def test_owned_by_falls_back_to_true_when_unknown():
    class NoParent:
        @property
        def parentDesign(self):
            raise RuntimeError('not available')
    assert fp._owned_by(_Design(), NoParent())


def _key(x, y, z, zz=1.0):
    return ' '.join('%.6f' % v for v in (x, y, z, 0.0, 0.0, zz))


def test_off_target_flags_a_part_on_another_hole():
    hole1, hole2 = _key(3.536, 3.536, 1.0), _key(-3.536, 3.536, 1.0)
    assert not fp.off_target(hole2, hole2)
    assert fp.off_target(hole2, hole1)  # a later screw landed on the first screw's hole
    assert fp.off_target(hole2, _key(-3.536, 3.536, 1.0, -1.0))  # head flipped into the hole
    assert not fp.off_target(hole2, _key(-3.536, 3.536, 1.0 + 5e-4))  # inside tolerance
    assert not fp.off_target('bad', hole1)


class _V:
    def __init__(self, v):
        self.v = list(v)

    def dotProduct(self, o):
        return sum(a * b for a, b in zip(self.v, o.v))

    def asPoint(self):
        return self

    def distanceTo(self, o):
        return sum((a - b) ** 2 for a, b in zip(self.v, o.v)) ** 0.5

    x = property(lambda self: self.v[0])
    y = property(lambda self: self.v[1])
    z = property(lambda self: self.v[2])


class _M:
    """Row-major 4x4 stand-in for adsk.core.Matrix3D. transformBy(o) makes this = o * this, as in Fusion."""

    def __init__(self, rows):
        self.r = [list(x) for x in rows]

    def copy(self):
        return _M(self.r)

    def transformBy(self, o):
        self.r = [[sum(o.r[i][k] * self.r[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

    @property
    def translation(self):
        return _V([self.r[0][3], self.r[1][3], self.r[2][3]])

    def getAsCoordinateSystem(self):
        col = lambda j: _V([self.r[0][j], self.r[1][j], self.r[2][j]])
        return col(3), col(0), col(1), col(2)


def _rot_x_180(tx=0.0, ty=0.0, tz=0.0):
    return _M([[1, 0, 0, tx], [0, -1, 0, ty], [0, 0, -1, tz], [0, 0, 0, 1]])


def _trans(x, y, z, zz=1.0):
    return _M([[1, 0, 0, x], [0, 1, 0, y], [0, 0, zz, z], [0, 0, 0, 1]])


class _Occ:
    def __init__(self, m):
        self.transform2 = m


class _Dz:
    def __init__(self, active):
        self.activeOccurrence = active


def test_to_world_is_a_copy_with_the_root_active():
    m = _trans(1, 2, 3)
    out = fp.to_world(_Dz(None), m)
    assert out is not m and out.r == m.r


def test_landed_nested_in_a_rotated_subcomponent():
    """Sub-component turned 180 deg about x and moved: a head-up world part is head-down in local space.
    Bug 2026-12-02: the raw local-vs-world compare accepted the wrong (head-down) joint flip here."""
    design = _Dz(_Occ(_rot_x_180(10, 0, 5)))
    want_world = _trans(12, 0, 3)  # head-up (+z) at (12, 0, 3)
    right_local = _rot_x_180(2, 0, 2)  # world: z = -1 * -1 = +1 at (12, 0, 3)
    wrong_local = _trans(2, 0, 2)  # local +z looks right but is -z in world
    assert fp.landed(design, _Occ(right_local), want_world)
    assert not fp.landed(design, _Occ(wrong_local), want_world)
    assert not fp.landed(design, _Occ(_rot_x_180(2.5, 0, 2)), want_world)  # off the hole centre


def test_landed_at_the_root_is_unchanged():
    design = _Dz(None)
    assert fp.landed(design, _Occ(_trans(1, 2, 3)), _trans(1, 2, 3))
    assert not fp.landed(design, _Occ(_trans(1, 2, 3, -1.0)), _trans(1, 2, 3))


# --- seat edge and joint in a moved sub-component (bug 2026-12-04: 'no joint: seat edge not found') ---

class _Circle:
    def __init__(self, centre, radius):
        self.center, self.radius = _V(centre), radius


class _Edge:
    def __init__(self, centre, radius):
        self.geometry = _Circle(centre, radius)


class _Body:
    def __init__(self, edges):
        self.edges = edges


def _fake_adsk(monkeypatch, tries):
    """Point3D / Circle3D / Arc3D and the joint classes the seat-edge search and join() touch."""
    core, fus = fp.adsk.core, fp.adsk.fusion
    monkeypatch.setattr(core, 'Point3D', types.SimpleNamespace(create=lambda x, y, z: _V([x, y, z])), raising=False)
    monkeypatch.setattr(core, 'Circle3D', types.SimpleNamespace(cast=lambda g: g if isinstance(g, _Circle) else None),
                        raising=False)
    monkeypatch.setattr(core, 'Arc3D', types.SimpleNamespace(cast=lambda g: None), raising=False)
    monkeypatch.setattr(core, 'ValueInput', types.SimpleNamespace(createByReal=lambda v: v), raising=False)
    monkeypatch.setattr(fus, 'DesignTypes', types.SimpleNamespace(ParametricDesignType=1), raising=False)
    monkeypatch.setattr(fus, 'JointKeyPointTypes', types.SimpleNamespace(CenterKeyPoint=0), raising=False)
    monkeypatch.setattr(fus, 'JointGeometry', types.SimpleNamespace(createByCurve=lambda e, k: e), raising=False)


class _Joint:
    def deleteMe(self):
        pass


class _JointInput:
    def setAsRigidJointMotion(self):
        pass


class _Joints:
    """Rigid joint: moves the part to `lands[i]` on the i-th try."""

    def __init__(self, occ, lands):
        self.occ, self.lands, self.n = occ, lands, 0

    def createInput(self, g1, g2):
        self.last = (g1, g2)
        return _JointInput()

    def add(self, ji):
        self.occ.transform2 = self.lands[min(self.n, len(self.lands) - 1)]
        self.n += 1
        return _Joint()


def _nested_case(monkeypatch):
    """Sub-component turned 180 deg about x and moved. Seat point is (12, 0, 3) in world, (2, 0, 2) in local."""
    _fake_adsk(monkeypatch, None)
    active = _Occ(_rot_x_180(10, 0, 5))
    design = types.SimpleNamespace(activeOccurrence=active, designType=1)
    world_m, local_m = _trans(12, 0, 3), _rot_x_180(2, 0, 2)
    # a native occurrence reports its edges in the active component's (local) frame
    seat = _Edge((2, 0, 2), 0.15)
    other = _Edge((2, 0, 3), 0.15)
    occ = _Occ(local_m)
    occ.bRepBodies = [_Body([other, seat])]
    return design, occ, seat, world_m, local_m


def test_seat_edge_found_in_a_rotated_subcomponent(monkeypatch):
    design, occ, seat, world_m, local_m = _nested_case(monkeypatch)
    assert fp._seat_edge(occ, world_m, 0.15) is None  # the old call: world point against local edges
    assert fp._seat_edge(occ, local_m, 0.15, world_m) is seat


def test_seat_edge_falls_back_to_world_frame(monkeypatch):
    design, occ, seat, world_m, local_m = _nested_case(monkeypatch)
    occ.bRepBodies = [_Body([_Edge((12, 0, 3), 0.15)])]  # edges reported in world space instead
    assert fp._seat_edge(occ, local_m, 0.15, world_m) is occ.bRepBodies[0].edges[0]


def test_seat_edge_at_the_root_is_unchanged(monkeypatch):
    _fake_adsk(monkeypatch, None)
    m = _trans(1, 2, 3)
    near, far = _Edge((1, 2, 3), 0.4), _Edge((1, 2, 3), 0.2)
    occ = _Occ(m)
    occ.bRepBodies = [_Body([near, far])]
    assert fp._seat_edge(occ, m, 0.21, m) is far  # closest radius wins
    assert fp._seat_edge(occ, m, 0.21) is far


def test_join_makes_a_joint_in_a_rotated_subcomponent(monkeypatch):
    design, occ, seat, world_m, local_m = _nested_case(monkeypatch)
    parent = types.SimpleNamespace(joints=_Joints(occ, [local_m]))
    hole = types.SimpleNamespace(radius=0.15, edge='hole edge')
    notes = []
    joint = fp.join(design, parent, occ, hole, world_m, local_m, notes)
    assert joint is not None
    assert notes == []
    assert parent.joints.last == (seat, 'hole edge')


def test_join_flips_when_the_first_direction_lands_head_down(monkeypatch):
    design, occ, seat, world_m, local_m = _nested_case(monkeypatch)
    wrong = _trans(2, 0, 2)  # local +z is -z in world: head down
    parent = types.SimpleNamespace(joints=_Joints(occ, [wrong, local_m]))
    notes = []
    joint = fp.join(design, parent, occ, types.SimpleNamespace(radius=0.15, edge='e'), world_m, local_m, notes)
    assert joint is not None and parent.joints.n == 2 and notes == []


# --- first part in a component is grounded by Fusion; a rigid joint on it is unhealthy (bug 2026-12-04) ---

class _GroundedOcc(_Occ):
    def __init__(self, m, grounded=True):
        super().__init__(m)
        self.isGroundToParent = grounded
        self.bRepBodies = []


class _GroundCheckJoints(_Joints):
    """Records whether the part was still grounded when the joint was added (Fusion then reports Compute Failed)."""

    def add(self, ji):
        self.grounded_at_add = self.occ.isGroundToParent
        return super().add(ji)


def _grounded_case(monkeypatch, grounded=True):
    design, occ, seat, world_m, local_m = _nested_case(monkeypatch)
    occ2 = _GroundedOcc(local_m, grounded)
    occ2.bRepBodies = occ.bRepBodies
    return design, occ2, seat, world_m, local_m


def test_release_ground_frees_a_grounded_part():
    occ = _GroundedOcc(_trans(0, 0, 0))
    assert fp._release_ground(occ) is True
    assert occ.isGroundToParent is False
    assert fp._release_ground(occ) is False  # already free: nothing to give back later
    assert occ.isGroundToParent is False


def test_release_ground_ignores_a_part_without_the_property():
    assert fp._release_ground(_Occ(_trans(0, 0, 0))) is False


def test_join_frees_a_grounded_first_part_before_the_joint(monkeypatch):
    design, occ, seat, world_m, local_m = _grounded_case(monkeypatch)
    parent = types.SimpleNamespace(joints=_GroundCheckJoints(occ, [local_m]))
    notes = []
    joint = fp.join(design, parent, occ, types.SimpleNamespace(radius=0.15, edge='e'), world_m, local_m, notes)
    assert joint is not None and notes == []
    assert parent.joints.grounded_at_add is False  # a grounded part makes the joint 'Compute Failed'
    assert occ.isGroundToParent is False  # and it stays free, held by the joint


def test_join_grounds_the_part_again_when_no_joint_is_made(monkeypatch):
    design, occ, seat, world_m, local_m = _grounded_case(monkeypatch)
    occ.bRepBodies = [_Body([])]  # no seat edge: join() gives up
    parent = types.SimpleNamespace(joints=_GroundCheckJoints(occ, [local_m]))
    notes = []
    assert fp.join(design, parent, occ, types.SimpleNamespace(radius=0.15, edge='e'), world_m, local_m, notes) is None
    assert notes == ['no joint: seat edge not found']
    assert occ.isGroundToParent is True  # left as Fusion had it


def test_join_leaves_a_free_part_free(monkeypatch):
    design, occ, seat, world_m, local_m = _grounded_case(monkeypatch, grounded=False)
    parent = types.SimpleNamespace(joints=_GroundCheckJoints(occ, [local_m]))
    assert fp.join(design, parent, occ, types.SimpleNamespace(radius=0.15, edge='e'), world_m, local_m, []) is not None
    assert parent.joints.grounded_at_add is False and occ.isGroundToParent is False


def test_join_in_direct_modeling_does_not_touch_the_ground(monkeypatch):
    design, occ, seat, world_m, local_m = _grounded_case(monkeypatch)
    design.designType = 0  # not parametric
    notes = []
    assert fp.join(design, None, occ, None, world_m, local_m, notes) is None
    assert notes == ['no joint: design is in direct modeling mode']
    assert occ.isGroundToParent is True


# --- hole geometry in the active sub-component's frame (bug 2026-12-04: parts buried in the plate) ---

class _Tok:
    def __init__(self, token, assembly_context=None):
        self.entityToken, self.assemblyContext = token, assembly_context


class _Pt3:
    """Point or vector: translation-aware transformBy for points, rotation-only for vectors (as in Fusion)."""

    def __init__(self, v, is_point=True):
        self.v, self.is_point = list(v), is_point

    def copy(self):
        return _Pt3(self.v, self.is_point)

    def transformBy(self, m):
        x, y, z = self.v
        r = m.r
        self.v = [r[i][0] * x + r[i][1] * y + r[i][2] * z + (r[i][3] if self.is_point else 0.0) for i in range(3)]

    def vectorTo(self, o):
        return _Pt3([b - a for a, b in zip(self.v, o.v)], False)

    def scaleBy(self, k):
        self.v = [a * k for a in self.v]

    def translateBy(self, o):
        self.v = [a + b for a, b in zip(self.v, o.v)]

    def dotProduct(self, o):
        return sum(a * b for a, b in zip(self.v, o.v))

    def normalize(self):
        n = sum(a * a for a in self.v) ** 0.5
        self.v = [a / n for a in self.v]


def _rot_x_90(tx=0.0, ty=0.0, tz=0.0):
    """+90 deg about x: local z maps to world -y, local y to world +z."""
    return _M([[1, 0, 0, tx], [0, 0, -1, ty], [0, 1, 0, tz], [0, 0, 0, 1]])


def _frame_design(sub_m, root_tokens=('sub',)):
    active = _Occ(sub_m)
    return types.SimpleNamespace(
        activeOccurrence=active,
        rootComponent=types.SimpleNamespace(entityToken='root', occurrences=[_Tok(t) for t in root_tokens]))


def _own_edge(owner_token):
    return types.SimpleNamespace(assemblyContext=None, body=types.SimpleNamespace(parentComponent=_Tok(owner_token)))


def test_frame_is_none_with_the_root_active():
    design = _frame_design(_rot_x_90(2, 3, 1))
    design.activeOccurrence = None
    assert fp.frame_to_world(design, _own_edge('subcomp')) is None


def test_frame_for_an_edge_on_the_active_components_own_body():
    sub_m = _rot_x_90(2, 3, 1)
    m = fp.frame_to_world(_frame_design(sub_m), _own_edge('subcomp'))
    assert m is not None and m is not sub_m and m.r == sub_m.r  # a copy of the active transform


def test_frame_for_an_edge_on_a_child_of_the_active_component():
    child = types.SimpleNamespace(assemblyContext=_Tok('plate:1'), body=None)  # proxy relative to the sub
    child.assemblyContext = _Tok('plate:1')
    assert fp.frame_to_world(_frame_design(_rot_x_90(2, 3, 1)), child) is not None


def test_frame_is_none_for_a_root_level_body_and_for_proxies_in_root_context():
    design = _frame_design(_rot_x_90(2, 3, 1))
    assert fp.frame_to_world(design, _own_edge('root')) is None
    in_root = types.SimpleNamespace(assemblyContext=_Tok('sub'), body=None)  # proxy through the root-level sub
    assert fp.frame_to_world(design, in_root) is None
    nested = types.SimpleNamespace(assemblyContext=_Tok('plate:1', _Tok('sub')), body=None)  # path sub > plate
    assert fp.frame_to_world(design, nested) is None


def test_frame_falls_back_to_world_when_fusion_cannot_say():
    class Boom:
        @property
        def activeOccurrence(self):
            raise RuntimeError('no design')
    assert fp.frame_to_world(Boom(), _own_edge('x')) is None


def test_to_world_helpers_move_points_and_only_turn_vectors():
    m = _rot_x_90(2, 3, 1)
    p = fp._to_world_point(m, _Pt3([0, 0, 0.267]))
    assert [round(a, 6) for a in p.v] == [2.0, 2.733, 1.0]
    z = fp._to_world_vector(m, _Pt3([0, 0, 1], False))
    assert [round(a, 6) for a in z.v] == [0.0, -1.0, 0.0]  # local +z (out of the plate) is world -y
    assert fp._to_world_point(None, p) is p and fp._to_world_vector(None, z) is z


def test_hole_along_keeps_the_frame():
    m = _rot_x_90(2, 3, 1)
    hole = fp.Hole('edge', _Pt3([2.0, 2.733, 1.0]), _Pt3([0, 1, 0], False), 0.17, None, m)
    assert fp.Hole('e', None, None, 1, None).frame is None
    along = fp._hole_along(hole, 0.5)
    assert along.frame is m
    assert [round(a, 6) for a in along.centre.v] == [2.0, 3.233, 1.0]  # 0.5 cm further along `into` (world +y)
    assert [round(a, 6) for a in along.into.v] == [0.0, -1.0, 0.0]


class _Geo:
    def __init__(self, centre, normal, radius):
        self.center, self.normal, self.radius = _Pt3(centre), _Pt3(normal, False), radius


class _FarFace:
    def __init__(self, normal):
        self.geometry = types.SimpleNamespace(surfaceType='plane')
        self.pointOnFace = _Pt3([0, 0, 0])
        self.evaluator = types.SimpleNamespace(getNormalAtPoint=lambda pt: (True, _Pt3(normal, False)))


class _FarEdge:
    def __init__(self, centre, normal, radius, face_normal):
        self.geometry = _Geo(centre, normal, radius)
        self.faces = types.SimpleNamespace(count=1, item=lambda i: _FarFace(face_normal))


def test_far_side_finds_the_exit_edge_in_a_rotated_subcomponent(monkeypatch):
    """Plate in a sub-component turned 90 deg about x and moved to (2, 3, 1); edges are local to the sub."""
    monkeypatch.setattr(fp.adsk.core, 'Circle3D', types.SimpleNamespace(cast=lambda g: g), raising=False)
    monkeypatch.setattr(fp.adsk.core, 'SurfaceTypes', types.SimpleNamespace(PlaneSurfaceType='plane'), raising=False)
    m = _rot_x_90(2, 3, 1)
    near = _FarEdge([0, 0, 0.267], [0, 0, 1], 0.17, [0, 0, 1])
    far = _FarEdge([0, 0, 0.0], [0, 0, -1], 0.17, [0, 0, -1])  # exit face looks along local -z
    near.body = far.body = types.SimpleNamespace(edges=[near, far])
    hole = fp.Hole(near, _Pt3([2.0, 2.733, 1.0]), _Pt3([0, 1, 0], False), 0.17, None, m)  # world: into = +y
    out = fp.far_side(hole)
    assert out is not None and out.edge is far
    assert [round(a, 6) for a in out.centre.v] == [2.0, 3.0, 1.0]  # the far face, in world
    assert [round(a, 6) for a in out.into.v] == [0.0, -1.0, 0.0]
    assert out.frame is m
    assert fp.far_side(fp.Hole(near, _Pt3([0, 0, 0.267]), _Pt3([0, 0, -1], False), 0.17, None)).centre.v == [0, 0, 0]  # no frame: unchanged


# --- the solved pose lives on the root proxy, not the native occurrence (bug 2026-12-04) ---

class _StaleOcc:
    """Native occurrence in the active sub-component: transform2 keeps the placed pose; a joint shows only on
    the proxy createForAssemblyContext(active) returns."""

    def __init__(self, native, solved_world):
        self.name = 'screw:1'
        self.transform2 = native
        self._solved = solved_world
        self.asked = []
        self.proxy = types.SimpleNamespace(transform2=solved_world)

    def createForAssemblyContext(self, ctx):
        self.asked.append(ctx)
        return self.proxy


def test_world_pose_reads_the_proxy_when_a_sub_component_is_active():
    active = _Occ(_rot_x_90(2, 3, 1))
    occ = _StaleOcc(_trans(0, 0, 0), _trans(5, 6, 7))
    assert fp.world_pose(_Dz(active), occ) is occ.proxy.transform2
    assert occ.asked == [active]


def test_world_pose_is_the_plain_transform_at_the_root():
    occ = _StaleOcc(_trans(1, 2, 3), _trans(5, 6, 7))
    assert fp.world_pose(_Dz(None), occ) is occ.transform2
    assert occ.asked == []


def test_world_pose_falls_back_to_the_local_pose_taken_to_world():
    design = _Dz(_Occ(_trans(10, 0, 0)))
    out = fp.world_pose(design, _Occ(_trans(1, 2, 3)))  # no createForAssemblyContext on this one
    assert out.translation.v == [11, 2, 3]


def test_landed_rejects_a_joint_that_flipped_the_part_when_transform2_is_stale():
    """The native transform2 still says 'right' (it is never updated), but the solved pose is head-down."""
    design = _Dz(_Occ(_rot_x_90(2, 3, 1)))
    want = _trans(2, 3, 1)
    flipped = _StaleOcc(_trans(2, 3, 1), _trans(2, 3, 1, -1.0))
    right = _StaleOcc(_trans(0, 0, 0), _trans(2, 3, 1))
    assert not fp.landed(design, flipped, want)
    assert fp.landed(design, right, want)


def test_check_targets_notes_a_part_the_solved_pose_moved(monkeypatch):
    design = _Dz(_Occ(_rot_x_90(2, 3, 1)))
    want = _trans(2, 3, 1)
    key = fp._matrix_key(want)
    ok = _StaleOcc(_trans(9, 9, 9), want)
    moved = _StaleOcc(_trans(2, 3, 1), _trans(2, 3, 1, -1.0))  # native stale, solved flipped
    notes = []
    fp.check_targets([(ok, key)], notes, design)
    assert notes == []
    fp.check_targets([(moved, key)], notes, design)
    assert notes


class _Proxy:
    def __init__(self):
        self.set_to = None

    @property
    def transform2(self):
        return self.set_to

    @transform2.setter
    def transform2(self, m):
        self.set_to = m


class _JointMoved:
    """Native occurrence that refuses transform2 once a joint moved it, as Fusion does in the active sub-component."""

    def __init__(self):
        self.proxy = _Proxy()

    def __setattr__(self, name, value):
        if name == 'transform2':
            raise RuntimeError('3 : transform overrides can only be set on Occurrence proxy from root component')
        object.__setattr__(self, name, value)

    def createForAssemblyContext(self, ctx):
        return self.proxy


def test_put_back_uses_the_root_proxy_when_the_native_occurrence_refuses():
    active = _Occ(_rot_x_90(2, 3, 1))
    occ = _JointMoved()
    world = _trans(2, 3, 1)
    fp._put_back(_Dz(active), occ, _trans(0, 0, 0), world)
    assert occ.proxy.set_to is world


def test_put_back_sets_the_native_pose_when_it_is_allowed():
    occ = _Occ(_trans(9, 9, 9))
    local = _trans(1, 1, 1)
    fp._put_back(_Dz(_Occ(_trans(0, 0, 0))), occ, local, _trans(2, 2, 2))
    assert occ.transform2 is local


def test_put_back_raises_at_the_root_when_the_part_refuses():
    occ = _JointMoved()
    try:
        fp._put_back(_Dz(None), occ, _trans(0, 0, 0), _trans(0, 0, 0))
    except RuntimeError:
        return
    raise AssertionError('should have raised')
