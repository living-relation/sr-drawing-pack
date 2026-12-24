"""Drawing units from the model, and alternate units per dimension (ADR-135, Daniel 2026-12-12).

The model's own length unit decides the drawing's units: Fusion's design units (`distanceDisplayUnits`, read by the
add-in) or, without Fusion, the STEP file's length unit. Never assumed: a model whose unit cannot be read keeps the
drawing's current units and the drawing check says so. Millimetres, centimetres and metres draw in mm; inches and
feet draw in inches (ISO 129-1 and ASME Y14.5 both dimension in mm or decimal inches).

View lines are always model millimetres (the engine reads STEP in mm), so a value is converted only when printed.
A dimension can also show an alternate unit, ISO style: the primary value then the alternate in brackets,
`25.4 [1.000]`. Plain Python.
"""
import re
import threading
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal

MM_PER = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'in': 25.4, 'ft': 304.8}
DRAWING_UNITS = ('mm', 'in')
# Decimals of a printed size (handbuilt-cad DRAWING-RULES 50a, ADR-295): the ones the engineer typed in Fusion; with no typed number the
# model's own when it is an exact one (`exact_places`); else the normal 1 in mm and 2 in inches (ADR-281, ADR-282), never fewer. The
# drawing adds none of its own; a bend's allowance and deduction, worked out here, print one more (`tight`). Plain 'mm' or 'in' text,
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
    least = None            # the fewest places a typed or exact number prints with; None: neither is looked up
    typed = ()              # [[size mm, unit, decimals, kind]] the engineer typed in Fusion (ADR-295)
    _index = None

    def typed_places(self, value_mm, kind=None):
        """(fewest, most) decimals the engineer typed this size with in Fusion, or None. kind 'dia': a diameter asks the typed
        diameters first, any other size the lengths. A size typed in the other unit keeps its row of the block."""
        if not self.typed:
            return None
        if self._index is None:
            self._index = {}
            for size, unit, places, what in self.typed:
                n = places if unit == str(self) else _across(places, self)
                self._index.setdefault(round(size, 3), []).append((what == 'dia', n))
        key = round(abs(float(value_mm)), 3)
        rows = [r for k in (key, round(key - .001, 3), round(key + .001, 3)) for r in self._index.get(k, ())]
        found = [n for dia, n in rows if dia == (kind == 'dia')] or [n for _dia, n in rows]
        return (min(found), max(found)) if found else None


def typed_rows(found):
    """A drawing's `typed_sizes` from the rows of the Fusion read (SR Export's sidecar_core.typed_size), each once."""
    return [list(r) for r in sorted({(r['size_mm'], 'in' if r['unit'] in ('in', 'ft') else 'mm', r['decimals'],
                                      'dia' if r['kind'] == 'diameter' else '') for r in found or () if r.get('size_mm')})]


def _across(places, units):
    """The places that keep a size of the other unit in its row of the block: X.XX mm is .XXX in."""
    return min(places + 1, INCH_DECIMALS) if units_of(units) == 'in' else min(max(places - 1, MM_PLACES), 2)


EXACT = {'mm': 3, 'in': 4}      # the most places a number counts as exact with


def exact_places(value_mm, units):
    """The places of a size nobody typed as one number, when the model has it exactly (up to 3 in mm, 4 in inches, or a 64th), or
    exactly in the other unit. None for a size with no exact number: it prints with the normal places."""
    def own(unit):
        v = from_mm(value_mm, unit)
        close = 1.1e-5 / MM_PER[unit]
        n = next((n for n in range(EXACT[unit] + 1) if abs(v - round(v, n)) <= close), None)
        return EXACT[unit] if n is None and unit == 'in' and abs(v * 64 - round(v * 64)) <= 64 * close else n
    n = own(units_of(units))
    if n is not None:
        return n
    n = own(other(units))
    return None if n is None else _across(n, units)


def shown_units(props):
    """The units to print a drawing's sizes in: pass it wherever `num` and `primary_decimals` take units. An inch drawing
    prints INCH_PLACES, a metric one MM_PLACES, and a size typed or exact in the model its own (ADR-295). A sheet metal drawing issued
    before ADR-273 keeps its look until it is changed."""
    props = props or {}
    units = props.get('units') or 'mm'
    metal = props.get('sheet_metal')
    old = isinstance(metal, dict) and not metal.get('bend_names')
    if units_of(units) != 'in':
        return 'mm' if old else _shown('mm', mm_places=MM_PLACES, least=MM_PLACES, typed=props.get('typed_sizes') or ())
    if old:
        return _shown('in')
    return _shown('in', places=INCH_PLACES, least=INCH_PLACES, typed=props.get('typed_sizes') or ())


def _shown(units, **places):
    out = Shown(units)
    out.__dict__.update(places)
    return out


_WATCH = threading.local()


@contextmanager
def watch_sizes():
    """The sizes printed with no tolerance of their own while a sheet is drawn: a set of their texts, for Checks (ADR-295)."""
    before, _WATCH.seen = getattr(_WATCH, 'seen', None), set()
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


def model_decimals(value_mm, units, kind=None, decimals=None):
    """The decimals the model gives a size (ADR-295): the ones typed in Fusion, else those of its exact number, else None. Never fewer
    than the drawing's normal ones: a plain 10 would take the whole-number row of the tolerance block. Two features typed the one size
    with different decimals: the fewest, or the engineer's own `decimals` between them."""
    least = getattr(units, 'least', None)
    if least is None or kind == 'tapped':       # a bore Fusion worked out from its thread
        return None
    span = units.typed_places(value_mm, kind)
    if span is None:
        n = exact_places(value_mm, units) if decimals is None else None
        return None if n is None else max(n, least)
    low, high = (max(n, least) for n in span)
    return low if decimals is None else min(max(int(decimals), low), high)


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


def primary_decimals(value_mm, units, decimals=None, kind=None):
    """Decimals a primary value prints with: the model's own (`model_decimals`), the dimension's, else the unit's normal ones. A
    tolerance never lengthens the size it stands beside."""
    own = model_decimals(value_mm, units, kind, decimals)
    if own is not None:
        return own
    if decimals is not None:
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
