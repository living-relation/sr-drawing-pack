"""The Fusion side of ADR-201: a vault model is locked until the engineer has it checked out in sparkCAD.

When a vault model is opened, sparkCAD is asked in the background who has it. Locked: Fusion's own "Read-Only For Me" is
turned on, so its Read-Only label shows on top of the model, and the status bar says why. A command that would change or
save the model is stopped before it runs; sparkCAD is asked again first, so a check-out made a moment ago counts at once.
Save As always works: the design carries the file it belongs to (lifecycle_fusion.stamp), so the copy is known as a copy.

No adsk import at the top: tests pass stand-ins. Everything that touches Fusion runs in its main thread; only the
question to sparkCAD runs in a thread of its own, with an access token and never a renewal (ADR-128).
"""
import json
import threading
import webbrowser

import lifecycle_fusion
from srdp_lifecycle import checkout, part_numbers, vault_client

EVENT = 'srDrawingVaultState'
ASK_TIMEOUT_S = 4       # a command waits for sparkCAD this long at most
RECHECK_S = {'save': 20, 'edit': 120}       # how old "checked out by you" may be when a command starts
LOOK_AGAIN_S = 60       # how old an answer may be when a model comes to the front


class Lock(object):
    """app, ui: Fusion's. sign_in() -> {'access_token', 'expires_at'} or None when nobody is signed in. client() -> a vault
    client without a session, or None when this PC has no sparkCAD set up. ask_sign_in() opens the sign-in window."""

    def __init__(self, app, ui, sign_in, client, ask_sign_in, design_of, busy=lambda: False):
        self.app, self.ui, self.sign_in, self.client = app, ui, sign_in, client
        self.ask_sign_in, self.design_of, self.busy = ask_sign_in, design_of, busy
        self.states = checkout.States()
        self.numbers = {}       # {Fusion file id: its number}: reading one from Fusion takes 0.7 s
        self.asking = set()
        self.read_only = set()  # Fusion file ids this add-in made read-only
        self.panels = None
        self.said = []          # messages waiting for the command to be over
        self.post = lambda what: self.app.fireCustomEvent(EVENT, json.dumps(what))

    # ---- which vault item is this ----
    def identity(self, design):
        """(number, is a copy) of a design; ('', False) when it is no vault model."""
        note = lifecycle_fusion.file_note(design)
        here = lifecycle_fusion.raw_file_id(design)
        if note['number'] and note['file'] in ('', here):
            return note['number'], False
        if here and here in self.numbers:
            number = self.numbers[here]
        else:
            named = part_numbers.parse_name(design.rootComponent.name) or {}
            number = named.get('pn') if part_numbers.is_vault_number(named.get('pn')) else design.rootComponent.partNumber
            number = number if part_numbers.is_vault_number(number) else ''
            if here:
                self.numbers[here] = number
        return number, bool(number) and lifecycle_fusion.is_copy(design)

    def _asker(self):
        """(ask function, '') or (None, why sparkCAD cannot be asked)."""
        client = self.client()
        if client is None:
            return None, 'This PC is not connected to sparkCAD yet.'
        token = self.sign_in()
        if not token:
            return None, 'Sign in to sparkCAD first.'
        client.adopt(token)
        client.timeout = ASK_TIMEOUT_S
        return client.checkout_state, ''

    def ask_now(self, number):
        ask, problem = self._asker()
        try:
            self.states.take(number, ask(number) if ask else None, problem)
        except vault_client.VaultError as e:
            self.states.take(number, None, str(e))

    def ask_later(self, number):
        """The same without waiting; `answered` runs in Fusion's main thread when sparkCAD has said it."""
        ask, problem = self._asker()
        if ask is None or number in self.asking:
            if ask is None:
                self.states.take(number, None, problem)
                self.show()
            return
        self.asking.add(number)

        def run():
            try:
                self.post({'number': number, 'state': ask(number)})
            except vault_client.VaultError as e:
                self.post({'number': number, 'state': None, 'problem': str(e)})
            except Exception as e:      # never leave the number waiting for an answer that will not come
                self.post({'number': number, 'state': None, 'problem': 'It gave no usable answer (%s).' % e})
        threading.Thread(target=run, daemon=True).start()

    def answered(self, what):
        if what.get('number'):
            self.asking.discard(what['number'])
            self.states.take(what['number'], what.get('state'), what.get('problem') or '')
            self.show()
        while self.said:
            self._say(*self.said.pop(0))

    def free(self, design, how=''):
        """(may this engineer change the design?, its number, why not). how: '' = the last answer; 'edit' or 'save' = ask
        again when that answer is no, or too old for this."""
        number, copy = self.identity(design)
        if not number or copy:
            return True, number, ''
        if how and (checkout.problem(number, self.states.get(number)[0]) or self.states.age(number) > RECHECK_S[how]):
            self.ask_now(number)
        state, problem = self.states.get(number)
        if self._other_file(design, state):
            return True, number, ''
        why = checkout.problem(number, state, problem)
        return not why, number, why

    @staticmethod
    def _other_file(design, state):
        """sparkCAD knows the item from another Fusion file: this one is a copy, made where SR Tools did not see it."""
        saved = (state or {}).get('fusion_file') or ''
        here = lifecycle_fusion.file_id(design)
        return bool(saved and here and saved != here) and not lifecycle_fusion.file_note(design)['ok']

    # ---- for the SR Drawing click ----
    def locked(self, design):
        """Why SR Drawing may not write numbers or names into this design, or ''. Asks sparkCAD now."""
        free, _number, why = self.free(design, 'edit')
        return '' if free else why

    def sort_out_copy(self, design):
        """Before the parts are read. A copy sparkCAD told us about gets the same note a Save As copy has. When the engineer
        has the first model checked out, this file may be meant to take its place, so they are asked."""
        number, copy = self.identity(design)
        if not number:
            return
        self.ask_now(number)
        state = self.states.get(number)[0] or {}
        if not copy:
            if not self._other_file(design, state) or lifecycle_fusion.file_note(design)['ok']:
                return
            lifecycle_fusion.stamp(design, number, file=state['fusion_file'])
        if state.get('mine') and self._yes(
                'This file is not the one %s was saved from.\n\nYes: this file takes its place and stays %s.\n'
                'No: this is a different part and gets its own number.' % (number, number)):
            lifecycle_fusion.stamp(design, number, replaces=True)

    # ---- Fusion's events ----
    def opened(self, document):
        """Fusion forgets Read-Only For Me when a design is closed."""
        design = _safe(lambda: self.design_of(document))
        if design is not None:
            self.read_only.discard(lifecycle_fusion.raw_file_id(design))

    def came_up(self):
        """A model was opened or came to the front."""
        design = self._active()
        if design is None:
            return
        number, copy = self.identity(design)
        if number and not copy and self.states.age(number) > LOOK_AGAIN_S:
            self.ask_later(number)
        self.show()

    def show(self):
        """Say on screen how the model in front stands."""
        design = self._active()
        if design is None or self.busy():
            return
        number, copy = self.identity(design)
        if not number or (self.states.age(number) == float('inf') and not copy):
            return
        free, number, why = self.free(design)
        state = self.states.get(number)[0] or {}
        self._read_only(design, not free)
        if copy or (free and self._other_file(design, state)):
            self._status('This is a copy of %s: free to edit. Click SR Drawing to give it its own number.' % number)
        elif not free:
            self._status('LOCKED: ' + why)
        elif state.get('mine'):
            self._status('%s is checked out by you.' % number)

    def starting(self, args):
        """commandStarting: stop a command that would change or save a locked model."""
        command = args.commandId
        if command == checkout.SAVE_AS:
            self._mark_before_copy()
            return
        kind = checkout.kind(command, self._panels().get(command, ()))
        if not kind:
            return
        for design in self._touched(kind):
            free, number, why = self.free(design, kind)
            if free:
                continue
            args.isCanceled = True
            self.said.append((kind, number, why))
            self.post({})
            return
        if kind == 'save' and command != 'DisableReadOnlyCmd':
            self._mark_before_save()

    def _touched(self, kind):
        design = self._active()
        if design is None:
            return []
        inside = _safe(lambda: design.activeComponent.parentDesign) if kind == 'edit' else None      # Edit In Place
        if inside is not None and _safe(lambda: inside.parentDocument != design.parentDocument):
            return [inside, design]
        return [design]

    def _mark_before_copy(self):
        """Save As: the design in memory gets the file it belongs to, and the copy takes that along."""
        design = self._active()
        if design is not None:
            number, copy = self.identity(design)
            if number and not copy and not lifecycle_fusion.file_note(design)['file']:
                lifecycle_fusion.stamp(design, number)

    _mark_before_save = _mark_before_copy

    def _active(self):
        return _safe(lambda: self.design_of(self.app.activeDocument))

    def _panels(self):
        """{command id: [toolbar panel ids]} of the Design workspace, read once from Fusion."""
        if self.panels is None:
            found = {}

            def walk(controls, panel):
                for i in range(controls.count):
                    control = controls.item(i)
                    inner = _safe(lambda: control.controls)
                    if inner is not None:
                        walk(inner, panel)
                    else:
                        found.setdefault(control.id, []).append(panel)
            for tab in _safe(lambda: list(self.ui.workspaces.itemById('FusionSolidEnvironment').toolbarTabs), []):
                for panel in tab.toolbarPanels:
                    _safe(lambda: walk(panel.controls, panel.id))
            self.panels = found
        return self.panels

    def _read_only(self, design, on):
        """Fusion's own Read-Only For Me, only where this add-in turned it on."""
        here = lifecycle_fusion.raw_file_id(design)
        if not here or on == (here in self.read_only):
            return
        name = 'EnableReadOnlyCmd' if on else 'DisableReadOnlyCmd'
        if _safe(lambda: self.ui.commandDefinitions.itemById(name).execute()):
            (self.read_only.add if on else self.read_only.discard)(here)

    def _status(self, text):
        _safe(lambda: setattr(self.ui, 'statusMessage', text))

    def _yes(self, text):
        import adsk.core as core
        return self.ui.messageBox(text, 'SR Drawing', core.MessageBoxButtonTypes.YesNoButtonType) == \
            core.DialogResults.DialogYes

    def _say(self, kind, number, why):
        """The message after a stopped command. Fusion's own message box, never a window of ours."""
        signed_in = self.client() is None or self.sign_in()
        url = '' if self.client() is None else self.client().item_url(number)
        text = checkout.refusal(kind, why)
        if not signed_in:
            if self._yes(text + '\n\nSign in now?'):
                self.ask_sign_in()
        elif url:
            if self._yes(text + '\n\nOpen %s in sparkCAD now?' % number):
                webbrowser.open(url)
        else:
            self.ui.messageBox(text, 'SR Drawing')

    def signed_in(self):
        self.states.forget()
        self.came_up()

    def renumbered(self):
        """SR Drawing wrote numbers: what was read before may be wrong now."""
        self.numbers.clear()
        self.show()


def _safe(run, default=None):
    try:
        return run()
    except Exception:
        return default
