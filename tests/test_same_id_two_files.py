"""ADR-310: a file made with Save As keeps the component ids of the file it came from. Two such files in one assembly are two parts:
each has its own row, its own number and its own shape (found on a real machine: three uprights showed one id)."""
import filecmp
import json
import os
from types import SimpleNamespace as NS

import fusion_read
import lifecycle_fusion as lf
from srdp_lifecycle.lost_parts import lost_parts
from srdp_lifecycle.part_ids import ids_in
from test_addin_own_common import ROOT


class _Items(list):
    count = property(len)

    def item(self, i):
        return self[i]


NONE = _Items()
FEATURES = NS(threadFeatures=NONE, rectangularPatternFeatures=NONE, circularPatternFeatures=NONE, pathPatternFeatures=NONE,
              mirrorFeatures=NONE)


def _comp(cid, name, number, file, *inside, bodies=1):
    """A component as Fusion shows it. file: the design file it lives in, None before the first save."""
    comp = NS(id=cid, name=name, partNumber=number, description=name, material=NS(name='Steel, Mild'), occurrences=_Items(inside),
              bRepBodies=_Items([NS(name='Body1', isLightBulbOn=True, isVisible=True, volume=1.0, area=6.0, material=None)] * bodies),
              attributes=NS(itemByName=lambda *a: None, count=0, item=None, add=lambda *a: None), features=FEATURES)
    comp.parentDesign = NS(rootComponent=comp, parentDocument=NS(
        name=name, isSaved=file is not None, dataFile=NS(id='urn:adsk.wipprod:dm.lineage:' + file, name=name) if file else None))
    return comp


def _occ(comp, name, linked=True):
    return NS(component=comp, name=name, fullPathName=name, isReferencedComponent=linked, assemblyContext=None,
              isLightBulbOn=True, isVisible=True, transform2=NS(asArray=lambda: [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]))


def _machine(file='HOST'):
    """An assembly with a post, a Save As copy of the post (used twice), a bracket of its own, and a linked file that shows the
    assembly's own id because the assembly was made from it."""
    post = _comp('u', 'POST, LEFT', 'PRT-0001', 'POST')
    copy = _comp('u', 'POST, RIGHT', 'PRT-0002', 'COPY')
    base = _comp('r', 'BASE', 'PRT-0003', 'BASE')
    own = _comp('b', 'BRACKET', 'PRT-0004', file)
    occs = [_occ(post, 'POST, LEFT:1'), _occ(copy, 'POST, RIGHT:1'), _occ(copy, 'POST, RIGHT:2'), _occ(base, 'BASE:1'),
            _occ(own, 'BRACKET:1', linked=False)]
    root = _comp('r', 'FRAME', 'ASY-0001', file, *occs, bodies=0)
    root.allOccurrences = root.occurrences
    return root.parentDesign


NUMBERS = {'r': 'ASY-0001', 'u@POST': 'PRT-0001', 'u@COPY': 'PRT-0002', 'r@BASE': 'PRT-0003', 'b': 'PRT-0004'}


def test_two_files_that_show_one_id_are_two_parts():
    for file in ('HOST', None):             # the ids stay the same through the assembly's first save
        recs = lf.component_records(_machine(file))
        assert {r['id']: r['part_number'] for r in recs} == NUMBERS
        assert [r['id'] for r in recs if r['is_root']] == ['r'] and [r['id'] for r in recs if r['in_file']] == ['r', 'b']


def test_the_slow_fields_are_kept_for_each_file_by_itself():
    known, design = {}, _machine()
    assert lf.read_some(design, known) == (5, 5)
    assert {cid: fields[0] for cid, fields in known.items()} == NUMBERS


def test_a_number_goes_to_the_file_it_is_for():
    design = _machine()
    assert lf.write_numbers(design, {'u@COPY': 'PRT-0009', 'r@BASE': 'PRT-0010'}) == []
    assert {cid: c.partNumber for cid, c in lf.components_by_id(design).items()} == dict(NUMBERS, **{'u@COPY': 'PRT-0009', 'r@BASE': 'PRT-0010'})


def test_the_drawing_reads_each_files_own_shape(tmp_path, monkeypatch):
    design = _machine()
    monkeypatch.setattr(fusion_read, '_design', lambda: (design.parentDocument, design))
    fusion_read.list_step(str(tmp_path))
    data = json.loads((tmp_path / 'occurrences.json').read_text())
    assert [b['key'] for b in data['bodies']] == ['u@POST#0', 'u@COPY#0', 'r@BASE#0', 'b#0']
    assert [p['ids'][-1] for p in data['parts']] == ['u@POST', 'u@COPY', 'u@COPY', 'r@BASE', 'b']


def test_a_deleted_part_inside_a_copy_is_counted_where_it_is():
    class Gone(object):
        name = 'SCREW:1'

        @property
        def component(self):
            raise RuntimeError('unavailable')
    whole, copy = _comp('p', 'PLATE', '', 'A'), _comp('p', 'PLATE COPY', '', 'B', Gone())
    root = _comp('r', 'BOX', '', 'HOST', _occ(whole, 'PLATE:1'), _occ(copy, 'PLATE COPY:1'))
    assert lost_parts(root) == [{'part': 'SCREW', 'within': 'PLATE COPY', 'count': 1}]


def test_a_design_whose_file_cannot_be_read_keeps_fusions_ids():
    assert ids_in(NS(id='r'))(NS(id='x')) == 'x'


def test_sr_export_carries_the_same_check():
    assert filecmp.cmp(os.path.join(ROOT, 'SRExport', 'part_ids.py'),
                       os.path.join(ROOT, 'SRDrawing', 'srdp_lifecycle', 'part_ids.py'), shallow=False)
