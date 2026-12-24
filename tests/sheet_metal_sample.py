"""SM-101, handbuilt-cad's sheet metal sample (examples/sheetmetal/geom.py at 4becf0d, read-only source, ADR-009): a
16 GA steel bracket 4 x 3 x 1.5 in with two side flanges and a back tab, as the facts SR Drawing reads from Fusion."""
import math

IN = 25.4
T, R, K = .0598 * IN, .071 * IN, .40
W, D, H = 4 * IN, 3 * IN, 1.5 * IN
TX0, TX1, HT = 1 * IN, 3 * IN, 1 * IN
RW, REX, TR = .140 * IN, .030 * IN, T + R
BA = math.pi / 2 * (R + K * T)
LF, LB = H - TR, W - 2 * TR
XT, XB0 = 2 * LF + 2 * BA + LB, LF + BA
YB = D - TR
YT = YB + BA + (HT - TR)


def fx(x):
    return x - TR + XB0


def lines(pts):
    return [{'kind': 'line', 'a': list(a), 'b': list(b)} for a, b in zip(pts, pts[1:] + pts[:1])]


def facts(reliefs=True, material='Steel', rule='Steel (in)', **over):
    x0, x1 = fx(TX0), fx(TX1)
    yr = D - TR - REX
    if reliefs:
        outer = [(0, 0), (XT, 0), (XT, D), (x1 + RW, D), (x1 + RW, yr), (x1, yr), (x1, YT), (x0, YT), (x0, yr),
                 (x0 - RW, yr), (x0 - RW, D), (0, D)]
    else:
        outer = [(0, 0), (XT, 0), (XT, D), (x1, D), (x1, YT), (x0, YT), (x0, D), (0, D)]
    holes = [(fx(x * IN), y * IN, .201 * IN) for x, y in ((.75, .75), (3.25, .75), (.75, 2), (3.25, 2))]
    for y in (.75, 2.25):
        holes += [(LF - (IN - TR), y * IN, .266 * IN), (XT - LF + (IN - TR), y * IN, .266 * IN)]
    holes.append((fx(2 * IN), YB + BA + (.6 * IN - TR), .375 * IN))
    bends = [((LF + BA / 2, 0), (LF + BA / 2, D)), ((XT - LF - BA / 2, 0), (XT - LF - BA / 2, D)),
             ((x0, YB + BA / 2), (x1, YB + BA / 2))]
    out = {'component': 'SM-101 BRACKET', 'material': material, 'rule': rule, 'k': K, 'radius': R, 'radii': [R],
           'thickness': T,
           'flat': {'loops': [{'outer': True, 'edges': lines(outer)}] +
                    [{'outer': False, 'edges': [{'kind': 'circle', 'c': [x, y], 'r': d / 2}]} for x, y, d in holes],
                    'bends': [{'p0': list(p), 'p1': list(q), 'up': True, 'angle': 90.0} for p, q in bends]}}
    out.update(over)
    return out


def drawing(units='in', answers=None, **kw):
    """A drawing with an empty first sheet, the sheet metal facts and the answers. No bent model comes with the sample,
    so the side its flat pattern shows is answered too (ADR-274)."""
    from sheet2d.commands import execute
    doc = execute(None, 'add_sheet', {'id': 's1', 'name': 'Sheet 1'})['document']
    for field, value in (('title', 'BRACKET'), ('pn', 'SM-101'), ('company', 'SAMPLE CO')):
        doc = execute(doc, 'set_title', {'field': field, 'value': value})['document']
    doc = execute(doc, 'set_drawing_units', {'units': units, 'source': 'fusion'})['document']
    doc = execute(doc, 'place_notes', {'sheet': 's1', 'x': 14, 'y': 62, 'width': 128})['document']
    doc = execute(doc, 'sheet_metal', {'facts': facts(**kw)})['document']
    for key, value in dict(answers or {'cut': 'laser'}, flat_side='same').items():
        doc = execute(doc, 'sheet_metal', {'key': key, 'value': value})['document']
    return doc
