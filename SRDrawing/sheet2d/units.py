"""Drawing units from the model, and alternate units per dimension (ADR-135, Daniel 2026-12-12).

The model's own length unit decides the drawing's units: Fusion's design units (`distanceDisplayUnits`, read by the
add-in) or, without Fusion, the STEP file's length unit. Never assumed: a model whose unit cannot be read keeps the
drawing's current units and the drawing check says so. Millimetres, centimetres and metres draw in mm; inches and
feet draw in inches (ISO 129-1 and ASME Y14.5 both dimension in mm or decimal inches).

View lines are always model millimetres (the engine reads STEP in mm), so a value is converted only when printed.
A dimension can also show an alternate unit, ISO style: the primary value then the alternate in brackets,
`25.4 [1.000]`. Plain Python.
"""
import math
import re
import threading
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal

MM_PER = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'in': 25.4, 'ft': 304.8}
DRAWING_UNITS = ('mm', 'in')
# Decimals of a printed size (handbuilt-cad DRAWING-RULES 50a, ADR-295, ADR-331): the ones the engineer typed in Fusion; with no typed
# number the model's own when it is an exact one (`exact_places`), a plain 10 as 10; else the normal 1 in mm and 2 in inches (ADR-281,
# ADR-282). A drawing issued before ADR-331 never prints fewer than the normal ones. The drawing adds none of its own; a bend's allowance and deduction, worked out here, print one more (`tight`). Plain 'mm' or 'in' text,
# with no drawing: at most 2 with zeros dropped, or 3. An alternate value: 1 in mm, 3 in inches.
INCH_DECIMALS = 3
INCH_PLACES = 2
MM_PLACES = 1
ALT_DECIMALS = {'mm': 1, 'in': 3}

_ALIASES = {
    'mm': 'mm', 'millimeter': 'mm', 'millimetre': 'mm', 'millimeters': 'mm', 'millimetres': 'mm',
    'cm': 'cm', 'centimeter': 'cm', 'centimetre': 'cm', 'm': 'm', 'meter': 'm', 'metre': 'm',
    'in': 'in', 'inch': 'in', 'inches': 'in', '"': 'in', 'ft': 'ft', 'foot': 'ft', 'feet': 'ft', "'": 'ft',
}


def model_unit(text):
    """'mm', 'cm', 'm', 'in' or 'ft' for a unit name (Fusion's or a STEP file's), or None."""
    if text is None:
        return None
    return _ALIASES.get(str(text).strip().lower().replace('distanceunits', '').replace('millimeterdistance', 'mm'))


def drawing_units_for(model):
    """The drawing units for a model unit: 'in' for inches and feet, 'mm' for metric, None when unknown."""
    unit = model_unit(model)
    if unit is None:
        return None
    return 'in' if unit in ('in', 'ft') else 'mm'


def other(units):
    return 'mm' if units_of(units) == 'in' else 'in'


def units_of(units):
    u = str(units or 'mm').strip().lower()      # unknown: the engine's own mm, only for the math
    return 'in' if u in ('in', 'inch', 'inches') else 'mm'


class Shown(str):
    """A drawing's units as its sizes print them: 'in' or 'mm' with the places of that drawing (mm_places None: at most 2, zeros
    dropped, as sheet metal was issued before ADR-273)."""
    places = INCH_DECIMALS
    mm_places = None
    least = None            # the fewest places a typed or exact number prints with, 0 since ADR-331; None: neither is looked up
    typed = ()              # [[size mm, unit, decimals, kind, place]] the engineer typed in Fusion (`typed_rows`, ADR-295)
    exact = True            # False: a size worked out from a bend, whose own digits mean nothing (`worked`)
    _index = None

    def typed_places(self, value_mm, kind=None, where=None):
        """(fewest, most) decimals the engineer typed this size with in Fusion, or None. kind: 'dia', 'depth', 'rad', 'cham', 'width' (a
        slot's) or None for a distance. where: which feature it is (`at_hole`, `in_view`, `along`); a size typed on another feature does not count
        (`typed_for`). A size typed in the other unit keeps its row of the block."""
        if not self.typed:
            return None
        if self._index is None:
            self._index = {}
            for r in self.typed:
                self._index.setdefault(round(r[0], 3), []).append(r)
        key = round(abs(float(value_mm)), 3)
        rows = [r for k in (key, round(key - .001, 3), round(key + .001, 3)) for r in self._index.get(k, ())]
        found = [self._shift(r[1], r[2], value_mm) for r in typed_for(rows, kind, where)]
        return (min(found), max(found)) if found else None

    def untold(self, value_mm, kind, where):
        """The decimals another hole of this diameter was typed with, when one more was not typed and none of them stands at this hole: a
        copy Fusion does not tie to its hole. None: nothing to say."""
        if kind != 'dia' or not where:
            return None
        rows = [r for r in self.typed if abs(r[0] - abs(float(value_mm))) < .0015]
        holes = [r for r in rows if r[3] == 'dia']
        if any(r[4:] and where(r[4]) for r in rows) or all(r[2] is not None for r in holes):
            return None
        return max((self._shift(r[1], r[2], value_mm) for r in holes if r[2] is not None), default=None)

    def _shift(self, unit, places, value_mm):
        """The places here of a size typed with `places` in `unit`; from the other unit those of its row. Never fewer than its exact number."""
        return max(places if unit == str(self) else _across(places, self), fewest(value_mm, self))


def typed_rows(found):
    """A drawing's `typed_sizes` from the rows of the Fusion read (SR Export's sidecar_core.typed_size), each once: [size, unit,
    decimals, kind (KINDS)] and, where Fusion gives it, its place in the model. Decimals None: a feature whose size nobody typed."""
    out = {}
    for r in found or ():
        if r.get('size_mm'):
            place = {k: list(r[k]) for k in ('at', 'axis', 'from', 'to') if r.get(k)}
            row = [r['size_mm'], 'in' if r['unit'] in ('in', 'ft') else 'mm', r['decimals'], KINDS.get(r['kind'], '')] + [place] * bool(place)
            out[repr(row)] = row
    return sorted(out.values(), key=lambda r: (r[0], repr(r[1:])))


# ---- which feature a size belongs to (ADR-295). Each gives a test of a typed size's place: True for that feature.
PLACE = .02         # model mm
KINDS = {'diameter': 'dia', 'depth': 'depth', 'radius': 'rad', 'chamfer': 'cham'}       # any other size is a distance, ''


def typed_for(rows, kind, where):
    """Of the typed sizes equal to one on the drawing, the ones that are that very size: typed on the same feature. A distance counts
    in no other way: Fusion has many of one size, and most are sums nobody typed. A diameter, a depth, a radius or a chamfer Fusion
    gives no place for goes by the others of its kind and size, when each of those was typed. A slot's 'width' is
    typed as a distance or as the diameter of its round end."""
    kind = kind or ''
    meant = {'depth': ('depth', ''), 'width': ('', 'dia')}.get(kind, (kind,))
    sure = [r for r in rows if where and r[4:] and r[3] in meant and where(r[4])]
    if sure or kind in ('', 'width'):
        return [r for r in sure if r[2] is not None]
    same = [r for r in rows if r[3] == kind]
    return [] if any(r[2] is None for r in same) else same


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def at_hole(center):
    """The hole whose axis goes through `center`; no test for a hole with no place of its own."""
    def test(place):
        if not place.get('at') or not place.get('axis'):
            return False
        off = [p - c for p, c in zip(place['at'], center)]
        t = _dot(off, place['axis'])
        return sum((o - t * d) ** 2 for o, d in zip(off, place['axis'])) < PLACE ** 2
    return test if center else None


def either(*tests):
    """The feature any of these tests finds."""
    return lambda place: any(t(place) for t in tests if t)


def typed_at(typed, size, center, kind='dia'):
    """'mm 2': the decimals a hole's diameter or depth was typed with, for telling apart holes that print differently; ''."""
    rows = typed_for([r for r in typed or () if abs(r[0] - size) < .0015], kind, at_hole(center))
    return '%s %d' % min((r[2], r[1]) for r in rows)[::-1] if rows else ''


def in_view(basis, u, v):
    """The round feature whose centre a view with this basis (toward, right, up) shows at (u, v), seen straight on."""
    def test(place):
        if not basis or not place.get('at') or not place.get('axis') or abs(_dot(place['axis'], basis[0])) < .9999:
            return False
        return abs(_dot(place['at'], basis[1]) - u) < PLACE and abs(_dot(place['at'], basis[2]) - v) < PLACE
    return test


def along(direction, a, b):
    """The distance from a to b, both measured along `direction` in the model."""
    def test(place):
        if not direction or not place.get('from') or not place.get('to'):
            return False
        p, q = _dot(place['from'], direction), _dot(place['to'], direction)
        runs = abs(abs(p - q) - math.dist(place['from'], place['to'])) <= PLACE
        return runs and max(abs(x - y) for x, y in zip(sorted((p, q)), sorted((a, b)))) < PLACE
    return test


def _across(places, units):
    """The places that keep a size of the other unit in its row of the block: X.XX mm is .XXX in."""
    return min(places + 1, INCH_DECIMALS) if units_of(units) == 'in' else min(max(places - 1, MM_PLACES), 2)


EXACT = {'mm': 3, 'in': 4}      # the most places a number counts as exact with
_ROWS = {'mm': 2, 'in': 3}      # the finest row of the tolerance block; a finer number is held closer, so none counts as exact by luck


def exact_places(value_mm, units):
    """The places of a size nobody typed as one number, when the model has it exactly (up to 3 in mm, 4 in inches, or a 64th), or
    exactly in the other unit. None for a size with no exact number: it prints with the normal places."""
    def own(unit):
        per = MM_PER[unit]
        v = float(value_mm) / per
        n = next((n for n in range(EXACT[unit] + 1) if abs(v - round(v, n)) * per < (1e-5 if n <= _ROWS[unit] else 1e-6)), None)
        return EXACT[unit] if n is None and unit == 'in' and abs(v * 64 - round(v * 64)) * per / 64 < 1e-6 else n
    n = own(units_of(units))
    if n is not None:
        return n
    n = own(other(units))
    return None if n is None else max(_across(n, units), INCH_PLACES if units_of(units) == 'in' else MM_PLACES)


def fewest(value_mm, units):
    """The fewest places a size prints with: its own exact number's, else the normal ones. Before ADR-331 the normal ones for every size."""
    n = None if units.least else exact_places(value_mm, units)
    return _normal(units) if n is None else n


def _normal(units):
    return units.places if units_of(units) == 'in' else units.mm_places


def shown_units(props):
    """The units to print a drawing's sizes in: pass it wherever `num` and `primary_decimals` take units. An inch drawing
    prints INCH_PLACES, a metric one MM_PLACES, and a size typed or exact in the model its own (ADR-295), with no zero added (ADR-331;
    `plain_sizes`, absent: a drawing issued before). A sheet metal drawing issued before ADR-273 keeps its look until it is changed."""
    props = props or {}
    units = props.get('units') or 'mm'
    metal = props.get('sheet_metal')
    old = isinstance(metal, dict) and not metal.get('bend_names')
    if units_of(units) != 'in':
        return 'mm' if old else _shown('mm', mm_places=MM_PLACES, least=0 if props.get('plain_sizes') else MM_PLACES, typed=props.get('typed_sizes') or ())
    if old:
        return _shown('in')
    return _shown('in', places=INCH_PLACES, least=0 if props.get('plain_sizes') else INCH_PLACES, typed=props.get('typed_sizes') or ())


def _shown(units, **places):
    out = Shown(units)
    out.__dict__.update(places)
    return out


_WATCH = threading.local()


class Seen(set):
    def __init__(self):
        set.__init__(self)
        self.mixed, self.untyped = set(), set()


@contextmanager
def watch_sizes():
    """The sizes printed with no tolerance of their own while a sheet is drawn: a set of their texts, for Checks (ADR-295). Its `mixed`:
    {(text, decimals printed, the other decimals, True when one of the two was not typed)} where nothing tells which feature is which.
    Its `untyped`: the texts of sizes nobody typed as one number, printed with no zero added (ADR-331)."""
    before, _WATCH.seen = getattr(_WATCH, 'seen', None), Seen()
    try:
        yield _WATCH.seen
    finally:
        _WATCH.seen = before


def printed(text, units):
    seen = getattr(_WATCH, 'seen', None)
    if seen is not None and getattr(units, 'least', None) is not None:
        seen.add(str(text))


def tight(units):
    """`units` for a bend's allowance and deduction and for a size compared with a limit: one more decimal (3 in inches, 2 in mm)."""
    if units_of(units) == 'in':
        return _shown('in', places=INCH_DECIMALS)
    return units if mm_places(units) is None else _shown('mm', mm_places=max(2, mm_places(units)))


def bent(units):
    """`units` for a bend's inside radius: as any size, but one with no exact number keeps 3 places in inches, 2 in mm (rule 50a)."""
    if getattr(units, 'least', None) is None:
        return units
    return _shown(units, places=INCH_DECIMALS, mm_places=2, least=units.least, typed=units.typed)


def worked(units):
    """`units` for a size of a flat pattern that depends on a bend: always the drawing's normal decimals (rule 50a, ADR-326)."""
    if getattr(units, 'least', None) is None:
        return units
    return _shown(units, places=units.places, mm_places=units.mm_places, least=units.least, exact=False)


def degree_places(degrees, close=1e-3):
    """The decimals of an angle as the model has it, up to 2 (22.5), else 0: the nearest whole degree (handbuilt-cad DRAWING-RULES
    50a). close: how near a number counts as exact; an angle measured between a view's lines is less sure."""
    d = float(degrees)
    return next((n for n in range(3) if abs(d - round(d, n)) < (close if n < 2 else close / 10)), 0)


def degrees_text(degrees, decimals=None, close=1e-3):
    """An angle as the model has it; decimals: the ones the engineer asked for, which only add (ADR-326)."""
    return places_text(degrees, max(degree_places(degrees, close), int(decimals or 0)))


def _mixed(value_mm, units, now, other, untyped=False):
    seen = getattr(_WATCH, 'seen', None)
    if now != other and seen is not None:
        seen.mixed.add((_plain(value_mm, units, now), now, other, untyped))


def _untyped(value_mm, units, now):
    seen = getattr(_WATCH, 'seen', None)
    if seen is not None and not units.least and round(float(value_mm), 5):       # the 0 a dimension starts from has no tolerance
        seen.untyped.add(_plain(value_mm, units, now))


def _plain(value_mm, units, places):
    text = places_text(from_mm(value_mm, units), places)
    return text[1:] if units_of(units) == 'in' and text.startswith('0.') else text


def model_decimals(value_mm, units, kind=None, decimals=None, where=None):
    """The decimals the model gives a size (ADR-295): the ones typed in Fusion, else those of its exact number, else None. No zero is added:
    a plain 10 takes the whole-number row of the tolerance block (ADR-331). Two features typed the one size with different decimals and
    `where` cannot tell which one this is: the fewest, and Checks says so until the engineer gives it `decimals` of its own."""
    if getattr(units, 'least', None) is None or not units.exact or kind == 'tapped':       # a bore Fusion worked out from its thread
        return None
    span = units.typed_places(value_mm, kind, where)
    if span is None:
        n = exact_places(value_mm, units)
        own = None if n is None else max(n, units.least)
        told = units.untold(value_mm, kind, where) if decimals is None else None
        if told is not None:
            _mixed(value_mm, units, fewest(value_mm, units) if own is None else own, told, True)
        elif own is not None and decimals is None:
            _untyped(value_mm, units, own)
        return own
    if decimals is None:
        _mixed(value_mm, units, *span)
    return span[0]


def inch_places(units):
    """The inch places `units` asks for: a drawing's own (shown_units), else three."""
    return getattr(units, 'places', INCH_DECIMALS)


def mm_places(units):
    """The fixed metric places `units` asks for, or None."""
    return getattr(units, 'mm_places', None)


def from_mm(value_mm, units):
    """A model length in the drawing's units, the CAD kernel's noise under 0.00001 mm cleaned off (handbuilt-cad DRAWING-RULES 50a)."""
    return round(float(value_mm), 5) / MM_PER[units_of(units)]


def places_text(value, places):
    """`value` with that many decimals, rounded once, a half going up: 6.775 is 6.78 and 12.25 is 12.3. Give it the model's own value,
    never one rounded before: 143.047 is 143.0, but by way of 143.05 it would print 143.1 (rule 50a, ADR-282)."""
    return str(Decimal(repr(round(float(value), 7))).quantize(Decimal(1).scaleb(-int(places)), ROUND_HALF_UP))


_SI = re.compile(r"SI_UNIT\s*\(\s*(?:\.(\w+)\.|\$)\s*,\s*\.METRE\.\s*\)", re.I)
_CONV = re.compile(r"CONVERSION_BASED_UNIT\s*\(\s*'([^']+)'", re.I)


def step_length_unit(path):
    """The length unit a STEP file was written in ('mm', 'cm', 'm', 'in', 'ft'), from its unit entities, or
    None when the file names none. A conversion-based unit (INCH, FOOT) wins over the SI metre it is defined
    from."""
    found_si = None
    with open(path, 'rb') as handle:
        for raw in handle:
            if b'UNIT' not in raw.upper():
                continue
            line = raw.decode('latin-1', 'replace')
            for name in _CONV.findall(line):
                unit = model_unit(name)
                if unit in ('in', 'ft'):
                    return unit
            for prefix in _SI.findall(line):
                if found_si is None:
                    found_si = {'MILLI': 'mm', 'CENTI': 'cm', '': 'm'}.get((prefix or '').upper())
    return found_si


def primary_decimals(value_mm, units, decimals=None, kind=None, where=None):
    """Decimals a primary value prints with: the model's own (`model_decimals`), else the unit's normal ones. decimals: the ones the
    engineer asked for on this size. They only ever add: a digit of the model's is never taken away or rounded off (handbuilt-cad
    DRAWING-RULES 50c, ADR-326). A tolerance never lengthens the size it stands beside."""
    if getattr(units, 'least', None) is not None:
        own = model_decimals(value_mm, units, kind, decimals, where)
        if own is None:
            own = inch_places(units) if units_of(units) == 'in' else mm_places(units)
        return max(own, int(decimals or 0))
    if decimals is not None:            # a drawing from before the model gave the decimals keeps its look
        return int(decimals)
    if units_of(units) == 'in':
        return inch_places(units)
    if mm_places(units) is not None:
        return mm_places(units)
    value = from_mm(value_mm, units)
    return 2 if abs(value * 10 - round(value * 10)) > 1e-6 else 1      # never a bare whole number (ADR-158)


def alt_text(value_mm, alt_units, decimals=None):
    """'[1.000]': the alternate value in brackets (ISO 129-1)."""
    u = units_of(alt_units)
    d = ALT_DECIMALS[u] if decimals is None else int(decimals)
    text = places_text(from_mm(value_mm, u), d)
    if u == 'in' and text.startswith('0.'):
        text = text[1:]   # inch values drop the leading zero (ASME), as primary inch values do
    return '[%s]' % text
