"""Real threads in detail and section views (ADR-114, Daniel T8a).

A view's thread symbol lines carry 'thread' (the thread's index) and the view keeps, for each thread seen from the
side, its 2D facts ('threads': axis ends p0 and p1, unit normal n, minor and major radius r0 and r1, pitch,
internal, ends). With "Show real threads" on, a detail view swaps the visible symbol lines of each such thread
for a SOLIDWORKS-like realistic thread built from those facts: the 60 degree V profile on both sides, and crest
and root lines across at pitch spacing, slanted half a pitch like the helix seen from the side. Drawn only where
the symbol was visible, so the detail's own clip keeps it inside the view's region. Hidden (dashed) symbol lines
stay as they are. Pure 2D: no model read, so it adds no noticeable time to a redraw.

Pure Python. No Fusion import.
"""
import math

FLANK_DEG = 30.0  # half of the ISO / unified 60 degree thread angle

# ISO 261 coarse pitch by nominal diameter (mm): used only when a view has no measured pitch.
ISO_COARSE = ((1.6, 0.35), (2, 0.4), (2.5, 0.45), (3, 0.5), (4, 0.7), (5, 0.8), (6, 1.0), (8, 1.25),
              (10, 1.5), (12, 1.75), (14, 2.0), (16, 2.0), (20, 2.5), (24, 3.0), (30, 3.5), (36, 4.0))


def coarse_pitch(major_d):
    """ISO coarse pitch for the nearest listed diameter."""
    return min(ISO_COARSE, key=lambda row: abs(row[0] - major_d))[1]


def _project(p, origin, d):
    return (p[0] - origin[0]) * d[0] + (p[1] - origin[1]) * d[1]


def _line_pts(line):
    return line.get('pts') or []


def visible_span(info, lines):
    """(t0, t1) along the axis where this thread's symbol is visible, or None. t is model units from p0."""
    p0, p1 = info['p0'], info['p1']
    length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if length < 1e-9:
        return None
    d = ((p1[0] - p0[0]) / length, (p1[1] - p0[1]) / length)
    ts = [_project(p, p0, d) for line in lines
          if line.get('thread') == info['thread'] and line.get('style') != 'hid'
          and line.get('thread_part') in ('major', 'minor') for p in _line_pts(line)]
    if not ts:
        return None
    return max(0.0, min(ts)), min(length, max(ts))


def real_thread_lines(info, span):
    """Realistic thread lines of one side-view thread over span (t0, t1)."""
    p0 = info['p0']
    p1 = info['p1']
    length = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    d = ((p1[0] - p0[0]) / length, (p1[1] - p0[1]) / length)
    n = info['n']
    r0, r1 = float(info['r0']), float(info['r1'])
    pitch = info.get('pitch') or coarse_pitch(2.0 * r1)
    depth = r1 - r0
    flank = min(depth * math.tan(math.radians(FLANK_DEG)), 0.5 * pitch)
    flat = max(0.0, 0.5 * pitch - flank)  # crest and root flats share what the flanks leave
    t0, t1 = span
    crest_r, root_r = (r0, r1) if info.get('internal') else (r1, r0)

    def at(t, s):
        return (p0[0] + d[0] * t + n[0] * s, p0[1] + d[1] * t + n[1] * s)

    out = []
    # One side's profile, then the other's shifted half a pitch: the helix rises half a pitch across the diameter.
    for side, shift in ((1.0, 0.0), (-1.0, 0.5 * pitch)):
        ts, rs = [], []
        k = math.floor((t0 - shift) / pitch) - 1
        while True:
            base = shift + k * pitch
            if base > t1:
                break
            for dt, r in ((0.0, crest_r), (0.5 * flat, crest_r), (0.5 * flat + flank, root_r),
                          (1.5 * flat + flank, root_r), (1.5 * flat + 2 * flank, crest_r), (pitch, crest_r)):
                ts.append(base + dt)
                rs.append(r)
            k += 1
        pts = []
        for i, (t, r) in enumerate(zip(ts, rs)):
            if t0 <= t <= t1:
                pts.append(at(t, side * r))
            elif i and ts[i - 1] < t0 < t:  # cut the profile at the span's ends
                f = (t0 - ts[i - 1]) / (t - ts[i - 1])
                pts.append(at(t0, side * (rs[i - 1] + f * (r - rs[i - 1]))))
            elif i and ts[i - 1] < t1 < t:
                f = (t1 - ts[i - 1]) / (t - ts[i - 1])
                pts.append(at(t1, side * (rs[i - 1] + f * (r - rs[i - 1]))))
        if len(pts) >= 2:
            out.append({'kind': 'poly', 'style': 'vis', 'pts': pts, 'thread': info['thread'],
                        'thread_part': 'real'})
    # Crest lines (thick) and root lines (thin) across, from one side's crest to the other's half a pitch on.
    k = math.floor(t0 / pitch) - 1
    while k * pitch <= t1:
        for off, r, style in ((0.25 * flat, crest_r, 'vis'), (0.5 * pitch + 0.25 * flat, root_r, 'thr')):
            a_t = k * pitch + off
            b_t = a_t + 0.5 * pitch
            if t0 <= a_t and b_t <= t1:
                out.append({'kind': 'poly', 'style': style, 'pts': [at(a_t, r), at(b_t, -r)],
                            'thread': info['thread'], 'thread_part': 'real'})
        k += 1
    # The thread-end lines stay: a realistic thread still stops at them.
    return out


def with_real_threads(lines, threads):
    """The view's lines with each side-view thread drawn real where its symbol was visible."""
    if not threads:
        return list(lines)
    swap = {}
    for info in threads:
        span = visible_span(info, lines)
        if span and span[1] - span[0] > 1e-6:
            swap[info['thread']] = span
    if not swap:
        return list(lines)
    out = [line for line in lines
           if not (line.get('thread') in swap and line.get('style') != 'hid'
                   and line.get('thread_part') in ('major', 'minor'))]
    for info in threads:
        if info['thread'] in swap:
            out.extend(real_thread_lines(info, swap[info['thread']]))
    return out
