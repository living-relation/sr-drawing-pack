"""ADR-085 step 2: the install plan found from the solids alone, the same every time."""
import numpy as np

from vieweng.asmplan import plan_from_mesh


def _box(lo, hi):
    """12 triangles of an axis box."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v[np.array(f)]


def _mesh(boxes):
    tris = np.concatenate([_box(*b) for b in boxes])
    owner = np.repeat(np.arange(len(boxes)), 12)
    return tris, owner


def _screw(x, y, z0, length, head):
    """A screw as a thin shank under a wider head, pointing down into z0 (two boxes, one solid)."""
    return [((x - 1.5, y - 1.5, z0), (x + 1.5, y + 1.5, z0 + length)),
            ((x - head, y - head, z0 + length), (x + head, y + head, z0 + length + 3))]


def _assembly():
    """Base block, a plate on top held by two screws, a cover on the plate."""
    solids = [
        [((0, 0, 0), (100, 60, 20))],                 # 0 base
        [((10, 5, 20), (90, 55, 26))],                # 1 plate
        _screw(20, 30, 14, 12, 3),                   # 2 screw (sits on the plate, goes into the base)
        _screw(80, 30, 14, 12, 3),                   # 3 screw
        [((30, 15, 26), (70, 45, 40))],               # 4 cover on the plate, between the screws
    ]
    tris, owner = [], []
    for i, boxes in enumerate(solids):
        t, _o = _mesh(boxes)
        tris.append(t)
        owner.append(np.full(len(t), i))
    names = ['PRT-0001 BASE', 'PRT-0002 PLATE', 'SHCS M3x12', 'SHCS M3x12', 'PRT-0003 COVER']
    return np.concatenate(tris), np.concatenate(owner), names


def _plan():
    tris, owner, names = _assembly()
    return plan_from_mesh(tris, owner, names, [False, False, True, True, False], cell=0.5, tol=0.1,
                          axes={2: np.array([0, 0, 1.0]), 3: np.array([0, 0, -1.0])})


def test_base_is_the_biggest_part():
    assert _plan()['base'] == 0


def test_install_order_is_plate_with_its_screws_then_cover():
    steps = _plan()['steps']
    assert [[p['index'] for p in s['parts']] for s in steps] == [[1, 2, 3], [4]]
    assert steps[0]['title'] == 'INSTALL PRT-0002 PLATE'
    assert steps[0]['note'] == 'Install 2 x SHCS M3x12 to PRT-0002 PLATE'


def test_parts_and_screws_come_in_from_above_and_screws_toward_the_head():
    steps = _plan()['steps']
    assert all(p['dir'] == [0.0, 0.0, 1.0] for s in steps for p in s['parts'])


def test_exploded_distance_clears_what_is_already_in_place():
    plate, screw = _plan()['steps'][0]['parts'][:2]
    assert plate['dist'] >= 8.0
    assert screw['dist'] > plate['dist']           # the screw rides out with its plate, then clears it


def test_contacts_and_no_guesses():
    plan = _plan()
    assert [0, 1] in plan['contacts'] and [1, 4] in plan['contacts'] and plan['flags'] == []


def test_same_plan_every_time():
    assert _plan() == _plan()


def test_a_captured_part_is_placed_by_guess_and_flagged():
    # a pin through a closed box (the box is the base): nothing frees it, so it is guessed and flagged
    boxes = [[((0, 0, 0), (40, 40, 4)), ((0, 0, 36), (40, 40, 40)), ((0, 0, 4), (4, 40, 36)),
              ((36, 0, 4), (40, 40, 36)), ((4, 0, 4), (36, 4, 36)), ((4, 36, 4), (36, 40, 36))],
             [((15, 15, 4), (25, 25, 36))]]
    tris = np.concatenate([_mesh(b)[0] for b in boxes])
    owner = np.concatenate([np.full(12 * len(b), i) for i, b in enumerate(boxes)])
    plan = plan_from_mesh(tris, owner, ['PRT-0001 BOX', 'PRT-0002 PIN'], [False, False], cell=0.5, tol=0.1)
    assert plan['flags'] == ['PRT-0002 PIN: no clear way out; placed by guess']
    assert plan['steps'][0]['parts'][0]['index'] == 1


def test_underscore_names_are_read_as_words_for_hardware():
    from sheet2d.meshparts import is_hardware
    from vieweng.xq import name_is_fastener
    for name in ('Power_Nut_Keps_M5_M8_A2', 'Power_BarBolt_ISO4017_A2', 'Logic_Washer_DIN127B_M4',
                 'Power_Stud_PEM_FHS-M5-12', 'SFHCS_M6x1.0x16_A2-70_SS'):
        assert name_is_fastener(name), name
    assert is_hardware('Logic_Nut_PEM_S-M4-2ZI')
    for name in ('Power_NutHolder_PA12_copies', 'Logic_Terminal_TE_42281-1', 'FH-201_Flange_revA'):
        assert not name_is_fastener(name), name


def test_a_part_that_would_float_waits_for_its_support():
    # the cover only touches the plate, so it can never be installed before the plate
    plan = _plan()
    order = [p['index'] for s in plan['steps'] for p in s['parts']]
    assert order.index(4) > order.index(1)
