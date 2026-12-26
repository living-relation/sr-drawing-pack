"""ADR-317 (Daniel 2026-12-24): a drawing's parts list has one row and one balloon for every sub-assembly that is its own file.
A drawing from before keeps its list until the engineer has seen the new one and says yes."""
import json
from types import SimpleNamespace as NS

import pytest

import fusion_read
import generate_sheet
from drawing_editor import bom_change
from sheet2d.callouts import rollup_components
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument
from sheet2d.partpick import bom_key_of, names_apart
from srdp_lifecycle import bom_list, flow

SCREW = 'M6 screw'
# (path, ids, box): a machine with a frame file (two legs, a bolt-on rail file and a screw in it), a loose leg and a screw
PARTS = [
    ('Frame:1+Leg:1', ['F', 'leg'], (0, 0, 0, 10, 10, 60)),
    ('Frame:1+Leg:2', ['F', 'leg'], (90, 0, 0, 100, 10, 60)),
    ('Frame:1+Rail set:1+Rail:1', ['F', 'S', 'rail'], (10, 0, 50, 90, 10, 60)),
    ('Frame:1+' + SCREW + ':1', ['F', 's1'], (45, -6, 52, 51, 0, 58)),
    ('Leg:3', ['leg'], (0, 40, 0, 10, 50, 60)),
    (SCREW + ':1', ['s2'], (2, 34, 20, 8, 40, 26)),
    ('Group:1+Cover:1', ['G', 'cover'], (40, 40, 0, 80, 44, 40)),
]


def _rec(cid, name, number, **more):
    return dict(dict(id=cid, name=name, fusion_name=name, part_number=number, description=name.upper(), material='Steel', is_root=False,
                     has_children=False, is_linked=True, solids=1), **more)


def _work(tmp_path, frames=1):
    parts = []
    for path, ids, box in PARTS:
        chain = path.split('+')
        for n in range(frames if chain[0] == 'Frame:1' else 1):
            step = box if not n else tuple(v + (200 if k % 3 == 0 else 0) for k, v in enumerate(box))
            occ = '+'.join(['Frame:%d' % (n + 1)] + chain[1:]) if chain[0] == 'Frame:1' else path
            parts.append({'occ': occ, 'name': chain[-1].split(':')[0], 'shown': True, 'pieces': 1, 'ids': ids, 'boxes': [step] * len(ids)})
    records = [_rec('top', 'Machine', 'ASY-0001', is_root=True, has_children=True, is_linked=False, solids=0),
               _rec('F', 'Frame', 'ASY-0002', has_children=True, solids=0), _rec('leg', 'Leg', 'PRT-0001'),
               _rec('S', 'Rail set', 'ASY-0003', has_children=True, solids=0), _rec('rail', 'Rail', 'PRT-0002'),
               _rec('s1', SCREW, '', fastener_pn='SHC-M6x20', is_linked=False), _rec('s2', SCREW, '', fastener_pn='SHC-M6x20', is_linked=False),
               _rec('G', 'Group', '', has_children=True, is_linked=False, solids=0), _rec('cover', 'Cover', 'PRT-0003', is_linked=False)]
    (tmp_path / 'occurrences.json').write_text(json.dumps({'document': 'Machine', 'parts': parts}))
    flow.write_work(str(tmp_path), {'records': records})
    return str(tmp_path)


def _said(rows):
    return [(r['pn'], r['qty'], bool(r.get('sub'))) for r in rows]


def test_a_sub_assembly_file_is_one_row_and_a_group_inside_the_file_is_not(tmp_path):
    bom, _tips = rollup_components(generate_sheet.model_bom_rows(_work(tmp_path)))
    assert _said(bom) == [('ASY-0002', 1, True), ('PRT-0001', 1, False), ('SHC-M6x20', 1, False), ('PRT-0003', 1, False)]
    assert bom[0]['desc'] == 'FRAME' and bom[0]['mat'] == ''            # no material of its own: its parts have theirs
    assert bom[0]['names'] == ['Frame', 'Leg', 'Rail set', 'Rail', SCREW]


def test_two_frames_are_two_of_one_row(tmp_path):
    bom, _tips = rollup_components(generate_sheet.model_bom_rows(_work(tmp_path, frames=2)))
    assert _said(bom)[0] == ('ASY-0002', 2, True) and _said(bom)[1:] == [('PRT-0001', 1, False), ('SHC-M6x20', 1, False), ('PRT-0003', 1, False)]


def test_the_same_rows_as_sr_bom(tmp_path):
    rows, _tips = rollup_components(generate_sheet.model_bom_rows(_work(tmp_path)))
    records = flow.load_work(str(tmp_path))['records']

    def node(cid, *children):
        return {'id': cid, 'children': list(children)}
    tree = bom_list.tidy([node('F', node('leg'), node('leg'), node('S', node('rail')), node('s1')), node('leg'), node('s2'), node('cover')], records)
    mine = bom_list.build_rows(tree)
    assert [(r['part_number'], r['qty'], r['material']) for r in mine] == [(r['pn'], r['qty'], r['mat']) for r in rows]


def test_a_part_that_only_sits_in_an_outer_file_keeps_its_material():
    outer, plate = _rec('o', 'Plate file', 'PRT-0009', has_children=True, solids=0, material='Default'), _rec('p', 'Body', '', is_linked=False)
    assert bom_list.material_with(outer, 'Default', {'p': 'Steel'}) == 'Steel'
    assert bom_list.tidy([{'id': 'o', 'children': [{'id': 'p', 'children': []}]}], [outer, plate])[0]['material'] == 'Steel'
    nuts = dict(outer, solids=1, material='Aluminum')                    # a plate with press-in nuts in it
    assert bom_list.material_with(nuts, 'Aluminum', {'n1': 'Steel', 'n2': 'Brass'}) == 'Aluminum'


def test_the_read_says_where_a_part_sits_that_is_loose_and_in_a_sub_assembly():
    def occ(name, cid, x, inside=None, linked=False):
        def point(*p):
            return NS(x=p[0], y=p[1], z=p[2])
        return NS(component=NS(id=cid, name=name), fullPathName=(inside.fullPathName + '+' if inside else '') + '%s:%d' % (name, x),
                  assemblyContext=inside, isReferencedComponent=linked, preciseBoundingBox=NS(minPoint=point(x, 0, 0), maxPoint=point(x + 1, 1, 2)))

    def read(*occs):
        chains = [fusion_read._chain(o) for o in occs]
        parts = [{'name': o.component.name, 'ids': [c.component.id for c in chain]} for o, chain in zip(occs, chains)]
        fusion_read._tell_apart(parts, chains)
        return ['boxes' in p for p in parts]
    frame, group = occ('Frame', 'F', 0, linked=True), occ('Group', 'G', 0)
    assert read(occ('Leg', 'leg', 1, frame, True), occ('Leg', 'leg', 3, linked=True), occ('Lid', 'l', 5)) == [True, True, False]
    assert read(occ('Leg', 'leg', 1, group), occ('Leg', 'leg', 3)) == [False, False]        # one row anyway


# ---- balloons, with the real model ----
@pytest.fixture(scope='module')
def step(tmp_path_factory):
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    path = str(tmp_path_factory.mktemp('sub') / 'machine.step')
    tp.write_step(path, [(BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape(), p.split('+')[-1].split(':')[0]) for p, _ids, b in PARTS])
    return path


def test_each_solid_finds_the_row_it_belongs_to(step, tmp_path):
    doc = DrawingDocument.from_dict(execute(None, 'bom_from_components', {'components': generate_sheet.model_bom_rows(_work(tmp_path))})['document'])
    names = names_apart(step, doc, [p.split('+')[-1].split(':')[0] for p, _ids, _b in PARTS])
    number = {r['key']: r['pn'] for r in doc.bom}
    assert [number[bom_key_of(doc, n)] for n in names] == ['ASY-0002'] * 4 + ['PRT-0001', 'SHC-M6x20', 'PRT-0003']


def _drawing(step, tmp_path):
    work = _work(tmp_path)
    data = flow.load_work(work)
    data.pop('folder', None)
    flow.write_work(work, dict(data, step=step))
    return work, generate_sheet.build_drawing(work)


def _numbers(doc):
    pn = {r['key']: r['pn'] for r in doc['bom']}
    return sorted(pn[e['bom_key']] for s in doc['sheets'] for e in s['elements'] if e['type'] == 'balloon')


def test_a_new_drawing_has_one_balloon_for_the_sub_assembly(step, tmp_path):
    _folder, doc = _drawing(step, tmp_path)
    assert doc['properties'][bom_change.TAKEN] is True
    assert _numbers(doc) == ['ASY-0002', 'PRT-0001', 'PRT-0003', 'SHC-M6x20']


@pytest.fixture
def old(step, tmp_path, monkeypatch):
    return _older(step, tmp_path, monkeypatch)


def _older(step, tmp_path, monkeypatch):
    """A drawing from before, that lists every part, open beside the read of its model."""
    from drawing_editor.session import Session
    real = generate_sheet.model_bom_rows
    with monkeypatch.context() as m:
        m.setattr(generate_sheet, 'model_bom_rows', lambda out, occ=None, by_file=True: real(out, occ, by_file=False))
        work, doc = _drawing(step, tmp_path)
    doc['properties'].pop(bom_change.TAKEN)
    doc['properties'].pop('first_explode', None)
    return Session(doc, step=step, path=str(tmp_path / 'machine.srdrawing'), work=flow.load_work(work))


def test_an_older_drawing_keeps_its_list_until_the_engineer_says_yes(old):
    assert old.scene()['bom_waits']
    before = json.dumps(old.doc, sort_keys=True)
    old._refresh_bom()
    assert json.dumps(old.doc, sort_keys=True) == before and old.scene()['bom_waits']
    assert _said(old.doc['bom']) == [('PRT-0001', 3, False), ('PRT-0002', 1, False), ('SHC-M6x20', 2, False), ('PRT-0003', 1, False)]
    got = old.command('bom_offer')
    assert json.dumps(old.doc, sort_keys=True) == before and not old.undo_stack
    assert [(r['number'], r['qty'], r['was'], r['sub']) for r in got['rows']] == [
        ('ASY-0002', 1, None, True), ('PRT-0001', 1, 3, False), ('SHC-M6x20', 1, 2, False), ('PRT-0003', 1, 1, False)]
    assert [r['number'] for r in got['gone']] == ['PRT-0002'] and got['before'] == 4


def test_yes_swaps_the_list_in_one_step_and_the_sub_assembly_takes_over_a_balloon(old):
    old._refresh_bom()
    assert 'PRT-0002' in _numbers(old.doc)
    old.command('take_bom')
    assert _said(old.doc['bom'])[0] == ('ASY-0002', 1, True) and [r['item'] for r in old.doc['bom']] == [1, 2, 3, 4]
    # the loose leg and screw keep one each, on their own piece
    assert _numbers(old.doc) == ['ASY-0002', 'PRT-0001', 'PRT-0003', 'SHC-M6x20']
    assert not old.scene()['bom_waits']
    assert old.scene()['bom_review'] == []
    with pytest.raises(ValueError):
        old.command('take_bom')
    old._refresh_bom()                                  # the next read keeps the new list
    assert _said(old.doc['bom'])[0] == ('ASY-0002', 1, True) and old.bom_note['added'] == 0
    old.command('undo')
    assert old.scene()['bom_waits'] and _said(old.doc['bom'])[0] == ('PRT-0001', 3, False)


def test_a_makers_number_typed_on_a_row_that_goes_is_said(old):
    old._refresh_bom()
    rail = next(r['key'] for r in old.doc['bom'] if r['pn'] == 'PRT-0002')
    old.command('edit_bom_mfr', {'key': rail, 'mfr': 'HGR20-R400'})
    assert [r['typed'] for r in old.command('bom_offer')['gone']] == ['HGR20-R400']


def test_a_bom_sheet_left_without_rows_goes():
    rows = [{'component_name': 'P%d' % i, 'description': 'P%d' % i, 'part_number': 'PRT-%04d' % i, 'qty': 1} for i in range(1, 121)]
    doc = execute(None, 'add_sheet', {'id': 's1'})['document']
    doc = execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'replace': True, 'anchor': 'above_title', 'continue_sheets': True})['document']
    assert len(doc['sheets']) > 1
    frame = [{'component_name': 'Frame', 'description': 'Frame', 'part_number': 'ASY-0002', 'qty': 1, 'names': ['Frame'] + ['P%d' % i for i in range(3, 121)], 'sub': True}]
    new, _said_so = bom_change.take(doc, frame + rows[:2])
    assert len(new['sheets']) == 1 and [r['pn'] for r in new['bom']] == ['ASY-0002', 'PRT-0001', 'PRT-0002']


# ---- exploded views and weldments ----
def test_an_exploded_view_keeps_the_sub_assembly_in_one_piece(monkeypatch):
    from drawing_editor import first_explode
    names = [p.split('+')[-1].split(':')[0] for p, _ids, _b in PARTS]
    rows = [{'component_name': 'Frame', 'part_number': 'ASY-0002', 'names': ['Frame', 'Leg'], 'qty': 1, 'sub': True},
            {'component_name': 'Cover', 'part_number': 'PRT-0003', 'qty': 1}]
    doc = execute(None, 'bom_from_components', {'components': rows})['document']
    paths = [['p%d' % i, []] for i in range(len(names))]
    plan = {'variants': [{'id': 'all', 'paths': paths}, {'id': 'parts', 'paths': paths}, {'id': 'g:1', 'label': 'Frame:1', 'paths': paths[:4], 'partIds': ['p0', 'p1', 'p2', 'p3']}]}
    monkeypatch.setattr(first_explode, 'names_apart', lambda _step, _doc, n: list(n))
    monkeypatch.setattr(first_explode, 'solid_boxes', lambda _glb: [((0, 0, 0), (1, 1, 1))] * len(names))
    ses = NS(doc=doc, step='x', explode=NS(plan=plan, copy={'names': names, 'glb': ''}))
    assert [(v['variant'], len(v['items'])) for v in first_explode._views(ses)] == [('all', 2)]
    for row in doc['bom']:
        row.pop('sub', None)
    assert [v['variant'] for v in first_explode._views(ses)] == ['parts']


def test_a_sub_assembly_in_a_weldment_has_no_stock_of_one_of_its_pieces():
    from sheet2d import weldment
    tube = {'shape': 'tube', 'dims': [25.4, 25.4, 2.1], 'length': 400.0}
    props = {weldment.KEY: {'material': 'steel', 'notes': {}, 'cuts': {'Leg': tube, 'Rail': dict(tube, length=80.0)}}}
    assert weldment.cut_row(props, {'names': ['Frame', 'Leg', 'Rail'], 'sub': True})['length'] is None
    assert weldment.cut_row(props, {'names': ['Leg file', 'Leg'], 'sub': True})['length'] == 400.0


# ---- the exploded view of a drawing from before ----
def _parts_plan(ses, *more):
    """The page's plan: every part moves up by its number; with one-piece sub-assemblies when it was told of any."""
    box = ses.scene()['explode']
    paths = [['p%d' % i, [[0, 0, 40.0 * i]]] for i in range(box['parts'])]
    held = {p for w in box['whole'] for p in w['parts']}
    none = {'lines': {'simple': [], 'all': []}, 'holds': [], 'partIds': None}
    variants = [dict(none, id='all', label='Exploded', paths=[[p, [] if p in held else s] for p, s in paths],
                     blocks=[{'id': w['id'], 'partIds': w['parts']} for w in box['whole']])]
    if held:
        variants.append(dict(none, id='parts', label='Exploded, every part', paths=paths, blocks=[]))
    return {'plan': {'version': 1, 'model': 'k', 'parts': box['parts'], 'variants': variants, 'whole': box['whole']}}


@pytest.fixture
def tree_step(tmp_path_factory):
    """The machine with its frame as a sub-assembly in the STEP."""
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    path, made = str(tmp_path_factory.mktemp('tree') / 'machine.step'), []
    for p, _ids, b in PARTS:
        made.append((p.split('+')[-1].split(':')[0], BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape()))
    tp.write_tree(path, [('Frame', made[:2] + [('Rail set', made[2:3])] + made[3:4])] + made[4:6] + [('Group', made[6:])])
    return path


def _exploded(ses):
    return [e for s in ses.doc['sheets'] for e in s['elements'] if e.get('kind') == 'exploded']


def test_the_exploded_view_of_an_older_drawing_keeps_the_frame_whole_once_the_list_does(tree_step, tmp_path, monkeypatch):
    from drawing_editor import explode_panel
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    ses = _older(tree_step, tmp_path, monkeypatch)
    ses.doc['properties']['first_explode'] = True
    ses.new_list = None                                             # the version before knew no sub-assemblies
    ses.explode.start(wait=True)
    assert ses.scene()['explode']['whole'] == []
    ses.command('explode_plan', _parts_plan(ses))                   # so every part is apart
    view, = _exploded(ses)
    assert view['label'] == explode_panel.LABEL and view['explode']['variant'] == 'all' and not view['explode']['blocks']
    ses._refresh_bom()
    box = ses.scene()['explode']
    assert box['whole'] == [{'id': box['whole'][0]['id'], 'parts': ['p0', 'p1', 'p2', 'p3']}] and not box['planned']
    ses.command('explode_plan', _parts_plan(ses))                   # the page plans again
    assert ses.scene()['explode']['planned']
    view['explode']['step'] = 'an older model'                      # the model changed: the list still has every part, so has the view
    ses.command('replan_exploded')
    view, = _exploded(ses)
    assert view['explode']['variant'] == 'parts' and not view['explode']['blocks'] and view['explode']['moves']['3'] == [0, 0, 120.0]
    before = json.dumps(ses.doc, sort_keys=True)
    ses.command('take_bom')
    view, = _exploded(ses)
    assert view['label'] == explode_panel.LABEL and view['explode']['variant'] == 'all'
    assert [view['explode']['moves'][str(i)] for i in range(5)] == [[0, 0, 0]] * 4 + [[0, 0, 160.0]]
    assert ses.scene()['explode']['planned']                        # the same sub-assemblies: nothing to plan again
    ses.command('undo')
    assert json.dumps(ses.doc, sort_keys=True) == before and _exploded(ses)[0]['explode']['variant'] == 'parts'


@pytest.mark.parametrize('rebuilt', [False, True])
def test_the_new_list_taken_before_the_page_has_planned_still_changes_the_exploded_view(tree_step, tmp_path, monkeypatch, rebuilt):
    # tried live 2026-12-25: "Use the new list" clicked within 2 seconds left the frame's screw pulled out, without a word
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    ses = _older(tree_step, tmp_path, monkeypatch)
    ses.doc['properties']['first_explode'] = True
    ses.explode.start(wait=True)
    ses.command('explode_plan', _parts_plan(ses))
    view, = _exploded(ses)
    view['explode'].update(variant='all', blocks=[], moves={str(i): [0, 0, 40.0 * i] for i in range(8)})
    before, steps = json.dumps(ses.doc, sort_keys=True), len(ses.undo_stack)
    ses.explode.start(wait=True)                                    # the Rebuild: the page has to plan again
    assert not ses.explode.planned() and ses.scene()['explode']['stale'] == []
    ses.command('take_bom')
    assert _exploded(ses)[0]['explode']['blocks'] == []             # no plan yet
    if rebuilt:                                                     # a drawing left like this: the next Rebuild puts it right
        ses.rebuild_from = None
        ses.explode.start(wait=True)
    ses.command('explode_plan', _parts_plan(ses))
    assert ses.scene()['explode']['stale'] == [view['id']]          # the page asks for the new plan by itself
    ses.command('replan_exploded')
    now, = _exploded(ses)
    assert [now['explode']['moves'][str(i)] for i in range(5)] == [[0, 0, 0]] * 4 + [[0, 0, 160.0]]
    assert ses.scene()['explode']['stale'] == [] and len(ses.undo_stack) == steps + (2 if rebuilt else 1)
    for _ in range(len(ses.undo_stack) - steps):
        ses.command('undo')
    assert json.dumps(ses.doc, sort_keys=True) == before and ses.scene()['explode']['stale'] == []


def test_steps_the_engineer_changed_stay_when_the_list_is_taken(tree_step, tmp_path, monkeypatch):
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))
    ses = _older(tree_step, tmp_path, monkeypatch)
    ses.doc['properties']['first_explode'] = True
    ses.explode.start(wait=True)
    ses.command('explode_plan', _parts_plan(ses))
    ses._refresh_bom()
    ses.command('explode_plan', _parts_plan(ses))
    _exploded(ses)[0]['explode']['edited'] = {'1': 'Leg'}
    was = json.dumps(_exploded(ses)[0]['explode'], sort_keys=True)
    ses.command('take_bom')
    assert json.dumps(_exploded(ses)[0]['explode'], sort_keys=True) == was and ses.scene()['explode']['stale'] == []


def test_a_drawing_made_before_the_split_gives_the_new_file_its_balloon_and_its_title(tmp_path, monkeypatch):
    # seen in work Fusion 2026-12-25: a drawing was open, then its two inside units became files with new descriptions
    pytest.importorskip('OCP')
    pytest.importorskip('vtk')
    import thread_parts as tp
    from drawing_editor.session import Session
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from sheet2d.drawingfile import model_fingerprint, step_fingerprint
    planner = tmp_path / 'explode-planner.js'
    planner.write_text('// test stand-in\n')
    monkeypatch.setenv('SRDP_EXPLODE_PLANNER', str(planner))
    monkeypatch.setenv('SRDP_CACHE', str(tmp_path / 'cache'))

    def read(folder, unit, desc, linked):
        """The machine as Fusion gives it while its frame is called `unit`."""
        out = tmp_path / folder
        out.mkdir()
        made = [('Rail' if 'Rail:' in p else p.split('+')[-1].split(':')[0], BRepPrimAPI_MakeBox(gp_Pnt(*b[:3]), gp_Pnt(*b[3:])).Shape()) for p, _i, b in PARTS]
        path = str(out / 'machine.step')
        tp.write_tree(path, [(unit, made[:4])] + made[4:])
        _work(out)
        text = (out / 'occurrences.json').read_text().replace('Frame:', unit + ':')
        (out / 'occurrences.json').write_text(text)
        data = flow.load_work(str(out))
        data.pop('folder', None)
        for rec in data['records']:
            if rec['id'] == 'F':
                rec.update(name=unit, fusion_name=unit, description=desc, is_linked=linked)
            rec['is_linked'] = rec['is_linked'] and rec['id'] != 'S'
        flow.write_work(str(out), dict(data, step=path))
        return str(out), path

    def plan(ses, unit):
        got = _parts_plan(ses)
        paths = got['plan']['variants'][0]['paths'][:4]
        got['plan']['variants'].append({'id': 'g:sub:n.1', 'label': 'Exploded: %s:1' % unit, 'paths': paths, 'partIds': ['p0', 'p1', 'p2', 'p3'],
                                        'lines': {'simple': [], 'all': []}, 'holds': [], 'blocks': []})
        return got
    work, step = read('before', 'Unit', 'UNIT', False)
    ses = Session(generate_sheet.build_drawing(work), step=step, path=str(tmp_path / 'machine.srdrawing'), work=flow.load_work(work))
    ses.source = {'step_name': 'machine.step', 'step_sha256': step_fingerprint(step), 'model_sha256': model_fingerprint(step)}
    ses.explode.start(wait=True)
    ses.command('explode_plan', plan(ses, 'Unit'))
    assert not any(row.get('sub') for row in ses.doc['bom'])
    for place in ((60, 60), (300, 60)):
        ses.command('place_exploded_view', {'variant': 'g:sub:n.1', 'x': place[0], 'y': place[1]})
    mine = [e for e in _exploded(ses) if e['explode']['variant'] == 'g:sub:n.1']
    assert len(mine) >= 2 and {e['label'] for e in mine} == {'Exploded: Unit'}
    typed = mine[-1]['id']
    next(e for e in _exploded(ses) if e['id'] == typed)['label'] = 'Exploded: my own'

    work, step = read('after', 'ASY-0002 FRAME, UPPER', 'FRAME, UPPER', True)
    ses.step, ses.model_read, ses.read_work = step, work, flow.load_work(work)
    ses._follow_model()
    ses.explode.start(wait=True)
    assert not ses.model_changed() and 'ASY-0002' not in _numbers(ses.doc)
    ses.command('explode_plan', plan(ses, 'ASY-0002 FRAME, UPPER'))
    assert _numbers(ses.doc).count('ASY-0002') == 1
    labels = {e['id']: e['label'] for e in _exploded(ses) if e['explode']['variant'] == 'g:sub:n.1'}
    assert labels.pop(typed) == 'Exploded: my own' and set(labels.values()) == {'Exploded: FRAME, UPPER'}
