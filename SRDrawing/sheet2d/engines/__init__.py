"""Pluggable view engines, and the display settings every view has (ADR-074).

The sheet asks an engine for one view's lines. Every engine returns the same
line dicts. Line styles: 'vis' (visible edge), 'thin' (tangent edge), 'tand'
(tangent edge drawn dashed), 'hid' (hidden edge, dashed: only in the hidden
lines visible mode), 'ctr' (centre line) and 'thr' (thin thread-symbol line).

The drawing-wide View quality (PRESETS, ADR-077) is the quality every new
view starts at. The bake-off picked XQ for both: draft is Quick Look, high
is Exact Lines.

Each view has, like a SOLIDWORKS drawing view:
- a display mode (VIEW_STYLES): 'shaded' (shaded with edges: a shaded picture
  under the visible edges), 'visible' (hidden lines removed, the default),
  'hidden_dashed' (hidden lines visible, dashed) or 'wireframe' (every edge,
  solid). Every mode projects the edges as they would look in real life.
- a quality (QUALITIES): 'draft' (coarser depth picture, fast) or 'high'.
- tangent edges (TANGENTS): 'visible' (thin solid, the default), 'hidden' or
  'dashed'.
"""
VIEW_STYLES = ('shaded', 'visible', 'hidden_dashed', 'wireframe')
QUALITIES = ('draft', 'high')
TANGENTS = ('visible', 'hidden', 'dashed')
DEFAULT_DISPLAY = {'style': 'visible', 'quality': 'high', 'tangent': 'visible'}  # tangent default: ADR-084
_LABELS = {'shaded': 'Shaded with edges', 'visible': 'Hidden lines removed',
           'hidden_dashed': 'Hidden lines visible', 'wireframe': 'Wireframe',
           'draft': 'Draft', 'high': 'High quality'}
TANGENT_LABELS = {'visible': 'Visible', 'hidden': 'Hidden', 'dashed': 'Dashed'}
# Small parts draw as their outline (no inner edges) by SIZE (ADR-114, Daniel T7a): a part whose largest box side
# is under this percent of the model's longest box side. A drawing setting (properties['small_part_pct']); 0 = off.
SMALL_PART_PCT = 2.0


def small_part_pct(value=None):
    """The size cutoff in percent: SMALL_PART_PCT when unset, 0 turns it off. Refused outside 0 to 50."""
    if value in (None, ''):
        return SMALL_PART_PCT
    value = float(value)
    if not 0 <= value <= 50:
        raise ValueError('small_part_pct must be from 0 to 50')
    return value


def mode_label(value):
    """The words the editor shows for a display mode or a quality."""
    return _LABELS[value]


def check_display(style=None, quality=None, tangent=None):
    """(style, quality, tangent) with the defaults filled in. An unknown value is refused."""
    style = style or DEFAULT_DISPLAY['style']
    quality = quality or DEFAULT_DISPLAY['quality']
    tangent = tangent or DEFAULT_DISPLAY['tangent']
    if style not in VIEW_STYLES:
        raise ValueError('view display must be one of %s' % ', '.join(VIEW_STYLES))
    if quality not in QUALITIES:
        raise ValueError('view quality must be one of %s' % ', '.join(QUALITIES))
    if tangent not in TANGENTS:
        raise ValueError('tangent edges must be one of %s' % ', '.join(TANGENTS))
    return style, quality, tangent


def display_of(item):
    """(style, quality, tangent) of a view element or a view's registered lines."""
    item = item or {}
    return check_display(item.get('style'), item.get('quality'), item.get('tangent'))


def apply_tangent(lines, tangent):
    """Tangent edges ('thin') as the view asks: kept, left out, or drawn dashed ('tand').
    A hidden tangent edge ('hid' with tangent=True) goes when tangent edges are hidden."""
    if tangent == 'visible':
        return list(lines)
    out = []
    for line in lines:
        style = line.get('style')
        if style in ('thin', 'tand'):
            if tangent == 'hidden':
                continue
            line = dict(line, style='tand')
        elif style == 'hid' and line.get('tangent') and tangent == 'hidden':
            continue
        out.append(line)
    return out


def restyle_tangents(lines, old, new):
    """The lines of a view drawn with tangent edges `old`, redrawn with `new`, or None when that needs the model
    (the tangent edges were left out)."""
    if old == new:
        return list(lines)
    if old == 'hidden':
        return None
    back = [dict(ln, style='thin') if ln.get('style') == 'tand' else ln for ln in lines]
    return apply_tangent(back, new)


def _xq():
    from vieweng.xq import XqEngine
    return XqEngine()


def _fusion():
    from vieweng.fusion import FusionEngine
    return FusionEngine()

# The drawing-wide View quality (ADR-077): the quality every new view starts at; a view's own quality
# overrides it. Same words as a view's quality. Both are XQ: draft is Quick Look, high is Exact Lines
# (ADR-052). The old mesh line engine is not a choice.
PRESETS = {
    'draft': ('xq', 'quick'),
    'high': ('xq', 'exact'),
}
_OLD_PRESET_WORDS = {'hq': 'high'}   # drawings saved before ADR-077


def check_preset(preset):
    """The drawing-wide View quality word ('draft' or 'high'); an older drawing's 'hq' reads as 'high'.
    Anything else is refused."""
    key = (preset or '').strip().lower()
    key = _OLD_PRESET_WORDS.get(key, key)
    if key not in PRESETS:
        raise ValueError('view quality must be one of %s' % ', '.join(PRESETS))
    return key


def default_quality(properties):
    """The quality a new view starts at: the drawing's View quality, or the view default when it has none."""
    preset = (properties or {}).get('view_preset')
    return check_preset(preset) if preset else DEFAULT_DISPLAY['quality']

# Built on first use. Building it at import time loads vieweng.xq while that
# module is still importing this package, which crashes a worker process.
_ENGINES = None


def _registry():
    global _ENGINES
    if _ENGINES is None:
        _ENGINES = {'xq': _xq(), 'fusion': _fusion()}
    return _ENGINES


def engine_names():
    return tuple(_registry())


def get_engine(name):
    engines = _registry()
    key = (name or '').strip().lower()
    if key not in engines:
        raise ValueError('view engine must be one of %s' % ', '.join(engines))
    return engines[key]


def engine_for_preset(preset):
    """(engine, mode, note). note is set when that engine cannot run.

    There is no mesh fallback. Lines come from exact edges, or from Fusion.
    """
    name, mode = PRESETS[check_preset(preset or 'draft')]
    chosen = get_engine(name)
    _ok, why = chosen.available()
    return chosen, mode, why


LINE_STYLES = ('vis', 'thin', 'tand', 'hid', 'ctr', 'thr')


def normalize_lines(lines):
    """Every line in one of LINE_STYLES: 'tan' is a tangent edge ('thin'), 'hidden' or 'dash' a hidden edge."""
    out = []
    for line in lines or []:
        style = line.get('style') or 'vis'
        item = dict(line)
        if style in ('hid', 'hidden', 'dash'):
            item['style'] = 'hid'
        elif style in ('tan', 'thin'):
            item['style'] = 'thin'
        elif style not in LINE_STYLES:
            item['style'] = 'vis'
        out.append(item)
    return out


def project_view(engine, name, parts=None, step=None, **opts):
    """One view from the named engine, its lines in the standard styles."""
    eng = engine if hasattr(engine, 'project_view') else get_engine(engine)
    ok, why = eng.available()
    if not ok:
        raise RuntimeError(why)
    view = eng.project_view(name, parts=parts, step=step, **opts)
    view = dict(view)
    view['lines'] = normalize_lines(view.get('lines'))
    view['engine'] = eng.name
    counts = {}
    for line in view['lines']:
        counts[line['style']] = counts.get(line['style'], 0) + 1
    view['style_counts'] = counts
    return view
