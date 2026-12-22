"""What a process note says about how a part is made, and the tolerance blocks that follow from it (ADR-208; the table is
handbuilt-cad DRAWING-RULES 58, its `dwg.PROCESSES`). Values and words change in handbuilt-cad first, then here.

Cut, bent and welded parts have their blocks in gauges.py and weldment.py; the machined and ISO 2768 rows are in
annotate.py. Here: the words, and the shop rows (FDM, PCB, harness, engraved marks). No standard publishes those, so the
block names none. Plain Python, no imports from this package."""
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

# Machined plastic and wood hold one ISO 2768 class less than metal.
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


# Shop rows: (inch, mm).
FDM_PERCENT, FDM_LEAST = 0.5, ('.020', '0.5')
PCB_ROWS = (('  BOARD OUTLINE, ROUTED    \u00b1%s', ('.008', '0.2')), ('  BOARD OUTLINE, V-SCORED  \u00b1%s', ('.020', '0.5')),
            ('  FINISHED HOLE SIZE       \u00b1%s', ('.003', '0.08')),
            ('  BOARD THICKNESS \u00b110%% (UNDER %s)', ('.039: \u00b1.004', '1.0: \u00b10.1')))
# A wire is never short: plus only, by length; the last row is a percentage. Places along it: about half of that each way.
HARNESS_LENGTH = (('TO 12 +1.00/-0', '12-60 +2.00/-0', '60-120 +4.00/-0', '120-300 +6.00/-0', 'OVER 300 +5%/-0'),
                  ('TO 300 +25/-0', '300-1500 +50/-0', '1500-3000 +100/-0', '3000-7500 +150/-0', 'OVER 7500 +5%/-0'))
HARNESS_PLACES = (('TO 12 \u00b1.50', '12-60 \u00b11.00', 'OVER 60 \u00b12.00'),
                  ('TO 300 \u00b113', '300-1500 \u00b125', 'OVER 1500 \u00b150'))
ENGRAVED = ('.020', '0.5')


def shop_kind(note):
    """'fdm', 'pcb' or 'harness' when the note's block is a shop one, else None."""
    k = kind(note)
    if k == 'printed':
        named = next((p for p in keys(note) if PROCESSES[p][0] == 'printed' and p != 'printed'), None)
        return 'fdm' if named == 'fdm' else None
    return k if k in ('pcb', 'harness') else None


def shop_rows(which, inch, angle):
    """The rows of a shop block, title first. angle: the text of its angle row; only FDM has one of its own."""
    i = 0 if inch else 1
    if which == 'fdm':
        return ['FDM PRINT TOLERANCES:', '  \u00b1%g%% OF SIZE, NOT LESS THAN \u00b1%s' % (FDM_PERCENT, FDM_LEAST[i]), angle]
    if which == 'pcb':
        return ['PCB TOLERANCES:'] + [text % values[i] for text, values in PCB_ROWS] + [
            '  COPPER, MASK, SILK: PER FABRICATION DATA']
    length = HARNESS_LENGTH[i]
    return ['HARNESS TOLERANCES (LENGTH AND POSITION ONLY):', '  WIRE / CABLE LENGTH (NEVER SHORT):',
            '    ' + '  '.join(length[:3]), '    ' + '  '.join(length[3:]), '  BREAKOUT, LABEL AND TIE POSITIONS:',
            '    ' + '  '.join(HARNESS_PLACES[i])]


def engraved_row(inch):
    return 'ENGRAVED MARKS: POSITION \u00b1%s' % ENGRAVED[0 if inch else 1]
