"""What a process note says about how a part is made, and the tolerance values that follow from it (ADR-208, ADR-218; the
table is handbuilt-cad DRAWING-RULES 58, its `dwg.PROCESSES` and `dwg.DEC_TOL`). Values and words change in handbuilt-cad
first, then here. annotate.py prints the block. Plain Python, no imports from this package."""
import math
import re

# key: (kind, whole-word pattern). Order matters where words overlap: the first pattern that fits at a spot wins ("printed
# circuit" is a PCB, "laser engraved" a mark, "CNC router" not a mill).
PROCESSES = {
    'pcb': ('pcb', r'PCBA?|PRINTED[\s-]?CIRCUIT(?:[\s-]?BOARDS?)?|FR[\s-]?4'),
    'harness': ('harness', r'(?:WIRE|CABLE)[\s_-]?HARNESS(?:ES)?|HARNESS(?:ES)?|CABLE[\s-]?ASSEMBL(?:Y|IES)'),
    'laser_engrave': ('mark', r'LASER[\s_-]?(?:ENGRAV(?:E|ED|ING)|MARK(?:ED|ING)?)|ENGRAV(?:E|ED|ING)'),
    'co2_laser': ('cut', r'(?:CNC[\s-]+)?(?:CO2[\s_-]?LASER(?:[\s-]?CUT)?|CO2)'),
    'router': ('cut', r'(?:CNC[\s-]?)?ROUT(?:ER|ED|ING)(?:[\s-]?CUT)?'),
    'plasma': ('cut', r'(?:CNC[\s-]+)?PLASMA(?:[\s-]?CUT)?'),
    'laser': ('cut', r'(?:CNC[\s-]+)?(?:FIBER[\s-]?)?LASER(?:[\s-]?CUT)?'),
    'waterjet': ('cut', r'(?:CNC[\s-]+)?WATER[\s-]?JET(?:[\s-]?CUT)?'),
    'punch': ('cut', r'(?:CNC[\s-]+)?PUNCH(?:ED)?'),
    'press_brake': ('bent', r'PRESS[\s_-]?BRAKE(?:D)?|BRAKE[\s-]?FORMED|BENT'),
    'weldment': ('welded', r'(?:HAND[\s-]?)?WELD(?:ED|MENT|MENTS|ING)?'),
    'fdm': ('printed', r'FDM|FFF'),
    'mjf': ('printed', r'MJF|(?:HP[\s-]?)?MULTI[\s-]?JET(?:[\s-]?FUSION)?'),
    'sls': ('printed', r'SLS'),
    'sla': ('printed', r'SLA'),
    'printed': ('printed', r'3D[\s-]?PRINT(?:ED|ING)?|PA[\s-]?12|PRINTED'),
    'turn': ('machined', r'TURN(?:ED|ING)?|LATHE'),
    'mill': ('machined', r'(?:CNC[\s-]?)?MILL(?:ED|ING)?|MULTI[\s-]?AXIS|[345][\s-]?AXIS|MACHIN(?:ED|ING)|CNC'),
    'generic': ('generic', r'GENERIC|ASSEMBL(?:Y|IES)'),
}
_WORDS = re.compile(r'(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])' % '|'.join(
    '(?P<%s>%s)' % (key, words) for key, (_kind, words) in PROCESSES.items()), re.I)
STRONGEST = ('welded', 'bent', 'pcb', 'harness', 'printed', 'cut', 'machined', 'generic')    # when a note names several
_TUBE = re.compile(r'(?<![A-Za-z0-9])TUB(?:E|ES|ING)(?![A-Za-z0-9])', re.I)

# Machined plastic and wood hold looser than metal.
_SOFT = re.compile(
    r'(?<![A-Za-z0-9])(PLASTIC|ABS|PLA|PETG|ASA|NYLON|PA[\s-]?\d{1,2}|POM|ACETAL|DELRIN|UHMW(?:PE)?|HDPE|LDPE|POLY\w*|PTFE|'
    r'TEFLON|PEEK|PEI|ULTEM|PC|ACRYLIC|PMMA|PVC|G[\s-]?10|FR[\s-]?4|GAROLITE|PHENOLIC|TPU|NORYL|'
    r'WOOD|PLYWOOD|MDF|HDF|HARDBOARD|BIRCH|OAK|MAPLE|PINE|BAMBOO)(?![A-Za-z0-9])', re.I)


def keys(note):
    """The processes a note names, in the order written, each once."""
    return list(dict.fromkeys(m.lastgroup for m in _WORDS.finditer(str(note or ''))))


def kind(note):
    """'welded', 'bent', 'pcb', 'harness', 'printed', 'cut', 'machined' or 'generic', the strongest the note names; '' when
    it names none. A cut part that is also machined, or a cut tube, is 'machined'; marks alone are 'generic'."""
    kinds = {PROCESSES[k][0] for k in keys(note)}
    if 'cut' in kinds and ('machined' in kinds or _TUBE.search(str(note))):
        kinds = kinds - {'cut'} | {'machined'}
    return next((k for k in STRONGEST if k in kinds), 'generic' if kinds else '')


def cut_process(note):
    """How a flat part that is only cut is cut ('laser', 'plasma', 'router' ...), else None."""
    return next((k for k in keys(note) if PROCESSES[k][0] == 'cut'), None) if kind(note) == 'cut' else None


def is_soft(material):
    """True for a plastic or wood."""
    return bool(_SOFT.search(str(material or '')))


# One simple block for every process (handbuilt-cad DRAWING-RULES 58, `dwg.DEC_TOL`; ADR-218): the inch values of the
# .X, .XX and .XXX rows. Shop values for general manufacturing, so the block names no standard beside them.
DEC_TOL = {
    'generic': (.1, .01, .005),         # assemblies and anything that names no process
    'mill': (.1, .01, .005), 'turn': (.1, .01, .005),
    'router': (.1, .01, .005), 'laser': (.1, .01, .005), 'co2_laser': (.1, .01, .005), 'punch': (.1, .01, .005),
    'pcb': (.1, .01, .008),             # routed board outline
    'waterjet': (.1, .02, .010),
    'mjf': (.1, .02, .010), 'sls': (.1, .02, .010), 'sla': (.1, .02, .010), 'printed': (.1, .02, .010),
    'fdm': (.1, .03, .020),
    'press_brake': (.1, .03, .015),     # across several bends .030, bend to edge or hole .015
    'plasma': (.1, .04, .030),
    'weldment': (.1, .08, .040),        # rounds to ISO 13920-B
}
SOFT_MACHINED = (.1, .02, .010)         # machined plastic and wood hold looser than metal
THICK_CUT = .015                        # a metal cut over .13 thick holds .XXX to this at best
THICK_CUT_KEYS = ('laser', 'co2_laser', 'punch', 'waterjet', 'plasma')      # a router keeps its own at any thickness
THICK_LIMIT_MM = 0.13 * 25.4
ANGLE_TOL_LONG = 2.0                    # sheet metal bends longer than 24 in
# A wire is never short: plus only, by length; the last band is a percentage. (up to (in, mm), plus (in, mm)).
HARNESS_LEN = (((12, 300), (1.0, 25)), ((60, 1500), (2.0, 50)), ((120, 3000), (4.0, 100)), ((300, 7500), (6.0, 150)),
               (None, (5, 5)))
ENGRAVED = ('.020', '0.5')


def dec_rows(note=None, material=None, t_mm=None):
    """The (.X, .XX, .XXX) inch values for a process note: each named process's values, the loosest of each row when
    it names several; none named: the generic ones. Machined plastic or wood is looser; a metal cut over .13 thick
    holds .XXX to .015 at best; the .XX row is always looser than the .XXX row (no two rows share a value)."""
    named = [k for k in keys(note) if k in DEC_TOL]
    rows = [DEC_TOL[k] for k in named] or [DEC_TOL['generic']]
    if is_soft(material) and kind(note) in ('machined', 'generic', ''):
        rows.append(SOFT_MACHINED)
    out = [max(r[i] for r in rows) for i in range(3)]
    if t_mm is not None and t_mm > THICK_LIMIT_MM + 1e-9 and any(k in THICK_CUT_KEYS for k in named):
        out[2] = max(out[2], THICK_CUT)
    if out[1] <= out[2] + 1e-9:
        out[1] = round(math.floor(round(out[2] * 100, 6)) / 100 + .01, 2)
    return tuple(out)


def mm_rows(x, xx, xxx):
    """The mm block's (X, X.X, X.XX) values: the inch (.X, .XX, .XXX) values converted and rounded to 0, 1 and 2
    decimals (half up), so both blocks allow the same amount per row; each finer row stays tighter (handbuilt-cad
    `dwg._mm_rows`, DRAWING-RULES 58 as of 2026-12-22)."""
    def r(v, d):
        return math.floor(v * 25.4 * 10 ** d + 0.5 + 1e-9) / 10 ** d
    a, b, c = r(x, 0), r(xx, 1), r(xxx, 2)
    if b <= c + 1e-9:
        b = round(math.floor(c * 10) / 10 + 0.1, 1)
    if a <= b + 1e-9:
        a = math.floor(b) + 1.0
    return a, b, c


def harness_rows(inch):
    """The rows of a harness block, title first: wire length plus only by length, places along a run half of it each
    way."""
    i = 0 if inch else 1
    bands = ['TO %g +%g' % (up[i], tol[i]) if up else 'OVER %g +%g%%' % (lo[i], tol[i])
             for (up, tol), lo in zip(HARNESS_LEN, [None] + [u for u, _ in HARNESS_LEN[:-1]])]
    return ['HARNESS TOLERANCES:', '  LENGTH (NEVER SHORT): ' + '  '.join(bands[:2]), '    ' + '  '.join(bands[2:]),
            '  POSITIONS: \u00b1 HALF THE LENGTH TOLERANCE']


def engraved_row(inch):
    return 'ENGRAVED MARKS: POSITION \u00b1%s' % ENGRAVED[0 if inch else 1]
