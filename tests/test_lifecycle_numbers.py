"""Get part numbers (lifecycle step 2, ADR-058, ADR-064): which components get a vault number, and of what kind."""
import pytest

from srdp_lifecycle import part_numbers as pn
from srdp_lifecycle.vault_client import VaultError, VaultRefused
from fake_vault import FakeVault


def rec(name, part_number='', **kw):
    base = dict(id=name, name=name, part_number=part_number, description='', material='', material_soft=False,
                is_root=False, has_children=False, source_override='', kind_override='')
    base.update(kw)
    return base


def test_vault_number_format():
    assert pn.is_vault_number('PRT-0001')
    assert pn.is_vault_number('ASY-12345')
    assert not pn.is_vault_number('PRT-001')
    assert not pn.is_vault_number('MFR-0001')      # ADR-064: no MFR / CUS kinds
    assert not pn.is_vault_number('prt-0001')
    assert not pn.is_vault_number(' PRT-0001x')
    assert pn.kind_of_number('WIR-0042') == 'WIR'
    assert pn.kind_of_number('91290A115') is None


def test_fusion_default_number_counts_as_blank():
    # Fusion fills partNumber with the component name when nobody typed one (sr-bom treats it the same way).
    assert pn.is_blank('', 'Bracket')
    assert pn.is_blank('  ', 'Bracket')
    assert pn.is_blank('Bracket', 'Bracket')
    assert not pn.is_blank('PRT-0003', 'Bracket')
    # New components get a creation time stamp as their part number (seen live in Fusion, 2026-11-30).
    assert pn.is_blank('2026-11-30-08-01-52-630', 'Plate')
    stamped = pn.classify(rec('Plate', '2026-11-30-08-01-52-630'))
    assert (stamped['source'], stamped['needs_number']) == ('made', True)
    assert not pn.is_blank('2026-11-30', 'Plate')                  # a typed date-like number is kept


def test_default_kind_from_tree_position():
    assert pn.default_kind(is_root=True, has_children=True) == 'ASY'
    assert pn.default_kind(is_root=False, has_children=True) == 'SUB'
    assert pn.default_kind(is_root=False, has_children=False) == 'PRT'
    assert pn.default_kind(is_root=True, has_children=False) == 'PRT'     # a single-part design


def test_classify_made_bought_customer():
    made = pn.classify(rec('Bracket'))
    assert (made['source'], made['kind'], made['needs_number']) == ('made', 'PRT', True)
    numbered = pn.classify(rec('Plate', 'SUB-0007'))
    assert (numbered['source'], numbered['kind'], numbered['needs_number']) == ('made', 'SUB', False)
    maker = pn.classify(rec('Shaft collar', '6435K13'))
    assert (maker['source'], maker['needs_number']) == ('bought', False)
    screw = pn.classify(rec('SHCS M3x8'))                      # hardware name rule, shared with the engine
    assert (screw['source'], screw['needs_number']) == ('bought', False)
    cable = pn.classify(rec('Loom', kind_override='CBL'))
    assert (cable['source'], cable['kind'], cable['needs_number']) == ('made', 'CBL', True)
    # no mark on a part can say made or bought: only its number does (ADR-232)
    assert pn.classify(rec('Bracket', '', source_override='bought'))['source'] == 'made'
    assert pn.classify(rec('Shaft collar', '6435K13', source_override='made'))['source'] == 'bought'


def test_plan_lists_only_made_blank_components():
    rows = pn.plan([rec('Top', is_root=True, has_children=True), rec('Bracket'), rec('Plate', 'PRT-0002'),
                    rec('Collar', '6435K13'), rec('Arm', has_children=True)])
    assert [(r['id'], r['kind']) for r in rows] == [('Top', 'ASY'), ('Bracket', 'PRT'), ('Arm', 'SUB')]


def test_request_numbers_one_call_per_kind(tmp_path):
    vault = FakeVault(str(tmp_path))
    rows = pn.plan([rec('Top', is_root=True, has_children=True), rec('A'), rec('B'), rec('Arm', has_children=True)])
    got = pn.request_numbers(rows, vault, user='dan')
    assert got == {'Top': 'ASY-0001', 'A': 'PRT-0001', 'B': 'PRT-0002', 'Arm': 'SUB-0001'}
    assert [c['kind'] for c in vault.calls] == ['ASY', 'PRT', 'SUB']
    again = pn.request_numbers(pn.plan([rec('C')]), vault, user='dan')
    assert again == {'C': 'PRT-0003'}                          # the counter moves on; nothing is reused


class ShortVault:
    def reserve(self, kind, count, user):
        return ['%s-0001' % kind]


class WrongKindVault:
    def reserve(self, kind, count, user):
        return ['ASY-%04d' % (i + 1) for i in range(count)]


class DuplicateVault:
    def reserve(self, kind, count, user):
        return ['%s-0001' % kind] * count


@pytest.mark.parametrize('vault', [ShortVault(), WrongKindVault(), DuplicateVault()])
def test_request_numbers_refuses_a_bad_answer(vault):
    rows = pn.plan([rec('A'), rec('B')])
    with pytest.raises(VaultError):
        pn.request_numbers(rows, vault, user='dan')


def test_request_numbers_without_a_vault_gives_nothing():
    rows = pn.plan([rec('A')])
    with pytest.raises(VaultError) as err:
        pn.request_numbers(rows, None, user='dan')
    assert err.value.taken == {}


class RefusesKind(FakeVault):
    """A real counter that says no to one kind, the way a vault can refuse a later call."""

    def __init__(self, folder, refused):
        FakeVault.__init__(self, folder)
        self.refused = refused

    def reserve(self, kind, count, user):
        if kind == self.refused:
            raise VaultRefused('the vault refused (HTTP 403): no %s numbers for dan' % kind, 403, 'forbidden')
        return FakeVault.reserve(self, kind, count, user)


def test_a_later_kind_refused_reports_the_numbers_already_taken(tmp_path):
    # ASY and PRT are taken (3 numbers over two calls), then SUB is refused.
    vault = RefusesKind(str(tmp_path), 'SUB')
    rows = pn.plan([rec('Top', is_root=True, has_children=True), rec('A'), rec('B'), rec('Arm', has_children=True)])
    with pytest.raises(VaultRefused) as err:                   # the vault's own error type is kept
        pn.request_numbers(rows, vault, user='dan')
    assert err.value.taken == {'Top': 'ASY-0001', 'A': 'PRT-0001', 'B': 'PRT-0002'}
    assert sorted(vault.issued()) == ['ASY-0001', 'PRT-0001', 'PRT-0002']     # really held in the vault


def test_the_first_kind_refused_has_nothing_taken(tmp_path):
    vault = RefusesKind(str(tmp_path), 'ASY')
    rows = pn.plan([rec('Top', is_root=True, has_children=True), rec('A')])
    with pytest.raises(VaultError) as err:
        pn.request_numbers(rows, vault, user='dan')
    assert err.value.taken == {} and vault.issued() == {}


def test_a_bad_answer_for_a_later_kind_reports_only_earlier_good_numbers(tmp_path):
    class ShortSub(FakeVault):
        def reserve(self, kind, count, user):
            got = FakeVault.reserve(self, kind, count, user)
            return got[:1] if kind == 'SUB' else got
    rows = pn.plan([rec('A'), rec('Arm', has_children=True), rec('Leg', has_children=True)])
    with pytest.raises(VaultError) as err:
        pn.request_numbers(rows, ShortSub(str(tmp_path)), user='dan')
    assert err.value.taken == {'A': 'PRT-0001'}


def test_a_number_that_the_fusion_hub_has_already_is_passed_over(tmp_path):
    """ADR-322: the live vault starts at 0001 while test files in the hub still have such numbers."""
    vault = FakeVault(str(tmp_path))
    rows = pn.plan([rec('A'), rec('B')])
    hub = {'PRT-0001', 'PRT-0003', 'PRT-0004'}
    assert sorted(pn.request_numbers(rows, vault, 'dan', used=hub.__contains__).values()) == ['PRT-0002', 'PRT-0005']
    with pytest.raises(VaultError, match='all in use in Fusion'):
        pn.request_numbers(rows, vault, 'dan', used=lambda n: True)
