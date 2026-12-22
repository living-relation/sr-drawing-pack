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
- The block (title-block) tolerance: inch drawings set it by the number of
  decimals on a dimension (.X / .XX / .XXX). Metric drawings print the
  ISO 2768-1 general tolerances instead, class m (machined metal parts, assemblies)
  or c (printed parts, machined plastic and wood), with that class's rows (ADR-150, ADR-155). Tiers set on the drawing (set_tolerance_tiers) still print as
  rows in either unit. The block prints in its own box in the title block.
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
HOLE_TOL_SHOW = ('note', 'callout', 'both')


# Inch rows only. A metric drawing has no default rows: it prints ISO 2768-1 (ADR-150), which covers angles too.
DEFAULT_TIERS = {
    'in': [{'decimals': 1, 'value': 0.1}, {'decimals': 2, 'value': 0.01}, {'decimals': 3, 'value': 0.005}],
}
DEFAULT_ANGLE_TOL = 1.0
ISO_LINE = 'GENERAL TOLERANCES ISO 2768-%s:'
ISO_LINE_INCH = 'GENERAL TOLERANCES ISO 2768-%s (IN INCHES):'
# ISO 2768-1:1989 tables 1 to 3, classes m and c, in mm: linear sizes, angles by the shorter leg, external radii and
# chamfer heights. The rows print so the reader needs no copy of the standard (ADR-155, from handbuilt-cad
# DRAWING-RULES 58).
ISO2768_ROWS = {
    'm': {'lin': ('0.5-3 \u00b10.1', '>3-6 \u00b10.1', '>6-30 \u00b10.2', '>30-120 \u00b10.3', '>120-400 \u00b10.5',
                  '>400-1000 \u00b10.8'),
          'ang': ('\u226410 \u00b11\u00b0', ">10-50 \u00b130'", ">50-120 \u00b120'", ">120-400 \u00b110'", ">400 \u00b15'"),
          'rad': ('0.5-3 \u00b10.2', '>3-6 \u00b10.5', '>6 \u00b11.0')},
    'c': {'lin': ('0.5-3 \u00b10.2', '>3-6 \u00b10.3', '>6-30 \u00b10.5', '>30-120 \u00b10.8', '>120-400 \u00b11.2',
                  '>400-1000 \u00b12.0'),
          'ang': ("\u226410 \u00b11\u00b030'", '>10-50 \u00b11\u00b0', ">50-120 \u00b130'", ">120-400 \u00b115'",
                  ">400 \u00b110'"),
          'rad': ('0.5-3 \u00b10.4', '>3-6 \u00b11.0', '>6 \u00b12.0')},
}
_BAND = re.compile('^([>\u2264]?)([\\d.]+)(?:-([\\d.]+))? \u00b1(.+)$')


def iso2768_inch(cls):
    """The class's rows with every length turned into inches: size ranges to 2 decimals, tolerances to 3. Angle
    tolerances are not lengths and stay. Still the standard's own table (handbuilt-cad `dwg.iso2768_inch`, ADR-168)."""
    def inch(mm, places):
        return ('%.*f' % (places, float(mm) / 25.4)).lstrip('0')

    def row(text, length=True):
        pre, a, b, tol = _BAND.match(text).groups()
        band = pre + inch(a, 2) + ('-' + inch(b, 2) if b else '')
        return '%s \u00b1%s' % (band, inch(tol, 3) if length else tol)
    rows = ISO2768_ROWS[cls]
    return {'lin': tuple(row(t) for t in rows['lin']), 'ang': tuple(row(t, False) for t in rows['ang']),
            'rad': tuple(row(t) for t in rows['rad'])}


ASME_LINE = 'INTERPRET PER ASME Y14.5-2018'
# sparkCAD part types (srdp_lifecycle.package.SEED_PART_TYPES) printed on a 3D printer get the coarse class.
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


def block_tiers(props):
    """The tiers in force for a drawing: its own, else the defaults for its units. A metric drawing, or one whose
    unit is not read yet, has none of its own: [] (ISO 2768 or nothing prints instead, ADR-150)."""
    tiers = props.get('tol_tiers')
    if props.get('sheet_metal') or props.get('weldment'):
        return []               # the sheet metal block has no rows by decimals (ADR-158)
    if tiers:
        return normalize_tiers(tiers)
    if uses_cut_block(props):
        return []
    if not props.get('units') or shop_kind(props) or uses_iso2768(props):
        return []
    return [dict(t) for t in DEFAULT_TIERS.get(units_key(props.get('units')), [])]


def iso2768_class(props):
    """ISO 2768-1 class of a drawing: 'c' when the process note says 3D printed (ADR-166; an older drawing with no
    process note: its printed part type) and for a machined plastic or wood part (ADR-208), else 'm' (machined metal
    parts, assemblies)."""
    kind = P.kind(props.get('process'))
    if kind == 'printed' or (kind == 'machined' or not props.get('process')) and P.is_soft(props.get('material')):
        return 'c'
    if props.get('process'):
        return 'm'
    pt = str(props.get('part_type') or '').strip().lower()
    return 'c' if pt in PRINTED_PART_TYPES or pt.startswith('print_') else 'm'


def uses_cut_block(props):
    """True for a flat part that is only cut (Daniel, Y7a; ADR-168): its size across the thinnest way is known, and it has
    no tiers of its own. With no size known the machined rows stay, never a guessed thickness."""
    return bool(P.cut_process(props.get('process')) and props.get('thin_mm') and not props.get('tol_tiers'))


def shop_kind(props):
    """'fdm', 'pcb' or 'harness' when the drawing prints that shop block (ADR-208), else None."""
    return None if not props.get('units') or props.get('tol_tiers') else P.shop_kind(props.get('process'))


def uses_iso2768(props):
    """True when the block prints ISO 2768: a metric drawing, or an inch drawing of a part held to the coarse class
    (3D printed, or machined plastic or wood; ADR-168, ADR-208), with no tiers of its own."""
    if not props.get('units') or props.get('tol_tiers') or uses_cut_block(props) or shop_kind(props):
        return False
    return units_key(props.get('units')) == 'mm' or iso2768_class(props) != 'm'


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
    """The text of the tolerance box in the title block: the block that fits how the part is made, and one more row
    when it also has engraved marks (ADR-208; not on a weldment or a harness)."""
    text = _block_text(props)
    if props.get('units') and 'laser_engrave' in P.keys(props.get('process')) and not props.get('weldment') \
            and shop_kind(props) != 'harness' and text.endswith(ASME_LINE):
        text = text[:-len(ASME_LINE)] + P.engraved_row(units_key(props['units']) == 'in') + '\n' + ASME_LINE
    return text


def _block_text(props):
    """The block without the engraved marks (ADR-150): inch rows by decimals plus angles; on a metric
    drawing ISO 2768-1 and its class's rows (ADR-155); with no unit read, the line UNITS NOT SET and the angles only,
    as handbuilt-cad prints it (ADR-164): never guessed, and the drawing check says so.
    Tiers set on the drawing print as rows in either unit."""
    from .sheetmetal import tol_text as sheet_metal_block
    block = sheet_metal_block(props)
    if block is None:           # a weldment's is ISO 13920 (ADR-161)
        from .weldment import tol_text as weldment_block
        block = weldment_block(props)
    if block is not None:       # a sheet metal part has its own block, by cutting process (ADR-158)
        return block
    if uses_cut_block(props):   # the sheet metal block without its bend rows
        from .gauges import sheet_tol_block
        text = sheet_tol_block(props.get('units'), props['thin_mm'], P.cut_process(props['process']), bends=False)
        if props.get('tol_angle') not in (None, ''):    # an angle the engineer set still prints
            text = text.replace(ASME_LINE, '  ANGLES \u00b1%s\u00b0\n' % fmt_tol_value(float(props['tol_angle']), False) + ASME_LINE)
        return text
    inch = units_key(props.get('units')) == 'in'
    which = shop_kind(props)
    if which:
        own = props.get('tol_angle') not in (None, '')
        angle = '  ANGLES \u00b1%s\u00b0' % fmt_tol_value(float(props['tol_angle']) if own else DEFAULT_ANGLE_TOL, False)
        rows = P.shop_rows(which, inch, angle)
        if own and angle not in rows:       # an angle the engineer set still prints
            rows.append(angle)
        return '\n'.join(['DIMENSIONS ARE IN %s' % ('INCHES' if inch else 'MILLIMETERS')] + rows + [ASME_LINE])
    if uses_iso2768(props):
        cls = iso2768_class(props)
        rows = iso2768_inch(cls) if inch else ISO2768_ROWS[cls]
        lines = ['DIMENSIONS ARE IN %s' % ('INCHES' if inch else 'MILLIMETERS'),
                 (ISO_LINE_INCH if inch else ISO_LINE) % cls,
                 '  ' + '  '.join(rows['lin'][:3]), '  ' + '  '.join(rows['lin'][3:])]
        if props.get('tol_angle') not in (None, ''):   # an angle the engineer set replaces ISO 2768's angle rows
            lines.append('  ANGLES \u00b1%s\u00b0' % fmt_tol_value(float(props['tol_angle']), False))
        else:
            lines += ['ANGLES: ' + '  '.join(rows['ang'][:3]), '  ' + '  '.join(rows['ang'][3:])]
        lines.append('RADII, CHAMFERS: ' + '  '.join(rows['rad']))
        return '\n'.join(lines + [ASME_LINE])
    tiers = block_tiers(props)
    if not tiers:
        ang = props.get('tol_angle')
        ang = DEFAULT_ANGLE_TOL if ang in (None, '') else float(ang)
        return '\n'.join(['UNITS NOT SET: SEE MODEL', 'TOLERANCES:', '  ANGLES \u00b1%s\u00b0' % fmt_tol_value(ang, False),
                          ASME_LINE])
    # The unit line follows the model's unit (ADR-135); with no unit read it is left out, never guessed.
    lines = ['DIMENSIONS ARE IN %s' % ('INCHES' if inch else 'MILLIMETERS')] if props.get('units') else []
    lines.append('TOLERANCES:')
    lines += ['  %-6s\u00b1%s' % (_tier_pattern(t['decimals'], inch), fmt_tol_value(t['value'], inch)) for t in tiers]
    ang = props.get('tol_angle')
    ang = DEFAULT_ANGLE_TOL if ang in (None, '') else float(ang)
    lines.append('  ANGLES \u00b1%s\u00b0' % fmt_tol_value(ang, False))
    lines.append(ASME_LINE)
    return '\n'.join(lines)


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
    """The caption lines drawn under a view. [] means no caption."""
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
        return []
    if kind == 'exploded':  # ADR-123
        return [label or 'EXPLODED VIEW'] + ([scale_line] if scale_line else [])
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
    {'kind': 'limits', 'upper': 25.05, 'lower': 24.98}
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
            if plus < 0 or minus < 0:
                raise ValueError('plus and minus are sizes; give both as 0 or more')
            if plus == 0 and minus == 0:
                raise ValueError('plus and minus cannot both be 0')
            out['plus'], out['minus'] = plus, minus
    return out


def _decimals_of(tol, nominal_text):
    if tol and tol.get('decimals') is not None:
        return tol['decimals']
    if '.' in nominal_text:
        return len(nominal_text.split('.', 1)[1])
    return 0


def _f(v, d):
    return ('%.' + str(d) + 'f') % v


def _t(v, d):
    """A deviation: at least the nominal's digits, more when needed. 0 stays 0."""
    if v == 0:
        return '0'
    for extra in range(d, 5):
        s = _f(v, extra)
        if abs(float(s) - v) < 1e-9:
            return s
    return _f(v, 4)


def dim_text(value, tol, prefix='', decimals=None, props=None):
    """Dimension text as one or two lines. value may be a number or text.

    With props (the drawing properties), a tolerance equal to the block
    tolerance for the shown decimals is dropped, and inch values lose the
    leading zero.
    """
    tol = normalize_tol(tol)
    inch = props is not None and units_key(props.get('units')) == 'in'
    if props is not None and tol is not None and tol['kind'] in ('pm', 'dev'):
        shown = _shown_decimals(value, tol, decimals)
        if tol_matches_block(tol, props, shown):
            tol = None
    text = _dim_text(value, tol, prefix, decimals)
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


def _dim_text(value, tol, prefix='', decimals=None):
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
        if 'upper' in tol:
            up, lo = tol['upper'], tol['lower']
        else:
            if nominal is None:
                raise ValueError('limits from plus/minus need a numeric value')
            # from the value as printed, with the digits the tolerance needs: 6.6 +0.05 reads 6.65, never 6.6 / 6.6
            nominal = round(nominal, d)
            up, lo = nominal + tol['plus'], nominal - tol['minus']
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


def normalize_hole_tol(args, current=None):
    """The drawing-wide hole tolerance. size and position are tolerance dicts or null."""
    out = dict(current or {})
    if 'size' in args:
        out['size'] = normalize_tol(args.get('size'))
    if 'position' in args:
        out['position'] = normalize_tol(args.get('position'))
    if 'show' in args and args['show'] is not None:
        if args['show'] not in HOLE_TOL_SHOW:
            raise ValueError('show must be one of %s' % ', '.join(HOLE_TOL_SHOW))
        out['show'] = args['show']
    out.setdefault('show', 'note')
    if 'note' in args:
        out['note'] = args.get('note') or ''
    if not out.get('size') and not out.get('position'):
        return None
    return out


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


def _own_decimals(tol):
    """Digits a tolerance is written with (0.05 -> 2), used to pick its block tier."""
    tol = normalize_tol(tol)
    if tol is None:
        return 0
    if tol.get('decimals') is not None:
        return tol['decimals']
    vals = [tol.get(k) for k in ('value', 'plus', 'minus', 'upper', 'lower') if tol.get(k)]
    best = 0
    for v in vals:
        s = ('%.6f' % v).rstrip('0').rstrip('.')
        best = max(best, len(s.split('.', 1)[1]) if '.' in s else 0)
    return best


def hole_differs(hole_tol, props, which, decimals=None):
    """The hole size or position tolerance when it differs from the block, else None."""
    if not hole_tol or not hole_tol.get(which):
        return None
    tol = hole_tol[which]
    if props is None:
        return tol
    d = _own_decimals(tol) if decimals is None else decimals
    return None if tol_matches_block(tol, props, d) else tol


def hole_note_text(hole_tol, props=None):
    """The hole note, or '' when nothing differs from the block or it shows in callouts only."""
    if not hole_tol or hole_tol.get('show', 'note') == 'callout':
        return ''
    if hole_tol.get('note'):
        return str(hole_tol['note'])
    parts = []
    size = hole_differs(hole_tol, props, 'size')
    pos = hole_differs(hole_tol, props, 'position')
    if size:
        parts.append('HOLE SIZE %s' % tol_phrase(size))
    if pos:
        parts.append('HOLE POSITION %s' % tol_phrase(pos))
    if not parts:
        return ''
    return 'ALL HOLES UNLESS OTHERWISE SPECIFIED: %s.' % ', '.join(parts)


TEXT_FIELDS = ('before', 'after', 'below')     # the engineer's own words round a dimension or hole callout (ADR-190)
TEXT_MAX = 60


def with_own_text(el, lines):
    """The lines with the engineer's own text (ADR-190): before and after the value on its first line, and a line of
    its own below everything."""
    if not lines or not any(el.get(k) for k in TEXT_FIELDS):
        return lines
    first = ' '.join(t for t in (el.get('before'), lines[0], el.get('after')) if t)
    return [first] + list(lines[1:]) + ([el['below']] if el.get('below') else [])


def is_threaded(el):
    """True for a tapped hole's callout: its fit is the thread's class, so it takes no size tolerance."""
    return bool((el.get('feature') or {}).get('thread') or (el.get('thread') or '').strip())


def hole_callout_lines(el, hole_tol, props=None):
    """Lines of a hole callout. Thread specs always print. The hole size
    tolerance is added when the drawing shows it in callouts (or both) and it
    differs from the block tolerance, unless the callout has its own."""
    lines = []
    count = int(el.get('count') or 1)
    lead = ('%dX ' % count) if count > 1 else ''
    own = el.get('tol')
    show_in_callout = bool(hole_tol) and hole_tol.get('show') in ('callout', 'both')
    size_tol = own if own else (hole_tol.get('size') if show_in_callout else None)
    thread = (el.get('thread') or '').strip()
    if el.get('feature'):
        # Recognised from the model by the smart dimension tool (ADR-135): the ISO note of that hole.
        from .features import hole_note
        lines = hole_note(el['feature'], (props or {}).get('units') or 'mm', count, size_tol, props)
    elif thread:
        tap = el.get('tap_drill')
        if tap not in (None, ''):
            lines.append('%s\u2300%s TAP DRILL%s' % (lead, _fmt_mm(tap), _depth(el.get('drill_depth'))))
            lines.append('%s%s' % (thread, _depth(el.get('thread_depth') or el.get('depth'))))
        else:
            lines.append('%s%s%s' % (lead, thread, _depth(el.get('thread_depth') or el.get('depth'))))
    else:
        dia = el.get('dia')
        body = dim_text(_fmt_mm(dia), size_tol, prefix='\u2300', props=props) if dia not in (None, '') else ''
        body = body.replace('\n', ' / ')
        lines.append('%s%s%s' % (lead, body, _depth(el.get('depth'))))
    for extra in el.get('extra') or []:
        lines.append(str(extra))
    pos = hole_differs(hole_tol, props, 'position') if show_in_callout else None
    if pos and not el.get('position_tol_off'):
        lines.append('POSITION %s' % tol_phrase(pos))
    return with_own_text(el, lines)


def _fmt_mm(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        text = '%.2f' % v
        return text[:-1] if text.endswith('0') else text      # never a bare whole number (ADR-158)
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
