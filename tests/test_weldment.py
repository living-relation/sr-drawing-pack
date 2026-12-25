"""Weldment drawings (ADR-161): the cut list read from the model, the tolerance block, notes, key and weld symbols."""
import pytest

from sheet2d import weldment as W
from sheet2d.annotate import block_text
from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, document_warnings, notes_with_auto, resolved_title

IN = 25.4
CUTS = {'UPRIGHT': {'length': 304.8, 'angles': [0.0, 45.0], 'shape': 'square_tube', 'dims': [38.1, 38.1, 3.048]},
        'GUSSET': {'shape': 'plate', 'dims': [4.7625]}}


def _assembly(units='in', views=True, material='Steel, A500'):
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    doc = execute(doc, 'set_drawing_units', {'units': units, 'source': 'fusion'})['document']
    rows = [{'component_name': n, 'part_number': 'WM-30%d' % i, 'description': n, 'material': material, 'qty': 1}
            for i, n in enumerate(('UPRIGHT', 'GUSSET'), 1)]
    if views:
        for vid, x, y, w, h in (('v_front', 16, 80, 169, 104), ('v_top', 16, 200, 169, 50), ('v_right', 201, 80, 50, 104),
                                ('v_trimetric', 283, 106, 117, 117)):
            doc = execute(doc, 'place_view', {'sheet': 's1', 'id': vid, 'x': x, 'y': y, 'w': w, 'h': h})['document']
    return execute(doc, 'bom_from_components', {'sheet': 's1', 'components': rows, 'replace': True,
                                                'anchor': 'bottom_left', 'continue_sheets': True})['document']


def _weldment(units='in', **kw):
    return execute(_assembly(units, **kw), 'weldment', {'on': True, 'cuts': CUTS})['document']


def _types(doc):
    return [(s['id'], e['type']) for s in doc['sheets'] for e in s['elements'] if e['type'] in ('notes', 'weld_key', 'weld')]


def test_the_cut_list_comes_from_the_model_and_replaces_the_bom_columns():
    doc = _weldment()
    heads, _w, _c, cells = W.table(doc['properties'])
    assert heads == ('ITEM', 'QTY', 'DESCRIPTION', 'MATERIAL / STOCK', 'LENGTH', 'ANGLE 1', 'ANGLE 2')
    rows = {r['name']: cells(r) for r in doc['bom']}
    assert rows['UPRIGHT'][3:] == ['SQ TUBE 1.500 x 1.500 x .120 WALL, Steel, A500', '12.00', '0°', '45°']
    assert rows['GUSSET'][3] == 'PL .188, Steel, A500' and rows['GUSSET'][4:] == ['-', '-', '-']
    d = DrawingDocument.from_dict(doc)
    assert resolved_title(d, d.sheets[0], 1, len(d.sheets))['material'] == 'SEE CUT LIST'
    assert doc['bom'] == _assembly()['bom']         # the BOM data itself does not change
    assert W.table(_assembly()['properties']) is None


def test_the_tolerance_block_follows_the_drawing_units():
    inch, mm = block_text(_weldment()['properties']), block_text(_weldment('mm')['properties'])
    assert inch.split('\n')[2:6] == ['  .X    ±.2', '  .XX   ±.08', '  .XXX  ±.039', '  ANGLES ±1°'] and 'INCHES' in inch
    assert mm.split('\n')[2:5] == ['  X     ±6', '  X.X   ±2.0', '  X.XX  ±1.00'] and 'MILLIMETERS' in mm and '13920' not in inch + mm


def test_marking_places_notes_and_key_on_free_paper_and_unmarking_takes_them_back():
    from sheet2d.layoutcheck import layout_warnings
    doc = _weldment()
    assert sorted(t for _s, t in _types(doc)) == ['notes', 'weld_key']
    assert layout_warnings(DrawingDocument.from_dict(doc)) == []
    roomy = _weldment(views=False)
    assert [s for s, _t in _types(roomy)] == ['s1', 's1'] and len(roomy['sheets']) == 1
    again = execute(doc, 'weldment', {'on': True, 'cuts': CUTS})['document']
    assert _types(again) == _types(doc)                     # nothing twice
    off = execute(doc, 'weldment', {'on': False})['document']
    assert _types(off) == [] and len(off['sheets']) == 1 and 'weldment' not in off['properties']


def test_notes_name_a_process_and_quality_only_when_given_and_keep_the_engineers_words():
    doc = _weldment()
    text = ' '.join(n['text'] for n in notes_with_auto(DrawingDocument.from_dict(doc)))
    assert not [t for t in ('4063', 'QUALITY', 'PIECE DRAWING', 'BOLTED') if t in text]          # handbuilt-cad rules 89, 91, 96
    doc = execute(doc, 'weldment', {'process': '141 TIG', 'quality': 'iso 10042-c'})['document']
    text = ' '.join(W.notes(doc['properties']))
    assert 'PROCESS NUMBERS PER ISO 4063 (141 = TIG). WELD QUALITY ISO 10042-C.' in text
    doc = execute(doc, 'weldment', {'notes': True, 'note': 'cut', 'text': ''})['document']
    doc = execute(doc, 'weldment', {'notes': True, 'note': None, 'text': 'GRIND FLUSH'})['document']
    assert 'CUT LIST' not in ' '.join(W.notes(doc['properties'])) and W.notes(doc['properties'])[-1] == 'GRIND FLUSH'
    doc = execute(doc, 'weldment', {'process': '', 'quality': ''})['document']
    assert '4063' not in ' '.join(W.notes(doc['properties'])) and 'QUALITY' not in ' '.join(W.notes(doc['properties']))


SYMBOL = {'sheet': 's1', 'x': 90.0, 'y': 140.0, 'ax': 60.0, 'ay': 90.0}


def test_a_weld_symbol_prints_its_size_letter_length_and_process():
    doc = execute(_weldment(), 'place_weld', dict(SYMBOL, size=0.125, side='both', count=3, length=1, gap=2, places=2))
    wid, doc = doc['result']['id'], doc['document']
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == wid)
    assert el['size'] == pytest.approx(0.125 * IN)
    assert W.texts(el, doc['properties']) == ('z.125', 'z.125', '3 x 1.00 (2.00)', '2 PL')
    given = execute(doc, 'weldment', {'process': '135'})['document']['properties']
    assert W.texts(el, given)[3] == '135 2 PL' and W.texts(dict(el, process='141'), given)[3] == '141 2 PL'
    assert W.texts(dict(el, places=None), doc['properties'])[3] == ''
    doc = execute(doc, 'move_weld', {'id': wid, 'kind': 'V', 'x': 100.0, 'letter': 's'})['document']
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == wid)
    assert el['x'] == 100.0 and el['ax'] == 60.0 and W.texts(el, doc['properties'])[0] == 's.125'
    doc = execute(doc, 'delete_weld', {'id': wid})['document']
    assert 'weld' not in [t for _s, t in _types(doc)]


@pytest.mark.parametrize('bad', [{}, {'size': -1}, {'size': 'nan'}, {'size': 0.1, 'letter': 'a'}, {'size': 0.1, 'kind': 'plug'},
                                 {'size': 0.1, 'count': 3}])
def test_a_weld_symbol_with_a_wrong_field_is_refused(bad):
    with pytest.raises(ValueError):
        execute(_weldment(), 'place_weld', dict(SYMBOL, **bad))


def test_a_throat_size_is_allowed_on_a_metric_drawing():
    doc = execute(_weldment('mm'), 'place_weld', dict(SYMBOL, size=3, letter='a'))['document']
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['type'] == 'weld')
    assert W.texts(el, doc['properties'])[0] == 'a3.0'


def test_weld_symbols_go_only_on_a_weldment():
    with pytest.raises(ValueError, match='weldment'):
        execute(_assembly(), 'place_weld', dict(SYMBOL, size=0.125))
    part = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    with pytest.raises(ValueError, match='no BOM'):
        execute(part, 'weldment', {'on': True})
    assert W.summary(DrawingDocument.from_dict(part)) is None


def test_the_drawing_check_asks_for_weld_symbols():
    doc = _weldment()
    assert any('no weld symbol' in w for w in document_warnings(DrawingDocument.from_dict(doc)))
    doc = execute(doc, 'place_weld', dict(SYMBOL, size=0.125))['document']
    assert not any('weld symbol' in w for w in document_warnings(DrawingDocument.from_dict(doc)))

def test_the_checks_tab_lists_what_the_weldment_leaves_open():
    """The engineer sees them in the editor, not only in the `check` command (go-live's look, 2026-12-25)."""
    from drawing_editor.session import Session

    def said(doc):
        return [t for t in Session(doc).scene()['model_checks'] if 'weld' in t]
    assert said(_weldment()) == ['This weldment has no weld symbol yet']
    assert said(execute(_weldment(), 'place_weld', dict(SYMBOL, size=0.125))['document']) == []
    assert said(_assembly()) == []


# ---- the pieces, measured on solids ----
def _solids():
    pytest.importorskip('OCP')
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec

    def box(*a):
        return BRepPrimAPI_MakeBox(gp_Pnt(*a[:3]), gp_Pnt(*a[3:])).Shape()

    def cut(a, b):
        return BRepAlgoAPI_Cut(a, b).Shape()

    def prism(pts, d):
        p = BRepBuilderAPI_MakePolygon()
        for q in pts:
            p.Add(gp_Pnt(*q))
        p.Close()
        return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(p.Wire()).Face(), gp_Vec(*d)).Shape()

    def cyl(r):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r, 200).Shape()
    tube = cut(box(0, 0, 0, 40, 40, 300), box(3, 3, -1, 37, 37, 301))
    return {
        'mitred': cut(tube, prism([(-1, -1, 259), (-1, -1, 301), (41, -1, 301)], (0, 42, 0))),
        'round': cut(cyl(20), cyl(17)), 'rod': cyl(10), 'bar': box(0, 0, 0, 30, 10, 200),
        'plate': cut(box(0, 0, 0, 500, 150, 6), box(20, 20, -1, 40, 40, 7)),
        'gusset': prism([(0, 0, 0), (0, 0, 50), (50, 0, 0)], (0, 5, 0)), 'block': box(0, 0, 0, 50, 40, 30),
        'screw': BRepAlgoAPI_Fuse(cyl(4), BRepPrimAPI_MakeCylinder(5.0, 5.0).Shape()).Shape(),
        'folded': cut(box(0, 0, 0, 200, 200, 40), box(2, 2, 2, 198, 201, 41)),
        'angle': cut(box(0, 0, 0, 40, 40, 300), box(4, 4, -1, 41, 41, 301)),
    }


def test_stock_length_and_cut_angles_are_read_from_the_solid():
    from vieweng.cutlist import cut_of
    got = {k: cut_of(s) for k, s in _solids().items()}
    assert got['mitred'] == {'length': 300.0, 'angles': [0.0, 45.0], 'shape': 'square_tube', 'dims': [40.0, 40.0, 3.0]}
    assert (got['round']['shape'], got['round']['dims'], got['round']['length']) == ('round_tube', [40.0, 3.0], 200.0)
    assert (got['rod']['shape'], got['rod']['dims']) == ('round_bar', [20.0])
    assert (got['bar']['shape'], got['bar']['dims']) == ('bar', [30.0, 10.0])
    assert (got['plate']['shape'], got['plate']['dims'], got['plate']['length']) == ('plate', [6.0, 150.0], 500.0)
    assert got['gusset'] == {'shape': 'plate', 'dims': [5.0]}           # a triangle is no mitred bar
    assert (got['angle']['shape'], got['angle']['dims']) == ('section', [40.0, 40.0, 4.0])
    assert got['block'] is None and got['screw'] is None and got['folded'] is None


def test_a_material_the_same_as_the_whole_design_still_prints_in_the_cut_list():
    """A steel frame in a steel design: Fusion cannot say the pieces' material was chosen (live frame, 2026-12-21)."""
    from sheet2d import bomlink
    from sheet2d.callouts import rollup_components
    comps = [{'component_name': 'UPRIGHT', 'description': 'UPRIGHT', 'material': '', 'mat_default': 'Steel', 'qty': 1},
             {'component_name': 'GUSSET', 'description': 'GUSSET', 'material': '', 'qty': 1}]
    doc = execute(_assembly(), 'bom_from_components', {'sheet': 's1', 'components': comps, 'replace': True})['document']
    doc = execute(doc, 'weldment', {'on': True, 'cuts': CUTS})['document']
    cells = W.table(doc['properties'])[3]
    assert [cells(r)[3] for r in doc['bom']] == ['SQ TUBE 1.500 x 1.500 x .120 WALL, Steel', 'PL .188']
    assert [r['mat'] for r in doc['bom']] == ['', '']           # the BOM keeps its rule
    said = ' '.join(W.warnings(DrawingDocument.from_dict(doc)))
    assert 'prints Steel for item 1, the same as the whole design' in said and 'no material in the cut list for item 2' in said
    d = DrawingDocument.from_dict(doc)
    comps[0].update(material='Aluminum 6061', mat_default='')
    bomlink.refresh(d, rollup_components(comps)[0])
    assert d.bom[0]['mat'] == 'Aluminum 6061' and 'mat_default' not in d.bom[0]


def test_a_fraction_of_an_inch_does_not_lose_its_last_digit_through_mm():
    from sheet2d.features import num
    assert [num(v * IN, 'in') for v in (.1875, .125, .4375)] == ['.188', '.125', '.438']


def test_an_assembly_whose_name_says_welded_is_suggested_and_never_turned_on():
    doc = _assembly()

    def why(**props):
        return W.summary(DrawingDocument.from_dict(dict(doc, properties=dict(doc['properties'], **props))))['suggested']
    assert why(title='FRAME, CART, WELDED') == 'the description says "WELDED"'
    assert why(title='FRAME', source='cart_frame_weldment.f3d') == 'the model file name says "weldment"'
    for name in ('PLATE, WELD NUT', 'CART, WELDING', 'FRAME, CART'):
        assert why(title=name, source='frame.f3d') == ''
    named = dict(doc, properties=dict(doc['properties'], title='FRAME, CART, WELDED'))
    hint = 'the description says "WELDED": turn on Welded assembly in the Sheet tab if it is welded'
    assert hint in document_warnings(DrawingDocument.from_dict(named))
    marked = DrawingDocument.from_dict(execute(named, 'weldment', {'on': True, 'cuts': CUTS})['document'])
    assert marked.properties.get('weldment') and hint not in document_warnings(marked)


def test_the_weld_table_numbers_the_welds_and_equal_welds_share_a_row():
    """ADR-221, handbuilt-cad DRAWING-RULES 103: W1, W2 in the tails, one row per kind of weld, QTY the places."""
    from sheet2d.render import render_sheets
    doc = _weldment()
    ids = []
    for more in (dict(size=0.125, places=2), dict(size=0.125, x=120.0), dict(size=0.25, side='both', count=3, length=1, gap=2)):
        out = execute(doc, 'place_weld', dict(SYMBOL, **more))
        doc = out['document']
        ids.append(out['result']['id'])
    d = DrawingDocument.from_dict(doc)
    assert W.weld_numbers(d) == {} and W.summary(d)['weld_table'] is False          # off until asked for
    el = next(e for s in doc['sheets'] for e in s['elements'] if e['id'] == ids[0])
    assert W.texts(el, W.props_of(d))[3] == '2 PL'
    doc = execute(doc, 'weldment', {'weld_table': True})['document']
    d = DrawingDocument.from_dict(doc)
    assert W.weld_numbers(d) == {ids[0]: 'W1', ids[1]: 'W1', ids[2]: 'W2'}
    assert W.weld_rows(d) == [['W1', 'FILLET', 'ARROW SIDE', 'z.125', 'FULL', '3', '-', '-', '-'],
                              ['W2', 'FILLET', 'BOTH SIDES', 'z.250', '3 x 1.00 (2.00)', '1', '-', '-', '-']]
    assert W.weld_rows(DrawingDocument.from_dict(execute(doc, 'weldment', {'process': '135'})['document']))[0][6] == '135'
    assert W.texts(el, W.props_of(d))[3] == 'W1'                  # the number stands for the process in the tail
    tables = [(s['id'], e) for s in doc['sheets'] for e in s['elements'] if e['type'] == 'weld_table']
    assert len(tables) == 1 and W.summary(d)['weld_table'] is True
    texts = [i[3] for sh in render_sheets(d) for i in sh.items if i[0] == 'tx']
    assert 'WELD TABLE' in texts and texts.count('W1') == 3 and 'BOTH SIDES' in texts       # two tails and the row
    assert [s['number'] for s in W.symbols(d, d.sheets[0])] == ['W1', 'W1', 'W2']
    doc = execute(doc, 'weldment', {'weld_table': False})['document']
    d = DrawingDocument.from_dict(doc)
    assert not [e for s in doc['sheets'] for e in s['elements'] if e['type'] == 'weld_table']
    assert W.texts(el, W.props_of(d))[3] == '2 PL'
    doc = execute(execute(doc, 'weldment', {'weld_table': True})['document'], 'weldment', {'on': False})['document']
    assert not [e for s in doc['sheets'] for e in s['elements'] if e['type'] in ('weld', 'weld_table')]


def test_a_groove_angle_or_root_gap_prints_in_the_weld_table_and_brings_it():
    """handbuilt-cad DRAWING-RULES 103 (ADR-223): ANGLE and ROOT GAP are table columns, never on the symbol."""
    doc = _weldment()
    kind = next(k for k in W.KINDS if k != 'fillet')
    doc = execute(doc, 'place_weld', dict(SYMBOL, size=0.125))['document']
    assert W.summary(DrawingDocument.from_dict(doc))['weld_table'] is False
    out = execute(doc, 'place_weld', dict(SYMBOL, kind=kind, size=0.25, x=140.0, angle=60, root_gap=0.06))
    d = DrawingDocument.from_dict(out['document'])
    assert W.summary(d)['weld_table'] is True                     # the table comes with the first angle or gap
    rows = W.weld_rows(d)
    assert rows[0][-2:] == ['-', '-'] and rows[1][-2:] == ['60\u00b0', '.060'] and len(W.WELD_HEADS) == len(W.WELD_COLS) == 9
    same = execute(out['document'], 'place_weld', dict(SYMBOL, kind=kind, size=0.25, x=160.0, angle=45, root_gap=0.06))
    assert len(W.weld_rows(DrawingDocument.from_dict(same['document']))) == 3       # another angle: another row
    with pytest.raises(ValueError):
        execute(doc, 'place_weld', dict(SYMBOL, angle=200))
