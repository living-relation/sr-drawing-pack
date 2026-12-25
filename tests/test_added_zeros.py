"""The engineer adds zeros to any one size on the drawing, for a tighter row of the tolerance block, and nothing else (ADR-326, handbuilt-cad
DRAWING-RULES 50c)."""
import pytest

import bent_parts as B
from drawing_editor.session import Session
from drawing_editor.sheetchecks import sheet_checks
from sheet2d.features import num
from sheet2d.units import degrees_text, shown_units, worked
import test_anchored_dims as P
from sheet2d.ownsize import part_rows
from test_overall_sizes_follow import disc  # noqa: F401 (a fixture)
from test_own_tolerances import _open, _plate, _size
from test_unfold import _drawing as _metal

MM, INCH = shown_units({'units': 'mm'}), shown_units({'units': 'in'})


def _ask(ses, size, n, **more):
    return ses.command('set_dimension_units', dict({'id': size if isinstance(size, str) else size['id'], 'decimals': n}, **more))['text']


@pytest.mark.parametrize('units, value, asked, want', [
    (MM, 20.0, 2, '20.00'), (MM, 20.0, 0, '20.0'), (MM, 2.15, 1, '2.15'), (MM, 2.15, 3, '2.150'), (MM, 6.0, 3, '6.000'),
    (MM, 143.04698, None, '143.0'), (MM, 143.04698, 2, '143.05'), (MM, 143.04698, 3, '143.047'),       # its own next decimal, never a false zero
    (INCH, 12.7, 3, '.500'), (INCH, 4.7625, 2, '.1875'), (INCH, 25.4, 1, '1.00')])
def test_decimals_only_add(units, value, asked, want):
    assert num(value, units, asked) == want


def test_a_place_across_a_bend_and_an_angle_take_them_too():
    assert num(20.0, worked(MM), 2) == '20.00' and num(33.3333, worked(MM), 1) == '33.3'
    assert [degrees_text(90.0, 1), degrees_text(22.5, 0), degrees_text(22.61986, 2), degrees_text(22.61986)] == ['90.0', '22.5', '22.62', '23']


@pytest.mark.parametrize('name, part, plain, want', [
    ('|slot|', 'length', 'SLOT 6.0 X 18.0', 'SLOT 6.0 X 18.00'), ('|boss|', 'size', '⌀18.0', '⌀18.00'), ('x:d_top|16', 'size', '16.0', '16.00'),
    ('size:d_top', 'size', '⌀4.0 THRU', '⌀4.00 THRU'), ('pd_top|u|45', 'size', 'EDGE 45.0', 'EDGE 45.00')])
def test_a_size_the_dimensions_sheet_writes_takes_zeros(name, part, plain, want):
    ses = _open(_plate(), 'dims')
    size = _size(ses, name)
    assert size['text'] == plain
    assert _ask(ses, size, 2, part=part) == want == _size(ses, name)['text']
    assert next(p for p in _size(ses, name)['parts'] if p['id'] == part)['decimals'] == 2
    with pytest.raises(ValueError, match="the model's size is .*never taken away"):
        _ask(ses, size, 0, part=part)
    assert _size(ses, name)['text'] == want                                 # a refused one changes nothing
    assert _ask(ses, size, None, part=part) == plain
    assert not any('own' in e for s in ses.doc['sheets'] for e in s['elements'])


def test_the_flat_pattern_takes_zeros_but_not_on_what_the_drawing_works_out(tmp_path):
    ses = _open(Session(_metal(tmp_path, B.tray())), 'flat')
    for name, want in (('|angle|20', '90.00°'), ('bend_radius|20', 'R2.00'), ('|hole|', '3X ⌀6.00 THRU'), ('below|42', '42.08')):
        assert _ask(ses, _size(ses, name), 2) == want, name
    for name in ('|allowance|', '|deduction|'):
        assert not _size(ses, name)['parts'][0]['zeros']
        with pytest.raises(ValueError, match='takes no added zeros'):
            _ask(ses, _size(ses, name), 3)


def test_zeros_and_a_tolerance_stand_together_and_checks_says_when_no_row_is_left():
    ses = _open(_plate(), 'dims')
    size = _size(ses, 'x:d_top|16')
    ses.command('set_dimension_tol', {'id': size['id'], 'tol': {'kind': 'limits', 'upper': 16.03, 'lower': 15.98}})
    assert _ask(ses, size, 2) == '16.03 / 15.98'                             # the engineer's own limits
    ses.command('set_dimension_tol', {'id': size['id'], 'tol': None})
    assert _size(ses, 'x:d_top|16')['text'] == '16.00'
    assert not [c for c in sheet_checks(ses) if 'more decimals' in c['text']]
    assert _ask(ses, size, 3) == '16.000'
    assert [c for c in sheet_checks(ses) if '16.000 has more decimals than the tolerance block has rows' in c['text']]


def test_checks_says_when_the_size_with_zeros_is_gone():
    ses = _open(_plate(), 'dims')
    _ask(ses, _size(ses, 'x:d_top|16'), 2)
    next(e for s in ses.doc['sheets'] for e in s['elements'] if e.get('own'))['own'][0]['p'] = [17.0, 50.0]
    assert [c['text'] for c in sheet_checks(ses) if 'no longer has' in c['text']] == [
        '2 DECIMALS was typed on a size the model no longer has, so it does not print: type it again where it belongs']


def test_placed_dimensions_and_every_number_of_a_hole_callout_take_zeros():
    doc = P._plate('xd:zeros', P.PLATE + [{'kind': 'poly', 'pts': [[30, 5], [50, 10]], 'closed': False, 'style': 'vis'}])
    toward, right, up = P.basis_of('top')
    feats = {'holes': [{'dir': list(toward), 'center': [20 * r + 20 * u for r, u in zip(right, up)], 'dia': 10.0, 'through': True, 'depth': None,
                        'rmax': 8.0, 'cbore': None, 'fcbore': None, 'csk': [12.4, 90.0], 'thread': None}]}

    def smart(doc, ident, *picks, **more):
        at = [P._sheet_pt(doc, *p) for p in picks]
        return P._go(doc, 'smart_dimension', id=ident, picks=[{'x': x, 'y': y} for x, y in at], at={'x': at[0][0] + 6, 'y': at[0][1] - 12}, **more)[0]
    doc = smart(doc, 'len', (40, 0), (40, 0))
    doc = smart(doc, 'dia', (63, 20))
    doc = smart(doc, 'ang', (45, 0), (40, 7.5))
    doc = smart(doc, 'hole', (25, 20), features=feats)

    def ask(ident, n, **more):
        return P._go(doc, 'set_dimension_units', id=ident, decimals=n, **more)[1]['text']
    assert [ask('len', 2), ask('dia', 2), ask('ang', 1)] == ['80.00', '⌀6.00', '166.0°']
    assert ask('hole', 2) == '⌀10.00 THRU\n⌵ ⌀12.4 X 90°'
    assert ask('hole', 2, part='csk') == '⌀10.0 THRU\n⌵ ⌀12.40 X 90°' and ask('hole', 1, part='csk_angle') == '⌀10.0 THRU\n⌵ ⌀12.4 X 90.0°'
    for ident, more, says in (('len', {}, '80.0'), ('hole', {'part': 'csk'}, '⌀12.4')):
        with pytest.raises(ValueError, match="the model's size is .*" + says):
            ask(ident, 0, **more)
    with pytest.raises(ValueError, match='0 to 5'):
        ask('len', 6)


def test_a_threads_name_takes_no_zeros_but_its_depth_does():
    from sheet2d.annotate import hole_callout_lines
    rec = {'dia': 5.0, 'through': False, 'depth': 15.0, 'thread': {'designation': 'M6x1', 'class': '6H', 'length': 12.0, 'through': False}}
    parts = []
    lines = hole_callout_lines({'type': 'hole', 'feature': rec, 'places': {'thread_depth': 2, 'drill': 2, 'depth': 3}}, {'units': 'mm'}, parts)
    assert lines == ['M6x1 - 6H ↧ 12.00', '⌀5.00 ↧ 15.000']
    assert [r['id'] for r in part_rows({}, parts) if not r['zeros']] == ['thread']


def test_an_inch_depth_prints_the_models_own_number():
    from sheet2d.features import hole_note
    assert hole_note({'dia': 6.35, 'through': False, 'depth': 4.7625}, INCH) == ['⌀.25 ↧ .1875']


def test_an_overall_size_keeps_its_zeros_when_the_part_grows(disc, tmp_path):
    from test_overall_sizes_follow import _disc, _update
    from sheet2d.commands import execute
    from sheet2d.model import DrawingDocument, find_element
    from sheet2d.render import dimension_text

    def text(doc):
        d = DrawingDocument.from_dict(doc)
        return dimension_text(d, *find_element(d, 'ad-w'))
    out = execute(disc, 'set_dimension_units', {'id': 'ad-w', 'decimals': 2})
    assert out['result']['text'] == '40.00'
    with pytest.raises(ValueError, match="the model's size is 40.0"):
        execute(disc, 'set_dimension_units', {'id': 'ad-w', 'decimals': 0})
    doc, _got = _update(out['document'], _disc(str(tmp_path / 'b.step'), 25.0))
    assert text(doc) == '50.00'
    typed = execute(doc, 'place_dimension', {'id': 'ad-w', 'value': '49.5'})['document']
    assert text(typed) == '50.00'                   # the size is the model's, whatever is typed (ADR-319)


def test_an_overall_size_is_the_models_own_number():
    from sheet2d.autodims import overall_text
    assert [overall_text(None, 'h', (0.0, w), MM, 2) for w in (2.125, 143.04698, 40.0)] == ['2.125', '143.0', '40.0']


def test_typed_two_ways_is_settled_by_the_engineers_own_decimals():
    from sheet2d.units import primary_decimals, watch_sizes
    units = shown_units({'units': 'mm', 'typed_sizes': [[40.0, 'mm', 2, 'dia'], [40.0, 'mm', 3, 'dia']]})
    for asked, places, mixed in ((None, 2, 1), (2, 2, 0), (3, 3, 0), (4, 4, 0)):
        with watch_sizes() as seen:
            assert primary_decimals(40.0, units, asked, 'dia') == places and len(seen.mixed) == mixed
