"""The Fusion side of the "Work in sparkCAD" strip (ADR-215): a slim panel docked on the right that shows what sparkCAD
holds for the part in front. What it says is decided in srdp_lifecycle/strip.py; the page is strip_page/strip.html.

It follows, in this order: the part picked in the model or its tree, the part being edited in place, the open model.
Fusion tells an add-in nothing about a file clicked in its own data panel, so the strip cannot follow that (Autodesk's API
help; ADR-215). It opens by itself when a vault model comes to the front, so it needs no toolbar button (ADR-072). Closed
by the engineer, it stays closed until another vault model comes to the front.

It never stops a command. Its one button does the next step sparkCAD allows, Start change or Check out, with sparkCAD's
own calls and rules (ADR-220); everything else only reads. No adsk import at the top: tests pass stand-ins. Everything that touches Fusion
runs in its main thread; only the question to sparkCAD runs in a thread of its own, with an access token and never a
renewal (ADR-128), as in vault_lock.py.
"""
import json
import threading
import time

from drawing_editor import window
from srdp_lifecycle import checkout, strip, vault_client

EVENT = 'srDrawingVaultStrip'
PALETTE_ID = 'srDrawingVaultStripPalette'
PALETTE_NAME = 'sparkCAD'
WIDTH, HEIGHT = 280, 640
REFRESH_S = 60          # sparkCAD is asked again this often while the strip is open
ASK_TIMEOUT_S = 8


class Strip(object):
    """app, ui: Fusion's. lock: the vault lock (it knows which vault part a design is), or None. sign_in, client,
    ask_sign_in, design_of: as in vault_lock.Lock. page: the page's address. wire(palette): hooks the palette's events to
    from_page and closed. dock(palette): docks it on the right. changed(): a check-out was made here, so the lock must ask
    sparkCAD again."""

    def __init__(self, app, ui, lock, sign_in, client, ask_sign_in, design_of, page, wire, dock, changed=lambda: None,
                 open_url=window.open_web, clock=time.monotonic, now=lambda: time.strftime('%H:%M')):
        self.app, self.ui, self.lock, self.sign_in, self.client = app, ui, lock, sign_in, client
        self.ask_sign_in, self.design_of, self.page, self.wire, self.dock = ask_sign_in, design_of, page, wire, dock
        self.open_url, self.clock, self.now, self.changed = open_url, clock, now, changed
        self.engineer = None        # the signed-in user is a sparkCAD Engineer; None until sparkCAD has said
        self.doing = False          # a Start change or Check out is on its way
        self.said = ''              # why sparkCAD refused the last one
        self.wanted = False         # the strip should be on screen
        self.closed_for = None      # the vault part in front when the engineer closed it
        self.items = {}             # number: {'item': sparkCAD's row or None, 'at': when asked, 'asked': 'HH:MM'}
        self.problem = ''           # why sparkCAD could not be asked last time
        self.asking = False
        self.sent = None
        self.about = None       # the part the strip was last drawn for
        self.url = ''
        self.inside = (None, [])    # (the file they were read from, the vault numbers inside the open assembly)
        self.timer = 0              # the running refresh timer's turn; a new one makes older ones stop
        self.post = lambda what: self.app.fireCustomEvent(EVENT, json.dumps(what))

    # ---- what the strip is about ----
    def subject(self):
        """(vault number, is a copy, what it is, the open model's number) for the part the strip should show now."""
        design = self._active()
        if design is None:
            return '', False, '', ''
        if self.lock is not None:
            top, copy = self.lock.identity(design)
        else:
            top, copy = strip.number_in(_safe(lambda: design.rootComponent.name, '')), False
        root = _safe(lambda: design.rootComponent)
        picked = self._picked(root)
        if picked:
            return picked, False, 'Selected part', top
        active = _safe(lambda: design.activeComponent)
        if active is not None and root is not None and active != root:
            number = strip.number_in(_safe(lambda: active.name, ''))
            if number:
                return number, False, 'Part being edited', top
        return top, copy, 'Open model', top

    def _picked(self, root):
        """The vault number of the part picked in the model or its tree, '' when nothing or the open model itself is."""
        entity = _safe(lambda: self.ui.activeSelections.item(0).entity)
        if entity is None:
            return ''
        for find in (lambda: entity.assemblyContext.component, lambda: entity.component,
                     lambda: entity.parentComponent, lambda: entity.body.parentComponent):
            component = _safe(find)
            if component is not None:
                return '' if component == root else strip.number_in(_safe(lambda: component.name, ''))
        return ''

    def _inside(self, design):
        """The vault numbers of the parts in the open assembly, read from their names (asking Fusion for each part number
        would ask its cloud each time). Read once per file and again on each refresh."""
        key = _safe(lambda: design.parentDocument.name, '')
        if self.inside[0] != key:
            root = _safe(lambda: design.rootComponent)
            found = set()
            for component in _safe(lambda: list(design.allComponents), []):
                if component != root:
                    found.add(strip.number_in(_safe(lambda: component.name, '')))
            self.inside = (key, sorted(found - {''}))
        return self.inside[1]

    # ---- drawing it ----
    def card(self):
        number, copy, what, top = self.subject()
        client = self.client()
        self.url = client.item_url(number) if client is not None and number else ''
        if self._active() is None:
            return strip.plain('none', strip.NO_DESIGN)
        if not number:
            return strip.plain('none', strip.NO_PART, subject=what)
        if copy:
            mine = (self.lock.states.get(number)[0] or {}).get('mine')        # said as in the status bar (ADR-337)
            return strip.plain('copy', checkout.copy_status(number, mine), number, what)
        if client is None:
            return strip.plain('setup', 'This PC is not connected to sparkCAD yet.', number, what)
        known = self.items.get(number)
        if known is None:
            if not self.sign_in():
                return strip.plain('signin', strip.SIGN_IN, number, what, self.url)
            if self.problem and not self.asking:
                return strip.plain('offline', self.problem, number, what, self.url)
            return strip.plain('wait', strip.WAIT, number, what, self.url)
        design = self._active()
        rows = {n: e['item'] for n, e in self.items.items() if e['item'] is not None}
        parts = strip.others(rows, self._inside(design), number) if design is not None else None
        out = strip.card(number, known['item'], self.url, what, parts, asked=known['asked'], engineer=bool(self.engineer))
        out['busy'], out['said'] = self.doing, self.said
        if number == top and self.lock is not None and design is not None and self.lock.seen(design.parentDocument):
            out['lock']['save'] = strip.VIEW_ONLY
        if self.problem:
            out['stale'] = 'sparkCAD did not answer. Shown as of %s.' % known['asked']
        return out

    def show(self, force=False):
        """Draw the strip again when it is on screen and something changed. Makes the panel when it should be there and
        Fusion has taken it away (it does on a workspace switch)."""
        if not self.wanted:
            return
        palette = self._palette(make=True)
        if palette is None:
            return
        if not _safe(lambda: palette.isVisible, False):
            palette.isVisible = True
        self.about = self.subject()[:3]
        text = json.dumps(self.card(), sort_keys=True)
        if force or text != self.sent:
            self.sent = text
            _safe(lambda: palette.sendInfoToHTML('card', text))

    def refresh(self, ask=False):
        """Show what is known, and ask sparkCAD when the answer for this part is missing or old."""
        number, copy, _what, top = self.subject()
        if self.wanted and number and not copy:
            known = self.items.get(number)
            if ask or known is None or self.clock() - known['at'] > REFRESH_S:
                design = self._active()
                self.ask_later({number, top} | set(self._inside(design) if design is not None else ()))
        self.show()

    def ask_later(self, numbers):
        """Ask sparkCAD without waiting; `answered` runs in Fusion's main thread with what it said."""
        numbers = sorted(n for n in numbers if n)
        client, token = self.client(), self.sign_in()
        if self.asking or not numbers or client is None or not token:
            return
        client.adopt(token)
        client.timeout = ASK_TIMEOUT_S
        self.asking = True

        know = self.engineer is not None

        def run():
            try:
                items = client.cards(numbers)
                self.post({'numbers': numbers, 'items': items,
                           'engineer': self.engineer if know else client.access() == 'engineer'})
            except vault_client.VaultError as e:
                self.post({'numbers': numbers, 'problem': str(e)})
            except Exception as e:      # never leave the strip waiting for an answer that will not come
                self.post({'numbers': numbers, 'problem': 'sparkCAD gave no usable answer (%s).' % e})
        self.run(run)

    def answered(self, what):
        """The custom event: sparkCAD's answer, or the refresh timer."""
        if what.get('tick'):
            if what['tick'] == self.timer and self.wanted:
                self.inside = (None, [])
                self.refresh(ask=True)
                self._again()
            return
        if 'did' in what:
            self.doing, self.said = False, what.get('problem') or ''
            if not self.said:
                _safe(self.changed)
            self.refresh(ask=True)
            self.show()
            return
        self.asking = False
        self.problem = what.get('problem') or ''
        if not self.problem:
            self.engineer = what.get('engineer', self.engineer)
            at, asked = self.clock(), self.now()
            for number in what.get('numbers') or []:
                self.items[number] = {'item': (what.get('items') or {}).get(number), 'at': at, 'asked': asked}
        if self.problem:
            self.show()         # never ask again at once: the timer or the next model does
        else:
            self.refresh()      # the part in front may have changed while sparkCAD was asked

    # ---- Fusion's events ----
    def came_up(self):
        """A model was opened or came to the front: open the strip for a vault model, unless it was closed for this one."""
        number, copy, _what, top = self.subject()
        if self.client() is not None and top and not copy and top != self.closed_for:
            if not self.wanted:
                self.wanted, self.closed_for = True, None
                self._again()
        self.refresh()

    def selected(self):
        """Something was picked, or a part was activated. A pick inside the same part costs nothing more."""
        if self.wanted and self.subject()[:3] != self.about:
            self.refresh()

    def saved(self):
        """A save went through: who saved last has changed."""
        if self.wanted:
            self.refresh(ask=True)

    def act(self, do):
        """The strip's button: Start change or Check out on the part shown, when sparkCAD's rules allow it for this
        engineer. sparkCAD is asked in a thread of its own and has the last word; its refusal is shown in the strip."""
        number = self.subject()[0]
        known = self.items.get(number) or {}
        step = strip.action(known.get('item') or {}, bool(self.engineer))
        client, token = self.client(), self.sign_in()
        if self.doing or not step or step['do'] != do or not step['item'] or client is None or not token:
            return
        client.adopt(token)
        client.timeout = ASK_TIMEOUT_S
        self.doing, self.said = True, ''

        def run():
            try:
                if do == 'start':
                    client.start_change(step['item'])
                else:
                    client.check_out(step['item'])
                self.post({'did': do, 'number': number})
            except vault_client.VaultError as e:
                self.post({'did': do, 'number': number, 'problem': str(e)})
            except Exception as e:
                self.post({'did': do, 'number': number, 'problem': 'sparkCAD gave no usable answer (%s).' % e})
        self.run(run)
        self.show()

    def signed_in(self):
        self.engineer, self.said = None, ''
        self.items.clear()
        self.problem = ''
        self.came_up()

    def closed(self):
        """The engineer closed the strip: it stays away until another vault model comes to the front."""
        self.wanted, self.sent = False, None
        self.closed_for = self.subject()[3] or None
        self.timer += 1

    def from_page(self, action, _data=''):
        """A click in the strip. Returns what the page gets back."""
        if action == 'ready':
            self.sent = None
            self.show(force=True)
        elif action == 'open' and self.url:
            self.open_url(self.url)
        elif action == 'signin':
            self.ask_sign_in()
        elif action in ('start', 'checkout'):
            self.act(action)
        elif action == 'refresh':
            self.inside = (None, [])
            self.refresh(ask=True)
        return 'OK'

    def start(self):
        """Take away a panel an earlier run of the add-in left (its clicks would go nowhere), then look at the model in front."""
        self.stop()
        self.came_up()

    def stop(self):
        self.wanted = False
        self.timer += 1
        palette = self._palette()
        if palette is not None:
            _safe(palette.deleteMe)

    # ---- helpers ----
    @staticmethod
    def run(work):
        threading.Thread(target=work, daemon=True).start()

    def _again(self):
        """Ask sparkCAD again in a minute, for as long as the strip is open."""
        self.timer += 1
        turn = self.timer
        timer = threading.Timer(REFRESH_S, lambda: _safe(lambda: self.post({'tick': turn})))
        timer.daemon = True
        timer.start()

    def _palette(self, make=False):
        palette = _safe(lambda: self.ui.palettes.itemById(PALETTE_ID))
        if palette is not None and not _safe(lambda: palette.isValid, True):
            palette = None
        if palette is None and make:
            # id, name, page, visible, close button, resizable, width, height
            palette = self.ui.palettes.add(PALETTE_ID, PALETTE_NAME, self.page, False, True, True, WIDTH, HEIGHT)
            _safe(lambda: palette.setMinimumSize(240, 320))
            _safe(lambda: self.dock(palette))
            self.wire(palette)
            self.sent = None
        return palette

    def _active(self):
        return _safe(lambda: self.design_of(self.app.activeDocument))


def _safe(run, default=None):
    try:
        return run()
    except Exception:
        return default
