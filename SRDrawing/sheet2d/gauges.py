"""Sheet metal stock, tolerances and bend math (ADR-158).

Ported from handbuilt-cad `drawing/sheetmetal.py` at 9eaa315 (read-only source, ADR-009; DRAWING-RULES 74-78, 86, the
owner's template of 2026-12-21). Every number here is handbuilt-cad's; where each came from, as recorded there:

- Thickness tolerances: the material standards' default tables, 48 in wide, 1 in from the edge, the total split evenly.
  Hot rolled ASTM A568-09/-15 table 4; cold rolled A568-09 table 18; galvanized ASTM A924-10 table 3; stainless ASTM
  A480-22a table A2.5; aluminum ANSI H35.2 (Aluminum Association Standards & Data 2009 reproduction).
- Gauge thickness: Manufacturers' Standard Gauge (a convention, not a standard), the galvanized gauge, and the stainless
  gauge, so the decimal thickness always prints.
- Shop values, printed with no standard named: the sheet tolerance rows and the flat pattern limits (Protolabs,
  SendCutSend, Protocase, Xometry); the inside radius as a share of the die (The Fabricator; the 6061-T6 share is a
  placeholder, so every bent 6061 part is flagged); die V about 8t, only to
  look up that radius; minimum flange 4t. No limit tied to one shop's tooling (the owner, 2026-12-21).
- Bend allowance = pi/180 A (R + K t); bend deduction = 2 tan(A/2)(R + t) - allowance.

Plain Python; lengths are model millimetres unless a name ends in _in.
"""
import math
from decimal import ROUND_HALF_UP, Decimal

from .units import units_of

IN = 25.4
HR = [('16 GA', .0598, .0045), ('14 GA', .0747, .005), ('12 GA', .1046, .006), ('11 GA', .1196, .006),
      ('10 GA', .1345, .006), ('7 GA', .1793, .006)]
CR = [('24 GA', .0239, .0015), ('22 GA', .0299, .0015), ('20 GA', .0359, .0015), ('18 GA', .0478, .002),
      ('16 GA', .0598, .0025), ('14 GA', .0747, .0025), ('12 GA', .1046, .003), ('11 GA', .1196, .003),
      ('10 GA', .1345, .003)]
GALV = [('24 GA', .0276, .002), ('22 GA', .0336, .002), ('20 GA', .0396, .002), ('18 GA', .0516, .0025),
        ('16 GA', .0635, .003), ('14 GA', .0785, .006), ('12 GA', .1084, .007), ('11 GA', .1233, .007),
        ('10 GA', .1382, .007)]
STAINLESS = [('24 GA', .025, .002), ('22 GA', .031, .002), ('20 GA', .0375, .0025), ('18 GA', .050, .003),
             ('16 GA', .0625, .004), ('14 GA', .078, .004), ('12 GA', .109, .005), ('11 GA', .125, .007),
             ('10 GA', .141, .007)]
ALUMINUM = [('.025', .025, .002), ('.032', .032, .0025), ('.040', .040, .0035), ('.050', .050, .0035),
            ('.063', .063, .0035), ('.080', .080, .0045), ('.090', .090, .0045), ('.100', .100, .006),
            ('.125', .125, .006), ('.160', .160, .009), ('.190', .190, .009)]
V_DIES_MM = (4, 6, 8, 10, 12, 16, 20, 25, 32, 40)
MATERIALS = {
    'steel_hr': dict(name='STEEL', spec='HR, ASTM A1011 CS TYPE B', k=0.40, ri_v=0.15, table=HR,
                     label='Mild steel, hot rolled (16 GA and thicker)'),
    'steel_cr': dict(name='STEEL', spec='CR, ASTM A1008 CS TYPE B', k=0.40, ri_v=0.16, table=CR,
                     label='Mild steel, cold rolled'),
    'galv': dict(name='GALV STEEL', spec='ASTM A653 CS TYPE B, G90', k=0.40, ri_v=0.16, table=GALV,
                 label='Galvanized steel, G90'),
    'ss304': dict(name='SS 304', spec='ASTM A240 TYPE 304, 2B', k=0.45, ri_v=0.21, table=STAINLESS,
                  label='Stainless steel 304'),
    'aluminum': dict(name='AL 5052-H32', spec='ASTM B209', k=0.42, ri_v=0.12, table=ALUMINUM,
                     label='Aluminum 5052-H32 (bends well)'),
    'al6061': dict(name='AL 6061-T6', spec='ASTM B209', k=0.42, ri_v=0.20, table=ALUMINUM,
                   label='Aluminum 6061-T6 (flat parts; bends may crack)',
                   bend_warning='6061-T6 cracks on tight bends: confirm the inside radius with the supplier, or use '
                                '5052-H32'),
}
CUT_PROCESSES = {'laser': .005, 'punch': .005, 'waterjet': .010, 'plasma': .030,    # cut-feature tolerance, inches
                 'co2_laser': .005, 'router': .005}
CUT_LABELS = {'laser': 'Laser', 'punch': 'Punch', 'waterjet': 'Waterjet', 'plasma': 'Plasma',
              'co2_laser': 'CO2 laser', 'router': 'CNC router'}
SOFT_CUTS = ('router', 'co2_laser')     # often plastic or wood: a flat part's block is then called CUT PART
STOCK_IN = ((48, 96), (48, 120), (60, 120))
STOCK_MM = ((1000, 2000), (1250, 2500), (1500, 3000))
THIN_LIMIT_IN = 0.13            # the tolerance rows change above this thickness
MODEL_SLOP_IN = .0005           # rounding allowed on a thickness read from a model
ASME_LINE = 'INTERPRET PER ASME Y14.5-2018'
NO_TOL_TEXT = 'NO TOLERANCES OR STANDARDS APPLY.\nDRAWN AS MODELED (OVERRIDE).'


def _material_of(raw):
    """The material key one name means, None for a blank name, or '?' for a named material with no table here."""
    t = ' %s ' % str(raw or '').lower().replace('-', ' ').replace(',', ' ').replace('(', ' ').replace(')', ' ')
    words = t.split()
    if not words:
        return None
    if 'stainless' in t or 'ss' in words or '304' in words:
        grades = [w.rstrip('l') for w in words if w.rstrip('l').isdigit() and len(w.rstrip('l')) == 3]
        return 'ss304' if not grades or '304' in grades else '?'
    if 'galv' in t or 'g90' in words or 'a653' in words:
        return 'galv'
    if 'alum' in t or 'al' in words:
        grades = [w[:4] for w in words if w[:4].isdigit()]
        return 'al6061' if '6061' in grades else 'aluminum' if not grades or '5052' in grades else '?'
    if 'cold rolled' in t or 'crs' in words or 'cr' in words or 'a1008' in words:
        return 'steel_cr'
    if 'hot rolled' in t or 'hrpo' in words or 'hr' in words or 'hrs' in words or 'a1011' in words:
        return 'steel_hr'
    if 'steel' in words and not any(w in t for w in ('alloy', 'tool', 'spring', 'high strength', 'aisi', 'cast')):
        return 'steel_hr'
    return '?'


def material_from_name(material, rule=None):
    """The material key a Fusion model means: its body's material and its sheet metal rule's name. None when neither
    says enough, or when they name different metals: the engineer then picks. 'Steel' alone is mild steel, hot rolled
    (the owner's shop standard); 'Aluminum' alone is 5052-H32."""
    body, by_rule = _material_of(material), _material_of(rule)
    if body == '?' or (body is None and by_rule == '?'):
        return None
    if body is None:
        return by_rule
    if by_rule in (None, '?') or MATERIALS[by_rule]['name'].split()[0] == MATERIALS[body]['name'].split()[0]:
        return body
    return None


def _row(mk, name, t, tol):
    m = MATERIALS[mk]
    v_mm = min(V_DIES_MM, key=lambda v: abs(v - 8 * t * IN))
    v = v_mm / IN
    ri = round(m['ri_v'] * v, 3)
    flange = round(4 * t, 3)
    return dict(material=mk, name=name, t=t, tol=tol, t_mm=t * IN, v_die=round(v, 3), v_die_mm=v_mm,
                ri=ri, ri_mm=ri * IN, min_flange=flange, min_flange_mm=flange * IN, k=m['k'])


def gauges(material):
    return [_row(material, *r) for r in MATERIALS[material]['table']]


def gauge(material, name):
    """One standard size by name, or ValueError naming the sizes there are."""
    for r in gauges(material):
        if r['name'] == name:
            return r
    raise ValueError('%s is not a standard %s size; use one of: %s'
                     % (name, MATERIALS[material]['name'], ', '.join(r['name'] for r in gauges(material))))


def match_gauge(material, t_mm):
    """The standard sizes whose thickness band holds a thickness read from the model, nearest first."""
    t = t_mm / IN
    hits = [r for r in gauges(material) if abs(t - r['t']) <= r['tol'] + MODEL_SLOP_IN]
    return sorted(hits, key=lambda r: abs(r['t'] - t))


def nonstandard_row(material, t_mm):
    """A row for a thickness the engineer confirmed as not standard. It has no tolerance: none is known, so none is
    printed."""
    r = _row(material, 'NONSTD', t_mm / IN, 0.0)
    r['nonstandard'] = True
    return r


def tol_text(v_in, units):
    """A tolerance or thickness given in inches, printed in the drawing's units."""
    if units_of(units) == 'mm':
        return '%.2f' % (v_in * IN)
    s = ('%.4f' % v_in).rstrip('0')
    if len(s.split('.')[1]) < 3:
        s = '%.3f' % v_in
    return s[1:] if s.startswith('0.') else s


def _thickness(r, units):
    if units_of(units) == 'mm':
        return '%.2f' % r['t_mm']
    return tol_text(float(Decimal(str(r['t'])).quantize(Decimal('.001'), ROUND_HALF_UP)), 'in')


def material_line(r, units, override=False):
    """The MATERIAL box, two lines: gauge, thickness with its tolerance as stock, metal; then the spec. override: drawn
    as modeled, so no tolerance and no standard."""
    m = MATERIALS[r['material']]
    if r.get('nonstandard'):
        t = '%.2f' % r['t_mm'] if units_of(units) == 'mm' else tol_text(round(r['t'], 4), 'in')
        if override:
            return '(%s) %s, AS MODELED' % (t, m['name'])
        return '(%s) %s, NONSTANDARD\n%s' % (t, m['name'], m['spec'])
    if m['table'] is ALUMINUM:
        t = '%.2f' % r['t_mm'] if units_of(units) == 'mm' else r['name']
        return '%s %s' % (m['name'], t) if override else \
            '%s %s \u00b1%s\n%s' % (m['name'], t, tol_text(r['tol'], units), m['spec'])
    if override:
        return '%s (%s) %s' % (r['name'], _thickness(r, units), m['name'])
    return '%s (%s \u00b1%s) %s\n%s' % (r['name'], _thickness(r, units), tol_text(r['tol'], units), m['name'], m['spec'])


def sheet_tol_block(units, t_mm, cut, long_bends=False, bends=True):
    """The sheet metal tolerance block: replaces the decimal and ISO 2768 rows. The cut row follows the cutting process
    and the thickness; with no process picked yet it says so and gives no number. bends=False: a flat part
    that is only cut has no bend rows. With no unit read there are no length rows (handbuilt-cad DRAWING-RULES 58)."""
    angle = '  BEND ANGLES %s' % ('\u00b12\u00b0' if long_bends else '\u00b11\u00b0')
    if not units:
        return '\n'.join(['UNITS NOT SET: SEE MODEL', 'SHEET METAL TOLERANCES:'] + ([angle] if bends else []) + [ASME_LINE])
    thick = t_mm is not None and t_mm > THIN_LIMIT_IN * IN + 1e-9
    cut_t, bend, multi = (.015, .025, .040) if thick else (.005, .015, .030)
    mm = units_of(units) == 'mm'

    def f(v):
        if mm:
            return '\u00b1%.1f' % (v * IN) if v * IN >= 0.15 else '\u00b1%.2f' % (v * IN)
        return '\u00b1' + tol_text(v, 'in')
    limit = ('T %s %.1f' % ('>' if thick else '\u2264', THIN_LIMIT_IN * IN)) if mm else \
        'T %s .13' % ('>' if thick else '\u2264')
    lines = ['DIMENSIONS ARE IN %s' % ('MILLIMETERS' if mm else 'INCHES')]
    lines.append('%s TOLERANCES (%s):' % ('CUT PART' if cut in SOFT_CUTS and not bends else 'SHEET METAL', limit))
    if cut in CUT_PROCESSES:
        cut_t = CUT_PROCESSES[cut] if cut == 'router' else max(cut_t, CUT_PROCESSES[cut])   # a router holds it at any depth
        lines.append(('  CUT FEATURES (%s)' % cut.replace('_', ' ').upper()).ljust(29) + f(cut_t))
    else:
        lines.append('  CUT FEATURES: CUTTING PROCESS NOT SET')
    if bends:
        lines += ['  BEND TO EDGE, HOLE, BEND   %s' % f(bend), '  ACROSS 3 OR MORE BENDS     %s' % f(multi), angle]
    return '\n'.join(lines + [ASME_LINE])


def bend_allowance(angle_deg, r, t, k):
    return math.pi / 180.0 * angle_deg * (r + k * t)


def bend_deduction(angle_deg, r, t, k):
    """2 x outside setback - allowance; None for a bend of 180 degrees (a hem has no outside setback)."""
    if angle_deg >= 179.99:
        return None
    return 2 * math.tan(math.radians(angle_deg) / 2) * (r + t) - bend_allowance(angle_deg, r, t, k)


def stock_fit(w_mm, h_mm, units):
    """The smallest standard sheet the blank fits on, as text, or None."""
    a, b = sorted((w_mm, h_mm))
    metric = units_of(units) == 'mm'
    for w, h in (STOCK_MM if metric else STOCK_IN):
        u = 1.0 if metric else IN
        if a <= w * u and b <= h * u:
            return '%d x %d' % (w, h)
    return None
