"""ADR-213: Save to vault takes only a Fusion file built the way the vault needs: every part and sub-assembly a file of
its own (SR Fastener hardware excepted), no Hybrid design holding components, no configurations, and the Fusion
preferences sparkCAD needs in place."""
import lifecycle_fusion as lf
from srdp_lifecycle import flow, fusion_settings


def _rec(i, name, **more):
    return dict(dict(id=i, name=name, part_number=name.split(' ')[0], description=name.split(' ', 1)[-1], material='Steel',
                     material_soft=False, is_root=False, has_children=False, is_linked=False, in_file=False,
                     source_override='', kind_override='', fastener_pn=''), **more)


def _asm(*parts, **root):
    return [_rec('r', 'ASY-0001 FRAME', **dict(dict(is_root=True, has_children=True, in_file=True, design_type=1), **root))
            ] + list(parts)


LINKED = _rec('x', 'PRT-0009 HINGE', is_linked=True)
SCREW = _rec('s', 'Socket Head Screw', part_number='', in_file=True, fastener_pn='SSH-M4-12-SS')


def test_an_assembly_of_linked_files_and_sr_fasteners_can_be_saved():
    assert flow.built_blockers(_asm(LINKED, SCREW)) == []
    assert flow.vault_blockers({'records': _asm(LINKED, SCREW)}) == []


def test_a_part_that_lives_only_inside_the_file_stops_the_save_and_is_named():
    line, = flow.built_blockers(_asm(LINKED, SCREW, _rec('b', 'PRT-0001 BRACKET', in_file=True)))
    assert line.startswith('1 part lives only inside this file: PRT-0001 BRACKET.')
    assert 'SR Fastener hardware excepted' in line


def test_a_sub_assembly_or_any_other_fastener_inside_the_file_stops_it_too():
    sub = _rec('u', 'SUB-0001 ARM', in_file=True, has_children=True)
    bolt = _rec('m', '91292A111 Screw', in_file=True)
    line, = flow.built_blockers(_asm(sub, bolt))
    assert line.startswith('2 parts live only inside this file: SUB-0001 ARM, 91292A111 Screw.')


def test_a_long_list_names_five_and_counts_the_rest():
    many = [_rec('p%d' % n, 'PRT-%04d PLATE' % n, in_file=True) for n in range(1, 9)]
    line, = flow.built_blockers(_asm(*many))
    assert line.startswith('8 parts live only inside this file: ') and 'PRT-0005 PLATE and 3 more.' in line
    assert 'PRT-0006' not in line


def test_a_multi_body_part_is_one_file_and_goes_through():
    part = [_rec('r', 'PRT-0001 WELDED BRACKET', is_root=True, in_file=True, design_type=0)]
    assert flow.built_blockers(part) == []


def test_a_hybrid_design_is_taken_only_as_a_single_part():
    alone = [_rec('r', 'PRT-0001 BRACKET', is_root=True, in_file=True, design_type=flow.HYBRID)]
    assert flow.built_blockers(alone) == []
    line, = flow.built_blockers(_asm(LINKED, design_type=flow.HYBRID))
    assert 'Hybrid design that holds components' in line and 'Assembly design' in line


def test_a_file_with_configurations_is_stopped():
    line, = flow.built_blockers(_asm(LINKED, configured=True))
    assert 'has configurations' in line


def test_a_fusion_preference_that_is_not_in_place_stops_the_save():
    line, = flow.built_blockers(_asm(LINKED, settings_missing=['Preferences > General > Automatic save on close = off']))
    assert line.startswith('Fusion preference not in place: Preferences > General > Automatic save on close = off.')


def test_the_save_itself_refuses_and_says_why():
    import pytest
    from srdp_lifecycle import package
    with pytest.raises(package.PackageError) as e:
        flow.handover_record({'records': _asm(_rec('b', 'PRT-0001 BRACKET', in_file=True))})
    assert 'lives only inside this file' in str(e.value)


def test_putting_a_preference_back_says_nothing_and_a_refused_one_is_kept_for_the_save():
    class General(object):
        defaultDesignType = 2
        isAutomaticSaveOnCloseEnabled = True

    general = General()

    class Prefs(object):
        generalPreferences = general

        class productPreferences(object):
            @staticmethod
            def itemByName(_name):
                return None                         # this Fusion has no Design preferences: one cannot be set

    watch = fusion_settings.Watch(lambda: Prefs)
    assert [r['state'] for r in watch.check()] == ['put_back', 'put_back', 'failed']
    assert general.defaultDesignType == 0 and general.isAutomaticSaveOnCloseEnabled is False
    assert watch.missing() == ['Preferences > General > Design > Assembly and Hybrid Designs > Default Edit-in-Place '
                               'behavior = Associative']
    assert not hasattr(fusion_settings, 'message')


def test_a_part_inside_a_linked_design_is_not_this_files_own():
    from test_rename_in_fusion import _Comp, _Design
    design = _Design(inside=[_Comp('L', 'PRT-0009 HINGE', [_Comp('p', 'pin', bodies=1)]), _Comp('b', 'bracket', bodies=1)])
    hinge, pin, bracket = design.rootComponent.allOccurrences
    hinge.isReferencedComponent, pin.assemblyContext = True, hinge
    assert {r['id']: r['in_file'] for r in lf.component_records(design)} == {'r': True, 'L': False, 'p': False, 'b': True}


def test_the_design_type_and_configurations_are_read_from_the_file():
    class Design(object):
        designIntent = 2
        isConfiguredDesign = False
        isConfiguration = True
    assert lf.built_as(Design()) == {'design_type': 2, 'configured': True}
    assert lf.built_as(object()) == {'design_type': None, 'configured': False}      # a Fusion from before design types
