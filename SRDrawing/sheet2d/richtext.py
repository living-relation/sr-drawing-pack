"""Rich-text notes on the sheet (ADR-141, Daniel f1a 2026-12-14: SOLIDWORKS Note parity).

A text note (element type 'text_note') is a block of paragraphs placed at (x, y), its top left corner in sheet mm,
with an optional leader whose tip (ax, ay) is tied to a model edge like any other annotation (sheet2d.anchors).
Each paragraph is {'bullet': bool, 'runs': [run, ...]}; each run is
{'t': text, 'b': bold, 'i': italic, 'u': underline, 'sup': superscript, 'sub': subscript, 'h': text height mm}.
Only true flags and an own height are kept.

The note is laid out here into the sheet's ordinary drawing items (text, lines, the italic item 'it'), so the
editor's screen and the PDF draw the very same items and cannot differ. Counterbore and countersink are drawn as
lines, as in hole callouts (sheet2d.symbols): the font has no glyph for them.

Plain Python: no Fusion and no OCP.
"""
import math

from .font import text_width_mm
from .symbols import DRAWN, SYMBOL_W, draw_symbol

DEFAULT_H = 3.0          # note text height, sheet mm (ASME Y14.2 minimum is 3 mm for notes)
H_RANGE = (1.5, 12.0)
PITCH = 1.6              # line pitch, of the tallest text on the line (as the sheet's other text)
SUP_SCALE = 0.62         # superscript and subscript height, of the run's height
SUP_RISE = 0.48          # superscript baseline rise, of the line's height
SUB_DROP = 0.18          # subscript baseline drop
BULLET = '•'
BULLET_INDENT = 1.4      # text after a bullet starts this many text heights in
SHOULDER = 2.5           # the leader's short horizontal shoulder at the text, sheet mm
DOT_R = 0.45             # a leader that ends on a face gets a dot, not an arrow
FLAGS = ('b', 'i', 'u', 'sup', 'sub')
# The editor's symbol buttons: (label, character). Counterbore and countersink print as drawn lines.
SYMBOLS = (
    ('Diameter', '⌀'), ('Plus-minus', '±'), ('Degree', '°'), ('Counterbore', '⌴'),
    ('Countersink', '⌵'), ('Depth', '↧'), ('Square', '□'), ('Centerline', '℄'),
)


# ---------------------------------------------------------------- the stored form
def normalize_paras(paras=None, text=None):
    """Checked paragraphs from `paras`, or from plain `text` (one paragraph per line; a line starting with
    '- ' or a bullet is a bullet)."""
    if paras is None:
        paras = []
        for line in str(text or '').split('\n'):
            bullet = line.startswith('- ') or line.startswith(BULLET)
            body = line[2:] if line.startswith('- ') else line.lstrip(BULLET).lstrip() if bullet else line
            paras.append({'bullet': bullet, 'runs': [{'t': body}] if body else []})
    if not isinstance(paras, list):
        raise ValueError('paras is a list of {bullet, runs}')
    out = []
    for para in paras:
        if not isinstance(para, dict):
            raise ValueError('each paragraph is {bullet, runs}')
        runs = []
        for run in para.get('runs') or []:
            if not isinstance(run, dict):
                raise ValueError('each run is {t, b, i, u, sup, sub, h}')
            t = str(run.get('t') or '').replace('\r', '').replace('\n', ' ')
            if not t:
                continue
            clean = {'t': t}
            for flag in FLAGS:
                if run.get(flag):
                    clean[flag] = True
            if clean.get('sup') and clean.get('sub'):
                del clean['sub']
            if run.get('h') not in (None, ''):
                h = float(run['h'])
                if not H_RANGE[0] <= h <= H_RANGE[1]:
                    raise ValueError('text height must be %g to %g mm' % H_RANGE)
                clean['h'] = h
            if runs and {k: v for k, v in runs[-1].items() if k != 't'} == {k: v for k, v in clean.items() if k != 't'}:
                runs[-1]['t'] += t      # same look: one run
            else:
                runs.append(clean)
        out.append({'bullet': bool(para.get('bullet')), 'runs': runs})
    while out and not out[-1]['runs'] and len(out) > 1:
        out.pop()
    if not any(p['runs'] for p in out):
        raise ValueError('a note needs some text')
    return out


def plain_text(paras):
    """The note as plain text, one line per paragraph (a bullet as '- ')."""
    return '\n'.join(('- ' if p.get('bullet') else '') + ''.join(r['t'] for r in p.get('runs') or [])
                     for p in paras or [])


# ---------------------------------------------------------------- layout
def _run_h(run, base_h):
    h = float(run.get('h') or base_h)
    return h * SUP_SCALE if run.get('sup') or run.get('sub') else h


def _width(text, run, base_h):
    """Width on paper of a piece of a run; drawn symbols count as SYMBOL_W of the height."""
    h = _run_h(run, base_h)
    plain = ''.join(ch for ch in text if ch not in DRAWN)
    return text_width_mm(plain, h, bool(run.get('b'))) + sum(SYMBOL_W * h for ch in text if ch in DRAWN)


def _words(run):
    """A run split into words with their trailing spaces, so lines wrap between words."""
    out, buf = [], ''
    for ch in run['t']:
        buf += ch
        if ch == ' ':
            out.append(buf)
            buf = ''
    if buf:
        out.append(buf)
    return out


def layout(el):
    """The note's lines: [{'base': y, 'h': tallest height, 'pieces': [(x, text, run)], 'bullet': x or None}],
    and its box (x0, y0, x1, y1). Lines wrap at el['width'] (sheet mm) when it is set."""
    base_h = float(el.get('h') or DEFAULT_H)
    x0, top = float(el['x']), float(el['y'])
    width = float(el.get('width') or 0.0)
    lines = []
    for para in el.get('paras') or []:
        indent = BULLET_INDENT * base_h if para.get('bullet') else 0.0
        start = x0 + indent
        cur = {'pieces': [], 'bullet': x0 if para.get('bullet') else None, 'right': start}
        para_lines = [cur]
        for run in para.get('runs') or []:
            for word in _words(run):
                w = _width(word, run, base_h)
                if width and cur['pieces'] and cur['right'] + _width(word.rstrip(' '), run, base_h) > x0 + width:
                    cur = {'pieces': [], 'bullet': None, 'right': start}
                    para_lines.append(cur)
                    if word.strip() == '':
                        continue
                last = cur['pieces'][-1] if cur['pieces'] else None
                if last is not None and last[2] is run:
                    cur['pieces'][-1] = (last[0], last[1] + word, run)
                else:
                    cur['pieces'].append((cur['right'], word, run))
                cur['right'] += w
        lines.extend(para_lines)
    y = top
    right = x0
    for line in lines:
        tall = max([float(r.get('h') or base_h) for _x, _t, r in line['pieces']] or [base_h])
        line['h'] = tall
        line['base'] = y - tall
        y -= tall * PITCH
        trimmed = [(px, t.rstrip(' ') if i == len(line['pieces']) - 1 else t, r)
                   for i, (px, t, r) in enumerate(line['pieces'])]
        line['pieces'] = trimmed
        if trimmed:
            px, t, r = trimmed[-1]
            right = max(right, px + _width(t, r, base_h))
    bottom = (lines[-1]['base'] if lines else top - base_h) - 0.25 * base_h
    if width:
        right = max(right, x0 + width)
    return lines, (x0, bottom, right, top)


def note_box(el):
    return layout(el)[1]


# ---------------------------------------------------------------- drawing
def _italic(sh, x, base, text, h, bold):
    sh.items.append(('it', float(x), float(base), str(text), float(h), bool(bold)))


def _draw_piece(sh, x, base, text, run, line_h, base_h):
    h = _run_h(run, base_h)
    b = base
    if run.get('sup'):
        b = base + SUP_RISE * line_h
    elif run.get('sub'):
        b = base - SUB_DROP * line_h
    bold = bool(run.get('b'))
    lead = len(text) - len(text.lstrip(' '))
    if lead:
        # leading spaces only move the pen: SVG text would drop them, so the screen and the PDF stay alike
        x += text_width_mm(' ' * lead, h, bold)
        text = text[lead:]
    start = x
    buf = ''

    def flush(at):
        if not buf:
            return at
        if run.get('i'):
            _italic(sh, at, b, buf, h, bold)
        else:
            sh.txt(at, b, buf, h=h, ha='left', va='bottom', bold=bold)
        return at + text_width_mm(buf, h, bold)
    for ch in text:
        if ch in DRAWN:
            x = flush(x)
            buf = ''
            draw_symbol(sh, DRAWN[ch], x, b, h, 'thin')
            x += SYMBOL_W * h
        else:
            buf += ch
    x = flush(x)
    if run.get('u') and x > start:
        sh.line((start, b - 0.18 * h), (x, b - 0.18 * h), 'thin')
    return x


def leader_start(el, box=None):
    """Where the leader leaves the text: the end of the shoulder beside the first line, on the side of the tip."""
    lines, box = layout(el) if box is None else (None, box)
    x0, _y0, x1, top = box
    first = (lines[0]['base'] + lines[0]['h'] / 2.0) if lines else top - float(el.get('h') or DEFAULT_H) / 2.0
    ax = float(el['ax'])
    if ax >= (x0 + x1) / 2.0:
        return (x1 + 0.8, first), (x1 + 0.8 + SHOULDER, first)
    return (x0 - 0.8, first), (x0 - 0.8 - SHOULDER, first)


def draw_text_note(sh, el):
    """Draw a text note: its runs, bullets, underlines, drawn symbols and its leader."""
    base_h = float(el.get('h') or DEFAULT_H)
    lines, box = layout(el)
    for line in lines:
        if line['bullet'] is not None:
            sh.txt(line['bullet'], line['base'], BULLET, h=base_h, ha='left', va='bottom')
        for x, text, run in line['pieces']:
            if text:
                _draw_piece(sh, x, line['base'], text, run, line['h'], base_h)
    if el.get('ax') is not None and el.get('ay') is not None:
        (sx, sy), (ex, ey) = leader_start(el, box)
        ax, ay = float(el['ax']), float(el['ay'])
        sh.pl([(sx, sy), (ex, ey), (ax, ay)], 'dim')
        dx, dy = ax - ex, ay - ey
        d = math.hypot(dx, dy)
        kind = ((el.get('anchors') or {}).get('a') or {}).get('kind')
        if kind == 'point':
            _dot(sh, ax, ay)          # on a face (SOLIDWORKS: a dot when the leader is not on an edge)
        elif d > 0.5:
            from .canvas import _arrow
            _arrow(sh, (ax, ay), dx / d, dy / d)
    return box


def _dot(sh, x, y, r=DOT_R, n=10):
    pts = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    for k in range(n):
        sh.tri([(x, y), pts[k], pts[(k + 1) % n]])
