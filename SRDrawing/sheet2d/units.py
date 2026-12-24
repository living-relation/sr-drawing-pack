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

MM_PER = {'mm': 1.0, 'cm': 10.0, 'm': 1000.0, 'in': 25.4, 'ft': 304.8}
DRAWING_UNITS = ('mm', 'in')
# Decimals shown when a dimension sets none: a primary mm value keeps the engine's rule (2, or 1 when that
# says it all: 50.0); an alternate value 1 in mm, 3 in inches. Inch part and assembly drawings print 2 places, so a
# size is held to the .XX row unless the engineer gives it 3 (a tight fit); sheet metal and weldments keep 3 (ADR-221,
# handbuilt-cad DRAWING-RULES 50a: "decimal places follow the fit, not the machine").
INCH_DECIMALS = 3
INCH_PLACES = 2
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
    """A drawing's units as its sizes print them: 'in' with the inch places of that drawing, 'mm' with fixed places on sheet
    metal (None: at most 2, zeros dropped)."""
    places = INCH_DECIMALS
    mm_places = None


def shown_units(props):
    """The units to print a drawing's sizes in: pass it wherever `num` and `primary_decimals` take units. An inch part
    or assembly drawing prints INCH_PLACES places; a sheet metal part and a weldment keep three. Metric sheet metal always
    prints 2, so every size takes the X.XX row of the block (handbuilt-cad DRAWING-RULES 50a, ADR-273)."""
    props = props or {}
    units = props.get('units') or 'mm'
    if units_of(units) != 'in':
        metal = props.get('sheet_metal')
        if not (isinstance(metal, dict) and metal.get('bend_names')):       # or a drawing issued before ADR-273
            return units_of(units)
        out = Shown('mm')
        out.mm_places = 2
        return out
    out = Shown('in')
    weld = props.get('weldment')
    three = isinstance(props.get('sheet_metal'), dict) or isinstance(weld, dict)
    out.places = INCH_DECIMALS if three else INCH_PLACES
    return out


def inch_places(units):
    """The inch places `units` asks for: a drawing's own (shown_units), else three."""
    return getattr(units, 'places', INCH_DECIMALS)


def mm_places(units):
    """The fixed metric places `units` asks for (sheet metal), or None."""
    return getattr(units, 'mm_places', None)


def from_mm(value_mm, units):
    return float(value_mm) / MM_PER[units_of(units)]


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
        return mm_places(units)
    return 2 if abs(value * 10 - round(value * 10)) > 1e-6 else 1      # never a bare whole number (ADR-158)


def alt_text(value_mm, alt_units, decimals=None):
    """'[1.000]': the alternate value in brackets (ISO 129-1)."""
    u = units_of(alt_units)
    d = ALT_DECIMALS[u] if decimals is None else int(decimals)
    text = '%.*f' % (d, from_mm(value_mm, u))
    if u == 'in' and text.startswith('0.'):
        text = text[1:]   # inch values drop the leading zero (ASME), as primary inch values do
    return '[%s]' % text
