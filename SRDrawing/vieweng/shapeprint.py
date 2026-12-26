"""One value for the shape of a model, whatever color it has and however it was built (ADR-342).

The text of a STEP file (sheet2d.drawingfile.model_fingerprint) changes with a color, and with a cut that was made and taken back. Here every
face is measured instead: its kind, its area, its middle and how it is spread around that middle, where it stands in the model. The spread has a
sign for each pair of axes, so a mirrored part gives another value. A part moved in its file gives another value too. In doubt there is no value: a
face that could not be read or measured counts as a changed model, never as the same one."""
import hashlib
import math
import re

# Finer than any change an engineer makes. A size typed in inches ends on 5 in the fourth decimal of a millimeter, where noise in the last digit would
# round both ways, so the steps are shifted off such values.
STEP_MM, STEP_MM2, STEP_SPREAD = 0.0001, 0.001, 0.001
SHIFT = 0.2371
_FACE = re.compile(rb'=\s*(?:ADVANCED_FACE|FACE_SURFACE)\s*\(')
_PRODUCT = re.compile(rb"\bPRODUCT\s*\(\s*('(?:[^']|'')*')\s*,\s*('(?:[^']|'')*')\s*,\s*('(?:[^']|'')*'|\$)")
_known = {}         # {sha256 of the file: its value}: a large assembly takes most of a minute to read


def _step(value, size):
    return math.floor(value / size + SHIFT)


def _faces(shape):
    """([(kind, area, middle, spread)] of every face in the model's own axes, how many different ones the file has)."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from .xq import _cast
    out, own, walk = [], {}, TopExp_Explorer(shape, TopAbs_FACE)
    while walk.More():
        face = _cast(TopoDS, 'Face')(walk.Current())
        walk.Next()
        shared = face.TShape()       # one face of a part that sits in several places; kept, or its hash is given out again
        own[hash(shared)] = shared
        got = GProp_GProps()
        _cast(BRepGProp, 'SurfaceProperties')(face, got)
        area = got.Mass()
        if not area > 0:
            return [], 0
        at, m = got.CentreOfMass(), got.MatrixOfInertia()
        spread = [m.Value(i, j) / area for i, j in ((1, 1), (2, 2), (3, 3), (1, 2), (1, 3), (2, 3))]
        out.append((int(BRepAdaptor_Surface(face).GetType()), area, (at.X(), at.Y(), at.Z()), spread))
    return out, len(own)


def shape_print(step):
    """sha256 of the shape in a STEP file, or '' when it holds no face, or one of its faces could not be read or measured."""
    from .xq import _read_step
    try:
        with open(step, 'rb') as handle:
            data = handle.read()
    except OSError:
        return ''
    key = hashlib.sha256(data).hexdigest()
    if key not in _known:
        value, faces = '', len(_FACE.findall(data))
        try:
            shape, _names = _read_step(step) if faces else (None, [])       # the reader stops Python on a file without a part
            rows, own = _faces(shape) if shape is not None and not shape.IsNull() else ([], 0)
            if rows and own == faces:
                value = hashlib.sha256('\n'.join(sorted('%d %d %s %s' % (
                    kind, _step(area, STEP_MM2), ' '.join(str(_step(v, STEP_MM)) for v in at),
                    ' '.join(str(_step(v, STEP_SPREAD)) for v in spread)) for kind, area, at, spread in rows)).encode('ascii')).hexdigest()
        except Exception:  # noqa: BLE001 - no OCP here, or a file it cannot read: no value
            value = ''
        _known[key] = value
    return _known[key]


def same_shape(a, b, number=''):
    """True when two STEP files hold the same parts by name and the same shape, whatever their colors. number: what the part of this number itself is
    called does not count (sheet2d.drawingfile.same_model)."""
    from sheet2d.drawingfile import _VERSION
    said = []
    for step in (a, b):
        with open(step, 'rb') as handle:
            data = handle.read()
        named = [f for f in _PRODUCT.findall(data) if not number or f[1][1:].split(b' ')[0].rstrip(b"'") != number.encode()]
        said.append((len(_FACE.findall(data)), sorted([b"''" if t == b'$' else _VERSION.sub(b'', t) for t in f] for f in named)))
    if said[0] != said[1]:
        return False
    one = shape_print(a)
    return bool(one) and one == shape_print(b)
