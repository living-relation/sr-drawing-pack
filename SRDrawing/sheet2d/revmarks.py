"""Rev markers and New Rev (ADR-098, ADR-100, ADR-148).

New Rev adds the next rev-log row (letter, date, the engineer's initials, a free-text description) and turns on the
rev-marker tool. A rev marker is the rev letter in a triangle, put beside each thing that changed. Rules (ADR-148,
handbuilt-cad DRAWING-RULES 33; credit: handbuilt-cad, read-only, ADR-009):

- No missing markers (Daniel 2026-12-15: "there can't be missing rev balloons in the drawing"). Every full letter
  in the rev log after Rev A needs at least one marker on the drawing, the drawing's own letter included. Old
  markers stay, so Rev C still shows the Rev B markers (as SOLIDWORKS revision symbols do). Clerical revs (C.01)
  are never rows and need none. A missing marker is a Drawing check and stops Save to vault.
- Letter revs only (Daniel 2026-12-19, ADR-153): the rev-marker tool works only while a full letter rev that New Rev
  started is open (not yet approved); the engineer turns it on and off as often as needed. A clerical rev (C.01, a
  drawing-only change) adds no row and places, deletes or adds no marker.
- A marker is pinned to what changed: a balloon (it follows the balloon), a BOM row, a note in the notes block, a
  spot in a view (it follows the view), or a spot on the sheet. It has no leader (ADR-100).
- The engine puts it in the nearest free spot round that thing: clear of every line, text, other marker, the
  title block, tolerance block, rev log and border. With no free spot it is not placed and the engineer is told.
- The row's date: New Rev writes today's date as a draft date. sparkCAD's approval sets the real date (Daniel
  2026-12-15 card pick "Approval date"): the vault PDF leaves a draft date blank and the stamp map names its box
  (`revdate`), and `approve_rev` writes the approval date into the drawing.

Element: {'id', 'type': 'rev_mark', 'rev', 'x', 'y', 'pin': {...} | absent, 'dx', 'dy'}. With a pin, x, y are
worked out from it every time (pin point + dx, dy); without one they are where the marker sits.
Plain Python: no Fusion and no OCP.
"""
import datetime
import math

from .revs import (
    RevEntry,
    base_letter,
    is_clerical,
    letter_to_index,
    next_letter,
    parse_rev,
    release_entries,
    to_ddmmyy,
)

TEXT_H = 3.0          # letter height in the triangle, sheet mm
SIDE_MIN = 6.5        # the triangle's side, sheet mm (wider for AA, AB ...)
CLEAR = 0.8           # free space kept round a marker, sheet mm
CELL = 0.5            # the free-spot grid, sheet mm
RING_STEP = 1.0       # the search grows by this much each ring, sheet mm
RING_MAX = 60.0       # farthest a marker goes from what it marks, sheet mm
PIN_KINDS = ('balloon', 'bom', 'note', 'view')
MISSING_TEXT = 'Rev %s has no rev marker on the drawing: put one beside each thing that changed (ADR-148)'


# ---------------------------------------------------------------- the triangle
def side_of(letter):
    from .font import text_width_mm
    return max(SIDE_MIN, text_width_mm(str(letter), TEXT_H, True) * 1.9 + 2.2)


def triangle(x, y, letter):
    """Corner points of the marker centred on x, y: point up, flat base."""
    s = side_of(letter)
    h = s * math.sqrt(3) / 2.0
    return [(x, y + h * 2.0 / 3.0), (x + s / 2.0, y - h / 3.0), (x - s / 2.0, y - h / 3.0)]


def box_of(x, y, letter):
    s = side_of(letter)
    h = s * math.sqrt(3) / 2.0
    return (x - s / 2.0, y - h / 3.0, x + s / 2.0, y + h * 2.0 / 3.0)


def draw_rev_mark(canvas, x, y, letter):
    canvas.pl(triangle(x, y, letter), 'tb', closed=True)
    canvas.txt(x, y - 0.2, str(letter), h=TEXT_H, bold=True)


# ---------------------------------------------------------------- where a marker sits
def _el_by_id(sheet, id_):
    for el in sheet.get('elements') or []:
        if el.get('id') == id_:
            return el
    return None


def _note_rows(doc, sheet):
    """[(note key, x0, y0, x1, y1)] of each numbered note in this sheet's notes block (draw_notes' own layout)."""
    from .canvas import _wrap
    from .model import notes_with_auto
    out = []
    for el in sheet.get('elements') or []:
        if el.get('type') != 'notes':
            continue
        x, y = float(el['x']), float(el['y'])
        h = float(el.get('text_h') or 2.6)
        width = float(el.get('width') or 136)
        yy = y - 5
        for i, note in enumerate(notes_with_auto(doc, sheet), 1):
            body = _wrap(str(note.get('text') or '').replace('\n', ' '), width, h)
            nh = h * 1.6 * max(1, len(body))
            out.append((note.get('key'), x, yy - nh, x + width, yy))
            yy -= nh + 1.0
    return out


def _bom_rows(doc, sheet):
    from .scene import piece_geometry
    out = []
    for piece in piece_geometry(doc, sheet.get('id')):
        for row in piece['rows']:
            out.append((row['key'], row['x0'], row['y0'], row['x1'], row['y1']))
    return out


def pin_point(doc, sheet, pin):
    """The sheet point a pin stands for now, or None when its thing is gone."""
    kind = (pin or {}).get('kind')
    if kind == 'balloon':
        el = _el_by_id(sheet, pin.get('id'))
        return (float(el['x']), float(el['y'])) if el is not None and el.get('type') == 'balloon' else None
    if kind == 'view':
        el = _el_by_id(sheet, pin.get('id'))
        if el is None or el.get('type') != 'view':
            return None
        return (float(el['x']) + float(pin.get('px') or 0), float(el['y']) + float(pin.get('py') or 0))
    if kind == 'bom':
        for key, x0, y0, _x1, y1 in _bom_rows(doc, sheet):
            if key == pin.get('key'):
                return (x0, (y0 + y1) / 2.0)          # left end of the row: the marker sits left of the table
        return None
    if kind == 'note':
        for key, x0, y0, _x1, y1 in _note_rows(doc, sheet):
            if key == pin.get('key'):
                return (x0, (y0 + y1) / 2.0)
        return None
    return None


def mark_xy(doc, sheet, el):
    """Where a marker is drawn: its pin's point plus its offset, else its own x, y (also when the pin is gone)."""
    if el.get('pin'):
        p = pin_point(doc, sheet, el['pin'])
        if p is not None:
            return (p[0] + float(el.get('dx') or 0), p[1] + float(el.get('dy') or 0))
    return (float(el['x']), float(el['y']))


def pin_at(doc, sheet, x, y):
    """What a click at x, y marks: a balloon under it, a BOM row, a note, a view, else nothing (a sheet spot)."""
    from .canvas import balloon_radius
    from .model import item_of
    for el in sheet.get('elements') or []:
        if el.get('type') == 'balloon':
            r = balloon_radius(item_of(doc, el.get('bom_key')) or 0)
            if math.hypot(float(el['x']) - x, float(el['y']) - y) <= r + 1.0:
                return {'kind': 'balloon', 'id': el['id']}
    for key, x0, y0, x1, y1 in _bom_rows(doc, sheet):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return {'kind': 'bom', 'key': key}
    for key, x0, y0, x1, y1 in _note_rows(doc, sheet):
        if x0 - 2 <= x <= x1 and y0 <= y <= y1:
            return {'kind': 'note', 'key': key}
    for el in sheet.get('elements') or []:
        if el.get('type') == 'view':
            vx, vy, w, h = (float(el[k]) for k in ('x', 'y', 'w', 'h'))
            if vx <= x <= vx + w and vy <= y <= vy + h:
                return {'kind': 'view', 'id': el['id'], 'px': round(x - vx, 4), 'py': round(y - vy, 4)}
    return None


# ---------------------------------------------------------------- free spot
class _Grid(object):
    """Taken cells of one sheet at CELL mm: every drawn line and text, the keep-out blocks and the border."""

    def __init__(self, doc, sheet, skip_id=None, avoid_views=False):
        from .font import text_width_mm
        from .layoutcheck import keepouts
        from .model import FRAME_MARGIN, _sheet_wh
        from .render import render_sheets
        index = doc.sheets.index(sheet)
        self.w, self.h = _sheet_wh(doc, sheet)
        self.nx, self.ny = int(math.ceil(self.w / CELL)) + 1, int(math.ceil(self.h / CELL)) + 1
        self.taken = bytearray(self.nx * self.ny)       # plain Python: sheet2d bundles no numpy (test_sheet_api)
        hidden = None
        if skip_id:
            hidden = _el_by_id(sheet, skip_id)
            if hidden is not None:
                sheet['elements'].remove(hidden)
        try:
            canvas = render_sheets(doc)[index]
        finally:
            if hidden is not None:
                sheet['elements'].append(hidden)
        taken, nx, ny, step = self.taken, self.nx, self.ny, CELL / 2.0
        for it in canvas.items:
            if it[0] == 'pl' and len(it[1]) >= 2:
                pts = it[1] + ([it[1][0]] if it[3] else [])
                for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
                    n = max(1, int(math.hypot(x1 - x0, y1 - y0) / step) + 1)
                    for k in range(n + 1):
                        t = k / float(n)
                        i = min(nx - 1, max(0, int((x0 + (x1 - x0) * t) / CELL)))
                        j = min(ny - 1, max(0, int((y0 + (y1 - y0) * t) / CELL)))
                        taken[j * nx + i] = 1
            elif it[0] == 'tx' and str(it[3]).strip():
                _x, _y, text, th, ha, va = it[1], it[2], str(it[3]), float(it[4]), it[5], it[6]
                lines = text.split('\n')
                tw = max(text_width_mm(t, th, bool(it[8])) for t in lines)
                tall = th * 1.6 * len(lines)
                x0 = _x - (tw / 2.0 if ha == 'center' else (tw if ha == 'right' else 0.0))
                y1 = _y + (tall / 2.0 if va == 'center' else (0.0 if va == 'top' else tall))
                self._fill((x0, y1 - tall, x0 + tw, y1))
        for rect in [r for _name, r in keepouts(doc, sheet, index, self.w, self.h)] + canvas.tables:
            self._fill(rect)        # a table is solid, its empty cells too (handbuilt-cad DRAWING-RULES 33, ADR-201)
        if avoid_views:
            # A marker for a balloon or note stays outside the view frames, beside what it marks. A BOM row's may
            # use the empty part of a frame next to the table (lines are still kept clear), so it stays near its row.
            for el in sheet.get('elements') or []:
                if el.get('type') == 'view':
                    vx, vy, vw, vh = (float(el[k]) for k in ('x', 'y', 'w', 'h'))
                    self._fill((vx, vy, vx + vw, vy + vh))
        m = FRAME_MARGIN
        self._fill((0, 0, m, self.h))
        self._fill((0, 0, self.w, m))
        self._fill((self.w - m, 0, self.w, self.h))
        self._fill((0, self.h - m, self.w, self.h))

    def _cells(self, rect):
        x0, y0, x1, y1 = rect
        i0, i1 = max(0, int(x0 / CELL)), min(self.nx - 1, int(math.ceil(x1 / CELL)))
        j0, j1 = max(0, int(y0 / CELL)), min(self.ny - 1, int(math.ceil(y1 / CELL)))
        return i0, i1, j0, j1

    def _fill(self, rect):
        i0, i1, j0, j1 = self._cells(rect)
        if i1 >= i0:
            row = b'\x01' * (i1 - i0 + 1)
            for j in range(j0, j1 + 1):
                self.taken[j * self.nx + i0:j * self.nx + i1 + 1] = row

    def free(self, rect):
        x0, y0, x1, y1 = rect[0] - CLEAR, rect[1] - CLEAR, rect[2] + CLEAR, rect[3] + CLEAR
        if x0 < 0 or y0 < 0 or x1 > self.w or y1 > self.h:
            return False
        i0, i1, j0, j1 = self._cells((x0, y0, x1, y1))
        for j in range(j0, j1 + 1):
            if any(self.taken[j * self.nx + i0:j * self.nx + i1 + 1]):
                return False
        return True


def free_spot(doc, sheet, ax, ay, letter, start=0.0, skip_id=None, avoid_views=False):
    """The nearest spot to (ax, ay), at least `start` mm away, where the marker touches nothing; None if none."""
    grid = _Grid(doc, sheet, skip_id, avoid_views)
    s = side_of(letter)
    r = max(start, s * 0.6)
    while r <= RING_MAX:
        n = max(12, int(2 * math.pi * r / 2.0))
        best = None
        for k in range(n):
            a = math.pi / 4.0 + 2 * math.pi * k / n          # start up and to the right
            x, y = ax + r * math.cos(a), ay + r * math.sin(a)
            if grid.free(box_of(x, y, letter)):
                best = (round(x, 3), round(y, 3))
                break
        if best is not None:
            return best
        r += RING_STEP
    return None


# ---------------------------------------------------------------- checks
def logged_letters(doc):
    """Full letters in the rev log, oldest first, once each."""
    out = []
    for e in doc.revlog:
        try:
            letter, clerical = parse_rev(e.rev)
        except ValueError:
            continue
        if not clerical and letter not in out:
            out.append(letter)
    return sorted(out, key=letter_to_index)


def needed_letters(doc):
    """Letters that must have a marker: every logged full letter after A, plus the drawing's own letter."""
    letters = [x for x in logged_letters(doc) if x != 'A']
    own = doc.properties.get('rev') or ''
    try:
        own = base_letter(own) if own else ''
    except ValueError:
        own = ''
    if own and own != 'A' and own not in letters:
        letters.append(own)
    return sorted(letters, key=letter_to_index)


def marks(doc):
    """[(sheet, el)] of every rev marker in the drawing."""
    return [(sheet, el) for sheet in doc.sheets for el in sheet.get('elements') or [] if el.get('type') == 'rev_mark']


def counts(doc):
    out = {}
    for _sheet, el in marks(doc):
        out[el.get('rev')] = out.get(el.get('rev'), 0) + 1
    return out


def missing(doc):
    """Letters that need a marker and have none: the drawing cannot go to the vault while this is not empty."""
    have = counts(doc)
    return [x for x in needed_letters(doc) if not have.get(x)]


def problems(doc):
    """Drawing-check lines: missing markers, markers of a letter not in the rev log, markers whose thing is gone."""
    out = [MISSING_TEXT % x for x in missing(doc)]
    logged = set(logged_letters(doc))
    for sheet, el in marks(doc):
        if el.get('rev') not in logged:
            out.append('rev marker %s shows rev %s, which is not in the rev log' % (el.get('id'), el.get('rev')))
        elif el.get('pin') and pin_point(doc, sheet, el['pin']) is None:
            out.append('rev marker %s: the %s it marked is gone; move it beside what changed'
                       % (el.get('id'), {'balloon': 'balloon', 'bom': 'BOM row', 'note': 'note',
                                         'view': 'view'}.get(el['pin'].get('kind'), 'item')))
    return out


# ---------------------------------------------------------------- the rev log's draft dates
def draft_letters(doc):
    return set(getattr(doc, 'rev_drafts', None) or ())


def vault_copy(doc_dict):
    """The drawing as the vault's PDF prints it: a draft rev-log date is blank, for the approval date stamp, and so are
    APPROVED BY, DATE (ADR-306) and REV: only the vault knows whether it releases as A or A.01 (ADR-011, ADR-126), and it
    stamps a blank box only."""
    out = dict(doc_dict, properties=dict(doc_dict.get('properties') or {}, rev='', approved='', approved_date=''))
    out['revlog'] = [dict(r, date='') if r.get('draft') else dict(r) for r in doc_dict.get('revlog') or []]
    return out


def revdate_box(doc, sheet_width, sheet_height):
    """(x, y, w, h) sheet mm of the newest rev-log row's DATE cell on sheet 1, its text height, and whether that
    row's date is a draft. None with no rev log rows."""
    from .canvas import REVLOG_COLS, REVLOG_RH, revlog_layout
    from .model import FRAME_MARGIN
    from .revs import REVLOG_MAX_ROWS, table_rows
    rows = table_rows(doc.revlog, REVLOG_MAX_ROWS)
    if not rows:
        return None
    _cells, hts, (_hd, ho), tot = revlog_layout(rows)
    x1, y1 = sheet_width - FRAME_MARGIN, sheet_height - FRAME_MARGIN
    y0 = y1 - tot
    x_date = x1 - REVLOG_COLS[3]
    del REVLOG_RH
    return {'box': (x_date, y0, REVLOG_COLS[3], hts[-1]), 'text_h': ho, 'rev': rows[-1].rev,
            'draft': rows[-1].rev in draft_letters(doc)}


# ---------------------------------------------------------------- commands
def _today():
    return datetime.date.today()


def cmd_new_rev(doc, args):
    """New Rev (ADR-098): the next letter's row with today's date (a draft date until sparkCAD approves it), the
    engineer's initials and a free-text description. Refused while the newest letter is still a draft. `rev`: the letter
    sparkCAD wants, when it skips one that was used before and rolled back; `finish`: the engineer says the finish changed,
    which only a note on the drawing shows (ADR-318)."""
    from .settings import check_initials
    by = check_initials(args.get('by') or '')
    letters = logged_letters(doc)
    latest = letters[-1] if letters else None
    if latest and latest in draft_letters(doc):
        raise ValueError('Rev %s is not approved yet; finish it in sparkCAD before starting a new rev' % latest)
    letter = base_letter(args['rev']) if args.get('rev') else next_letter(latest) if latest else 'A'
    if latest and letter_to_index(letter) <= letter_to_index(latest):
        raise ValueError('Rev %s is not after Rev %s, the newest in the revision table' % (letter, latest))
    doc.revlog = release_entries(doc.revlog, letter, str(args.get('desc') or ''), by, args.get('date') or _today())
    doc.rev_drafts = draft_letters(doc) | {letter}
    doc.properties['rev'] = letter
    doc.properties['approved'] = doc.properties['approved_date'] = ''       # the new rev is not approved yet (ADR-306)
    _set_reason(doc, FINISH if args.get('finish') else '')
    if not latest:
        doc.properties['drawn'] = by
    return {'rev': letter, 'by': by, 'date': doc.revlog[-1].date, 'draft_date': True,
            'needs_marker': letter != 'A'}


FINISH = 'finish'           # the one reason for a letter that only the engineer can give (ADR-318)


def _set_reason(doc, why):
    doc.properties.pop('letter_reason', None)
    if why:
        doc.properties['letter_reason'] = why


def letter_reason(doc):
    """Why the open letter rev is one, when the engineer had to say it ('finish'), or ''."""
    return doc.properties.get('letter_reason') or '' if open_letter(doc) else ''


def note_texts(doc):
    """Every note's words, sorted: the numbered notes, those of sheet metal parts and weldments, and the notes typed on
    a sheet. A made part's finish stands in one of them (Daniel 2026-12-24)."""
    from .richtext import plain_text
    said = [n.get('text') for n in doc.notes]
    for key in ('sheet_metal', 'weldment'):
        said += _texts((doc.properties.get(key) or {}).get('notes'))
    said += [plain_text(el.get('paras')) for s in doc.sheets for el in s.get('elements') or [] if el.get('type') == 'text_note']
    return sorted(t for t in (' '.join(str(x or '').split()).upper() for x in said) if t)


def _texts(notes):
    if not isinstance(notes, dict):
        return []
    return [notes['text']] if 'text' in notes else [t for n in notes.values() for t in _texts(n)]


def cmd_remove_rev(doc, args):
    """Take back the rev New Rev started, its markers too (ADR-191). Never one sparkCAD has approved, nor Rev A."""
    letter = base_letter(args.get('rev') or '')
    if letter == 'A' or letter != open_letter(doc):
        raise ValueError('only a rev that is not approved yet can be removed')
    doc.revlog = [e for e in doc.revlog if is_clerical(e.rev) or base_letter(e.rev) != letter]
    doc.rev_drafts = draft_letters(doc) - {letter}
    _set_reason(doc, '')
    gone = 0
    for sheet, el in marks(doc):
        if el.get('rev') == letter:
            sheet['elements'].remove(el)
            gone += 1
    doc.properties['rev'] = logged_letters(doc)[-1]
    return {'rev': doc.properties['rev'], 'removed': letter, 'markers': gone}


def cmd_new_rev_info(doc, args):
    """What New Rev would add: the next letter and whether one is allowed now."""
    letters = logged_letters(doc)
    latest = letters[-1] if letters else None
    blocked = bool(latest and latest in draft_letters(doc))
    return {'next': next_letter(latest) if latest else 'A', 'latest': latest or '', 'blocked': blocked,
            'reason': ('Rev %s is not approved yet' % latest) if blocked else ''}


def cmd_edit_rev_desc(doc, args):
    """The description cell is free text, editable any number of times (ADR-098). Rev A is always Initial."""
    letter = base_letter(args.get('rev') or '')
    if letter == 'A':
        raise ValueError('Rev A is always "Initial"')
    hit = False
    for i, e in enumerate(doc.revlog):
        if not is_clerical(e.rev) and base_letter(e.rev) == letter:
            doc.revlog[i] = RevEntry(e.rev, str(args.get('desc') or ''), e.by, e.date)
            hit = True
    if not hit:
        raise ValueError('rev %s is not in the rev log' % letter)
    return {'rev': letter, 'desc': str(args.get('desc') or '')}


def cmd_approve_rev(doc, args):
    """sparkCAD approved this rev: its row takes the approval date (Daniel 2026-12-15) and is no longer a draft."""
    letter = base_letter(args.get('rev') or '')
    date = to_ddmmyy(args.get('date') or '')
    if not date:
        raise ValueError('date is required (the approval date)')
    hit = False
    for i, e in enumerate(doc.revlog):
        if not is_clerical(e.rev) and base_letter(e.rev) == letter:
            doc.revlog[i] = RevEntry(e.rev, e.desc, e.by, date)
            hit = True
    if not hit:
        raise ValueError('rev %s is not in the rev log' % letter)
    doc.rev_drafts = draft_letters(doc) - {letter}
    _set_reason(doc, '')
    return {'rev': letter, 'date': date}


CLOSED_TEXT = ('rev markers go on only during a letter rev: click New Rev first. A clerical rev (like C.01, a '
               'drawing-only change) adds no rev-log row and no rev markers')


def open_letter(doc):
    """The letter rev New Rev started and sparkCAD has not approved yet, or None (Daniel 2026-12-19: the rev-marker
    tool works only during a full letter rev; a clerical rev uses none)."""
    letters = logged_letters(doc)
    return letters[-1] if letters and letters[-1] in draft_letters(doc) else None


def markable_letters(doc):
    """Letters the rev-marker tool may place now: none unless a letter rev after A is open; then every letter that
    needs markers (the open one, and older ones so a gap can be fixed during the change)."""
    letter = open_letter(doc)
    if not letter or letter == 'A':
        return []
    return needed_letters(doc)


def cmd_place_rev_mark(doc, args):
    """Put a marker for `rev` (default: the drawing's letter) beside what is at x, y; the engine finds the free spot."""
    from .model import _observe, alloc_id, sheet_by_id
    _i, sheet = sheet_by_id(doc, args.get('sheet') or (doc.sheets[0]['id'] if doc.sheets else None))
    letter = base_letter(args.get('rev') or doc.properties.get('rev') or '')
    if letter not in logged_letters(doc):
        raise ValueError('rev %s is not in the rev log; click New Rev first' % letter)
    if letter == 'A':
        raise ValueError('Rev A is a new drawing and gets no rev markers')
    if not open_letter(doc):
        raise ValueError(CLOSED_TEXT)
    given = args.get('pin', True)
    if isinstance(given, dict):
        pin = dict(given)
        if pin.get('kind') not in PIN_KINDS:
            raise ValueError('pin kind must be one of %s' % ', '.join(PIN_KINDS))
        point = pin_point(doc, sheet, pin)
        if point is None:
            raise ValueError('nothing on sheet %s matches pin %r' % (sheet.get('id'), pin))
        x, y = float(args.get('x', point[0])), float(args.get('y', point[1]))
    else:
        x, y = float(args['x']), float(args['y'])
        pin = pin_at(doc, sheet, x, y) if given else None
    ax, ay = (pin_point(doc, sheet, pin) if pin else None) or (x, y)
    start = 0.0
    if pin and pin['kind'] == 'balloon':
        from .canvas import balloon_radius
        start = balloon_radius(9) + side_of(letter) * 0.45
    spot = free_spot(doc, sheet, ax, ay, letter, start=start,
                     avoid_views=bool(pin) and pin['kind'] in ('balloon', 'note'))
    if spot is None:
        raise ValueError('no free spot near there for a rev marker; make room or click another spot')
    id_ = args.get('id') or alloc_id(doc, 'rmk')
    _observe(doc, id_)
    el = {'id': id_, 'type': 'rev_mark', 'rev': letter, 'x': spot[0], 'y': spot[1]}
    if pin:
        el.update(pin=pin, dx=round(spot[0] - ax, 4), dy=round(spot[1] - ay, 4))
    sheet.setdefault('elements', []).append(el)
    return {'id': id_, 'rev': letter, 'x': spot[0], 'y': spot[1], 'pin': pin}


def _find_mark(doc, id_):
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('id') == id_ and el.get('type') == 'rev_mark':
                return sheet, el
    raise ValueError('no rev marker %r' % (id_,))


def cmd_move_rev_mark(doc, args):
    """Drag a marker: it stays pinned to the same thing at the new offset."""
    sheet, el = _find_mark(doc, args.get('id'))
    x, y = float(args['x']), float(args['y'])
    el['x'], el['y'] = round(x, 4), round(y, 4)
    if el.get('pin'):
        p = pin_point(doc, sheet, el['pin'])
        if p is not None:
            el['dx'], el['dy'] = round(x - p[0], 4), round(y - p[1], 4)
    return {'id': el['id'], 'x': el['x'], 'y': el['y']}


def cmd_delete_rev_mark(doc, args):
    if not args.get('id'):
        return {'deleted': None}
    try:
        sheet, el = _find_mark(doc, args['id'])
    except ValueError:
        return {'deleted': None}
    if not open_letter(doc):
        raise ValueError('rev markers change only during a letter rev: click New Rev first. A clerical rev '
                         '(a drawing-only change) leaves them as they are')
    sheet['elements'].remove(el)
    left = missing(doc)
    return {'deleted': el['id'], 'missing': left}


def cmd_rev_marks(doc, args):
    """Every marker with where it is drawn, the count per letter, and the letters still missing one."""
    out = []
    for sheet, el in marks(doc):
        x, y = mark_xy(doc, sheet, el)
        out.append({'id': el['id'], 'sheet': sheet.get('id'), 'rev': el.get('rev'), 'x': x, 'y': y,
                    'pin': el.get('pin')})
    return {'marks': out, 'counts': counts(doc), 'needed': needed_letters(doc), 'missing': missing(doc),
            'open': open_letter(doc) or '', 'markable': markable_letters(doc)}


def follow(doc):
    """Put every pinned marker where its pin is now (x, y kept in step for the PDF and the checks)."""
    for sheet, el in marks(doc):
        x, y = mark_xy(doc, sheet, el)
        el['x'], el['y'] = round(x, 4), round(y, 4)


COMMANDS = {
    'new_rev': cmd_new_rev,
    'new_rev_info': cmd_new_rev_info,
    'remove_rev': cmd_remove_rev,
    'edit_rev_desc': cmd_edit_rev_desc,
    'approve_rev': cmd_approve_rev,
    'place_rev_mark': cmd_place_rev_mark,
    'move_rev_mark': cmd_move_rev_mark,
    'delete_rev_mark': cmd_delete_rev_mark,
    'rev_marks': cmd_rev_marks,
}
DOCS = {
    'new_rev': 'New Rev (ADR-098, ADR-148): add the next rev-log row (letter, today as a draft date until sparkCAD '
               'approves it, by = initials, desc free text) and set the drawing\'s letter. Refused while the newest '
               'rev is not approved. Every rev after A then needs at least one rev marker.',
    'new_rev_info': 'The letter New Rev would add, and whether New Rev is allowed now. Changes nothing.',
    'remove_rev': 'Take back the rev New Rev started (rev), with its rev markers. Refused once sparkCAD approved it.',
    'edit_rev_desc': 'Edit a rev-log row\'s description (rev, desc). Rev A is always "Initial".',
    'approve_rev': 'sparkCAD approved a rev (rev, date): its row takes the approval date and stops being a draft.',
    'place_rev_mark': 'A rev marker (triangle with the letter, no leader, ADR-100/148) for rev (default the '
                      'drawing\'s letter) beside what is at x, y on sheet: a balloon, BOM row, note or view spot it '
                      'then follows, else a sheet spot. The engine picks the nearest spot clear of every line, '
                      'text, marker, block and the border. pin false: no pin; or pin {kind balloon id | bom key | '
                      'note key | view id px py} names the thing (then x, y are not needed). Only during a '
                      'letter rev New Rev opened; a clerical rev places none.',
    'move_rev_mark': 'Move a rev marker to x, y; it stays pinned to the same thing. id is required.',
    'delete_rev_mark': 'Delete a rev marker, only during a letter rev New Rev opened. Missing id is a no-op. Says '
                       'which revs are left with none.',
    'rev_marks': 'Every rev marker, the count per rev, the revs that need one, and the revs still missing one.',
}
