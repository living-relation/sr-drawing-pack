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

PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRFastener')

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
