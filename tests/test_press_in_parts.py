"""Press-in parts on a sheet metal drawing, and a slanted bend line placed by both ends (ADR-266, handbuilt-cad DRAWING-RULES
81, 86b and 99)."""
import json
import os
import subprocess
import sys

import pytest

from sheet2d import pressin as P
from sheet2d import sheetmetal as SM
from sheet2d.annotate import hole_callout_lines
from sheet2d.commands import execute
from sheet_metal_sample import IN, drawing, facts
from test_sheet_metal import _texts

HERE = os.path.dirname(os.path.abspath(__file__))
NUT = 'S-M4-1ZI'


def _facts(d=5.41, **over):
    """The sample bracket with its four .201 holes made for an M4 clinch nut."""
    f = facts(**over)
    for lp in f['flat']['loops']:
        e = lp['edges'][0]
        if e['kind'] == 'circle' and abs(e['r'] - .1005 * IN) < 1e-6:
            e['r'] = d / 2
    return f


def _same_side(doc):
    """No bent model comes with the sample: the engineer says which side its flat pattern shows (ADR-274)."""
    return execute(doc, 'sheet_metal', {'key': 'flat_side', 'value': 'same'})['document']


def _drawing(units='in', d=5.41, side='near', pn=NUT, **over):
    doc = _same_side(execute(drawing(units), 'sheet_metal', {'facts': _facts(d, **over)})['document'])
    return execute(doc, 'sheet_metal', {'hardware': {'d': d, 'pn': pn, 'side': side}})['document'] if pn else doc


def _summary(doc):
    return SM.summary(doc['properties'])


def test_only_parts_made_for_the_hole_and_this_sheet_are_offered():
    row, = _summary(_drawing(pn=None))['hardware']
    names = [o[0] for o in row['options']]
    assert (row['count'], row['pn']) == (4, None) and NUT in names
    assert 'S-M4-2ZI' in names                                  # made for 1.4 mm and thicker, and the sheet is 1.52
    assert not [n for n in names if '-M3-' in n]
    assert _summary(drawing())['hardware'] == []                # .201 holes: nothing is made for them


@pytest.mark.parametrize('units, says', [('in', '4X \u2300.213 +.003/-.000 THRU, H1'), ('mm', '4X \u23005.41 +0.08/-0.00 THRU, H1')])
def test_the_flat_pattern_prints_the_makers_hole_and_the_table(units, says):
    texts = '\n'.join(_texts(_drawing(units, side='far')))
    assert 'CLINCH HARDWARE' in texts and NUT in texts and 'SELF-CLINCHING NUT, M4 X 0.7' in texts and 'FAR' in texts
    st = SM.state(_drawing(units, side='far')['properties'])
    from sheet2d.flatsheet import hole_groups
    assert says in ['%dX %s' % (len(c), n) for _l, n, c in hole_groups(st)]


def test_the_formed_part_gives_that_hole_the_same_size():
    props = _drawing()['properties']
    plain = {'dia': 5.41, 'through': True}
    assert hole_callout_lines({'feature': plain, 'count': 4}, None, props) == ['4X \u2300.213 +.003/-.000 THRU, H1']
    assert 'H1' not in hole_callout_lines({'feature': dict(plain, csk=(8, 90)), 'count': 1}, None, props)[0]
    assert 'H1' not in hole_callout_lines({'feature': plain, 'tol': {'kind': 'pm', 'value': .01}}, None, props)[0]
    assert 'CLINCH HARDWARE (H1)' in ' '.join(SM.part_notes(props))


def test_no_press_in_part_changes_nothing():
    a, b = _drawing(pn=None), _drawing()
    b = execute(b, 'sheet_metal', {'hardware': {'d': 5.41, 'pn': None}})['document']
    assert _texts(a) == _texts(b) and SM.part_notes(a['properties']) == SM.part_notes(b['properties'])


def test_a_model_that_misses_the_makers_limit_is_a_problem_nobody_can_accept():
    f = _facts()
    f['flat']['loops'][1]['edges'][0]['c'][1] = 6.0             # PEM: 6.9 mm at least from the hole's center to the edge
    doc = execute(_drawing(), 'sheet_metal', {'facts': f})['document']
    s = _summary(doc)
    i = next(i for i, p in enumerate(s['problems']) if NUT in p)
    assert s['can_accept'][i] is None and s['problems'][i].startswith('HOLE CENTER FOR %s TOO CLOSE TO THE EDGE' % NUT)
    assert any(NUT in w and 'too close to the edge' in w for w in SM.warnings(doc['properties']))
    st = SM.state(doc['properties'])
    where = next(p for p in st['problems'] if p.get('maker'))
    with pytest.raises(ValueError):
        execute(doc, 'accept_limit', {'check': SM._check(where), 'where': where['where'], 'by': 'DG', 'reason': 'ok'})


def test_a_hole_that_changed_size_is_said_and_can_be_taken_off():
    doc = execute(_drawing(), 'sheet_metal', {'facts': _facts(5.0)})['document']
    s = _summary(doc)
    assert any('NO \u2300.213 +.003/-.000 HOLE FOR %s' % NUT in p for p in s['problems'])
    lost = s['hardware'][-1]
    assert (lost['d'], lost['pn']) == (None, NUT)
    doc = execute(doc, 'sheet_metal', {'hardware': {'d': None, 'was': NUT, 'pn': ''}})['document']
    assert not any(NUT in p for p in _summary(doc)['problems'])


def test_a_thin_sheet_and_a_wrong_part_are_refused_or_flagged():
    with pytest.raises(ValueError):
        _drawing(pn='S-M3-1ZI')
    doc = execute(_drawing(), 'sheet_metal', {'facts': _facts(thickness=.032 * IN, material='Aluminum 5052-H32')})['document']
    assert any('SHEET IS TOO THIN FOR %s' % NUT in p for p in _summary(doc)['problems'])


def test_stainless_sheet_gets_the_hardness_line():
    doc = _drawing(material='Stainless Steel 304')
    assert any('HRB 80' in w for w in SM.warnings(doc['properties']))
    assert not any('HRB' in w for w in SM.warnings(_drawing()['properties']))


def test_the_part_numbers_come_from_sr_fasteners_catalog():
    code = ("import sys; sys.path.insert(0, 'tools/srfastener'); import build_catalog as b; sys.stdout.write(b.pressin_json())")
    root = os.path.join(HERE, '..')
    made = subprocess.run([sys.executable, '-c', code], cwd=root, capture_output=True, text=True, encoding='utf-8', check=True,
                          env=dict(os.environ, PYTHONIOENCODING='utf-8')).stdout
    with open(P.DATA, encoding='utf-8') as f:
        assert json.loads(made) == json.load(f)
    assert all(r['source'] and r['hole'] and r['min_t'] and r['min_edge'] for r in P.table())
    assert len({r['pn'] for r in P.table()}) == len(P.table())


def test_a_slanted_bend_line_is_placed_by_both_ends():
    f = facts()
    f['flat']['bends'].append({'p0': [70.0, 10.0], 'p1': [100.0, 30.0], 'up': True, 'angle': 30.0})
    doc = execute(drawing('mm'), 'sheet_metal', {'facts': f})['document']
    texts = _texts(doc)
    assert {'70.00 B4 LEFT', '100.00 B4 RIGHT', '10.00 B4 LEFT', '30.00 B4 RIGHT'} <= set(texts)
    assert not any('by hand' in w for w in SM.warnings(doc['properties']))
    for mark in ('bend_names', 'bend_ends'):
        if mark == 'bend_ends':
            assert {'70.0', '100.0', '10.0', '30.0'} <= set(_texts(doc))         # issued between ADR-266 and ADR-273
        del doc['properties']['sheet_metal'][mark]           # saved by an older version: it looks as it was issued
    assert not {'70.0', '100.0'} & set(_texts(doc)) and any('by hand' in w for w in SM.warnings(doc['properties']))


def test_the_editor_lists_the_choice_and_takes_it():
    from drawing_editor.session import Session
    ses = Session(_drawing(pn=None))
    assert ses.scene()['sheet_metal']['hardware'][0]['pn'] is None
    ses.command('sheet_metal', {'hardware': {'d': 5.41, 'was': None, 'pn': NUT, 'side': ''}})
    now = ses.scene()['sheet_metal']['hardware'][0]
    assert now['pn'] == NUT and not now['side']
    with open(os.path.join(HERE, '..', 'SRDrawing', 'drawing_editor', 'static', 'editor.js'), encoding='utf-8') as f:
        assert 'function smHardware(' in f.read()


# ---------------------------------------------------------------- the face the flat pattern shows (ADR-270)
def _over(flat):
    """The same blank seen from its other face, as Fusion may show it: mirrored, with each bend the other way."""
    def p(q):
        return [-q[0], q[1]]
    edges = [[dict(e, **{k: p(e[k]) for k in ('a', 'b', 'c') if k in e}) for e in lp['edges']] for lp in flat['loops']]
    return {'loops': [dict(lp, edges=e) for lp, e in zip(flat['loops'], edges)],
            'bends': [dict(b, p0=p(b['p0']), p1=p(b['p1']), up=not b['up']) for b in flat['bends']]}


def _turned(flat):
    def p(q):
        return [-q[1], q[0]]
    edges = [[dict(e, **{k: p(e[k]) for k in ('a', 'b', 'c') if k in e}) for e in lp['edges']] for lp in flat['loops']]
    return {'loops': [dict(lp, edges=e) for lp, e in zip(flat['loops'], edges)],
            'bends': [dict(b, p0=p(b['p0']), p1=p(b['p1'])) for b in flat['bends']]}


def _side(doc):
    row, = _summary(doc)['hardware']
    return row['side']


def _again(doc, flat):
    return _same_side(execute(doc, 'sheet_metal', {'facts': dict(_facts(), flat=flat)})['document'])


def test_the_side_turns_over_with_the_flat_pattern():
    flat = _facts()['flat']
    assert _side(_again(_drawing(), _turned(flat))) == 'NEAR'
    doc = _again(_drawing(), _over(flat))
    assert _side(doc) == 'FAR' and 'FAR' in _texts(doc) and _side(_again(doc, _turned(flat))) == 'NEAR'
    assert _side(_again(_drawing(side='far'), _over(flat))) == 'NEAR'
    doc = execute(doc, 'sheet_metal', {'hardware': {'d': 5.41, 'pn': NUT, 'side': 'near'}})['document']     # the engineer says it
    assert _side(doc) == 'NEAR' and _side(_again(doc, _over(flat))) == 'NEAR'


def test_a_new_part_starts_with_its_side_not_answered():
    doc = execute(_drawing(pn=None), 'sheet_metal', {'hardware': {'d': 5.41, 'pn': NUT}})['document']
    assert _side(doc) is None and '?' in _texts(doc) and any('which face' in p for p in SM.release_problems(doc['properties']))


def test_a_side_nobody_can_tell_is_asked_again():
    other = _over(_facts()['flat'])
    other['loops'][1]['edges'][0]['c'][1] += 3.0                 # the model changed too, and no bent model to go by
    doc = _again(_drawing(), other)
    assert _side(doc) is None and '?' in _texts(doc)
    assert any('which face' in p for p in SM.release_problems(doc['properties']))
    doc = execute(doc, 'sheet_metal', {'hardware': {'d': 5.41, 'pn': NUT, 'side': 'far'}})['document']
    assert _side(doc) == 'FAR' and not SM.release_problems(doc['properties'])


def test_a_flat_pattern_made_in_fusion_later_turns_the_side_over(tmp_path):
    """As seen in work Fusion, 2026-12-24: picked on the blank from the bent model, then Fusion's own showed the other face."""
    import bent_parts as B
    from test_unfold import _drawing as bent, _facts as bent_facts, _step
    from vieweng.unfold import unfold

    def part(x):
        return B.cut(B.strip([60, 90, 20]), *[B.drill(px, 20, 5.41 / 2, -1, 5) for px in (x, 40)])
    doc = execute(bent(tmp_path, part(15)), 'sheet_metal', {'hardware': {'d': 5.41, 'pn': NUT, 'side': 'near'}})['document']
    flats = {x: {k: unfold(part(x), B.K)[k] for k in ('loops', 'bends')} for x in (15, 22)}

    def fusion(doc, x, flat):
        return execute(doc, 'sheet_metal', {'facts': bent_facts(flat), 'step': _step(tmp_path, part(x), '%d.step' % x), 'unfold_again': True})['document']
    assert _side(fusion(doc, 15, flats[15])) == 'NEAR'
    made = fusion(doc, 15, _over(flats[15]))
    assert _side(made) == 'FAR'
    assert _side(fusion(made, 15, None)) == 'NEAR'               # the flat pattern deleted again
    assert _side(fusion(doc, 22, _over(flats[22]))) == 'FAR'     # a hole moved in the same step: each against its own bent model
    assert _side(fusion(made, 22, flats[22])) == 'NEAR'
