"""Letters cut into a part or raised on it get no sizes (ADR-341). Fusion says which faces a text made: the read of the design
(`fusion_read.letter_boxes`) gives the box of each one, model mm, kept in the drawing's properties under KEY. The outline of a
letter is then no edge, corner, hole or step to size, in any view. Nothing is told from its shape: a part whose model has no text has
no boxes, and a shape that only looks like a letter keeps its sizes."""
import math

KEY = 'letters'
TOL = 0.05      # mm


def boxes(props):
    return (props or {}).get(KEY) or []


def inside(box, others, tol=TOL):
    """True when `box` ([low corner + high corner], any number of axes) lies in one of the others."""
    n = len(box) // 2
    return any(all(o[k] - tol <= box[k] and box[n + k] <= o[n + k] + tol for k in range(n)) for o in others)


def without(features, props):
    """The model's holes without the round ones a letter made, such as the ring of an O: their bore is that letter's own face. A hole
    drilled inside a letter does not fill the letter's box and stays."""
    text = boxes(props)
    holes, bores = (features or {}).get('holes') or [], (features or {}).get('bores') or []
    if not text or len(holes) != len(bores):
        return features

    def lettered(rec, bore):
        d, r = rec['dir'], rec['dia'] / 2.0
        reach = [r * max(0.0, 1.0 - c * c) ** 0.5 for c in d]
        box = [min(p[k] for p in bore) - reach[k] for k in range(3)] + [max(p[k] for p in bore) + reach[k] for k in range(3)]
        return any(all(abs(a - b) <= TOL for a, b in zip(box, o)) for o in text)
    keep = [not lettered(h, b) for h, b in zip(holes, bores)]
    if all(keep):
        return features
    return dict(features, holes=[h for h, k in zip(holes, keep) if k], bores=[b for b, k in zip(bores, keep) if k])


def in_view(props, basis):
    """[[u0, v0, u1, v1]]: the letters' boxes in a view's plane; one that lies in another is left out."""
    out = []
    for o in boxes(props):
        lo, hi = [], []
        for axis in basis[1:]:
            ends = [sorted((o[k] * axis[k], o[3 + k] * axis[k])) for k in range(3)]
            lo.append(round(sum(e[0] for e in ends), 5))
            hi.append(round(sum(e[1] for e in ends), 5))
        if not inside(lo + hi, out, 0.0):
            out = [b for b in out if not inside(b, [lo + hi], 0.0)] + [lo + hi]
    return out


def shape_lines(lines, text):
    """A view's lines without those of a letter: a line, arc or circle that lies whole in the box of a letter's face."""
    return [ln for ln in lines if not inside(_line_box(ln), text)] if text else lines


def _line_box(ln):
    if ln.get('kind') in ('arc', 'circle') and ln.get('c'):
        (x, y), r = ln['c'], ln['r']
        if ln['kind'] == 'circle':
            return [x - r, y - r, x + r, y + r]
        a0, a1 = sorted((ln['a0'], ln['a1']))
        turns = [a0, a1] + [q * math.pi / 2 for q in range(int(a0 // (math.pi / 2)), int(a1 // (math.pi / 2)) + 1) if a0 < q * math.pi / 2 < a1]
        pts = [(x + r * math.cos(t), y + r * math.sin(t)) for t in turns]
    else:
        pts = ln.get('pts') or [ln['a'], ln['b']]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]
