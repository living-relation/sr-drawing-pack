"""Text with drawn ISO symbols (ADR-135).

The embedded font (DejaVu Sans) has no counterbore (⌴, U+2334) or countersink (⌵, U+2335) glyph, so those two
are drawn as lines in the text's place, the shapes of ISO 129-1 / ASME Y14.5: the counterbore an open-topped
square, the countersink a 90° V. Everything else is ordinary text. Horizontal lines of text only (callouts).
"""
from .font import text_width_mm

DRAWN = {'⌴': 'cbore', '⌵': 'csk'}
SYMBOL_W = 0.95   # of the text height, with its spaces


def has_symbols(text):
    return any(ch in DRAWN for ch in str(text))


def _runs(line):
    out, buf = [], ''
    for ch in line:
        if ch in DRAWN:
            if buf:
                out.append(('t', buf))
                buf = ''
            out.append(('s', DRAWN[ch]))
        else:
            buf += ch
    if buf:
        out.append(('t', buf))
    return out


def line_width(line, h):
    return sum(text_width_mm(v, h) if k == 't' else SYMBOL_W * h for k, v in _runs(line))


def draw_symbol(sh, kind, x, base, h, sty='dim'):
    """One symbol with its left edge at x on baseline `base`, h the text height."""
    w = 0.7 * h
    x0 = x + 0.12 * h
    top = base + 0.72 * h
    if kind == 'cbore':
        sh.pl([(x0, top), (x0, base), (x0 + w, base), (x0 + w, top)], sty)
    else:
        sh.pl([(x0, top), (x0 + w / 2.0, top - w / 2.0), (x0 + w, top)], sty)   # 90 degrees


def draw_line(sh, x, base, line, h, ha='left'):
    """One line of text with drawn symbols, its baseline at `base`."""
    width = line_width(line, h)
    if ha == 'right':
        x -= width
    elif ha == 'center':
        x -= width / 2.0
    for kind, value in _runs(line):
        if kind == 't':
            sh.txt(x, base, value, h=h, ha='left', va='bottom')
            x += text_width_mm(value, h)
        else:
            draw_symbol(sh, value, x, base, h)
            x += SYMBOL_W * h
    return width


def draw_lines(sh, x, y, lines, h, ha='left', va='bottom'):
    """Several lines (1.6 x h apart, as the sheet's text): with va 'bottom' the last line sits on y."""
    pitch = h * 1.6
    n = len(lines)
    base0 = y + pitch * (n - 1) if va == 'bottom' else y - h
    for i, line in enumerate(lines):
        draw_line(sh, x, base0 - i * pitch, line, h, ha)
