"""Who may save over a vault model in Fusion (ADR-219, Daniel 2026-12-22; replaces the edit block of ADR-203): only the
engineer who has it checked out in sparkCAD, after starting a change there. Anyone can open and edit any model; the work is
kept with Save As, as a file of their own, or dropped.

Plain Python: which Fusion commands are a save, what the vault's answer means, and the words shown. The Fusion side is
vault_lock.py. A save is stopped as the command it is (tried in work Fusion 2026-12-22: Ctrl+S, the Save button and API
saves all start PLM360SaveCommand).
"""
import time

from .vault_client import checkout_problem

SAVES = frozenset((
    'PLM360SaveCommand', 'SaveDocumentCommand', 'PLM360SaveAsLatestCommand', 'PLM360SaveAsLatestOnQATCommand',
    'SaveMigratedDocumentsCmd', 'SaveComputedStateCommand', 'SaveBOMDataCmd', 'CreateVersionCommand',
    'CreateVersionCommandFromCtxMenu', 'DashboardCreateMilestoneCommand'))
SAVE_AS = 'PLM360SaveAsCommand'


def problem(number, state, no_answer='', again='save again'):
    """'' when this engineer may save over the model, else why not and what to do: the same words as in Save to vault.
    no_answer: why sparkCAD could not be asked (then state is None)."""
    if state is None:
        return '%s is a vault part, and sparkCAD could not say who has it checked out. %s' % (number, no_answer)
    return checkout_problem(number, state, again)


def status(why):
    """The quiet line in Fusion's status bar while a protected model is open."""
    return 'PROTECTED: %s You can edit it, but not save over it.' % why


def look_status(why):
    """The line while a model opened view only is in front."""
    return 'VIEW ONLY: %s' % why


def copy_status(number, mine):
    """The line in the status bar and the strip while a copy of a vault model is in front (ADR-337)."""
    if mine:
        return 'This is a copy of %s, which you have checked out: SR Drawing makes it %s. For a new part, type another part ' \
               'number in its properties first.' % (number, number)
    return 'This is a copy of %s: free to edit and save. SR Drawing makes a new part of it.' % number


def no_drawing(number, why, can_open):
    """The words instead of a drawing: this part number is in the vault, and this engineer may not change it (ADR-337)."""
    return ('No drawing was made: %s is already in the vault.\n\n%s\n\nTo make a new part from it, use Save As, change the '
            'model, then click SR Drawing in the new file.%s' % (
                number, why, '\n\nYes: open %s in sparkCAD.\nNo: close this message.' % number if can_open else ''))


def refusal(why, other=''):
    """The words after a stopped save. other: what the No button does, '' when there are only Yes and No."""
    return ('This was not saved. Your changes are still here.\n\n%s\n\n'
            'Yes: keep them as a new file of your own (Save As).\n%s'
            'To drop the changes, close the file without saving.' % (
                why, 'No: %s\nCancel: keep working.\n' % other if other else 'No: keep working.\n'))


def version_words(seen):
    """'Rev B, released' or 'under change, last checked-in version': what someone who only looks has open (ADR-338)."""
    if seen.get('which') == 'working':
        return 'under change, last checked-in version'
    return 'Rev %s, released' % seen['rev'] if seen.get('rev') else 'released'


def look_only(seen):
    """Why nothing done to an item opened view only goes to the vault, and what to do (ADR-303, Daniel 2026-12-24).
    seen: {'number', 'which', 'rev', 'held_by', 'change_open'}."""
    number = seen.get('number') or 'This item'
    if seen.get('held_by'):
        todo = '%s has it checked out. To change it, wait until it is checked in, check it out in sparkCAD, then open it ' \
               'from the vault again.' % seen['held_by']
    elif seen.get('change_open'):
        todo = 'To change it, check it out in sparkCAD, then open it from the vault again.'
    else:
        todo = 'To change it, start a change in sparkCAD (that checks it out to you), then open it from the vault again.'
    return '%s is open view only (%s). %s' % (number, version_words(seen), todo)


def older(number, version, newest):
    """A vault model open at an older version of its Fusion file: a save would put it over the newer one (ADR-303)."""
    return ('This is version %d of the Fusion file of %s, and version %d is the newest. A save would put the older model over '
            'it. Open the newest version, then make the change there.' % (version, number, newest))


def alone(why, parts):
    """The assembly is not this engineer's, the parts changed inside it are (H4a). Fusion saves an assembly together with
    the parts changed in it, so each part is saved from its own window."""
    names = ', '.join(parts)
    return ('The assembly was not saved.\n\n%s\n\nFusion saves an assembly together with the parts changed inside it. '
            'Your changes to %s can be saved without it.\n\nYes: save %s now, %s.\nNo: keep working.'
            % (why, names, names, 'each on its own' if len(parts) > 1 else 'on its own'))


def slipped(number, why):
    """A save SR Tools could not stop."""
    return ('Fusion saved %s, and SR Tools could not stop it.\n\n%s\n\nThe vault is unchanged, and Save to vault will '
            'not take this file. Tell your sparkCAD admin, so the Fusion file can be put back to the version before.'
            % (number, why))


class States(object):
    """What sparkCAD last said about each part number. ask(number) -> its answer (HttpVault.checkout_state); an error means
    no answer, and then the last answer of this Fusion session counts: a lost connection does not lock the engineer who has
    the file checked out, and never opens a locked one."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.found = {}         # number: {'state', 'at', 'problem'}

    def take(self, number, state, problem=''):
        old = self.found.get(number) or {}
        self.found[number] = {'state': state if state is not None else old.get('state'), 'at': self.clock(),
                              'problem': problem}

    def get(self, number):
        entry = self.found.get(number) or {}
        return entry.get('state'), entry.get('problem') or ''

    def age(self, number):
        entry = self.found.get(number)
        return self.clock() - entry['at'] if entry else float('inf')

    def forget(self):
        """After a sign-in: another engineer's answers say nothing about this one."""
        self.found.clear()
