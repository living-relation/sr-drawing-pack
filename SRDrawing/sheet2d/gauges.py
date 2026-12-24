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
- What MATERIAL says (ADR-313, handbuilt-cad rules 75, 76, 78 and 83 of 2026-12-24): the model's own words. A standard only
  when the words or the engineer's pick name its grade; a stock tolerance only when every table of that metal agrees; the
  usual radius serves the checks and is never printed; the usual K prints as assumed.
- Bend allowance = pi/180 A (R + K t); bend deduction = 2 tan(A/2)(R + t) - allowance.

- Copper C110: UNS C11000 is listed by ASTM B187/B187M (bar) and ASTM B152/B152M (sheet). handbuilt-cad read no size,
  thickness tolerance, inside radius or K for it, so all of them come from the model and none is printed as stock.
- Flat bar (ADR-239, rule 75): thickness x width from the model, no gauge, no die, no stock tolerance.

Plain Python; lengths are model millimetres unless a name ends in _in.
"""
import math
import re

from .font import text_width_mm
from .units import places_text, units_of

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
# plain 'Steel': the hot rolled gauges, and the cold rolled ones where hot rolled sheet is not made that thin
PLAIN_STEEL = [r for r in CR if r[1] < HR[0][1]] + HR
MATERIALS = {
    'steel': dict(name='STEEL', k=0.40, ri_v=0.15, table=PLAIN_STEEL, stock_tol=False),
    'steel_hr': dict(name='HOT ROLLED STEEL', k=0.40, ri_v=0.15, table=HR),
    'steel_cr': dict(name='COLD ROLLED STEEL', k=0.40, ri_v=0.16, table=CR),
    'galv': dict(name='GALVANIZED STEEL', k=0.40, ri_v=0.16, table=GALV),
    'stainless': dict(name='STAINLESS STEEL', k=0.45, ri_v=0.21, table=STAINLESS),
    'aluminum': dict(name='ALUMINUM', k=0.42, ri_v=0.12, table=ALUMINUM),
    'al6061': dict(name='AL 6061', k=0.42, ri_v=0.20, table=ALUMINUM,
                   bend_warning='6061-T6 cracks on tight bends: confirm the inside radius with the supplier, or use '
                                '5052-H32'),
    'copper': dict(name='COPPER', k=None, ri_v=None, table=[]),
}
# What the engineer picks from when the model's material is not clear: metal, the words printed, the choice's label.
PICKS = {
    'steel_hr': ('steel_hr', 'HOT ROLLED STEEL', 'Mild steel, hot rolled, A1011 (16 GA and thicker)'),
    'steel_cr': ('steel_cr', 'COLD ROLLED STEEL', 'Mild steel, cold rolled, A1008'),
    'galv': ('galv', 'GALVANIZED STEEL', 'Galvanized steel, A653'),
    'ss304': ('stainless', 'SS 304', 'Stainless steel 304'),
    'al5052': ('aluminum', 'AL 5052-H32', 'Aluminum 5052-H32 (bends well)'),
    'al6061': ('al6061', 'AL 6061-T6', 'Aluminum 6061-T6 (flat parts; bends may crack)'),
    'c110': ('copper', 'COPPER C110', 'Copper C110, bar or sheet'),
}
OLD_PICKS = {'aluminum': 'al5052', 'copper': 'c110'}        # answers kept by drawings made before ADR-313
# The standard of a grade: what names it, the metal, the sheet standard, the bar standard. A grade not here prints alone.
GRADES = ((r'\bA1011\b', 'steel_hr', 'ASTM A1011', ''), (r'\bA1008\b', 'steel_cr', 'ASTM A1008', ''),
          (r'\bA653M?\b', 'galv', 'ASTM A653', ''), (r'\b(SS|AISI|TYPE)?304L?\b', 'stainless', 'ASTM A240', ''),
          (r'\b5052\b', 'aluminum', 'ASTM B209', ''), (r'\b6061\b', 'al6061', 'ASTM B209', ''),
          (r'\bC110(00)?\b', 'copper', 'UNS C11000, ASTM B152', 'UNS C11000, ASTM B187'))
PICK_GRADE = {'steel_hr': 'A1011', 'steel_cr': 'A1008', 'galv': 'A653'}     # a pick whose words do not say its grade
# The metal a model's words name, first match first, after the grades above.
METALS = ((r'STAINLESS|INOX|\b(SS)?316L?\b|\bSS\b', 'stainless'), (r'ALUMINI?UM|\bAL\b', 'aluminum'),
          (r'GALV|\bG90\b', 'galv'), (r'HOT.?(OR|AND|/).*COLD.?ROLLED|COLD.?(OR|AND|/).*HOT.?ROLLED', 'steel'),
          (r'COLD.?ROLLED|\bCRS\b', 'steel_cr'), (r'HOT.?ROLLED|\bHRS\b|\bHRPO\b', 'steel_hr'), (r'STEEL\b', 'steel'),
          (r'COPPER', 'copper'))
FAMILY = {'steel_hr': 'steel', 'steel_cr': 'steel', 'al6061': 'aluminum'}   # else the metal itself
OTHER_TOL = r'\b[27]\d{3}\b'          # 2xxx and 7xxx aluminum have a table of their own that was not read: no tolerance
# A bare abbreviation, spelled out. Nothing else is ever added to the model's words.
SHORT = {'HR': 'HOT ROLLED STEEL', 'HRS': 'HOT ROLLED STEEL', 'HR STEEL': 'HOT ROLLED STEEL', 'HOT ROLLED': 'HOT ROLLED STEEL',
         'HRPO': 'HRPO STEEL', 'CR': 'COLD ROLLED STEEL', 'CRS': 'COLD ROLLED STEEL', 'CR STEEL': 'COLD ROLLED STEEL',
         'COLD ROLLED': 'COLD ROLLED STEEL', 'GALVANIZED': 'GALVANIZED STEEL', 'G90': 'GALVANIZED STEEL G90',
         'STAINLESS': 'STAINLESS STEEL', 'SS': 'STAINLESS STEEL', '304': 'SS 304', 'AL': 'ALUMINUM', '5052': 'AL 5052',
         '5052-H32': 'AL 5052-H32', '6061': 'AL 6061', '6061-T6': 'AL 6061-T6', 'CU': 'COPPER', 'C110': 'COPPER C110',
         'C11000': 'COPPER C11000', 'A1011': 'HOT ROLLED STEEL A1011', 'A1008': 'COLD ROLLED STEEL A1008',
         'A653': 'GALVANIZED STEEL A653'}
# How the blank is cut (rule 77); the tolerance rows each takes are processes.TOL_CLASS. A sawn blank is bar unless the
# engineer says sheet.
CUT_PROCESSES = ('laser', 'punch', 'waterjet', 'plasma', 'co2_laser', 'router', 'saw', 'machined')
CUT_LABELS = {'laser': 'Laser', 'punch': 'Punch', 'waterjet': 'Waterjet', 'plasma': 'Plasma',
              'co2_laser': 'CO2 laser', 'router': 'CNC router', 'saw': 'Sawn to length and drilled',
              'machined': 'Machined'}
STOCK_IN = ((48, 96), (48, 120), (60, 120))
STOCK_MM = ((1000, 2000), (1250, 2500), (1500, 3000))
ROUNDING_IN = .00002            # number noise only, handbuilt-cad's: the size printed must hold the model (rule 74, ADR-269)
NO_TOL_TEXT = 'NO TOLERANCES OR STANDARDS APPLY.\nDRAWN AS MODELED (OVERRIDE).'


def read_material(m):
    """What a material says (handbuilt-cad rule 76), or None when it names no metal with a table here: {'key': its metal in
    MATERIALS, 'words': what MATERIAL prints, 'spec', 'bar_spec': the standard of the grade it names ('' for none),
    'stock_tol': whether its stock tolerance is known}. m: the model's own words, or a pick from PICKS."""
    raw = ' '.join(str(m or '').split())
    pick = OLD_PICKS.get(raw, raw)
    pick = pick if pick in PICKS else None
    words = PICKS[pick][1] if pick else SHORT.get(raw.upper(), raw.upper())
    look = PICK_GRADE.get(pick, words)
    grade = next((g for g in GRADES if re.search(g[0], look)), None)
    key = grade[1] if grade else next((k for rx, k in METALS if re.search(rx, words)), None)
    if key is None:
        return None

    def said(spec):         # not what the words already say
        return ', '.join(x for x in spec.split(', ') if x and x.split()[-1] not in words.split())
    return {'key': key, 'words': words, 'spec': said(grade[2]) if grade else '', 'bar_spec': said(grade[3]) if grade else '',
            'stock_tol': MATERIALS[key].get('stock_tol', True) and not (key == 'aluminum' and re.search(OTHER_TOL, words))}


def material_from_model(material, rule=None):
    """`read_material` of a Fusion model: its body's material, else its sheet metal rule's metal. None when neither says
    enough, or when they name different metals: the engineer then picks."""
    body, by_rule = read_material(material), read_material(rule)
    if not str(material or '').strip():     # a rule's name is not a material's: only the metal it names prints
        return by_rule and dict(by_rule, words=MATERIALS[by_rule['key']]['name'], spec='', bar_spec='')
    if body is None or by_rule is None:
        return body
    a, b = (FAMILY.get(q['key'], q['key']) for q in (body, by_rule))
    # Fusion's own default rule ("Steel (mm)") is on every part until somebody changes it (ADR-243)
    return body if a == b or str(rule).lower().startswith('steel (') else None


def _row(q, name, t, tol):
    m = MATERIALS[q['key']]
    v_mm = min(V_DIES_MM, key=lambda v: abs(v - 8 * t * IN))
    v = v_mm / IN
    ri = None if m['ri_v'] is None else round(m['ri_v'] * v, 3)      # for the checks only, never printed
    flange = round(4 * t, 3)
    return dict(material=q['key'], words=q['words'], spec=q['spec'], stock_tol=q['stock_tol'], name=name, t=t, tol=tol, t_mm=t * IN,
                v_die=round(v, 3), v_die_mm=v_mm, ri=ri, ri_mm=None if ri is None else ri * IN, min_flange=flange,
                min_flange_mm=flange * IN, k=m['k'])


def _read(material):
    q = material if isinstance(material, dict) else read_material(material)
    if q is None:
        raise ValueError('%r names no sheet metal with a size table here' % material)
    return q


def gauges(material):
    """The standard sizes of a material: what `read_material` gave, or its words."""
    q = _read(material)
    return [_row(q, *r) for r in MATERIALS[q['key']]['table']]


def as_modeled(r, t_mm):
    """With no stock tolerance to print, the row prints the model's own thickness and not the gauge's nominal (rule 76)."""
    return r if r['stock_tol'] else dict(r, t_printed_mm=t_mm)


def match_gauge(material, t_mm):
    """The standard sizes whose thickness band holds a thickness read from the model, nearest first."""
    t = t_mm / IN
    hits = [r for r in gauges(material) if abs(t - r['t']) <= r['tol'] + ROUNDING_IN]
    return sorted(hits, key=lambda r: abs(r['t'] - t))


def nonstandard_row(material, t_mm):
    """A row for a thickness the engineer confirmed as not standard. It has no tolerance: none is known, so none is
    printed."""
    return dict(_row(_read(material), 'NONSTD', t_mm / IN, None), nonstandard=True)


def bar_row(material, t_mm, width_mm):
    """A row for flat bar: its size from the model, no gauge, no die and no stock tolerance. spec: the named grade's bar
    standard, or '' when none is known, never its sheet standard."""
    q = _read(material)
    return dict(_row(q, 'BAR', t_mm / IN, None), bar=True, width_mm=float(width_mm), v_die=None, v_die_mm=None, ri=None,
                ri_mm=None, spec=q['bar_spec'])


def bar_size(t_mm, width_mm, units):
    """'3.00 x 15.00' (mm) or '.125 x 1.500' (inch): thickness x width."""
    def v(x):
        return places_text(x, 2) if units_of(units) == 'mm' else tol_text(float(places_text(x / IN, 3)), 'in')
    return '%s x %s' % (v(t_mm), v(width_mm))


def tol_text(v_in, units):
    """A tolerance or thickness given in inches, printed in the drawing's units."""
    if units_of(units) == 'mm':
        return places_text(v_in * IN, 2)
    s = ('%.4f' % v_in).rstrip('0')
    if len(s.split('.')[1]) < 3:
        s = '%.3f' % v_in
    return s[1:] if s.startswith('0.') else s


MATERIAL_W, MATERIAL_H = 68.0, 2.2      # mm: the MATERIAL cell's width, and the text height of two lines in it


def _size_text(r, units, tol):
    """'.060 \u00b1.0045': the thickness, and its stock tolerance when one is known."""
    t_mm = r.get('t_printed_mm', r['t_mm'])
    t = places_text(t_mm, 2) if units_of(units) == 'mm' else \
        tol_text(float(places_text(t_mm / IN, 4 if r.get('nonstandard') else 3)), 'in')
    return t + (' \u00b1' + tol_text(r['tol'], units) if tol and r['stock_tol'] and r['tol'] is not None else '')


def material_line(r, units, override=False):
    """The MATERIAL box (rule 76): the gauge, the stock thickness with its tolerance when one is known, and the metal in the
    model's own words; then the standard, only of a named grade. Aluminum goes by its decimal size, flat bar by its size and
    the bar's own standard. override: drawn as modeled, so no tolerance and no standard."""
    words, spec = r['words'], '' if override else r['spec']
    if r.get('bar'):
        return '%s %s%sFLAT BAR%s' % (bar_size(r['t_mm'], r['width_mm'], units), words, ' ' if override else '\n',
                                      ', ' + spec if spec else '')
    size = _size_text(r, units, not override)
    table = MATERIALS[r['material']]['table']
    if r.get('nonstandard'):
        parts = ['(%s)' % size, words + (', AS MODELED' if override else ', NONSTANDARD' if table else '')]
    elif table is ALUMINUM:
        parts = [words, size]
    else:
        parts = ['%s (%s)' % (r['name'], size), words]
    one = ' '.join(parts)
    if text_width_mm(one, MATERIAL_H) <= MATERIAL_W:
        return one + ('\n' + spec if spec else '')
    return parts[0] + '\n' + ', '.join(x for x in (parts[1], spec) if x)     # long words get a line of their own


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
