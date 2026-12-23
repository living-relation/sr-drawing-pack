"""ADR-226 (Daniel 2026-12-23): "Every part must have a part number and must be listed on bom. No exceptions." Save to vault
stops while any part, at any level, has neither a Spark number nor its maker's, and one line names them all."""
from srdp_lifecycle import flow, handover, part_numbers


def _rec(cid, name, number='', **kw):
    return dict(dict(id=cid, name=name, part_number=number, description=name.upper(), material='Steel'), **kw)


ROOT = _rec('r', 'ASY-0001 FRAME', 'ASY-0001', is_root=True, has_children=True)


def test_what_counts_as_a_number():
    has = part_numbers.has_number
    assert has(_rec('a', 'PRT-0001 PLATE', 'PRT-0001'))                         # Spark's own
    assert has(_rec('b', 'Valve', '9452K12'))                                   # the maker's
    assert has(_rec('c', 'Screw', fastener_pn='SSH-M5-16-SS'))                  # SR Fastener hardware
    assert has(_rec('d', 'SHCS_M4x0.7x14_A2-70_SS'))                            # hardware named by its code
    assert has(_rec('e', 'Customer bracket', 'C-77', source_override='customer'))
    # what Fusion fills in by itself is no number
    assert not has(_rec('f', 'Motor', 'Motor')) and not has(_rec('g', 'Motor', ''))
    assert not has(_rec('h', 'Motor', '2026-12-22-07-48-20-931')) and not has(_rec('i', 'Motor', '2026-12-22-07-48-20-931_2'))
    assert not has(_rec('j', 'Motor', 'SOLID')) and not has(_rec('k', 'Motor', 'Motor (1)'))
    assert not has(_rec('l', 'Motor', '', source_override='bought')) and not has(_rec('m', 'Lid', '', source_override='customer'))


def test_one_line_names_every_part_with_no_number_at_any_level():
    recs = [ROOT, _rec('a', 'PRT-0001 PLATE', 'PRT-0001', is_linked=True),
            _rec('b', 'Motor', '2026-12-22-07-48-20-931_1', is_linked=True),        # a piece of an imported STEP
            _rec('c', 'Gearbox', '', source_override='bought', is_linked=True),
            _rec('d', 'Bracket', '', is_linked=True),                               # Spark's own, never numbered
            _rec('e', 'Hidden cover', '', is_linked=True, hidden=True),
            _rec('f', 'Screw', fastener_pn='SSH-M5-16-SS'), _rec('g', 'Valve', '9452K12', is_linked=True)]
    lines = flow.vault_blockers({'records': recs})
    assert lines == ['4 parts have no part number: Motor, Gearbox, Bracket, Hidden cover. ' + flow.NO_NUMBER]


def test_every_one_is_named_however_many_and_a_name_used_twice_once():
    recs = [ROOT] + [_rec('p%d' % i, 'Part %d' % (i % 9), '', source_override='bought', is_linked=True) for i in range(12)]
    (line,) = flow.vault_blockers({'records': recs})
    assert line.startswith('9 parts have no part number: Part 0, Part 1, ') and 'Part 8. Every part needs' in line
    assert 'more' not in line


def test_a_fully_numbered_assembly_goes_and_the_design_itself_counts_too():
    ok = [ROOT, _rec('a', 'PRT-0001 PLATE', 'PRT-0001', is_linked=True), _rec('g', 'Valve', '9452K12', is_linked=True)]
    assert flow.vault_blockers({'records': ok}) == []
    alone = [_rec('r', 'Lid', '', is_root=True)]
    assert flow.vault_blockers({'records': alone}) == ['1 part has no part number: Lid. ' + flow.NO_NUMBER]


def test_no_row_goes_to_sparkcad_without_a_number(tmp_path):
    """The other half of the shared test: a child row the save would send blank is exactly a part unnumbered() names."""
    comps = [{'id': 'a', 'name': 'Motor', 'part_number': '2026-12-22-07-48-20-931', 'occurrences': ['Motor:1']},
             {'id': 'b', 'name': 'Valve', 'part_number': '9452K12', 'occurrences': ['Valve:1']},
             {'id': 'c', 'name': 'SHCS_M4x0.7x14_A2-70_SS', 'part_number': '', 'occurrences': ['S:1']}]
    rows = handover.children_from_sidecar({'components': comps})
    assert [r['part_number'] for r in rows] == ['', '9452K12', 'SHCS_M4x0.7x14_A2-70_SS']
    bare = part_numbers.unnumbered([_rec(c['id'], c['name'], c['part_number']) for c in comps])
    assert [r['id'] for r in bare] == ['a']
