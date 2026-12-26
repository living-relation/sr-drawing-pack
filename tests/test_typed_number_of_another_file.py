"""ADR-344: an engineer types a part number on a part inside the assembly, and another Fusion file has that number. Seen in work Fusion
2026-12-26 on made-up files: Fusion says nothing, shows the other file's description on the part, and SR Drawing went on with both."""
import types

import drawing_job
import lifecycle_fusion as lf
from fake_vault import FakeVault
from srdp_lifecycle import flow
from srdp_lifecycle import own_record as own
from test_own_record import Comp, pair, told, twice  # noqa: F401 - pair is a fixture
from test_rename_in_fusion import RenameSide, _finish, _open, dialog  # noqa: F401 - dialog is a fixture

NS = types.SimpleNamespace


def _assembly(cloud, **parts):
    """An assembly file with parts that live only inside it: {name: the file whose record the part uses, '' for its own}."""
    design = cloud.file('ASM', 'STAND', 'ASY-0070', 'STAND')
    root, occs = design.rootComponent, []
    for name, owner in parts.items():
        cloud.at[name] = cloud.at[owner] if owner else {'first': name, 'name': name, 'partNumber': 'PRT-01%02d' % len(occs), 'description': name}
        inside = Comp(cloud, name, name)
        inside.id = name
        inside.parentDesign = design
        inside.occurrences = NS(count=0)
        occs.append(NS(component=inside, isReferencedComponent=False, assemblyContext=None, name=name + ':1', fullPathName=name + ':1'))
    root.allOccurrences = root.occurrences = NS(count=len(occs), item=lambda i: occs[i])
    return design, {o.component.id: o.component for o in occs}


def _records(comps):
    return [{'id': 'root', 'is_root': True, 'in_file': True, 'part_number': 'ASY-0070'}] + [
        {'id': cid, 'in_file': True, 'part_number': c.partNumber} for cid, c in comps.items()]


def test_a_number_of_another_file_is_found_and_the_parts_own_are_not(pair):
    cloud = pair[0]
    cloud.file('OWNER', 'PLATE, OWNER ONE', 'PRT-0586', 'PLATE, OWNER ONE')
    design, comps = _assembly(cloud, REAR='OWNER', LEFT='', TWIN='LEFT')     # TWIN has the number of a part in this very file
    assert comps['REAR'].description == 'PLATE, OWNER ONE'
    assert lf.other_files(design, _records(comps)) == {'REAR': ['PRT-0586', 'PLATE, OWNER ONE']}
    cloud.down = True
    assert lf.other_files(design, _records(comps)) == {}        # the write asks again


def test_only_our_own_numbers_on_parts_in_this_file_cost_a_question(pair):
    cloud = pair[0]
    design, comps = _assembly(cloud, LEFT='', BOUGHT='')
    cloud.at['BOUGHT']['partNumber'] = '2966171'
    cloud.sent[:] = []
    lf.other_files(design, _records(comps) + [{'id': 'linked', 'in_file': False, 'part_number': 'PRT-0001'}])
    assert cloud.asked == ['LEFT']
    many, comps = _assembly(cloud, **{'P%d' % i: '' for i in range(own.MANY + 5)})
    cloud.sent[:], cloud.asked[:] = [], []
    lf.other_files(many, _records(comps))
    assert len(cloud.sent) == 2 and len(cloud.asked) == own.MANY + 5        # one question for many parts, not one each


def test_the_part_gets_its_own_number_and_loses_the_other_description_while_the_other_file_stays_as_it_is(pair):
    cloud = pair[0]
    owner = cloud.file('OWNER', 'PLATE, OWNER ONE', 'PRT-0586', 'PLATE, OWNER ONE')
    design, comps = _assembly(cloud, REAR='OWNER')
    known = {'REAR': ['PRT-0586', 'PLATE, OWNER ONE']}
    assert twice(cloud, lambda: lf.write_numbers(design, {'REAR': 'PRT-0640'}, known, anew=True)) == []
    assert (comps['REAR'].partNumber, comps['REAR'].description) == ('PRT-0640', '') and 'REAR' not in known     # read again
    assert told(owner) == ('PRT-0586', 'PLATE, OWNER ONE')
    new = {'name': 'PRT-0640 SHIM, EAST', 'number': 'PRT-0640', 'description': 'SHIM, EAST'}
    assert lf.rename_part(design, 'REAR', new, known) == []
    assert comps['REAR'].description == 'SHIM, EAST' and told(owner) == ('PRT-0586', 'PLATE, OWNER ONE')    # it went there on 2026-12-26


class TypedSide(RenameSide):
    """The bracket inside the frame has the number of another file, and with it that file's description."""
    anew = False

    def __init__(self, *a, **kw):
        RenameSide.__init__(self, *a, **kw)
        self.waits, self.pn = -1, {'r': 'ASY-0001', 'b': 'PRT-0586'}
        self.names = {'r': {'name': 'ASY-0001 FRAME', 'description': 'FRAME'}, 'b': {'name': 'Bracket', 'description': 'PLATE, OWNER ONE'}}

    def records(self):
        return [dict(r, in_file=True) for r in RenameSide.records(self)]

    def other_files(self, records):
        return {r['id']: ['PRT-0586', 'PLATE, OWNER ONE'] for r in records if r['part_number'] == 'PRT-0586'}

    def write_numbers(self, numbers, anew=False):
        self.anew = anew
        self.pn.update(numbers)
        if anew:
            self.names['b']['description'] = ''
        return []


def _click(tmp_path):
    vault = FakeVault(str(tmp_path / 'vault'))
    vault.reserve('ASY', 1, 'dan')
    vault.issued_numbers = lambda numbers: {n: True for n in numbers}
    side, state, work = TypedSide(tmp_path, client=vault), drawing_job.fresh_state(), str(tmp_path / 'work')
    while state['phase'] == 'prepare':
        state = drawing_job.step(state, work, side)
    return side, state, work


def test_the_window_offers_a_new_number_and_the_parts_own_words(tmp_path, dialog):
    side, state, work = _click(tmp_path)
    row, = [r for r in state['rows'] if r['id'] == 'b']
    assert (row['number'], row['description'], row['others_number']) == ('PRT-0001', 'BRACKET', 'PRT-0586')
    window, _answers = _open(dialog, state['rows'])
    assert window.commandInputs['state'].formattedText.startswith(
        'PRT-0586 is the number of the file "PLATE, OWNER ONE", so Bracket gets PRT-0001. Meant to be that part? Click Not now, delete it here and insert that file. ')
    data = _finish(drawing_job.answered(state, {r['id']: {'description': 'BRACKET, MOTOR'} for r in state['rows']}), work, side)
    assert [(r['part_number'], r['description']) for r in data['records']][1] == ('PRT-0001', 'BRACKET, MOTOR')
    line, = [t for t in flow.flags(data) if 'PRT-0586' in t]
    assert 'insert that file' in line and side.pn['b'] == 'PRT-0001'


def test_not_now_still_takes_the_other_number_and_words_off_and_the_save_asks_for_a_description(tmp_path):
    side, state, work = _click(tmp_path)
    data = _finish(drawing_job.answered(state, None), work, side)
    assert side.anew and side.pn['b'] == 'PRT-0001' and data['records'][1]['part_number'] == 'PRT-0001'
    assert any('escription' in t for t in flow.vault_blockers(data))
