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
from decimal import ROUND_HALF_UP, Decimal

MM_PER = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'in': 25.4, 'ft': 304.8}
DRAWING_UNITS = ('mm', 'in')
# Decimals shown when a dimension sets none (handbuilt-cad DRAWING-RULES 50a: "decimal places follow the fit, not the
# machine"). In mm 1 (17.0, 31.4), in inches 2, sheet metal too (ADR-279, ADR-281, ADR-282). A hole with a
# tolerance of its own and a bend's radius, allowance and deduction get one more (`tight`). Plain 'mm' or 'in' text, with no drawing: at most 2 with zeros dropped, or 3.
# An alternate value: 1 in mm, 3 in inches.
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


def shown_units(props):
    """The units to print a drawing's sizes in: pass it wherever `num` and `primary_decimals` take units. An inch drawing
    prints INCH_PLACES, a metric one MM_PLACES, so sizes alike take one row of the block (handbuilt-cad DRAWING-RULES 50a,
    ADR-281, ADR-282). A sheet metal drawing issued before ADR-273 keeps its look until it is changed."""
    props = props or {}
    units = props.get('units') or 'mm'
    metal = props.get('sheet_metal')
    old = isinstance(metal, dict) and not metal.get('bend_names')
    if units_of(units) != 'in':
        return 'mm' if old else _shown('mm', mm_places=MM_PLACES)
    return _shown('in', places=INCH_DECIMALS if old else INCH_PLACES)


def _shown(units, **places):
    out = Shown(units)
    out.__dict__.update(places)
    return out


def tight(units):
    """`units` for the size and the place of a hole with a tolerance of its own, and for a bend's numbers: one more decimal (3 in inches, 2 in mm)."""
    if units_of(units) == 'in':
        return _shown('in', places=INCH_DECIMALS)
    return units if mm_places(units) is None else _shown('mm', mm_places=max(2, mm_places(units)))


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


def primary_decimals(value, units, decimals=None, tol=None):
    """Decimals a primary value prints with: the dimension's own, its tolerance's, else the unit's default."""
    if decimals is not None:
        return int(decimals)
    if tol and tol.get('decimals') is not None:
        return int(tol['decimals'])
    if units_of(units) == 'in':
        return inch_places(units)
    if mm_places(units) is not None:
        return max(mm_places(units), _tol_places(tol))
    return 2 if abs(value * 10 - round(value * 10)) > 1e-6 else 1      # never a bare whole number (ADR-158)


def _tol_places(tol):
    """The decimals a metric tolerance needs: its value never says more than the size it belongs to (31.39 \u00b10.05)."""
    if not tol or tol['kind'] not in ('pm', 'dev', 'limits', 'fit'):
        return 0
    if tol['kind'] == 'fit':
        return 2
    said = [('%.3f' % abs(tol[k])).rstrip('0').split('.')[1] for k in ('value', 'plus', 'minus', 'upper', 'lower') if tol.get(k) is not None]
    return max(len(t) for t in said)


def alt_text(value_mm, alt_units, decimals=None):
    """'[1.000]': the alternate value in brackets (ISO 129-1)."""
    u = units_of(alt_units)
    d = ALT_DECIMALS[u] if decimals is None else int(decimals)
    text = places_text(from_mm(value_mm, u), d)
    if u == 'in' and text.startswith('0.'):
        text = text[1:]   # inch values drop the leading zero (ASME), as primary inch values do
    return '[%s]' % text
