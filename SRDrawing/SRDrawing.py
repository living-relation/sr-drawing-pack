"""SR Drawing: one toolbar button that makes a drawing of the open design with our engine and opens the editor.

One click runs every step automatically, in a fixed order (drawing_job.py, ADR-072): part numbers for blank made
parts, the drawing checks, the model read for the views, a hidden STEP + bom.json for Save to vault, then the sheet
is built outside Fusion and the drawing editor opens. Problems are shown in the editor, never as extra buttons.
Save to vault is a button inside the editor. This add-in has no other toolbar button and no Fusion-drawing path.
Rebuild in the editor runs the same steps on the design in front, for the drawing that asked (ADR-298, fusion_door.py).
Open from vault in the editor opens the Fusion model here too (ADR-303, vault_open.py). A click with no model open, or on one
opened view only, starts the editor on that window instead of making a drawing.
"""
# Compatible with Fusion 360 v2703+
import getpass
import os
import shutil
import sys
import tempfile
import time
import traceback

import adsk
import adsk.core
import adsk.fusion

_HERE = os.path.dirname(os.path.abspath(__file__))


def _own_common(here):
    """Use this add-in's own sr_fusion_common. Fusion runs every SR add-in in one Python, and each ships its own copy
    of that package (its settings folder differs), so the first copy imported would win for all of them. Put this
    folder first and drop a copy another add-in loaded; modules that already imported keep theirs."""
    while here in sys.path:
        sys.path.remove(here)
    sys.path.insert(0, here)
    mine = os.path.join(os.path.normcase(os.path.abspath(here)), 'sr_fusion_common')
    for name in [n for n in sys.modules if n == 'sr_fusion_common' or n.startswith('sr_fusion_common.')]:
        path = os.path.normcase(os.path.abspath(getattr(sys.modules[name], '__file__', '') or ''))
        if not path.startswith(mine):
            del sys.modules[name]


_own_common(_HERE)
from sr_fusion_common import settings, panels  # noqa: E402

CMD_ID = 'srDrawingCmd'
CMD_NAME = 'SR Drawing'
CMD_TIP = 'Make a drawing of the open design and open it in the drawing editor'
STEP_EVENT = 'srDrawingStep'
LIFECYCLE = 'lifecycle'
LIFECYCLE_DEFAULTS = {'render_mode': 'Exact Lines'}
_handlers = []  # keep references alive so Python does not garbage-collect them
_watched = []   # (event, handler) of the vault lock, taken off again when the add-in stops
_event = None
_pending = None          # (state, work folder, side) for the next step
_own_save_until = 0.0    # while SR Drawing saves a part as its own file, the lock lets that save through (ADR-214)
OWN_SAVE_S = 90.0
SHOP_WAIT_S = 20.0      # how long the shop files wait for the engineer to finish a command in Fusion
_lock = None             # vault_lock.Lock: a vault model that is not checked out cannot be saved over (ADR-219)
_strip = None            # vault_strip.Strip: the "Work in sparkCAD" strip on the right (ADR-215)
_sign_in_only = False    # the next sign-in window only signs in, no drawing
_shop_run = None         # (work, done): the next run of the command makes the shop files and is dropped (ADR-311)
_settings_watch = None   # the required Fusion preferences, checked on every connection (ADR-211)
_door = None             # fusion_door.Door: where a drawing editor asks for a Rebuild (ADR-298)
_opening = False         # a model from the vault is being opened (ADR-303)
LOOK_S = 3.0            # how long one slice of a look at the part numbers may hold Fusion up
SAVED_S = 1.0           # the same after a save in Fusion, where there is no second slice
_looks = {}             # {an editor's look: the part numbers and descriptions it read so far}, the last few
_rebuilding = None       # the _Side of the Rebuild that is running
_drawn = {}              # {read folder: its document}: how a design that was never saved is known again
_declined = {}           # {design: what the engineer answered "not now" to}: a Rebuild does not ask it again
_vault_login = {}        # this Fusion session's vault sign-in: client, checked (the checks after a sign-in ran)


def _app_ui():
    app = adsk.core.Application.get()
    return app, app.userInterface


def _message(text):
    _app_ui()[1].messageBox(text, CMD_NAME)


def _vault_config():
    from srdp_lifecycle import vault_client
    cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
    return cfg, vault_client.from_settings(cfg, settings.settings_dir())


def _needs_login(client):
    """True when the vault is online and nobody is signed in. The sign-in this PC remembers for its Windows user is
    taken up without a password (ADR-212); one that was signed out in the editor is dropped here too."""
    from srdp_lifecycle import vault_client
    if not isinstance(client, vault_client.HttpVault):
        return False
    if 'client' in _vault_login and not _vault_login['client'].live():
        _vault_login.clear()
    if 'client' not in _vault_login and client.resume():
        _vault_login.update(client=client, checked=False)
    return 'client' not in _vault_login


def _after_sign_in(client):
    """Once per Fusion session, right after a sign-in or the first use of a remembered one: the engine version check
    (ADR-115) and the Spark logo (ADR-204). (note that blocks Save to vault, info)."""
    from srdp_lifecycle import vault_client
    _vault_login['checked'] = True
    version = vault_client.engine_check(client)
    vault_client.keep_logo(client)
    if version['action'] == 'warn':
        return '', version['message']
    if version['action'] == 'block':
        return version['message'] + ' Save to vault stays blocked until then.', ''
    return '', ''


def _token():
    """An access token for a question to sparkCAD, or None when nobody is signed in."""
    from srdp_lifecycle import vault_client
    _cfg, client = _vault_config()
    if client is None or _needs_login(client):
        return None
    try:
        return _vault_login['client'].hand_over(min_left=120)
    except vault_client.VaultError:
        return None


def _ask_sign_in():
    global _sign_in_only
    _sign_in_only = True
    _app_ui()[1].commandDefinitions.itemById(CMD_ID).execute()


class _Side(object):
    """The Fusion calls drawing_job needs, for one design."""

    def __init__(self, design, note='', info=''):
        import fusion_read
        import model_stamp
        self.design = design
        self.reader = fusion_read
        self.steady = model_stamp.Steady(lambda: model_stamp.stamp(design), lambda: model_stamp.stamp(design, inside=True))
        self.note = note        # why the vault is not used (no sign-in, sign-in failed, engine blocked)
        self.known = {}         # part numbers and descriptions read so far (each read asks the cloud)
        self._to_keep = []      # [(component id, part)]: new files of a split that must take the part's own number
        self.info = info        # shown in the editor, vault still used (engine version warning)

    def whole_stamp(self, shape):
        from lifecycle_fusion import said
        from model_stamp import with_words
        return with_words(shape, said(self.design, self.known))

    def read_some(self):
        from lifecycle_fusion import read_some
        return read_some(self.design, self.known)

    def records(self):
        from lifecycle_fusion import component_records
        found = component_records(self.design, self.known)
        found[0]['settings_missing'] = _settings()       # the model is read with the preferences in place (ADR-213)
        return found

    def number_used(self, number):
        from srdp_lifecycle.own_record import in_use
        return in_use(number)

    def other_files(self, records):
        from lifecycle_fusion import other_files
        return other_files(self.design, records)

    def write_numbers(self, numbers, **how):
        from lifecycle_fusion import write_numbers
        return write_numbers(self.design, numbers, self.known, **how)

    def vault(self):
        if self.note:
            return None, getpass.getuser(), self.note
        _cfg, client = _vault_config()
        if _needs_login(client):
            return None, getpass.getuser(), 'Not logged in to the vault, so no part numbers were taken.'
        return _vault_login.get('client', client), getpass.getuser(), self.info

    def file(self):
        from lifecycle_fusion import raw_file_id
        return raw_file_id(self.design)

    def locked(self):
        return _lock.locked(self.design) if _lock else ''

    def solids_out(self, cid):
        from lifecycle_fusion import solids_out
        return solids_out(self.design, cid)

    def split_order(self, ids):
        from lifecycle_fusion import split_order
        return split_order(self.design, ids)

    def split_save(self, part):
        from lifecycle_fusion import split_save
        global _own_save_until      # the lock lets this one save through; the design itself is not written
        _own_save_until = time.monotonic() + OWN_SAVE_S
        self._upload = split_save(self.design, part['id'], part['name'], part['description'])

    def split_saved(self):
        from lifecycle_fusion import split_saved
        global _own_save_until
        try:
            self._new_file = split_saved(self._upload)
        except Exception:
            _own_save_until = 0.0
            raise
        if self._new_file is not None:
            _own_save_until = 0.0
        return self._new_file is not None

    def split_swap(self, part):
        from lifecycle_fusion import part_fields, split_swap
        fields = part_fields(self.design, part, self.known)
        wrong = split_swap(self.design, part['id'], self._new_file, self.known, part.get('around') or ())
        if not wrong and (fields['part_number'] or fields['description']):
            self._to_keep.append((part['id'], fields))
        return wrong

    def split_to_keep(self):
        """The names of the new files that must still take their part's number and description."""
        return [part['name'] for _cid, part in self._to_keep]

    def split_keep(self, at):
        from lifecycle_fusion import split_keep
        return split_keep(self.design, *self._to_keep[at])

    def settle(self):
        from lifecycle_fusion import settle
        settle(self.design, self.known)
        if _lock:
            _lock.renumbered()

    def save_design(self):
        """Start saving the design after a split; '' or why it was not saved."""
        from lifecycle_fusion import save_design
        return (_lock.save_problem(self.design) if _lock else '') or save_design(self.design)

    def design_saved(self):
        from lifecycle_fusion import design_saved
        return design_saved(self.design)

    def rename_file(self, new):
        from lifecycle_fusion import rename_file
        return rename_file(self.design, new)

    def file_renamed(self, new):
        from lifecycle_fusion import file_renamed
        return file_renamed(self.design, new)

    def rename_part(self, cid, new):
        from lifecycle_fusion import rename_part
        return rename_part(self.design, cid, new, self.known)

    def material_names(self):
        from lifecycle_fusion import material_names
        return material_names(self.design)

    def has_material(self, name):
        from lifecycle_fusion import has_material
        return has_material(self.design, name)

    def write_material(self, cid, name, replace=False):
        from lifecycle_fusion import write_material
        return write_material(self.design, cid, name, replace)

    def export_step(self, path):
        from lifecycle_fusion import export_step
        return export_step(self.design, path)

    def export_f3d(self, path):
        from lifecycle_fusion import export_f3d
        return export_f3d(self.design, path)

    def export_shop(self, folder, name):
        from shop_export import export_shop
        return export_shop(self.design, folder, name)

    def write_sidecar(self, step_path):
        from lifecycle_fusion import bundled_srexport, write_sidecar
        found = bundled_srexport(_HERE)
        if not found:
            raise RuntimeError('SR Export is missing from this SR Tools package (its SRExport folder beside SRDrawing); '
                               'update the clone with pull.cmd')
        return write_sidecar(self.design, step_path, found, self.known)


def _front_design():
    """The design in front, or None: the document's own, also while Fusion shows its flat pattern, which is another
    product (ADR-271)."""
    from fusion_read import _design
    try:
        return _design()[1]
    except RuntimeError:
        return None


def begin(note='', info=''):
    """Start the flow on the active design. Returns the work folder, or None when no design is open. `note` says why
    the vault is not used (no part numbers); `info` is only shown (an engine version warning still takes numbers)."""
    global _rebuilding
    if _rebuilding is not None:
        _rebuilding = None
        _door.tell('failed', 'SR Drawing was clicked in Fusion meanwhile. Click Rebuild again.')
    design = _front_design()
    seen = _lock.seen(design.parentDocument) if design is not None and _lock else None
    if design is None or seen:      # nothing of the engineer's own to draw: the vault has the drawings (ADR-303)
        _from_vault(seen[0] if seen else '')
        return None
    from lifecycle_fusion import has_bodies
    from srdp_lifecycle.lost_parts import lost_message, lost_parts
    lost = lost_message(lost_parts(design.rootComponent), 'SR Drawing')
    if lost:                            # Fusion lists none of the design's parts then, so nothing after this could run (ADR-292)
        _message(lost)
        return None
    if not has_bodies(design):          # before the vault is asked: an empty design must not use up a part number
        if _untouched(design):          # the empty Untitled Fusion shows when no model is open
            _from_vault('')
            return None
        _message('There is nothing to draw yet: this design has no bodies. Open or model a part, then click SR Drawing '
                 'again.')
        return None
    if _lock:
        number, why = _lock.in_the_vault(design)
        if number:                      # a vault item this engineer has not checked out (ADR-337)
            _lock.say_in_the_vault(number, why)
            return None
    return _start(_Side(design, note, info))


def _untouched(design):
    """True for a design never saved, with nothing made or placed in it (it has no bodies)."""
    root = design.rootComponent
    return not design.parentDocument.isSaved and not any(
        made.count for made in (root.sketches, root.meshBodies, root.allOccurrences))


def _from_vault(number):
    """Start the editor on its Open from vault window."""
    from sheet_job import first_use, spawn_from_vault
    first = first_use()
    spawn_from_vault(number)
    if first:
        _message(first)


def _start(side, words=None):
    from drawing_job import fresh_state
    work = tempfile.mkdtemp(prefix='sr-drawing-')
    _drawn[work] = side.design.parentDocument
    _queue(fresh_state(words), work, side)
    return work


# ---- Rebuild, asked for by a drawing editor (ADR-298) ----
def _is_drawn(doc, what):
    """True when this open document is the design the drawing was made from. A design the editor knows by its Fusion file is
    that file only, so a Save As copy never counts; one never saved is known by its open document; a drawing opened from
    sparkCAD by its part number."""
    from fusion_read import _design_id
    if _lock is not None and _lock.seen(doc):       # view only: it is not the model a drawing for the vault follows (ADR-303)
        return False
    if (what.get('design_id') or '').startswith('urn:'):       # a path while the first save is still being sent
        return _design_id(doc) == what['design_id']
    known = _drawn.get(what.get('folder') or '')
    if known is not None:
        try:
            if known.isValid:
                return known == doc
        except Exception:
            pass
    if not what.get('number') or _lock is None:
        return False
    design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
    return design is not None and _lock.is_item(design, what['number'])


def _find_drawn(what):
    """(the drawing's design when it is open, True when it is the one in front)."""
    app = adsk.core.Application.get()
    front = app.activeDocument
    docs = ([front] if front is not None else []) + [d for d in app.documents if d != front]
    for doc in docs:
        try:
            if _is_drawn(doc, what):
                return adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType')), doc == front
        except Exception:
            continue        # a document still loading, or not a design
    return None, False


def _asked(what, body):
    """A drawing editor's request, in Fusion's main thread: (answer, what to run after it)."""
    if what == 'open_model':
        return _asked_model(body)
    design, in_front = _find_drawn(body)
    name = body.get('file') or 'the design of this drawing'
    if what == 'stamp':
        return _stamp_now(design, body.get('look')) if design is not None else {'stamp': ''}, None
    if _opening:
        return {'problem': 'Fusion is opening a model from the vault. Click Rebuild when it is done.'}, None
    if design is None and _lock is not None and _lock.looked_at(body.get('number') or ''):
        return {'problem': '%s is open view only in Fusion. Check it out, open it from the vault again, then click Rebuild.' % name}, None
    if design is None:
        return {'problem': '%s is not open in Fusion. Open it there, then click Rebuild.' % name}, None
    if not in_front:
        return {'problem': 'Another design is in front in Fusion. Click the tab of %s there, then click Rebuild.' % name}, None
    if _pending is not None:
        return {'problem': 'SR Drawing is reading a design in Fusion already. Click Rebuild when it is done.'}, None
    running = _app_ui()[1].activeCommand
    if running not in ('', 'SelectCommand'):        # never end what the engineer is in the middle of
        return {'problem': 'A command is open in Fusion. Finish or cancel it there, then click Rebuild.'}, None
    from lifecycle_fusion import has_bodies
    if not has_bodies(design):
        return {'problem': 'The design in Fusion has no bodies now, so there is nothing to draw.'}, None
    _door.begin(body.get('id'), 'reading the model')
    return {'started': True}, lambda: _rebuild(design, body)


def _stamp_now(design, look, seconds=LOOK_S):
    """{'stamp'} of a design as it stands now, or {'reading': True}: ask again with the same `look`. Fusion may fetch each part
    number and description from its cloud, so a big assembly is read in slices and Fusion never stands still for long."""
    from lifecycle_fusion import read_some, said
    from model_stamp import stamp, with_words
    known = _looks.pop(look, {})
    read, parts = read_some(design, known, seconds)
    if read < parts:
        if look:
            _looks[look] = known
            for old in list(_looks)[:-3]:       # an editor that never asked again
                del _looks[old]
        return {'reading': True}
    return {'stamp': with_words(stamp(design), said(design, known))}


def _asked_model(body):
    """Open from vault wants the model too (ADR-303)."""
    if _opening or _pending is not None or _rebuilding is not None:
        return {'problem': 'The model was not opened: SR Drawing is busy in Fusion. Try again when it is done.'}, None
    if _app_ui()[1].activeCommand not in ('', 'SelectCommand'):     # never end what the engineer is in the middle of
        return {'problem': 'The model was not opened: a command is open in Fusion. Finish or cancel it there, then try again.'}, None
    _door.begin(body.get('id'), 'opening the model')
    return {'started': True}, lambda: _open_model(body)


def _open_model(body):
    global _opening
    import vault_open
    _opening = True
    try:
        _door.tell('done', vault_open.open_model(adsk.core.Application.get(), _lock, body))
    except ValueError as e:
        _door.tell('failed', str(e))
    except Exception as e:
        adsk.core.Application.get().log('SR Drawing, Open from vault:\n' + traceback.format_exc())
        _door.tell('failed', 'Fusion could not open the model (%s).' % (str(e).strip().splitlines() or [type(e).__name__])[0])
    finally:
        _opening = False


def _rebuild(design, body):
    global _rebuilding
    try:
        _settings()
        _cfg, client = _vault_config()
        note = info = ''
        if not _needs_login(client) and _vault_login and not _vault_login.get('checked'):
            note, info = _after_sign_in(_vault_login['client'])
        if _lock:
            _number, why = _lock.in_the_vault(design)
            if not _is_drawn(design.parentDocument, body):
                _door.tell('failed', 'The design in front in Fusion is a copy and gets its own drawing. Open the design of '
                                     'this drawing, then click Rebuild.')
                return
            if body.get('number') and _lock.not_the_item(design, body['number']):
                _door.tell('failed', 'The design in front in Fusion is a different part now, so this stays the drawing of %s. '
                                     'Click SR Drawing in Fusion to make its own drawing.' % body['number'])
                return
            if why:
                _door.tell('failed', why.replace('click SR Drawing again', 'click Rebuild again'))
                return
        _rebuilding = _Side(design, note, info)
        _start(_rebuilding, body.get('words'))
    except Exception as e:
        _rebuild_failed(e)


def _rebuild_failed(e):
    global _rebuilding
    _rebuilding = None
    _busy()
    from drawing_job import Refused
    if isinstance(e, Refused):
        _door.tell('failed', str(e))
        return
    adsk.core.Application.get().log('SR Drawing, Rebuild:\n' + traceback.format_exc())
    _door.tell('failed', 'Fusion could not read the model (%s).' % (str(e).strip().splitlines() or [type(e).__name__])[0])


def _asked_before(side, state):
    """True when a Rebuild would ask what the engineer already said "not now" to in this Fusion session. The drawing's
    checks still list it, and a click on SR Drawing asks again."""
    if side is not _rebuilding:
        return False
    return _question(state) == _declined.get((side.file() or side.design.parentDocument.name, state['phase']))


def _question(state):
    """What a "not now" answers. The names window comes again for something new in it. The two questions about how the design
    is built come once: every change to the parts list would bring them back."""
    if state['phase'] != 'approve':
        return ''
    return repr(sorted(str(sorted((k, str(v)) for k, v in row.items() if k in ('id', 'number', 'name', 'description',
                                                                             'needs_material', 'vault_material')))
                       for row in state['rows']))


def _answered(side, state, yes):
    key = (side.file() or side.design.parentDocument.name, state['phase'])
    if yes:
        _declined.pop(key, None)
    else:
        _declined[key] = _question(state)


def _queue(state, work, side):
    """Ask Fusion to run the next step. Returns at once."""
    global _pending
    _pending = (state, work, side)
    from drawing_job import progress
    _busy(progress(state))
    if side is _rebuilding:
        _door.tell('reading', progress(state).replace('SR Drawing: ', ''))
    adsk.core.Application.get().fireCustomEvent(STEP_EVENT, '')


def _busy(text=''):
    """What SR Drawing is doing, in Fusion's status bar; '' takes it away. Never modal, so it can never lock Fusion."""
    try:
        bar = adsk.core.Application.get().userInterface.progressBar
        if text:
            bar.showBusy(text, False)
        else:
            bar.hide()
    except Exception:
        pass            # an older Fusion without the bar still makes the drawing


class _Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        global _sign_in_only, _shop_run
        if _shop_run:
            run, _shop_run = _ShopRun(*_shop_run), None
            args.command.isRepeatable = False
            args.command.execute.add(run)
            closed = _ShopClosed(run)
            args.command.destroy.add(closed)
            _handlers.extend((run, closed))
            return
        only, _sign_in_only = _sign_in_only, False
        _settings()
        try:
            cmd = args.command
            _cfg, client = _vault_config()
            if _needs_login(client):
                # The sparkCAD sign-in (http vault, once per PC and Windows user, ADR-212). No inputs = no dialog. The
                # only other one opens by itself when a name has to change (rename_dialog, ADR-169).
                inputs = cmd.commandInputs
                inputs.addTextBoxCommandInput('note', '', 'sparkCAD sign-in (your platform email): shows which vault '
                                              'models you have checked out, so you can change them in Fusion. This PC '
                                              'remembers it, so you type it once.' if only else
                                              'sparkCAD sign-in (your platform email): takes part numbers for '
                                              'new parts and opens the drawing editor, where only sparkCAD Engineers '
                                              'can edit. This PC remembers it, so you type it once. Leave it blank '
                                              'to make a DRAFT drawing without numbers; the editor then asks you to '
                                              'sign in.', 3, True)
                inputs.addStringValueInput('user', 'sparkCAD email', '')
                inputs.addStringValueInput('password', 'sparkCAD password', '').isPassword = True
            h = _Execute()
            h.only = only
            cmd.execute.add(h)
            _handlers.append(h)
        except Exception:
            _message('SR Drawing failed to open:\n' + traceback.format_exc())


class _Execute(adsk.core.CommandEventHandler):
    only = False            # sign in, make no drawing

    def notify(self, args):
        try:
            from srdp_lifecycle import vault_client
            problem = vault_client.setup_problem(settings.settings_dir())
            if problem:         # before the model is read: without sparkCAD the editor shows nothing (ADR-130, ADR-187)
                _message(problem)
                return
            note = info = ''
            inputs = args.command.commandInputs
            user = inputs.itemById('user')
            if user is not None:
                password = inputs.itemById('password').value
                if password:
                    _cfg, client = _vault_config()
                    try:
                        client.login(user.value, password)
                        _vault_login.update(client=client, checked=False)
                        try:
                            if client.access() == 'engineer':   # only an Engineer's sign-in is remembered (ADR-212)
                                client.remember()
                        except vault_client.VaultError:
                            pass                                # signed in for this Fusion session, not remembered
                        if _lock:
                            _lock.signed_in()
                        if _strip:
                            _strip.signed_in()
                        note, info = _after_sign_in(client)
                    except vault_client.VaultError as e:
                        note = 'Vault login failed (%s), so no part numbers were taken.' % e
                else:
                    note = 'No vault login, so no part numbers were taken.'
            elif _vault_login.get('client') is not None and not _vault_login.get('checked'):
                note, info = _after_sign_in(_vault_login['client'])
            if self.only:
                if note:
                    _message(note)
                return
            begin(note, info)
        except Exception:
            _message('SR Drawing failed:\n' + traceback.format_exc())


class _ShopRun(adsk.core.CommandEventHandler):
    """SR Drawing's own command, run by itself for the shop files: it says that it failed, so Fusion takes back all it did, the
    "changed" mark of a just saved design too. A transaction taken back keeps that mark (work Fusion 2026-12-25)."""

    def __init__(self, work, done):
        super().__init__()
        self.work, self.done, self.made = work, done, None

    def notify(self, args):
        args.executeFailed = True
        args.executeFailedMessage = ''
        self.made = self.work()


class _ShopClosed(adsk.core.CommandEventHandler):
    def __init__(self, run):
        super().__init__()
        self.run = run

    def notify(self, args):
        self.run.done(self.run.made)


def _dropped(work, done):
    """Run work() inside SR Drawing's one command and have Fusion drop what it did; done(what it gave, or None) after it closed."""
    global _shop_run
    _shop_run = (work, done)
    if not _app_ui()[1].commandDefinitions.itemById(CMD_ID).execute():
        _shop_run = None
        done(None)


def _shop_files(state, work, side):
    """A part's shop files, in a command Fusion drops (ADR-311). It never ends a command the engineer is in the middle of: it
    waits for that one, and after SHOP_WAIT_S the drawing goes on without the files, which Checks and Save to vault say."""
    import drawing_job
    from shop_export import not_made
    ui, since = _app_ui()[1], state.get('since', time.monotonic())

    def go_on(made):
        _queue(dict(state, made=made or not_made('a command was open in Fusion. Finish or cancel it there, then click Rebuild')),
               work, side)
    if ui.activeCommand in ('', 'SelectCommand'):
        _dropped(lambda: side.export_shop(*drawing_job.shop_place(work)), go_on)
    elif time.monotonic() - since < SHOP_WAIT_S:
        _queue(dict(state, since=since), work, side)
    else:
        go_on(None)


class _Step(adsk.core.CustomEventHandler):
    def notify(self, args):
        global _pending, _rebuilding
        if not _pending:
            return
        state, work, side = _pending
        _pending = None
        try:
            import drawing_job
            from sheet_job import first_use, spawn_background
            mode = settings.load(LIFECYCLE, LIFECYCLE_DEFAULTS).get('render_mode') or 'Exact Lines'
            phase = state['phase']
            if 'made' in state:
                side.steady.after(phase)        # only now has Fusion taken back what the shop files needed
            else:
                side.steady.before(phase, renaming=phase == 'rename' and 'asked' in state)
            if phase == 'shop' and 'made' not in state:
                _shop_files(state, work, side)
                return
            state = drawing_job.step(state, work, side, render_mode=mode)
            side.steady.after(phase)
            if state['phase'] == 'approve':
                if _asked_before(side, state):
                    _queue(drawing_job.answered(state, None), work, side)
                    return
                _busy()
                if side is _rebuilding:
                    _door.tell('asking', 'Fusion asks about part names or materials. Answer it there')
                import rename_dialog

                def named(found):
                    global _rebuilding
                    if found is None and drawing_job.a_copy(state):     # still the vault's part number: no drawing (ADR-337)
                        _drawn.pop(work, None)
                        shutil.rmtree(work, ignore_errors=True)
                        if side is _rebuilding:
                            _rebuilding = None
                            _door.tell('failed', 'The design in front in Fusion is a copy, and it was not made a new part.')
                        return
                    _answered(side, state, found is not None)
                    _queue(drawing_job.answered(state, found), work, side)
                rename_dialog.ask(_app_ui()[1], state['rows'], side.material_names, named)
                return
            asks = {'split_ask': (drawing_job.split_question, drawing_job.split_answered, 'parts inside this file'),       # ADR-214, ADR-316
                    'solids_ask': (drawing_job.solids_question, drawing_job.solids_answered, 'a solid beside other parts')}.get(state['phase'])
            if asks:
                question, answered, about = asks
                yes = False
                if not _asked_before(side, state):
                    if side is _rebuilding:
                        _door.tell('asking', 'Fusion asks about %s. Answer it there' % about)
                    yes = _app_ui()[1].messageBox(question(state), CMD_NAME,
                                                  adsk.core.MessageBoxButtonTypes.YesNoButtonType,
                                                  adsk.core.MessageBoxIconTypes.QuestionIconType) == adsk.core.DialogResults.DialogYes
                    _answered(side, state, yes)
                _queue(answered(state, yes), work, side)
                return
            first = ''
            if drawing_job.sheet_ready(state):
                stamp, moved = side.steady.end()
                stamp = side.whole_stamp(stamp)
                drawing_job.keep_stamp(work, stamp, moved)
                _seen(side.design.parentDocument, stamp)
                if side is _rebuilding:         # the editor that asked takes the read itself
                    _rebuilding = None
                    _busy()
                    _door.tell('done', folder=work)
                    return
                first = first_use()
                spawn_background(work)
            if state['phase'] == 'done':
                _busy()
            else:
                _queue(state, work, side)
            if first:
                # The first click on a PC sets up SR Drawing's own Python (ADR-092) or window (ADR-276) first.
                _message(first)
        except Exception as e:
            if side is _rebuilding:
                _rebuild_failed(e)
                return
            _busy()
            _message('SR Drawing failed while reading the design:\n' + traceback.format_exc())


def _settings():
    """ADR-211: put back the Fusion preferences sparkCAD needs, without a word; run on every connection. Returns the
    ones that are not in place, one line each: Save to vault is stopped on them (ADR-213)."""
    global _settings_watch
    try:
        if _settings_watch is None:
            from srdp_lifecycle import fusion_settings
            _settings_watch = fusion_settings.Watch(lambda: adsk.core.Application.get().preferences)
        _settings_watch.check()
        return _settings_watch.missing()
    except Exception as e:
        return ['the Fusion preferences sparkCAD needs could not be checked (%s: %s)' % (type(e).__name__, e)]


def _watch(event, base, act):
    """Run act(args) on a Fusion event. A fault in it never stops Fusion's own command."""
    class Handler(base):
        def notify(self, args):
            try:
                act(args)
            except Exception:
                adsk.core.Application.get().log('SR Drawing vault lock: ' + traceback.format_exc())
    handler = Handler()
    event.add(handler)
    _watched.append((event, handler))


def _start_lock(app, ui):
    """ADR-219: ask sparkCAD about each vault model that is opened, and stop a save over one that is not checked out."""
    global _lock
    import json
    import vault_lock
    _stop_lock(app)
    _lock = vault_lock.Lock(app, ui, _token, lambda: _vault_config()[1], _ask_sign_in,
                            lambda doc: adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType')),
                            busy=lambda: _pending is not None,
                            own_save=lambda: time.monotonic() < _own_save_until)
    _watch(app.registerCustomEvent(vault_lock.EVENT), adsk.core.CustomEventHandler,
           lambda args: _lock.answered(json.loads(args.additionalInfo)))
    _watch(app.documentActivated, adsk.core.DocumentEventHandler, lambda args: (_settings(), _lock.came_up()))
    _watch(app.documentSaving, adsk.core.DocumentEventHandler, lambda args: _lock.saving(args))
    _watch(app.documentSaved, adsk.core.DocumentEventHandler, lambda args: _lock.saved(args))
    _watch(ui.commandStarting, adsk.core.ApplicationCommandEventHandler, lambda args: _lock.starting(args))
    vault_lock._safe(_lock.came_up)         # the model that is in front already


def _start_door(app):
    """ADR-298: the drawing editors of this Windows user can ask for a Rebuild, and hear when a design was saved."""
    global _door
    import fusion_door
    import model_stamp
    _stop_door(app)
    event = app.registerCustomEvent(fusion_door.EVENT)
    _door = fusion_door.Door(_asked, lambda: app.fireCustomEvent(fusion_door.EVENT, ''), settings.settings_dir())
    _watch(event, adsk.core.CustomEventHandler, lambda args: _door.work())

    def saved(args):
        design = adsk.fusion.Design.cast(args.document.products.itemByProductType('DesignProductType'))
        if design is not None:
            drawn = any(doc.isValid and doc == args.document for doc in _drawn.values())
            whole = _stamp_now(design, None, SAVED_S).get('stamp') if drawn else ''
            _seen(args.document, whole or model_stamp.stamp(design))
    _watch(app.documentSaved, adsk.core.DocumentEventHandler, saved)
    _door.open()


def _seen(document, stamp):
    """Tell the drawing editors what this design looks like now."""
    from fusion_read import _design_id
    if _door is not None:
        _door.saved([_design_id(document)] + [folder for folder, doc in _drawn.items() if doc.isValid and doc == document], stamp)


def _stop_door(app):
    global _door, _rebuilding
    _rebuilding = None
    if _door is not None:
        _door.close()
        _door = None
    try:
        app.unregisterCustomEvent('srDrawingFusionDoor')
    except Exception:
        pass


def _start_strip(app, ui):
    """ADR-215: the "Work in sparkCAD" strip. It opens by itself for a vault model, so it has no toolbar button."""
    global _strip
    import json
    import pathlib
    import vault_strip

    def wire(palette):
        _watch(palette.incomingFromHTML, adsk.core.HTMLEventHandler,
               lambda args: setattr(args, 'returnData', _strip.from_page(args.action, args.data)))
        _watch(palette.closed, adsk.core.UserInterfaceGeneralEventHandler, lambda args: _strip.closed())

    def dock(palette):
        palette.dockingState = adsk.core.PaletteDockingStates.PaletteDockStateRight
        palette.isDockedInCanvas = False        # beside the model, never over it (a newer Fusion; else it lies over the edge)

    _strip = vault_strip.Strip(app, ui, _lock, _token, lambda: _vault_config()[1], _ask_sign_in,
                               lambda doc: adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType')),
                               pathlib.Path(os.path.join(_HERE, 'strip_page', 'strip.html')).as_uri(), wire, dock,
                               changed=lambda: _lock.signed_in() if _lock else None)
    _watch(app.registerCustomEvent(vault_strip.EVENT), adsk.core.CustomEventHandler,
           lambda args: _strip.answered(json.loads(args.additionalInfo)))
    _watch(app.documentActivated, adsk.core.DocumentEventHandler, lambda args: _strip.came_up())
    _watch(app.documentSaved, adsk.core.DocumentEventHandler, lambda args: _strip.saved())
    _watch(ui.activeSelectionChanged, adsk.core.ActiveSelectionEventHandler, lambda args: _strip.selected())
    _watch(ui.commandTerminated, adsk.core.ApplicationCommandEventHandler,
           lambda args: _strip.selected() if 'Activate' in args.commandId or 'EditInPlace' in args.commandId else None)
    _watch(ui.workspaceActivated, adsk.core.WorkspaceEventHandler, lambda args: _strip.show())
    vault_strip._safe(_strip.start)         # the model that is in front already


def _stop_lock(app):
    global _lock, _strip
    if _strip is not None:
        try:
            _strip.stop()
        except Exception:
            pass
    _strip = None
    try:
        app.unregisterCustomEvent('srDrawingVaultStrip')
    except Exception:
        pass
    _lock = None
    for event, handler in _watched:
        try:
            event.remove(handler)
        except Exception:
            pass
    del _watched[:]
    try:
        app.unregisterCustomEvent('srDrawingVaultState')
    except Exception:
        pass


def run(context):
    """Add the one SR Drawing button to the SR Tools tab and the step event."""
    global _event
    try:
        app, ui = _app_ui()
        _remove_ui(ui)
        if _event is None:
            _event = app.registerCustomEvent(STEP_EVENT)
            h = _Step()
            _event.add(h)
            _handlers.append(h)
        cd = ui.commandDefinitions.addButtonDefinition(CMD_ID, CMD_NAME, CMD_TIP,
                                                       os.path.join(_HERE, 'resources', 'drawing'))
        h = _Created()
        cd.commandCreated.add(h)
        _handlers.append(h)
        panels.add_command(ui, cd, CMD_ID)
    except Exception:
        _message('SR Drawing failed to start:\n' + traceback.format_exc())
        return
    _settings()
    try:
        _start_lock(app, ui)
    except Exception:
        _message('SR Drawing could not start its check-out watch, so vault models are not protected in Fusion:\n'
                 + traceback.format_exc())
    try:
        _start_strip(app, ui)
    except Exception:
        app.log('SR Drawing could not start the sparkCAD strip:\n' + traceback.format_exc())
    try:
        _start_door(app)
    except Exception:
        app.log('SR Drawing could not start listening for Rebuild:\n' + traceback.format_exc())
    try:
        from bundle import ensure_bundled
        notes = ensure_bundled(app.scripts, _HERE)
        if notes:
            _message('SR Tools package:\n' + '\n'.join(notes))
    except Exception:
        _message('SR Tools package: could not start the other SR add-ins:\n' + traceback.format_exc())
    try:
        import self_update
        problem = self_update.start(_HERE)      # ADR-159: updates itself once Fusion is closed
        if problem:
            _message(problem)
    except Exception:
        _message('SR Tools could not start its update check; update with pull.cmd:\n' + traceback.format_exc())
    try:
        import window_engine
        from sheet_job import base_python
        window_engine.start_setup(base_python())    # ADR-276: ahead of the first drawing, also after an update
    except Exception:
        app.log('SR Drawing could not start setting up its window:\n' + traceback.format_exc())


def _remove_ui(ui):
    panels.remove_command(ui, CMD_ID)
    import rename_dialog
    for name in (CMD_ID, rename_dialog.CMD_ID):
        cd = ui.commandDefinitions.itemById(name)
        if cd:
            cd.deleteMe()


def stop(context):
    global _event, _pending
    try:
        app, ui = _app_ui()
        _remove_ui(ui)
        _stop_door(app)
        _stop_lock(app)
        _pending = None
        if _event is not None:
            try:
                app.unregisterCustomEvent(STEP_EVENT)
            except Exception:
                pass
            _event = None
        _handlers.clear()
    except Exception:
        pass


def editor_api():
    """The sheet-editor commands, the copy already loaded in this process.

    Agents call this on the add-in module Fusion loaded. It looks in
    sys.modules first and does not put this folder on sys.path again when
    the folder is already there.
    """
    import importlib
    import sys
    here = os.path.dirname(os.path.abspath(__file__))

    def _real(path):
        # realpath follows the junction Fusion uses for AddIns, and a symlink.
        return os.path.normcase(os.path.realpath(path))

    package_root = _real(os.path.join(here, 'sheet2d')) + os.sep

    def _from_here(mod):
        path = getattr(mod, '__file__', None) or ''
        if not path:
            return False
        return _real(path).startswith(package_root)

    named = sys.modules.get('sheet2d.commands')
    if named is not None and getattr(named, 'API_ID', None) == 'srDrawingPdfSheetApi':
        if _from_here(named):
            return named
        raise RuntimeError(
            'sheet2d.commands is already loaded from a different folder. '
            'Restart Fusion so only this add-in is loaded.')
    for mod in list(sys.modules.values()):
        if getattr(mod, 'API_ID', None) == 'srDrawingPdfSheetApi' and _from_here(mod):
            return mod
    target = _real(here)
    already = False
    for entry in sys.path:
        if not entry:
            continue
        try:
            if _real(entry) == target:
                already = True
                break
        except OSError:
            continue
    if not already:
        sys.path.insert(0, here)
    return importlib.import_module('sheet2d.commands')
