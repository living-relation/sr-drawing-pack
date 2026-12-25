"""What the "Work in sparkCAD" strip in Fusion shows (ADR-215, Daniel 2026-12-22, card B9a and in words).

A slim panel docked on Fusion's right that follows the model in front, the part picked in it or the part edited in place.
It shows what sparkCAD holds for that part: its data card, state, who has it checked out, who saved it last, its linked
documents, and which parts of the open assembly someone else has. It reads, and offers the one next step sparkCAD allows: Start change or Check out (ADR-220). Nothing in it scrolls: every list is cut
to a fixed length and says how many more sparkCAD has.

Plain Python: sparkCAD's item (the row of its own item list, IAP scad_bundles) becomes the card the page draws. The Fusion
side is vault_strip.py, the page is strip_page/strip.html.
"""
import datetime

from .part_numbers import is_vault_number, parse_name

DOCS_SHOWN = 6          # linked documents listed before "+ n more"
PARTS_SHOWN = 4         # parts someone else has, listed before "+ n more"
SAVES = ('save', 'check in', 'checkin', 'upload', 'add', 'replace')
# The fixed rows of the data card, in this order whatever the part: a blank value shows as a dash.
FIELDS = (('Type', 'part_type_label'), ('Customer', 'customer'), ('Customer P/N', 'customer_pn'),
          ('Department', 'department'))


def number_in(name):
    """The vault number a Fusion component or file name starts with, '' when it has none. No question to Fusion's cloud."""
    found = (parse_name(name) or {}).get('pn') or ''
    return found.upper() if is_vault_number(found) else ''


def when(stamp, zone=None):
    """'2026-12-22 14:05' in this PC's time from sparkCAD's time stamp, '' when there is none."""
    try:
        at = datetime.datetime.fromisoformat(str(stamp).replace('Z', '+00:00'))
    except ValueError:
        return ''
    if at.tzinfo is None:
        at = at.replace(tzinfo=datetime.timezone.utc)
    return at.astimezone(zone).strftime('%Y-%m-%d %H:%M')


def _state(item):
    """(words, tone) of the item's state. tone: ok (released), work (a change is open), off (obsolete), new."""
    released = item.get('released') or {}
    rev = str(item.get('rev') or released.get('rev') or '')
    if item.get('obsolete'):
        return 'Obsolete', 'off'
    if item.get('working') or (item.get('checked_out_by') and not released):
        return ('Change open on Rev %s' % rev if released and rev else 'Change open, not released yet'), 'work'
    if released:
        return ('Released Rev %s' % rev if rev else 'Released'), 'ok'
    return 'Not released yet', 'new'


def _lock(item, zone):
    """Who has it: {'text', 'tone', 'since'}. tone: mine (you may save), other (someone else has it), free."""
    since = when(item.get('checked_out_at'), zone)
    if item.get('checked_out_by_me'):
        return {'text': 'Checked out by you', 'tone': 'mine', 'since': since, 'save': 'You can save changes.'}
    who = item.get('checked_out_by_name') or ''
    if who or item.get('checked_out_by'):
        return {'text': 'Checked out by %s' % (who or 'someone else'), 'tone': 'other', 'since': since,
                'save': 'Edit freely. Save As keeps your work.'}
    return {'text': 'Not checked out', 'tone': 'free', 'since': '',
            'save': 'Edit freely. Check out to save.'}


def _last(item, zone):
    """The newest save in the item's history: {'who', 'when', 'what'}, or the newest entry of any kind, or None."""
    history = [h for h in item.get('history') or [] if h.get('by')]
    saves = [h for h in history if str(h.get('action') or '').strip().lower().startswith(SAVES)]
    for entry in (saves or history)[:1]:
        return {'who': entry['by'], 'when': when(entry.get('at'), zone), 'what': str(entry.get('action') or '')}
    return None


def _documents(item):
    """The files of the open change, else of the released rev: (names shown, how many more, which version)."""
    for version, label in ((item.get('working'), 'open change'), (item.get('released'), 'released')):
        names = sorted({f.get('file_name') or '' for f in (version or {}).get('files') or []
                        if f.get('file_name') and f.get('stored', True)}, key=_doc_order)
        if names:
            return names[:DOCS_SHOWN], max(0, len(names) - DOCS_SHOWN), label
    return [], 0, ''


def _doc_order(name):
    """Drawing first, then the model, then the shop files, by name."""
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    order = ('pdf', 'srdrawing', 'step', 'stp', 'f3d', 'dxf')
    return (order.index(ext) if ext in order else len(order), name.lower())


def action(item, engineer):
    """The one step this engineer can take on the item from the strip, by sparkCAD's own rules (ADR-220), or None:
    {'do': 'start'} on a released item with no open change (it starts the change and checks it out), {'do': 'checkout'} on
    an open change nobody has. Never on an obsolete item, never for someone who is not a sparkCAD Engineer, and nothing
    when someone has it. sparkCAD still has the last word when the button is clicked."""
    if not engineer or item.get('obsolete') or item.get('checked_out_by') or item.get('checked_out_by_name'):
        return None
    if item.get('working'):
        waiting = any(f.get('approval') == 'awaiting' for f in item['working'].get('files') or [])
        return None if waiting else {'do': 'checkout', 'text': 'Check out', 'item': item.get('item_id') or ''}
    if item.get('released'):
        return {'do': 'start', 'text': 'Start change', 'item': item.get('item_id') or '',
                'sure': 'Click again to start the change'}
    return None


def others(items, numbers, subject=''):
    """The parts of the open assembly someone else has checked out: {'rows': [{'number', 'who'}], 'more', 'count'}.
    items: {number: sparkCAD's item}. numbers: the vault numbers found in the assembly."""
    held = []
    for number in sorted(set(numbers)):
        item = items.get(number) or {}
        if number == subject or item.get('checked_out_by_me'):
            continue
        if item.get('checked_out_by_name') or item.get('checked_out_by'):
            held.append({'number': number, 'who': item.get('checked_out_by_name') or 'someone else'})
    return {'rows': held[:PARTS_SHOWN], 'more': max(0, len(held) - PARTS_SHOWN), 'count': len(held)}


def card(number, item, url='', subject='Open model', parts=None, zone=None, asked='', engineer=False):
    """What the page draws for one vault part. item: sparkCAD's row for it, None when sparkCAD does not have the number."""
    out = {'mode': 'item', 'number': number, 'subject': subject, 'url': url, 'asked': asked,
           'parts': parts or {'rows': [], 'more': 0, 'count': 0}}
    if item is None:
        out.update(mode='new', note='%s is not in sparkCAD yet. The first Save to vault adds it.' % number)
        return out
    words, tone = _state(item)
    names, more, version = _documents(item)
    out.update(rev=str(item.get('rev') or ''), description=str(item.get('description') or ''), state={'text': words, 'tone': tone}, lock=_lock(item, zone),
               fields=[[label, str(item.get(key) or '')] for label, key in FIELDS], last=_last(item, zone),
               documents={'names': names, 'more': more, 'of': version}, action=action(item, engineer))
    return out


def plain(mode, note, number='', subject='Open model', url=''):
    """A card without sparkCAD's data. mode: none (no vault part), copy, signin, setup, offline, wait."""
    return {'mode': mode, 'note': note, 'number': number, 'subject': subject, 'url': url}


NO_PART = 'This model has no vault number yet. Click SR Drawing to give it one.'
COPY = 'A copy of %s: free to edit and save. Click SR Drawing to give it its own number.'
SIGN_IN = 'Sign in to see what sparkCAD holds for this part.'
VIEW_ONLY = 'View only: it cannot be saved. Check out, then open it from the vault.'
NO_DESIGN = 'Open a model to see its sparkCAD card.'
WAIT = 'Asking sparkCAD...'
