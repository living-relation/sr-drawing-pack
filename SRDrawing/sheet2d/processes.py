"""What a process note says about how a part is made, and the tolerance values that follow from it (ADR-208, ADR-218; the
table is handbuilt-cad DRAWING-RULES 58, its `dwg.PROCESSES` and `dwg.TOL_STD`). Values and words change in handbuilt-cad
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
    'saw': ('machined', r'SAW(?:N|ED|ING)?(?:[\s-]?CUT)?'),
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


_STEP = re.compile(r'\s*(?:[,;+&]|(?<!\w)(?:AND|THEN)(?!\w))\s*', re.I)


def split(note):
    """The steps a process note names, one text each, in the order written (ADR-314): "WATERJET CUT, CNC MILLED" is two.
    Words that name no step stay with the one before ("MJF, PA12"), "3D PRINTED, FDM" is one. No step named: the whole note."""
    text = re.sub(r'^\s*PROCESS(?:ES)?\b\s*:?\s*', '', str(note or ''), flags=re.I).strip()
    out, start, end, before = [], 0, 0, None
    for m in list(_STEP.finditer(text)) + [None]:
        now = keys(text[end:m.start() if m else len(text)])
        if now:
            if before and not (['printed'] in (before, now) and all(PROCESSES[k][0] == 'printed' for k in before + now)):
                out.append(text[start:cut].strip())
                start = end
            before = now
        if m:
            cut, end = m.start(), m.end()
    return out + [text[start:].strip()] if text else []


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


def is_plate_cut(note):
    """True when a note names a cut from sheet or plate, also with machining after it. A cut tube is no plate."""
    return any(PROCESSES[k][0] in ('cut', 'bent') for k in keys(note)) and not _TUBE.search(str(note)) \
        and kind(note) in ('cut', 'bent', 'machined')


def is_soft(material):
    """True for a plastic or wood."""
    return bool(_SOFT.search(str(material or '')))


# One simple block for every process (handbuilt-cad DRAWING-RULES 58, `dwg.TOL_STD` and `dwg.TOL_CLASS`, 0108; ADR-222):
# every row is a value read from a general-tolerance standard's own table, in mm, at three sizes of that table: X.XX /
# .XXX = over 6 up to 30 mm (ISO 13920: 2 up to 30), X.X / .XX = over 30 up to 120 mm, X / .X = over 2000 up to 4000 mm.
# The mm block prints the standard's values; the inch block prints them converted. The block names no standard.
TOL_STD = {     # mm: (X, X.X, X.XX)
    'ISO 2768-m': (2.0, 0.3, 0.2),      # ISO 2768-1 table 1, class m (medium)
    'ISO 2768-c': (4.0, 0.8, 0.5),      # class c (coarse)
    'ISO 2768-v': (8.0, 1.5, 1.0),      # class v (very coarse)
    'ISO 13920-B': (6.0, 2.0, 1.0),     # ISO 13920 table 1, class B (welded constructions)
}
# The standard each process takes: the general, looser class with room for process variation. A tighter tolerance
# goes beside its own dimension, never in the block.
TOL_CLASS = {
    'generic': 'ISO 2768-m',            # assemblies and anything that names no process
    'mill': 'ISO 2768-m', 'turn': 'ISO 2768-m', 'saw': 'ISO 2768-m',
    'router': 'ISO 2768-m', 'laser': 'ISO 2768-m', 'co2_laser': 'ISO 2768-m', 'punch': 'ISO 2768-m', 'pcb': 'ISO 2768-m',
    'waterjet': 'ISO 2768-c', 'press_brake': 'ISO 2768-c',
    'mjf': 'ISO 2768-c', 'sls': 'ISO 2768-c', 'sla': 'ISO 2768-c', 'printed': 'ISO 2768-c',
    'fdm': 'ISO 2768-v', 'plasma': 'ISO 2768-v',
    'weldment': 'ISO 13920-B',
}
SOFT_CLASS = 'ISO 2768-c'               # machined plastic and wood
THICK_CUT_CLASS = 'ISO 2768-c'          # a metal cut over .13 thick (a router keeps its class at any thickness)
THICK_CUT_KEYS = ('laser', 'co2_laser', 'punch', 'waterjet', 'plasma')      # a router keeps its own at any thickness
THICK_LIMIT_MM = 0.13 * 25.4
ANGLE_TOL_LONG = 2.0                    # sheet metal bends longer than 24 in
# A wire is never short: plus only, by length; the last band is a percentage. (up to (in, mm), plus (in, mm)).
HARNESS_LEN = (((12, 300), (1.0, 25)), ((60, 1500), (2.0, 50)), ((120, 3000), (4.0, 100)), ((300, 7500), (6.0, 150)),
               (None, (5, 5)))
ENGRAVED = ('.020', '0.5')


def tol_classes(note=None, material=None, t_mm=None):
    """The standards a process note's block is read from, in TOL_STD order: one per named process (none named: the
    generic one), ISO 2768-c added for machined plastic or wood and for a metal cut over .13 thick."""
    named = [k for k in keys(note) if k in TOL_CLASS]
    cls = {TOL_CLASS[k] for k in named} or {TOL_CLASS['generic']}
    if is_soft(material) and kind(note) in ('machined', 'generic', ''):
        cls.add(SOFT_CLASS)
    if t_mm is not None and t_mm > THICK_LIMIT_MM + 1e-9 and any(k in THICK_CUT_KEYS for k in named):
        cls.add(THICK_CUT_CLASS)
    return tuple(c for c in TOL_STD if c in cls)


def mm_rows(note=None, material=None, t_mm=None):
    """The mm block's (X, X.X, X.XX) values: the standard's own; several standards: the loosest of each row, so no
    step is held tighter than it can make."""
    rows = [TOL_STD[c] for c in tol_classes(note, material, t_mm)]
    return tuple(max(r[i] for r in rows) for i in range(3))


def dec_rows(note=None, material=None, t_mm=None):
    """The inch block's (.X, .XX, .XXX) values: the mm rows converted and rounded (half up) to 1, 2 and 3 decimals,
    so both blocks allow the same amount per row."""
    return tuple(math.floor(v / 25.4 * 10 ** d + 0.5 + 1e-9) / 10 ** d
                 for v, d in zip(mm_rows(note, material, t_mm), (1, 2, 3)))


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
