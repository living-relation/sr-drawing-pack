"""The Fusion side of ADR-219: a vault model can be saved over only by the engineer who has it checked out in sparkCAD.

Anyone can open and edit any model. When a vault model comes to the front, sparkCAD is asked in the background who has
it, and Fusion's status bar says how it stands; nothing pops up while editing. A save is stopped, with the reason and a
way on: Save As (the work becomes a file of the engineer's own), check it out, or keep working. sparkCAD is asked again
at that moment, so a check-out made just before counts at once.
Three places watch a save, because Fusion has more than one way to write a file:
- the save commands, before they run (commandStarting; tried and works);
- the save itself (documentSaving, isOperationCancelled), for the prompt on close and automatic saves;
- after a save (documentSaved): one that got through anyway is said plainly, never hidden.
A save writes every changed file, so saving an assembly is stopped while a changed part in it is someone else's.
A model opened from the vault without a check-out (vault_open.py, ADR-303) is view only for as long as it is open, whatever is
checked out meanwhile; and a vault model open at an older version is never saved over the newer one.
Save As always works: the design carries the file it belongs to (lifecycle_fusion.stamp), so the copy is known as a copy.

No adsk import at the top: tests pass stand-ins. Everything that touches Fusion runs in its main thread; only the
question to sparkCAD runs in a thread of its own, with an access token and never a renewal (ADR-128).
"""
import json
import threading

import lifecycle_fusion
from drawing_editor import window
from srdp_lifecycle import checkout, part_numbers, vault_client

EVENT = 'srDrawingVaultState'
ASK_TIMEOUT_S = 4       # a command waits for sparkCAD this long at most
RECHECK_S = {'save': 20, 'write': 120}      # how old "checked out by you" may be when a save or SR Drawing starts
SAY_AGAIN_S = 60        # a save Fusion tries by itself is not answered with a box each time
SHOW_AGAIN_S = 1.5
LOOK_AGAIN_S = 60       # how old an answer may be when a model comes to the front


class Lock(object):
    """app, ui: Fusion's. sign_in() -> {'access_token', 'expires_at'} or None when nobody is signed in. client() -> a vault
    client without a session, or None when this PC has no sparkCAD set up. ask_sign_in() opens the sign-in window."""

    def __init__(self, app, ui, sign_in, client, ask_sign_in, design_of, busy=lambda: False, own_save=lambda: False):
        self.app, self.ui, self.sign_in, self.client = app, ui, sign_in, client
        self.ask_sign_in, self.design_of, self.busy = ask_sign_in, design_of, busy
        self.own_save = own_save        # SR Drawing is saving a part as a new file of its own (ADR-214)
        self.states = checkout.States()
        self.numbers = {}       # {Fusion file id: its number}: reading one from Fusion takes 0.7 s
        self.asking = set()
        self.copying = False    # a Save As is running
        self.told_at = {}       # {number: when a stopped save was last said}
        self.alone = [], []     # (documents, numbers) of the engineer's own parts changed inside someone else's assembly
        self.looks = []         # [(document, its file id, its number, why)]: opened from the vault view only (ADR-303)
        self.stopped_doc = {}   # {number: the document whose save was stopped at the save itself}
        self.told = ''          # our text in the status bar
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
            # Fusion can show no number yet while a file is still opening; a copy's own note names the item it came from.
            number = next((n for n in (number, note['number']) if part_numbers.is_vault_number(n)), '')
            if here:
                self.numbers[here] = number
        return number, bool(number) and lifecycle_fusion.is_copy(design)

    def _look_again(self, design):
        """A file that had no number at the last look may have one now: it is read again when it comes to the front and at a click."""
        here = lifecycle_fusion.raw_file_id(design) if design is not None else ''
        if not self.numbers.get(here):
            self.numbers.pop(here, None)

    # ---- opened from the vault view only (ADR-303) ----
    def look_only(self, doc, number, why):
        """This open document may not be saved over its file, for `why`; '' takes that back."""
        self.looks = [e for e in self.looks if _safe(lambda: e[0].isValid) and _safe(lambda: e[0] != doc)]
        if why:
            self.looks.append((doc, doc.dataFile.id, number, why))
        self.show()

    def seen(self, doc):
        """(number, why) of a document that is view only, else None. After Save As it is another file, so it is not."""
        return next(((number, why) for known, file, number, why in self.looks
                     if _safe(lambda: known == doc and doc.dataFile.id == file)), None)

    def looked_at(self, number):
        """True when that vault item is open view only in some window."""
        return any(e[2] == number and self.seen(e[0]) for e in self.looks)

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
        elif what.get('show'):
            self.show()
        while self.said:
            self._say(*self.said.pop(0))

    def free(self, design, how=''):
        """(may this engineer save over the design?, its number, why not). how: '' = the last answer; 'save' or 'write' (SR
        Drawing writes names and numbers) = ask again when that answer is no, or too old for this."""
        seen = self.seen(design.parentDocument) if self.looks else None
        if seen:
            return False, seen[0], seen[1]
        number, copy = self.identity(design)
        if not number or copy:
            return True, number, ''
        if how and (checkout.problem(number, self.states.get(number)[0]) or self.states.age(number) > RECHECK_S[how]):
            self.ask_now(number)
        state, problem = self.states.get(number)
        if self._other_file(design, state):
            return True, number, ''
        why = checkout.problem(number, state, problem, 'click SR Drawing again' if how == 'write' else 'save again')
        if not why and how == 'save':
            version, newest = _safe(lambda: _versions(design), (0, 0))
            why = checkout.older(number, version, newest) if version < newest else ''
        return not why, number, why

    @staticmethod
    def _other_file(design, state):
        """sparkCAD knows the item from another Fusion file: this one is a copy, made where SR Tools did not see it. Not when the
        engineer who has the item checked out clicked SR Drawing in it: then it takes that file's place (ADR-337)."""
        saved = (state or {}).get('fusion_file') or ''
        here = lifecycle_fusion.file_id(design)
        taken_over = (state or {}).get('mine') and lifecycle_fusion.file_note(design)['file'] == here
        return bool(saved and here and saved != here) and not taken_over

    def is_item(self, design, number):
        """True when this design is that vault item itself, not a copy of it (ADR-298)."""
        found, copy = self.identity(design)
        return found == number and not copy and not self._other_file(design, self.states.get(number)[0])

    # ---- for the SR Drawing click ----
    def locked(self, design):
        """Why SR Drawing may not write numbers or names into this design, or ''. Asks sparkCAD now."""
        free, _number, why = self.free(design, 'write')
        return '' if free else why

    def save_problem(self, design):
        """Why SR Drawing may not save this design now, or '': the rule of the Save button, for every file it would write."""
        return next((why for free, _number, why in [self.free(d, 'save') for d in self._written(design)] if not free), '')

    def in_the_vault(self, design):
        """Before the parts are read (ADR-337): (number, why) when this design is a vault item the engineer has not checked out, so
        no drawing is made; ('', '') to go on. The engineer who has it checked out goes on in any file of it, also a copy: that
        file is the item's from now on. Anybody else's copy gets the note a Save As copy has, and becomes a new part."""
        self._look_again(design)
        number, copy = self.identity(design)
        if not number:
            return '', ''
        self.ask_now(number)
        state = self.states.get(number)[0]
        saved, here = (state or {}).get('fusion_file') or '', lifecycle_fusion.file_id(design)
        if copy or (saved and here and saved != here):
            # a part number of the engineer's own, typed in Fusion's properties, makes it a new part too
            its = (state or {}).get('mine') and not lifecycle_fusion.typed_anew(design)
            if here:
                lifecycle_fusion.stamp(design, number, file=None if its else lifecycle_fusion.other_file(design) or saved)
            return '', ''
        if state is None:           # nobody could be asked: a draft, and nothing is written (locked)
            return '', ''
        why = checkout.problem(number, state, '', 'click SR Drawing again')
        return (number, why) if why else ('', '')

    def say_in_the_vault(self, number, why):
        """The message instead of a drawing, with the way to the check-out."""
        client = self.client()
        url = '' if client is None else client.item_url(number)
        if self._pick(checkout.no_drawing(number, why, bool(url)), False) == 'yes' and url:
            window.open_web(url)

    def not_the_item(self, design, number):
        """True when this file still carries `number` from the model it was copied from, and is a part of its own."""
        return lifecycle_fusion.is_copy(design) and lifecycle_fusion.file_note(design)['number'] == number

    # ---- Fusion's events ----
    def came_up(self):
        """A model was opened or came to the front."""
        design = self._active()
        self._look_again(design)
        number, copy = self.identity(design) if design is not None else ('', False)
        if number and not copy and self.states.age(number) > LOOK_AGAIN_S:
            self.ask_later(number)
        self.show()
        self.show_again()

    def show_again(self):
        """Fusion empties the status bar after a model has come up, so the text is set once more a moment later."""
        timer = threading.Timer(SHOW_AGAIN_S, lambda: _safe(lambda: self.post({'show': True})))
        timer.daemon = True
        timer.start()

    def show(self):
        """Say on screen how the model in front stands."""
        design = self._active()
        if self.busy():
            return
        seen = self.seen(design.parentDocument) if design is not None and self.looks else None
        if seen:
            self._status(checkout.look_status(seen[1]))
            return
        number, copy = self.identity(design) if design is not None else ('', False)
        if not number or (self.states.age(number) == float('inf') and not copy):
            if self.told:       # what stands there is about another model
                self._status('')
            return
        free, number, why = self.free(design)
        state = self.states.get(number)[0] or {}
        if copy or (free and self._other_file(design, state)):
            self._status(checkout.copy_status(number, state.get('mine')))
        elif not free:
            self._status(checkout.status(why))
        elif state.get('mine'):
            self._status('%s is checked out by you.' % number)
        elif self.told:
            self._status('')

    def starting(self, args):
        """commandStarting: stop a save that would write a file this engineer does not have checked out."""
        command = args.commandId
        self.copying = command == checkout.SAVE_AS
        if self.copying:
            self._mark_before_copy()
            return
        if command not in checkout.SAVES or self.own_save():
            return
        written = self._written()
        answers = [self.free(design, 'save') for design in written]
        for design, (free, number, why) in zip(written, answers):
            if not free:
                args.isCanceled = True
                parts = written[1:]
                if design is written[0] and parts and all(a[0] for a in answers[1:]) \
                        and not _safe(lambda: design.parentDocument.isModified, True):
                    # only parts changed, all of them this engineer's: they save from their own windows (tried in Fusion)
                    self.alone = [d.parentDocument for d in parts], [a[1] for a in answers[1:]]
                    self.said.append(('alone', number, why))
                    self.post({})
                else:
                    self._stopped(number, why)
                return
        self._mark_before_save()

    def saving(self, args):
        """documentSaving: a save that did not start as a command (the prompt on close, an automatic save)."""
        design = _safe(lambda: self.design_of(args.document))
        if design is None or self.copying or self.own_save():
            return
        free, number, why = self.free(design, 'save')
        if not free:
            args.isOperationCancelled = True
            _safe(lambda: setattr(args, 'cancelReason', why))
            self.stopped_doc[number] = args.document
            self._stopped(number, why, asked=False)

    def saved(self, args):
        """documentSaved: say so when a protected file was written after all. After Save As the copy is in front. The
        split's own new file is no such save (ADR-214)."""
        design = _safe(lambda: self.design_of(args.document))
        if design is not None and not self.copying and not self.own_save():
            free, number, why = self.free(design)
            if not free:
                self.said = [m for m in self.said if m[1] != number] + [('slipped', number, why)]
                self.post({})
        self.copying = False
        self.came_up()

    def _stopped(self, number, why, asked=True):
        """asked: the engineer pressed Save; a save Fusion starts by itself is answered once a minute at most."""
        now = self.states.clock()
        if not asked and now - self.told_at.get(number, float('-inf')) < SAY_AGAIN_S:
            return
        self.told_at[number] = now
        self.said.append(('stopped', number, why))
        self.post({})

    def _written(self, design=None):
        """The designs a save of this design (none given: the one in front) writes now, itself first: it is written when it changed or when a file it uses
        changed (a part edited in place; Fusion then saves both or neither, tried 2026-12-22). Nothing changed: nothing
        is written, and Save says nothing."""
        design = design or self._active()
        if design is None:
            return []
        doc = design.parentDocument
        changed = []
        for ref in _safe(lambda: list(doc.allDocumentReferences), []):
            used = _safe(lambda: ref.referencedDocument)
            if used is not None and _safe(lambda: used.isModified):
                inner = _safe(lambda: self.design_of(used))
                if inner is not None:
                    changed.append(inner)
        return ([design] if changed or _safe(lambda: doc.isModified, True) else []) + changed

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

    def _status(self, text):
        self.told = text
        _safe(lambda: setattr(self.ui, 'statusMessage', text))

    def _pick(self, text, three):
        """'yes', 'no' or 'cancel' from Fusion's own message box, never a window of ours."""
        import adsk.core as core
        kinds = core.MessageBoxButtonTypes
        buttons = kinds.YesNoCancelButtonType if three else kinds.YesNoButtonType
        answer = self.ui.messageBox(text, 'SR Drawing', buttons)
        return {core.DialogResults.DialogYes: 'yes', core.DialogResults.DialogNo: 'no'}.get(answer, 'cancel')

    def _say(self, what, number, why):
        """The message after a stopped save, with the ways on."""
        if what == 'slipped':
            self.ui.messageBox(checkout.slipped(number, why), 'SR Drawing')
            return
        if what == 'alone':
            docs, numbers = self.alone
            if self._pick(checkout.alone(why, numbers), False) == 'yes':
                back = _safe(lambda: self.app.activeDocument)
                for doc in docs:
                    _safe(doc.activate)
                    _safe(lambda: doc.save('Saved on its own from %s' % _safe(lambda: back.name, 'its assembly')))
                _safe(back.activate)
            return
        doc = self.stopped_doc.pop(number, None)
        if doc is not None:     # stopped on Fusion's own "unsaved changes" prompt: Fusion has asked "close without save?"
            if not _safe(lambda: doc.isValid, False):
                return          # the engineer closed it: the changes are gone by their own choice
            if _safe(lambda: self.app.activeDocument != doc, False):
                _safe(doc.activate)     # Save As must take this file, not the one in front
        client = self.client()
        url = '' if client is None else client.item_url(number)
        other, act = '', None
        if client is not None and not self.sign_in():
            other, act = 'sign in to sparkCAD, then save again.', self.ask_sign_in
        elif url:
            again = 'open it from the vault again' if self.looked_at(number) else 'save again'
            other, act = 'open %s in sparkCAD to check it out, then %s.' % (number, again), lambda: window.open_web(url)
        answer = self._pick(checkout.refusal(why, other), bool(other))
        if answer == 'yes':
            _safe(lambda: self.ui.commandDefinitions.itemById(checkout.SAVE_AS).execute())
        elif answer == 'no' and act:
            act()

    def signed_in(self):
        self.states.forget()
        self.came_up()

    def renumbered(self):
        """SR Drawing wrote numbers: what was read before may be wrong now."""
        self.numbers.clear()
        self.show()


def _versions(design):
    data = design.parentDocument.dataFile
    return int(data.versionNumber), int(data.latestVersionNumber)


def _safe(run, default=None):
    try:
        return run()
    except Exception:
        return default
