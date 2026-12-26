"""View captions, dimension tolerances, and the drawing-wide hole tolerance.

Rules (Daniel, Nov 22 2026):

- The sheet scale is set once, in the title block (or the sheet's own scale).
- A view at the sheet scale gets no view label and no scale label.
- Default views (front, top, right, left, back, bottom, iso, trimetric, ...)
  get no label.
- A view gets a subtitle when its scale differs from the sheet scale, or when
  the user asks for one (show_label).
- Detail and section views keep their letter labels. Their scale shows only
  when it differs from the sheet scale.
- Detail views are never added by the engine. It may only suggest one
  (see suggest.py); the engineer decides.
- The block (title-block) tolerance goes by the number of decimals on a
  dimension (.X / .XX / .XXX; metric X.X / X.XX), with the values of the way
  the part is made (ADR-218). Tiers set on the drawing (set_tolerance_tiers)
  print as its rows instead. The block prints in its own box beside the title block.
- A dimension that follows the block tolerance prints no tolerance text.
  A tolerance set on one annotation prints only when it differs from the
  block tolerance for that dimension's decimals.
- One hole tolerance (size and position) can be set for the whole file. It
  prints (in a hole note, in each hole callout, or both) only where it
  differs from the block tolerance. Hole callouts always carry thread specs.
"""
import math
import re

from . import processes as P
from .units import places_text, shown_units

VIEW_KINDS = ('standard', 'detail', 'section', 'auxiliary', 'exploded', 'flat')

# Default projected and pictorial views. These never get a name label.
DEFAULT_VIEW_NAMES = frozenset((
    'FRONT', 'TOP', 'BOTTOM', 'LEFT', 'RIGHT', 'BACK', 'REAR', 'SIDE',
    'ISO', 'ISOMETRIC', 'TRIMETRIC', 'DIMETRIC', 'PICTORIAL', 'BASE', 'HOME',
))

TOL_KINDS = ('pm', 'dev', 'limits', 'basic', 'ref', 'fit')
# ISO 286 fit (ADR-146): a hole class (capital letters), a shaft class (small letters), or hole/shaft, each with its
# tolerance grade (IT01, IT0, IT1 ... IT18).
FIT_SHOWS = ('fit', 'fit_tol', 'tol_only')     # SOLIDWORKS: Fit, Fit with tolerance, Fit (tolerance only)
_FIT_GRADE = r'(01|0|1[0-8]|[1-9])'
_FIT_HOLE = r'(A|B|C|CD|D|E|EF|F|FG|G|H|JS|J|K|M|N|P|R|S|T|U|V|X|Y|Z|ZA|ZB|ZC)' + _FIT_GRADE
_FIT_SHAFT = r'(a|b|c|cd|d|e|ef|f|fg|g|h|js|j|k|m|n|p|r|s|t|u|v|x|y|z|za|zb|zc)' + _FIT_GRADE


DEFAULT_ANGLE_TOL = 1.0
ASME_LINE = 'INTERPRET PER ASME Y14.5-2018'
PRINTED_PART_TYPES = ('print_mjf', 'print_fff', 'printed')      # picks kept in drawings made before ADR-166


def units_key(units):
    # Only the math needs an answer when the model's unit is unknown: the engine's own mm. Nothing shows it.
    u = str(units or 'mm').strip().lower()
    return 'in' if u in ('in', 'inch', 'inches') else 'mm'


def normalize_tiers(tiers):
    """[{'decimals': n, 'value': v}, ...] sorted by decimals. Each decimals once, value > 0."""
    out = {}
    for t in tiers or []:
        d = int(t['decimals'])
        v = float(t['value'])
        if d < 0 or d > 6:
            raise ValueError('tier decimals must be 0 to 6')
        if v <= 0:
            raise ValueError('tier tolerance must be greater than 0')
        if d in out:
            raise ValueError('decimals %d is listed twice' % d)
        out[d] = v
    if not out:
        raise ValueError('give at least one tier')
    return [{'decimals': d, 'value': out[d]} for d in sorted(out)]


def _made(props):
    """(process note, material, thickness of a cut, angle tolerance) the block's values follow, or None when the block
    has no rows: no unit read, a harness, or a sheet metal part drawn as modeled. A sheet metal part names its cut and,
    when bent, the press brake; a weldment names welding (handbuilt-cad DRAWING-RULES 58, 77, 92)."""
    from .sheetmetal import block_facts
    from .weldment import data_of
    if not props.get('units'):
        return None
    note = str(props.get('process') or '')
    part_type = str(props.get('part_type') or '').strip().lower()
    if not note and (part_type in PRINTED_PART_TYPES or part_type.startswith('print_')):
        note = '3D PRINTED'     # a drawing made before the process note (ADR-166) keeps its printed part type
    sheet = block_facts(props)
    if sheet is not None:
        if sheet.get('override'):
            return None
        words = [sheet['cut'] or ''] + (['press_brake'] if sheet['bends'] else []) + [note]
        return ', '.join(w for w in words if w), props.get('material'), sheet['t_mm'], sheet['angle']
    if data_of(props) is not None:
        return ', '.join(w for w in ('weldment', note) if w), props.get('material'), None, None
    if P.kind(note) == 'harness':
        return None
    return note, props.get('material'), props.get('thin_mm') if P.is_plate_cut(note) else None, None


def block_tiers(props):
    """The rows in force for a drawing: its own, else the ones for how it is made (ADR-218): inches .X, .XX and .XXX;
    millimetres X, X.X and X.XX, the inch rows converted (handbuilt-cad 0105). [] when the unit is not read yet and for a harness."""
    if props.get('tol_tiers'):
        return normalize_tiers(props['tol_tiers'])
    from .model import process_open
    made = None if process_open(props) else _made(props)
    if made is None:
        return []
    if units_key(props.get('units')) == 'in':
        return [{'decimals': d + 1, 'value': v} for d, v in enumerate(P.dec_rows(*made[:3]))]
    return [{'decimals': d, 'value': v} for d, v in enumerate(P.mm_rows(*made[:3]))]


def block_angle(props):
    """The angle tolerance in degrees: the engineer's own, else 1, or 2 on a sheet metal part with a long bend."""
    if props.get('tol_angle') not in (None, ''):
        return float(props['tol_angle'])
    made = _made(props)
    return made[3] if made and made[3] else DEFAULT_ANGLE_TOL


def block_value(props, decimals):
    """The block ± tolerance for a dimension shown with `decimals` digits, or None."""
    for t in block_tiers(props):
        if t['decimals'] == decimals:
            return t['value']
    return None


def _tier_pattern(decimals, inch):
    if inch:
        return '.' + 'X' * decimals if decimals else 'X'
    return 'X' + ('.' + 'X' * decimals if decimals else '')


def fmt_tol_value(v, inch):
    s = ('%.6f' % v).rstrip('0').rstrip('.')
    if inch and s.startswith('0.'):
        s = s[1:]
    return s


def block_text(props):
    """The text of the tolerance box: one simple block for every way of making a part (ADR-218, handbuilt-cad
    DRAWING-RULES 58): the unit, TOLERANCES, a row per number of decimals with that process's values, the angles and
    the ASME line. A harness has its own length rows; engraved marks add a row; a sheet metal part drawn as modeled
    says no tolerance applies; with no unit read the line UNITS NOT SET and the angles only, never a guess.
    Tiers set on the drawing print as its rows in either unit."""
    from .sheetmetal import block_facts
    sheet = block_facts(props)
    if sheet is not None and sheet.get('override'):
        return sheet['override']
    angle = '  ANGLES \u00b1%s\u00b0' % fmt_tol_value(block_angle(props), False)
    if not props.get('units'):
        return '\n'.join(['UNITS NOT SET: SEE MODEL', 'TOLERANCES:', angle, ASME_LINE])
    inch = units_key(props['units']) == 'in'
    lines = ['DIMENSIONS ARE IN %s' % ('INCHES' if inch else 'MILLIMETERS')]
    tiers = block_tiers(props)
    from .model import process_open
    if not tiers and process_open(props):       # nobody chose a tolerance yet, and the sheet says so (ADR-301)
        return '\n'.join(lines + ['TOLERANCES: NOT SET', '  PROCESS NOT PICKED', ASME_LINE])
    harness = not tiers and P.kind(props.get('process')) == 'harness'
    if harness:
        lines += P.harness_rows(inch)
    else:
        lines.append('TOLERANCES:')
        lines += ['  %-6s\u00b1%s' % (_tier_pattern(t['decimals'], inch), _row_value(t, inch)) for t in tiers]
        lines.append(angle)
        if 'laser_engrave' in P.keys(props.get('process')):
            lines.append(P.engraved_row(inch))
    return '\n'.join(lines + [ASME_LINE])


def _row_value(tier, inch):
    """A row's value with as many decimals as the row: .XX \u00b1.01, .XXX \u00b1.010; an engineer's finer value keeps its
    own digits."""
    text = fmt_tol_value(tier['value'], inch)
    have = len(text.split('.')[1]) if '.' in text else 0
    if have < tier['decimals']:                 # decimals match the row, in inches and millimetres alike
        text = (text if have else text + '.') + '0' * (tier['decimals'] - have)
    return text


_TOL_MM = re.compile(r'MILLIMET|\bMM\b|ISO\s*2768', re.I)
_TOL_IN = re.compile(r'\bINCH(ES)?\b|\d\s*"', re.I)


def tol_units(text):
    """The units a tolerance text names: {'mm'}, {'in'}, both, or none (ISO 2768 counts as mm, unless the text
    says its rows are in inches). From handbuilt-cad dwg.tol_units (2026-12-16, 2026-12-21)."""
    t = str(text or '')
    if re.search(r'ISO\s*2768-\w\s*\(IN INCHES\)', t, re.I) and not re.search(r'MILLIMET|\bMM\b', t, re.I):
        return {'in'}
    return ({'mm'} if _TOL_MM.search(t) else set()) | ({'in'} if _TOL_IN.search(t) else set())


def tol_units_mismatch(props):
    """The units a custom tol text names that are not the drawing's, or an empty set (ADR-150)."""
    if not props.get('tol') or not props.get('units'):
        return set()
    return tol_units(props['tol']) - {units_key(props.get('units'))}


def tol_matches_block(tol, props, decimals):
    """True when a tolerance is the same as the block tolerance for these decimals."""
    tol = normalize_tol(tol)
    if tol is None:
        return True
    bv = block_value(props, decimals)
    if bv is None:
        return False
    if tol['kind'] == 'pm':
        return abs(tol['value'] - bv) < 1e-9
    if tol['kind'] == 'dev' and abs(tol['plus'] - tol['minus']) < 1e-9:
        return abs(tol['plus'] - bv) < 1e-9
    return False


def scale_value(text):
    """A ratio like '1:2' or '2:1' as a number (0.5, 2.0). None if not a ratio."""
    if text in (None, ''):
        return None
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text) if text > 0 else None
    s = str(text).strip().upper().replace('SCALE', '').replace(' ', '')
    for sep in (':', '/'):
        if sep in s:
            a, _, b = s.partition(sep)
            try:
                a, b = float(a), float(b)
            except ValueError:
                return None
            return a / b if a > 0 and b > 0 else None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if v > 0 else None


def same_scale(view_scale, sheet_scale):
    """True when the view has no scale of its own or it matches the sheet scale."""
    if view_scale in (None, ''):
        return True
    a = scale_value(view_scale)
    b = scale_value(sheet_scale)
    if a is None or b is None:
        return str(view_scale).strip().upper() == str(sheet_scale or '').strip().upper()
    return abs(a - b) <= 1e-9 * max(a, b)


def is_default_name(label):
    s = str(label or '').strip().upper()
    for tail in (' VIEW',):
        if s.endswith(tail):
            s = s[:-len(tail)].strip()
    return s in DEFAULT_VIEW_NAMES


def view_caption(el, sheet_scale):
    """The caption lines drawn under a view, a title wider than CAPTION_WIDE over several. [] means no caption."""
    from .canvas import CAPTION_WIDE, _wrap, caption_height
    return [line for text in _caption(el, sheet_scale)
            for line in _wrap(text, CAPTION_WIDE, caption_height(text), bold=True)]


def _caption(el, sheet_scale):
    """The caption before its lines are broken: a title, a scale line, both or neither."""
    kind = el.get('kind') or 'standard'
    scale = el.get('scale')
    differs = not same_scale(scale, sheet_scale)
    scale_line = ('SCALE %s' % str(scale).strip().upper()) if differs else None
    letter = str(el.get('letter') or '').strip().upper()
    label = str(el.get('label') or '').strip().upper()
    if kind == 'detail':
        head = 'DETAIL %s' % letter if letter else (label or 'DETAIL')
        return [head] + ([scale_line] if scale_line else [])
    if kind == 'section':
        head = 'SECTION %s-%s' % (letter, letter) if letter else (label or 'SECTION')
        return [head] + ([scale_line] if scale_line else [])
    if kind == 'flat':      # titled by its own marks (ADR-158)
        return [scale_line] if scale_line else []
    if kind == 'exploded':  # no caption unless the engineer typed a name of their own (handbuilt-cad DRAWING-RULES 44)
        own = label and label != 'EXPLODED' and not label.startswith('EXPLODED VIEW')      # ours: EXPLODED VIEW, 1 OF 3
        return ([label] if own else []) + ([scale_line] if scale_line else [])
    want = bool(el.get('show_label'))
    lines = []
    if want and label:
        lines.append(label)
    elif differs and label and not is_default_name(label):
        lines.append(label)
    elif kind == 'auxiliary' and letter:
        lines.append('VIEW %s' % letter)
    if scale_line:
        lines.append(scale_line)
    return lines


def _num(v):
    if v is None or v == '':
        return None
    return float(v)


def normalize_tol(tol):
    """Check a tolerance dict and return a clean copy. None means general tolerance.

    {'kind': 'pm', 'value': 0.05}               25.00 ±0.05
    {'kind': 'dev', 'plus': 0.05, 'minus': 0}    25.00 +0.05/-0
    {'kind': 'limits', 'plus': 0.05, 'minus': 0.02}  stacked limits from the nominal
    {'kind': 'limits', 'upper': 25.05, 'lower': 24.98}   becomes the line above on a drawing (modelrule.settle)
    {'kind': 'basic'}   boxed basic dimension (position comes from a frame)
    {'kind': 'ref'}     (25.00) reference
    {'kind': 'fit', 'cls': 'H7/g6', 'show': 'fit'}          25 H7/g6 (ISO 286 fit, ADR-146)
    {'kind': 'fit', 'cls': 'H7', 'show': 'fit_tol', 'upper': 0.021, 'lower': 0}   25 H7 (+0.021/0)
    show 'tol_only' prints the deviations alone; upper and lower are signed deviations from the nominal, typed by
    the engineer (ISO 286 values are not built in: no licensed table yet).
    Optional 'decimals' sets the digits shown.
    """
    if tol in (None, '', 'general'):
        return None
    if not isinstance(tol, dict):
        raise ValueError('tol must be a dict or null')
    kind = tol.get('kind') or ('pm' if 'value' in tol else 'dev' if ('plus' in tol or 'minus' in tol) else None)
    if kind not in TOL_KINDS:
        raise ValueError('tol kind must be one of %s' % ', '.join(TOL_KINDS))
    out = {'kind': kind}
    if tol.get('decimals') is not None:
        out['decimals'] = int(tol['decimals'])
    if '_seen' in tol:
        out['_seen'] = tol['_seen']         # modelrule.settle asks which size the limits stand on
    if kind == 'fit':
        return _normalize_fit(tol, out)
    if kind == 'pm':
        v = _num(tol.get('value'))
        if v is None or v <= 0:
            raise ValueError('a ± tolerance needs a value greater than 0')
        out['value'] = v
    elif kind in ('dev', 'limits'):
        if kind == 'limits' and ('upper' in tol or 'lower' in tol):
            up, lo = _num(tol.get('upper')), _num(tol.get('lower'))
            if up is None or lo is None or up <= lo:
                raise ValueError('limits need upper greater than lower')
            out['upper'], out['lower'] = up, lo
        else:
            plus, minus = _num(tol.get('plus')) or 0.0, _num(tol.get('minus')) or 0.0
            if kind == 'dev' and (plus < 0 or minus < 0):
                raise ValueError('plus and minus are sizes; give both as 0 or more')
            if plus + minus <= 0:           # limits may both be above or both below the size: a press fit (ADR-319)
                raise ValueError('limits need upper greater than lower' if plus or minus else 'plus and minus cannot both be 0')
            out['plus'], out['minus'] = plus, minus
    return out


def _decimals_of(tol, nominal_text):
    if tol and tol.get('decimals') is not None:
        return tol['decimals']
    if '.' in nominal_text:
        return len(nominal_text.split('.', 1)[1])
    return 0


def _f(v, d):
    return places_text(v, d)


def _t(v, d):
    """A deviation: at least the nominal's digits, more when needed. 0 stays 0."""
    if v == 0:
        return '0'
    for extra in range(d, 5):
        s = _f(v, extra)
        if abs(float(s) - v) < 1e-9:
            return s
    return _f(v, 4)


def dim_text(value, tol, prefix='', decimals=None, props=None, exact=None):
    """Dimension text as one or two lines. value may be a number or text.

    With props (the drawing properties), a tolerance equal to the block
    tolerance for the shown decimals is dropped, and inch values lose the
    leading zero. exact: the size itself when value is its printed text; limits are worked out from it.
    """
    tol = normalize_tol(tol)
    inch = props is not None and units_key(props.get('units')) == 'in'
    if props is not None and tol is not None and tol['kind'] in ('pm', 'dev'):
        shown = _shown_decimals(value, tol, decimals)
        if tol_matches_block(tol, props, shown):
            tol = None
    text = _dim_text(value, tol, prefix, decimals, exact)
    if inch:
        text = '\n'.join(_strip_lead(line, prefix) for line in text.split('\n'))
    return text


def _shown_decimals(value, tol, decimals):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if decimals is not None:
            return decimals
        if tol and tol.get('decimals') is not None:
            return tol['decimals']
        return 2 if value != int(value) else 0
    s = str(value)
    return len(s.split('.', 1)[1]) if '.' in s else 0


def _strip_lead(line, prefix):
    out = []
    for word in line.split(' '):
        w = word
        for lead in (prefix + '0.', '\u00b10.', '+0.', '-0.', '(+0.', '(-0.', '(0.', '0.'):
            if lead and w.startswith(lead):
                w = lead[:-2] + '.' + w[len(lead):]
                break
        out.append(w)
    line = ' '.join(out)
    return line.replace('/-0.', '/-.').replace('/+0.', '/+.')


def _dim_text(value, tol, prefix='', decimals=None, exact=None):
    tol = normalize_tol(tol)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        d = decimals if decimals is not None else (tol or {}).get('decimals', 2 if value != int(value) else 0)
        nominal = float(value)
        ntext = _f(nominal, d)
    else:
        ntext = str(value)
        try:
            nominal = float(ntext)
        except ValueError:
            nominal = None
        d = _decimals_of(tol, ntext)
    base = prefix + ntext
    if tol is None:
        return base
    kind = tol['kind']
    if kind == 'pm':
        return '%s \u00b1%s' % (base, _t(tol['value'], d))
    if kind == 'dev':
        if tol['plus'] == tol['minus']:
            return '%s \u00b1%s' % (base, _t(tol['plus'], d))
        return '%s +%s/-%s' % (base, _t(tol['plus'], d), _t(tol['minus'], d))
    if kind == 'limits':
        if '_seen' in tol and nominal is not None:
            tol['_seen'].append(nominal if exact is None else float(exact))
        if 'upper' in tol:
            up, lo = tol['upper'], tol['lower']
        else:
            if nominal is None:
                raise ValueError('limits from plus/minus need a numeric value')
            # from the size itself, with the digits the limits need: 6.6 +0.05 reads 6.65, never 6.6 / 6.6
            nominal = float(ntext) if exact is None else float(exact)
            d = max([d] + [len(t.split('.')[1]) for t in (_t(tol['plus'], d), _t(tol['minus'], d)) if '.' in t])
            up, lo = round(nominal + tol['plus'], d), round(nominal - tol['minus'], d)
        d = max([d] + [len(t.split('.')[1]) for t in (_t(up, d), _t(lo, d)) if '.' in t])
        return '%s%s\n%s%s' % (prefix, _f(up, d), prefix, _f(lo, d))
    if kind == 'ref':
        return '(%s)' % base
    if kind == 'fit':
        return fit_text(base, tol, d)
    return base  # basic: the caller draws the box


def _normalize_fit(tol, out):
    import re
    cls = str(tol.get('cls') or '').replace(' ', '')
    parts = cls.split('/')
    ok = (len(parts) == 1 and (re.fullmatch(_FIT_HOLE, parts[0]) or re.fullmatch(_FIT_SHAFT, parts[0]))) or \
        (len(parts) == 2 and re.fullmatch(_FIT_HOLE, parts[0]) and re.fullmatch(_FIT_SHAFT, parts[1]))
    if not ok:
        raise ValueError('fit class: a hole class like H7, a shaft class like g6, or both like H7/g6 (ISO 286)')
    out['cls'] = cls
    show = tol.get('show') or 'fit'
    if show not in FIT_SHOWS:
        raise ValueError('fit show must be one of %s' % ', '.join(FIT_SHOWS))
    out['show'] = show
    up, lo = _num(tol.get('upper')), _num(tol.get('lower'))
    if show != 'fit' or up is not None or lo is not None:
        if up is None or lo is None:
            raise ValueError('type the upper and lower deviations for this fit (ISO 286 values are not built in)')
        if up <= lo:
            raise ValueError('the upper deviation must be greater than the lower one')
        out['upper'], out['lower'] = up, lo
    return out


def _signed(v, d):
    return '0' if v == 0 else ('+' if v > 0 else '-') + _t(abs(v), d)


def fit_text(base, tol, d):
    """A dimension with an ISO 286 fit: class, class with deviations, or deviations only."""
    if tol['show'] == 'fit':
        return '%s %s' % (base, tol['cls'])
    # both deviations with the same digits (the longer one's), as the SOLIDWORKS fit display does
    dd = max(len(_t(abs(v), d).split('.')[1]) if '.' in _t(abs(v), d) else 0 for v in (tol['upper'], tol['lower']))
    dev = '%s/%s' % (_signed(tol['upper'], dd), _signed(tol['lower'], dd))
    if tol['show'] == 'tol_only':
        return '%s %s' % (base, dev)
    return '%s %s (%s)' % (base, tol['cls'], dev)


def tol_phrase(tol):
    """Short tolerance text with no nominal: '±0.05', '+0.05/-0'."""
    tol = normalize_tol(tol)
    if tol is None:
        return ''
    d = tol.get('decimals', 0)
    if tol['kind'] == 'pm':
        return '\u00b1%s' % _t(tol['value'], d)
    if tol['kind'] in ('dev', 'limits') and 'plus' in tol:
        if tol['plus'] == tol['minus']:
            return '\u00b1%s' % _t(tol['plus'], d)
        return '+%s/-%s' % (_t(tol['plus'], d), _t(tol['minus'], d))
    if tol['kind'] == 'limits':
        d = tol.get('decimals', 2)
        return '%s/%s' % (_f(tol['upper'], d), _f(tol['lower'], d))
    if tol['kind'] == 'fit':
        return fit_text('', tol, d).strip()
    return tol['kind'].upper()


TEXT_FIELDS = ('before', 'after', 'below')     # the engineer's own words round a dimension or hole callout (ADR-190)
TEXT_MAX = 60


def with_own_text(el, lines):
    """The lines with the engineer's own text (ADR-190): before and after the value on its first line, and a line of
    its own below everything."""
    if not lines or not any(el.get(k) for k in TEXT_FIELDS):
        return lines
    first = ' '.join(t for t in (el.get('before'), lines[0], el.get('after')) if t)
    return [first] + list(lines[1:]) + ([el['below']] if el.get('below') else [])


def hole_callout_lines(el, props=None, parts=None):
    """Lines of a hole callout, with the tolerances and words the engineer typed on it. parts: see features.hole_note."""
    count = int(el.get('count') or 1)
    lead = ('%dX ' % count) if count > 1 else ''
    thread = (el.get('thread') or '').strip()
    seen = [] if parts is None else parts
    if el.get('feature'):
        # Recognised from the model by the smart dimension tool (ADR-135): the ISO note of that hole.
        from .features import hole_note
        lines = hole_note(el['feature'], shown_units(props), count, el, props, seen)
    elif thread:
        from .ownsize import decimals_of, phrased, tol_of
        seen.append(('thread', 'Thread', False, False))
        name, tap = phrased(el, 'thread', thread), el.get('tap_drill')
        depth = _depth(el.get('thread_depth') or el.get('depth'))
        lines = [lead + name + depth]
        if tap not in (None, ''):
            seen.append(('drill', 'Drill', False))
            drill = dim_text(_fmt_mm(tap, decimals_of(el, 'drill')), tol_of(el, 'drill'), prefix='\u2300', props=props).replace('\n', ' / ')
            lines = ['%s%s TAP DRILL%s' % (lead, drill, _depth(el.get('drill_depth'))), name + depth]
    else:
        seen.append(('size', 'Hole', False))
        dia = el.get('dia')
        body = dim_text(_fmt_mm(dia, el.get('decimals')), el.get('tol'), prefix='\u2300', props=props) if dia not in (None, '') else ''
        lines = ['%s%s%s' % (lead, body.replace('\n', ' / '), _depth(el.get('depth')))]
    return with_own_text(el, lines + [str(extra) for extra in el.get('extra') or []])


def _fmt_mm(v, decimals=None):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        text = places_text(v, 2)
        text = text[:-1] if text.endswith('0') else text      # never a bare whole number (ADR-158)
        return places_text(v, max(int(decimals or 0), len(text.partition('.')[2])))
    return str(v)


def _depth(depth):
    if depth in (None, ''):
        return ''
    if str(depth).strip().upper() == 'THRU':
        return ' THRU'
    return ' \u21a7 %s' % _fmt_mm(depth)


def dim_measure(el):
    """Measured length in sheet mm between the two points, along the dimension direction."""
    x1, y1, x2, y2 = (float(el[k]) for k in ('x1', 'y1', 'x2', 'y2'))
    orient = el.get('orient') or 'aligned'
    if orient == 'h':
        return abs(x2 - x1)
    if orient == 'v':
        return abs(y2 - y1)
    return math.hypot(x2 - x1, y2 - y1)
