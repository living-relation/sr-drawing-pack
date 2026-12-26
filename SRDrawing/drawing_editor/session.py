"""One editing session: the drawing, undo, the open sheet, the file it came from and, when given, the model.

Every page action is one command. A command that changes the drawing leaves one undo step; a command that
fails leaves the drawing as it was. The screen comes from the engine (sheet2d.scene.build_scene, the same
item list as the PDF) plus the view frames and links this editor adds on top.
"""
import copy
import datetime
import json
import os
import tempfile

from sheet2d.commands import execute
from sheet2d.drawingfile import numbered_path
from sheet2d import family, stampmap
from sheet2d.model import DrawingDocument, layout_bom, resolved_title
from sheet2d.partdims import next_issue
from sheet2d.formats import template_for
from sheet2d.scene import build_scene
from sheet2d.viewsheet import project_display, scale_label, register_view_geometry, view_geometry

from . import agent, arrange, bom_change, docio, explode_panel, exports, first_explode, fusion_link, grown, links, palette_panel, vaultwindow, view_jobs
from .freeplace import free_centre

UNDO_DEPTH = 50
# A view made with no frame yet (a new projected view) is projected for this frame size, sheet mm.
NEW_VIEW_FRAME = {'w': 120.0, 'h': 90.0}
# A new split BOM piece hangs under the rev table, right of the top view.
SPLIT_AT = {'anchor': 'free', 'x1': 412.0, 'ytop': 245.0, 'max_height': 60.0}
# Accepted detail views: just above the section view, then to its left.
DETAIL_SLOTS = ((312.0, 176.0, 78.0, 32.0), (220.0, 176.0, 78.0, 32.0))
MODEL_CHANGED = 'the model changed since this drawing was brought up to date: click Rebuild'
OUTSIDE = 'this drawing was last saved by an older SR Drawing, or something else changed its file: %s, so that everything from the model is right'
OTHER_PART = ('%s holds the drawing of %s, but it lies where the drawing of %s belongs. Nothing was opened. Move that file away, '
              'then try again.')
MISPLACED = ('this is the drawing of %s, but its file lies where the drawing of %s belongs, so it has no model here. Move the file away, '
             'then click SR Drawing on %s in Fusion')
OLD_VIEWS = 'an older version of SR Drawing drew these views, so an overall size or a hole callout can be wrong: %s'
UPDATE_THEM = 'click Rebuild'
FROM_FUSION = 'open the design in Fusion, then click Rebuild'
ENGINE_EDITS = ('move_bom', 'split_table', 'merge_tables', 'move_balloon', 'delete_balloon', 'accept_suggestion',
                'reset_bom_mfr', 'check_bom_row',
                'dismiss_suggestion', 'set_view_options',
                'add_explode_line', 'delete_explode_line', 'explode_lines_to_hand',
                # Smart dimensions tied to the model (ADR-135, Daniel X6a 2026-12-12)
                'smart_dimension', 'move_annotation', 'set_dimension_units', 'delete_dimension',
                'delete_hole_callout', 'place_center_mark', 'delete_center_mark',
                'place_bolt_circle', 'delete_bolt_circle',   # ADR-145
                'sheet_metal',   # one answer: material, gauge, cut or mode (ADR-158)
                'accept_limit',   # a shape limit accepted by name, never by an agent (ADR-255)
                'set_process',   # the process note, how the part is made (ADR-166)
                'set_sheet_size',   # every sheet of the drawing, from the Sheet tab (ADR-221)
                'part_dimensions',   # rename or hide one dimension of the Dimensions sheet (ADR-160)
                'weldment', 'place_weld', 'move_weld', 'delete_weld',   # ADR-161
                'set_dimension_tol',   # ADR-146
                'set_dimension_text',   # ADR-190
                'set_arc_condition',     # ADR-137
                'place_text_note', 'move_text_note', 'delete_text_note',   # rich-text notes, ADR-141
                'add_note', 'edit_note', 'delete_note', 'place_note_flag', 'move_note_flag', 'delete_note_flag',   # ADR-180
                'new_rev', 'remove_rev', 'edit_rev_desc', 'place_rev_mark', 'move_rev_mark', 'delete_rev_mark')   # ADR-148
# What the page and the chat may say in the commands that also take facts about the model. The editor gives those facts
# itself, from the model it has (ADR-319).
SAID = {'sheet_metal': ('key', 'value', 'notes', 'note', 'text'),
        'weldment': ('on', 'weld_table', 'notes', 'note', 'text', 'process', 'quality'),
        'part_dimensions': ('id', 'axis', 'at', 'name', 'hidden', 'added')}
# Commands that read the drawing and change nothing: no undo step.
READ_ONLY = ('snap_at', 'smart_preview', 'rev_marks')
# What still works while a Rebuild draws every view again (ADR-176): looking, not changing.
LOOKS = READ_ONLY + ('bom_offer', 'set_sheet', 'select_view', 'select_bom_row', 'new_rev_info', 'part_at',
                     'open_vault_window', 'vault_items', 'model_opening')
NOTHING_NEW = 'Nothing changed in the model.'
NOT_SHOWN = 'The model changed, but nothing that this drawing shows.'
TITLE_WORDS = {'pn': 'part number', 'title': 'description', 'material': 'material'}      # the title block's, from the model
NEW_WORDS = 'The words are the ones this SR Tools version writes.'
SKETCH_NEW = 'The "Cut file" sketch changed.'       # the shape did not (ADR-319)
AGENT_READS = ('agent_query', 'agent_render', 'agent_check')   # answers only: no new sheet picture (ADR-144)


def _sheet_to_show(before, after, shown):
    """The sheet to show after undo or redo: the one shown when it changed (or nothing on a sheet did), else the first
    one that changed; when the shown sheet went, the one in front of it."""
    old = {s['id']: s for s in before.get('sheets') or []}
    ids = [s['id'] for s in after['sheets']]
    changed = [s['id'] for s in after['sheets'] if s != old.get(s['id'])]
    if shown in ids:
        return shown if shown in changed or not changed else changed[0]
    at = list(old).index(shown) if shown in old else 0
    return ids[max(0, min(at - 1, len(ids) - 1))]


class Session(object):
    def __init__(self, doc, path=None, step=None, out_dir=None, source=None, work=None, access=None):
        """step: the STEP file the views are drawn from (the model), or None; with it new views and display
        changes are drawn again with exact lines. source: the STEP name and fingerprint the views come from
        ({'step_name', 'step_sha256'}), recorded
        when the drawing is saved as .srdrawing; None when not known. work: the SR Drawing flow's record
        (srdp_lifecycle.flow.load_work) when the drawing came from Fusion; it carries the flags shown to the
        engineer and what Save to vault needs. None for a drawing opened from a file. access: the sign-in gate
        (access.Access, ADR-128); the editor window always has one, None only where this class is used as a library."""
        self.access = access
        self.work = work
        self.vault_client = None
        self.open_web = None        # opens a web page on this PC; the editor's server sets it, a test never does
        self.step = step
        self.path = path
        self.out_dir = out_dir
        self.source = dict(source) if source else dict(docio.NO_SOURCE)
        self.panel = palette_panel.ModelViews(self)
        self.explode = explode_panel.ExplodeViews(self)
        self.old_lines = {}      # lines this edit replaces, for undo
        self.to_place = {}       # view id -> its centre while it waits for its lines, then it goes where it fits (ADR-192)
        self.rebuild = fusion_link.Rebuild(self)     # the Rebuild button (ADR-298)
        self.join = False        # a Rebuild put the model's data in; its views belong to the same undo step
        self.was_number = ''            # the number a new part had before the Save to vault window gave it another (ADR-339)
        self.rebuild_from = None        # the drawing the last Rebuild (or new list) started from, as the undo stack holds it
        self.refit = set()              # exploded views planned again that may take another scale when they outgrew their sheet
        self.rescaled = {}              # view id -> (its scale before the last Rebuild, the one it took), for Checks (ADR-332)
        self.first_parts = {}           # what the first exploded view shows, for an undo back to before its lines came
        self.in_batch = False
        self.views = view_jobs.ViewJobs(self)
        self._features = {}
        self._fingerprint = {}
        # The Fusion read this editor was opened beside (occurrences.json + the numbered records): the BOM's
        # source. Kept when another drawing is opened, so a saved drawing of the same design refreshes (ADR-134).
        folder = (work or {}).get('folder')
        self.model_read = folder if folder and os.path.isfile(os.path.join(folder, 'occurrences.json')) else None
        self.read_work = work if self.model_read else None
        self.bom_note = None
        self.new_list = None     # the model's rows, when they hold a sub-assembly, for a drawing that still lists every part (ADR-317)
        self.misplaced = self._in_place_of(path, doc) if path else ''
        if self.misplaced:              # never this design's model with another part's drawing (ADR-319)
            self.work = self.step = None
        self.metal_unread = None        # why the sheet metal facts of this drawing are not the model's now (ADR-270)
        self.looks = []             # the folders of what was opened view only (drop_looks)
        self._open_doc(doc)
        self._follow_model()

    def keep_unsaved(self):
        """The editor ends for an SR Tools update with changes not saved: keep them beside the drawing (ADR-223)."""
        try:
            return docio.keep_unsaved(self.doc, self.path, self.source)
        except Exception:
            return None

    # ---- state ----
    def _open_doc(self, doc):
        self.from_vault = None      # a part number, or '': the page starts on Open from vault (server.py, ADR-303)
        doc = links.ensure_links(doc)
        self.doc = doc
        if self.step is not None:
            docio.restore_geometry(doc, self.make_geometry)
        self.undo_stack = []
        self.in_batch = False
        self.geom_undo = []
        self.from_undo = []        # what each kept drawing was made from (`_made_from`): undo goes back to that too
        self.rev_said = None       # what sparkCAD answered last about this change's rev (ADR-318)
        self.released = None       # the drawing sparkCAD released last (ADR-319)
        self.follows = None        # the Fusion read whose properties and BOM the drawing has
        self.redo_stack = []       # [(drawing, lines, made from)]: what undo took back (ADR-177)
        self.dirty = False
        self.sheet_id = doc['sheets'][0]['id'] if doc.get('sheets') else None
        self.selected_view = None
        self.selected_row = None
        self.exports = {}

    def _made_from(self):
        return dict(self.source), self.follows

    def _go_to(self, doc, lines, made_from):
        """Undo and redo: the drawing becomes `doc`, with the view lines it had, on the sheet that changed."""
        before, was = self.doc, self.sheet_id
        self.doc = doc
        self.source, self.follows = dict(made_from[0]), made_from[1]
        for key, geom in (lines or {}).items():
            if geom is not None:
                register_view_geometry(key, geom)
        self._same_model()
        self.dirty = True
        doc = copy.deepcopy(doc)
        for sheet in doc['sheets']:                 # from before its lines came in: they are here now
            for el in links.views(sheet):
                if float(el['w']) == float(el['h']) == 1.0 and view_geometry(el.get('geom')) is not None:
                    self._fit(doc, el)
                    self.doc = doc
        for vid in [el['id'] for sheet in doc['sheets'] for el in links.views(sheet) if el.get(first_explode.MARK)]:
            if vid in self.first_parts:
                self.doc = doc = first_explode.landed(self, doc, vid, self.first_parts[vid])
        self.sheet_id = _sheet_to_show(before, self.doc, was)
        try:
            if self.selected_view:
                links.find_view(self.doc, self.selected_view)
        except ValueError:
            self.selected_view = None

    def can_undo(self):
        return bool(self.undo_stack)

    # ---- opened view only (ADR-303) ----
    def view_only(self):
        """{} for a drawing the engineer may save to the vault, else what was opened without a check-out: {'number',
        'which', 'rev', 'held_by', 'change_open'}. It is in the drawing itself, so a copy made with Save as has it too."""
        from srdp_lifecycle.flow import VIEW_ONLY
        return (self.doc.get('properties') or {}).get(VIEW_ONLY) or {}

    @staticmethod
    def _as_released(doc, client):
        """A released rev opened to look at says what sparkCAD says: its rev and its approval date in the rev table, and not
        DRAFT, NOT RELEASED. Saved work that is not released stays as it is."""
        from srdp_lifecycle import flow, vault_client
        seen = doc['properties'][flow.VIEW_ONLY]
        if not flow.is_released(seen):
            return doc
        doc = dict(doc, draft=None, properties=dict(doc['properties'], rev=seen['rev']))
        try:
            dates = client.release_dates(seen['number'])
        except vault_client.VaultError:
            return doc              # the date in the table stays New rev's
        return _approved(doc, dates)

    def _shows_released(self):
        """True while the drawing on screen is a released rev just as sparkCAD has it. A change or a copy is a draft."""
        from srdp_lifecycle.flow import is_released
        return is_released(self.view_only()) and self.doc.get('draft') is None

    def _draft_again(self):
        if self._shows_released():
            self.doc = dict(self.doc, draft=1)

    def _look_only(self):
        from srdp_lifecycle.checkout import look_only
        return look_only(self.view_only()) if self.view_only() else ''

    # ---- BOM tied to the part files (ADR-134) ----
    def _follow_model(self):
        """What follows the Fusion read by itself when a drawing opens beside it: the title fields the model gives, the
        BOM and the sheet metal facts. The views wait for Rebuild."""
        self._refresh_tapped()
        self._same_model()
        self.follows = self.model_read
        titles = self._model_says()
        if titles:
            from generate_sheet import design_id, follow_titles
            design, units = '', None
            if self.model_read and self._own_read():
                with open(os.path.join(self.model_read, 'occurrences.json'), encoding='utf-8') as handle:
                    units = json.load(handle).get('length_units')
                design = design_id(self.model_read)
            doc = follow_titles(self.doc, titles, design, units)
            self.doc, self.dirty = doc, self.dirty or doc['properties'] != self.doc['properties']
        self._refresh_bom()
        self._refresh_sheet_metal()

    def _model_says(self):
        """The title fields the model gives: the Fusion read beside this drawing, or what the last save of one opened from the
        vault read. {} when neither is there."""
        if self.model_read and self._own_read():
            from generate_sheet import model_titles
            return model_titles(self.model_read)
        said = (self.work or {}).get('handover')
        if not said:
            return {}
        titles = {'pn': said.get('part_number') or '', 'title': (said.get('description') or '').upper()}
        if 'material' in said:
            titles['material'] = said['material'] or ''
        return titles

    def _same_model(self):
        """The same model exported again: the views are right as they are, and they now belong to this STEP."""
        from sheet2d.drawingfile import model_fingerprint
        recorded = (self.source or {}).get('model_sha256')
        if recorded and self.model_changed(bytes_only=True) and not self.model_changed():
            from sheet2d.exploded import same_model_again
            doc = DrawingDocument.from_dict(copy.deepcopy(self.doc))
            if same_model_again(doc, doc.properties.get(explode_panel.STATES) or [], self.source['step_sha256'], self._fingerprint['sha']):
                self.doc = doc.to_dict()
            self.source = dict(self.source, step_name=os.path.basename(self.step), step_sha256=self._fingerprint['sha'],
                               model_sha256=model_fingerprint(self.step))

    # ---- Rebuild (ADR-298, fusion_link.py) ----
    def fusion_design(self):
        """How SR Tools in Fusion finds this drawing's design."""
        from generate_sheet import design_id
        mine = self.model_read if self.model_read and self._own_read() else None
        props = self.doc.get('properties') or {}
        return {'folder': mine or '', 'design_id': design_id(mine) if mine else '', 'number': (props.get('pn') or '').strip(),
                'file': props.get('source') or '', 'drawing': self.path or ''}

    def read_stamp(self):
        return (self.read_work or {}).get('model_stamp') or '' if self.model_read and self._own_read() else ''

    def read_moved(self):
        """True when the model was changed while Fusion read it."""
        return bool((self.read_work or {}).get('model_moved')) and self._own_read()

    def left_behind(self):
        """True when an undo went back to the properties and BOM of an earlier read."""
        return bool(self.model_read and self.follows != self.model_read and self._own_read())

    def rebuilt(self, folder, drawing, words=None):
        """Fusion read the design again for this drawing: take the properties, the BOM and the views from it, as one undo
        step. Returns {'said': what changed}, or {'problem'} when another drawing is open by now. words: what the Save to vault window
        had written into Fusion before that read (ADR-339); it is a problem when Fusion does not say so now."""
        from generate_sheet import _belongs, drawing_number, start_step_copy
        if (self.path or '') != drawing or self.view_only():
            return {'problem': 'Another drawing was opened meanwhile. Click Rebuild again.'}
        from srdp_lifecycle.existing import drawn_as_other
        from srdp_lifecycle.part_numbers import shared_notes
        number, mine = drawing_number(folder), (self.doc['properties'].get('pn') or '').strip()
        if mine and number != mine and drawn_as_other(self.path, number):
            return {'problem': 'The design in Fusion is %s now and has a drawing of its own, so this stays the drawing of %s. '
                               'Click SR Drawing in Fusion to open the other one.' % (number, mine)}
        before, made_from, shop, stamp = copy.deepcopy(self.doc), copy.deepcopy(self._made_from()), self._shop(), self.read_stamp()
        if self.path:
            _belongs(folder, self.path)
        if not self.new_read(folder, self.path):
            return {'problem': 'The model from Fusion could not be read. Click Rebuild again.'}
        start_step_copy(folder)
        from sheet2d.commands import take_new_words
        from sheet2d.savedwords import older
        if older(self.doc):
            drawing = DrawingDocument.from_dict(self.doc)
            take_new_words(drawing)             # ADR-330
            self.doc = drawing.to_dict()
        said = [self._rebuild_step(before, made_from), self._shop_news(shop)] + \
            [text for _name, text in shared_notes((self.read_work or {}).get('records') or [])[:1]]        # a number that is not taken
        self._look_at_rev()
        if stamp and self.read_stamp() not in ('', stamp):
            said[0] = said[0].replace(NOTHING_NEW, NOT_SHOWN)
        if words and number != mine and number == words['number']:
            self.was_number = mine      # its file takes the new number at the save
        wrong = vaultwindow.not_taken(self, words) if words else ''
        if wrong:
            return {'problem': wrong}
        return {'said': ' '.join(t for t in said if t and not (t in (NOTHING_NEW, NOT_SHOWN, SKETCH_NEW) and any(said[1:])))}

    def _shop_news(self, was):
        """What this read did for the part's shop file, when that is news (ADR-311): a sketch named "Cut file" changes nothing
        in the shape, so the rest of the drawing has nothing to say about it."""
        from srdp_lifecycle.shopfiles import LABEL
        now, was = self._shop() or {}, was or {}
        if [now.get(k) for k in ('answer', 'from', 'problem')] == [was.get(k) for k in ('answer', 'from', 'problem')]:
            return ''
        if now['problem']:
            return '%s is missing now: see Checks.' % LABEL
        return 'New: %s, %s.' % (LABEL, now['from']) if now['from'] else ''

    def catch_up(self):
        """Rebuild without a new read from Fusion: what the last read still has to bring in. Returns what was done, or ''."""
        if self.step is None or not (self.model_changed() or self.model_unknown() or self.left_behind() or self.views_old()
                                     or self.outside() and self._heals()):
            return ''
        before, made_from = copy.deepcopy(self.doc), copy.deepcopy(self._made_from())
        self._follow_model()
        return 'The drawing now matches what SR Drawing read last. ' + self._rebuild_step(before, made_from)

    def _rebuild_step(self, before, made_from):
        self.rescaled = {}
        note = self.bom_note or {}
        parts = ['%d %s' % (note[k], k) for k in ('added', 'changed', 'removed') if note.get(k)]
        said = ['BOM rows: %s.' % ', '.join(parts)] if parts else []
        if not self._same_drawing(before, self.doc):
            self._keep(before, None, made_from)
            self.join, self.rebuild_from = True, before
            was, now = before['properties'], self.doc['properties']
            said += ['The %s is %s now.' % (word, now.get(field) or 'blank') for field, word in TITLE_WORDS.items()
                     if (was.get(field) or '') != (now.get(field) or '')]
            if not said and self._same_drawing({**before, 'words': None}, {**self.doc, 'words': None}):
                said = [NEW_WORDS]
            if not said:
                said = ['The properties follow the model.' if not self._same_drawing(before, self.doc, 'cut_sketch') else SKETCH_NEW]
        if self.model_changed() or self.model_unknown() or self.views_old() or self.outside():
            try:
                self._update_views()
            except Exception:
                self.join = False
                raise
        else:
            self.join = False
            said = [NOTHING_NEW] + said if said in ([], [NEW_WORDS]) else said      # not when views are drawn again: new sizes may follow
        return ' '.join(said)

    @staticmethod
    def _same_drawing(one, other, *but):
        a, b = [dict(d, properties={k: v for k, v in d['properties'].items() if k not in ('design',) + but}) for d in (one, other)]
        return a == b

    def _keep(self, doc, lines, made_from):
        """One more step to undo."""
        self.undo_stack.append(doc)
        self.geom_undo.append(lines or None)
        self.from_undo.append(made_from)
        self.redo_stack = []
        if not self.in_batch:      # an agent batch (ADR-144) trims once, after it becomes one step
            self.trim_undo()

    def trim_undo(self):
        for stack in (self.undo_stack, self.geom_undo, self.from_undo):
            del stack[:-UNDO_DEPTH]

    def _take_context(self):
        """The model and record that belong to the drawing just opened (self.path, self.doc): the Fusion read when it is
        this design's, else the record kept beside the file (Open from vault), else none. Never another drawing's:
        Save to vault would send that model with this drawing (ADR-173)."""
        from srdp_lifecycle.flow import load_work
        if not self.model_read and not self.work:
            return                                              # started on a plain STEP or sample: nothing to mix up
        work = self.read_work if self.model_read and self._own_read() else load_work(os.path.dirname(self.path or ''))
        step = (work or {}).get('step')
        self.work = work
        self.step = step if step and os.path.isfile(step) else None
        self._item_kind = None

    def new_read(self, folder, path):
        """SR Drawing was clicked again on this drawing's design (ADR-173): take the new Fusion read, keep the drawing with
        its unsaved work and undo. False when this editor has another drawing open by now."""
        from srdp_lifecycle.flow import load_work
        work = load_work(folder)
        same = self.path and os.path.normcase(os.path.abspath(self.path)) == os.path.normcase(os.path.abspath(path or ''))
        if not same or not work or not os.path.isfile(os.path.join(folder, 'occurrences.json')):
            return False
        before, was = copy.deepcopy(self.doc), self.follows
        self.model_read, self.read_work = folder, work
        self.rebuild.saved = ''      # older than this read, or said again in a moment
        self._take_context()
        self._follow_model()
        if self._same_drawing(before, self.doc):    # what the steps to undo hold is as good as this read
            def moved_on(made_from):
                return (made_from[0], folder if made_from[1] == was else made_from[1])
            self.from_undo = [moved_on(m) for m in self.from_undo]
            self.redo_stack = [(doc, lines, moved_on(m)) for doc, lines, m in self.redo_stack]
        self._start_model()
        self.views.kick()
        return True

    def _start_model(self):
        self.panel.start()
        self.explode.start()
        self.start_features()

    def _remember(self, **changes):
        """Where this design's drawing is now, for the next click on SR Drawing (ADR-173)."""
        from generate_sheet import design_id
        from srdp_lifecycle import existing
        if not self.path or not docio.is_srdrawing(self.path) or self.view_only():
            return
        design = design_id(self.model_read) if self.model_read and self._own_read() else ''
        existing.remember((self.doc.get('properties') or {}).get('pn'), design, path=os.path.abspath(self.path), **changes)

    def _refresh_sheet_metal(self):
        """The sheet metal facts of the Fusion read beside this drawing, when they are this part's (ADR-158): a changed
        model redraws the flat pattern sheet and asks again what to do about a model that fails the checks. A hole can move with
        every fact the same, so a changed model is always laid flat again (ADR-269)."""
        from sheet2d.drawingfile import as_saved
        from sheet2d.sheetmetal import data_of, needs_unfolding
        self.metal_unread = None
        if not self.model_read or not self._own_read():
            return False
        with open(os.path.join(self.model_read, 'occurrences.json'), encoding='utf-8') as handle:
            read = json.load(handle)
        facts, old = read.get('sheet_metal'), data_of(self.doc.get('properties'))
        if old is not None and not facts:
            why = read.get('sheet_metal_error')
            self.metal_unread = ('the sheet metal data in Fusion could not be read (%s)' % why if why else
                                 'the model in Fusion is no longer one sheet metal body') + ', so the flat pattern sheet and its checks may be old'
        same = not facts or old is None or as_saved(old['facts']) == as_saved(facts)
        moved = bool(facts and old and self.step and self.model_changed())
        if same and not moved and not (facts and self.step and needs_unfolding(self.doc.get('properties'))):
            return False
        try:
            doc = execute(self.doc, 'sheet_metal', {'facts': facts, 'step': self.step, 'unfold_again': moved})['document']
            new = data_of(doc['properties'])
            if same and all(as_saved(new.get(k)) == as_saved(old.get(k)) for k in ('unfolded', 'answers')):
                return False        # changed elsewhere, or laid flat when it was last opened
            self.doc = doc
        except ImportError:     # no OCP to unfold the model with
            if same:
                return False
            self.doc = execute(self.doc, 'sheet_metal', {'facts': facts})['document']
        self.dirty = True
        if self.sheet_id not in [sh['id'] for sh in self.doc['sheets']]:
            self.sheet_id = self.doc['sheets'][0]['id']      # the model lost its flat pattern: its sheet went
        return True

    def _refresh_tapped(self):
        """The tapped holes and the typed decimals of the Fusion read beside this drawing (ADR-172, ADR-295). The callouts
        follow with the views."""
        from sheet2d.drawingfile import as_saved
        if not self.model_read or not self._own_read():
            return
        with open(os.path.join(self.model_read, 'occurrences.json'), encoding='utf-8') as handle:
            read = json.load(handle)
        found, props = read.get('tapped'), self.doc.setdefault('properties', {})
        if read.get('typed_sizes') is not None:         # the decimals typed in Fusion (ADR-295)
            from sheet2d.units import typed_rows
            typed = typed_rows(read['typed_sizes'])
            if as_saved(typed) != as_saved(props.get('typed_sizes') or []):
                props['typed_sizes'] = typed
                ways = {(r[0], r[1], r[2]) for r in typed if r[3] == 'dia'}
                if len({size for size, _unit, _n in ways}) < len(ways):     # holes of one size typed two ways: their own callouts
                    self.source.pop('model_sha256', None)
                self.dirty = True
        studs = (found or {}).get('studs')
        if studs is not None and as_saved(props.get('studs')) != as_saved(studs):      # no view shows them (ADR-319)
            props['studs'] = studs
            self.dirty = True
        text = read.get('letters')
        if text is not None and as_saved(props.get('letters') or []) != as_saved(text):      # which faces are letters (ADR-341)
            props['letters'] = text
            self.source.pop('model_sha256', None)
            self.dirty = True
        from srdp_lifecycle.shopfiles import own_sketch
        cut = own_sketch((self.read_work or {}).get('shop'))
        if cut is not None and cut != (props.get('cut_sketch') or ''):     # not in the STEP either (ADR-319)
            props['cut_sketch'] = cut
            self.dirty = True
        if found is None or as_saved(props.get('tapped') or []) == as_saved(found['holes']):
            return
        props['tapped'] = found['holes']
        self.source.pop('model_sha256', None)   # a thread is not in the geometry: this counts as a changed model
        self.dirty = True

    def _own_read(self):
        """True when the Fusion read beside the editor is this drawing's: made in it, or the same part number. Never for one
        opened view only: it shows what the vault holds, not the model as it is now (ADR-303)."""
        from generate_sheet import design_id, drawing_number
        from srdp_lifecycle.existing import other_part
        if self.view_only():
            return False
        read = self.model_read
        if other_part(self.doc.get('properties'), drawing_number(read), design_id(read)):
            return False            # in this design's folder, but another part's drawing (ADR-319)
        pn = ((self.doc.get('properties') or {}).get('pn') or '').strip()
        here = os.path.normcase(os.path.abspath(self.path)) if self.path else ''
        made_here = bool(here) and (os.path.dirname(here) == os.path.normcase(os.path.abspath(read)) or here ==
                                    os.path.normcase(os.path.abspath((self.read_work or {}).get('drawing') or read)))
        return made_here or bool(pn and pn == drawing_number(read))

    def _in_place_of(self, path, doc):
        """The part whose place the drawing file at `path` lies in, when it is another part's than the drawing's; else ''."""
        from generate_sheet import design_id, drawing_number
        from srdp_lifecycle import flow
        from srdp_lifecycle.existing import other_part
        props, here = doc.get('properties') or {}, os.path.dirname(os.path.abspath(path))
        beside = flow.load_work(here)
        if beside and other_part(props, flow.item_number(beside), design_id(here)):
            return flow.item_number(beside) or 'another design'
        read = self.model_read
        kept = os.path.abspath((self.read_work or {}).get('drawing') or read or '')
        if read and os.path.normcase(os.path.abspath(path)) == os.path.normcase(kept) and \
                other_part(props, drawing_number(read), design_id(read)):
            return drawing_number(read) or 'another design'
        return ''

    def outside(self):
        """True when something other than this SR Drawing wrote the file, so a number in it may not be the model's (ADR-319)."""
        return bool((self.source or {}).get('outside'))

    def _heals(self):
        """True when a Rebuild can write everything from the model again: Fusion's read of this design is here."""
        return bool(self.model_read and self._own_read())

    def _list_waits(self):
        """True while the drawing lists every part and the model has sub-assemblies that are files of their own."""
        return bool(self.new_list and not self.doc['properties'].get(bom_change.TAKEN))

    def _refresh_bom(self):
        """Refresh every locked BOM cell from the model when this drawing belongs to the Fusion read beside it
        (same part number, or the drawing was made in that read). Typed MFR P/N stay; added, changed and removed
        rows are flagged. Not an undo step: the BOM always follows the model. A drawing that lists every part of its
        sub-assemblies keeps doing so until the engineer takes the new list (ADR-317)."""
        self.bom_note = self.new_list = None
        read = self.model_read
        if not read or not self.doc.get('bom'):
            return None      # no model beside it, or a part drawing (no BOM, ADR-121)
        from generate_sheet import model_bom_rows
        if not self._own_read():
            return None      # another design's drawing: its BOM is not this model's
        rows = model_bom_rows(read)
        if not rows:
            return None
        self.new_list = rows if any(row.get('sub') for row in rows) else None
        if self._list_waits():
            rows = model_bom_rows(read, by_file=False)
        out = execute(self.doc, 'refresh_bom', {'components': rows})
        report = out['result']
        model = 'unknown'
        if self.step and (self.source or {}).get('step_sha256'):
            model = 'changed' if self.model_changed() else 'match'
        self.bom_note = {'model': model, 'added': len(report['added']), 'changed': len(report['changed']),
                         'removed': len(report['removed']), 'balloons_removed': report['balloons_removed']}
        if not report['unchanged']:
            self.doc = out['document']
            self.dirty = True
        return report

    def make_geometry(self, name, key=None, el=None):
        """Project the model for view `name` and register its lines. None without a model.
        el: the view element whose frame and display (mode, quality) the lines are made for."""
        if self.step is None:
            return None
        key = key or 'editor:%s' % name
        if el is None:
            from sheet2d.engines import default_quality
            el = self._element_with_geom(key) or dict(NEW_VIEW_FRAME,
                                                      quality=default_quality(self.doc.get('properties')))
        from sheet2d.engines import display_of
        ready = self.panel.lines_for(name, display_of(el))
        if ready is not None:
            # Drawn already by the Model views panel (ADR-120): no engine run.
            register_view_geometry(key, dict(ready))
            return key
        register_view_geometry(key, project_display(self.step, name, el, self._small_pct()))
        return key

    def _small_pct(self, doc=None):
        doc = doc if doc is not None else getattr(self, 'doc', None)
        return ((doc or {}).get('properties') or {}).get('small_part_pct')

    def _element_with_geom(self, key, doc=None):
        doc = doc if doc is not None else getattr(self, 'doc', None)
        for sheet in (doc or {}).get('sheets') or []:
            for el in links.views(sheet):
                if el.get('geom') == key:
                    return el
        return None

    def _own_geometry(self, doc, el):
        """Give view `el` a lines key of its own when another view shares its lines (a projected view can reuse
        the lines of a view with the same name), so a display change does not redraw the other one too."""
        key = el.get('geom')
        shared = [o for s in doc.get('sheets') or [] for o in links.views(s)
                  if o is not el and o.get('geom') == key]
        if not shared or view_geometry(key) is None:
            return
        head, _sep, name = key.rpartition(':')
        new = '%s-%s:%s' % (head or 'view', el['id'], name)
        register_view_geometry(new, dict(view_geometry(key)))
        el['geom'] = new

    def _sync_views(self, doc, only=None):
        """Make each view's lines match its display (ADR-074). Without the model a view whose
        lines have to change raises ValueError naming the view. Returns the ids redone."""
        from sheet2d.engines import display_of, small_part_pct
        from sheet2d.viewsheet import geometry_pct
        pct = small_part_pct(self._small_pct(doc))
        done = []
        for sheet in doc.get('sheets') or []:
            for el in links.views(sheet):
                if only is not None and el['id'] not in only:
                    continue
                key = el.get('geom')
                geom = view_geometry(key)
                if geom is None or el.get('kind') in ('detail', 'section', 'exploded', 'auxiliary'):
                    continue  # a section is made from its cut, an exploded view from its plan (_sync_sections)
                want = display_of(el)
                have = display_of(geom)
                if want == have and geometry_pct(geom) == pct:
                    continue
                if self.step is not None:
                    self.views.display(el, geom.get('name'), pct)
                elif want == have:
                    raise ValueError('%s: a new small-part cutoff needs new lines from the model. Open the design '
                                     'in Fusion, then click Rebuild.'
                                     % (el.get('label') or el['id']))
                else:
                    raise ValueError('%s: this change needs new lines from the model. Open the design in '
                                     'Fusion, then click Rebuild.'
                                     % (el.get('label') or el['id']))
                done.append(el['id'])
        return done + self._sync_sections(doc)

    def _sync_sections(self, doc):
        """Section views (ADR-117) whose cut, parent, switch or display changed are made again from the model,
        and exploded views (ADR-123) whose plan, direction or display changed are drawn again.
        Without the model they stay blank with "Out of date" (never old lines)."""
        if self.step is None:
            return []
        return self.views.linked(doc)

    def lines_landed(self, doc, el, parts=None, balloons=None):
        """New lines for view `el` of `doc` came in from the background (ADR-176): `doc` becomes the drawing, the view's
        frame fits its lines around the same centre, and what is tied to the view follows."""
        self._fit(doc, el)
        if el.get(first_explode.MARK):
            self.first_parts[el['id']] = parts
            doc = first_explode.landed(self, doc, el['id'], parts)
        spot = self.to_place.pop(el['id'], None)
        if spot and all(abs(p - q) < 0.01 for p, q in zip(spot, links.centre(el))):     # not dragged meanwhile
            cx, cy = free_centre(self, doc, el)
            el['x'], el['y'] = round(cx - float(el['w']) / 2.0, 4), round(cy - float(el['h']) / 2.0, 4)
        doc = _reanchored(doc)
        self.doc = self.balloons_back(doc, el['id'], balloons) if balloons else doc
        if el.get('kind') == 'exploded':
            self.doc = self._exploded_in(self.doc, el['id'])
        self.dirty = True

    def _exploded_in(self, doc, vid):
        """Exploded view `vid` shows the changed model now: it fits its sheet again, and what is new has its balloon."""
        if vid in self.refit:
            self.refit.discard(vid)
            before = copy.deepcopy(doc)
            doc = grown.fit_again(self, doc, vid)
            self.rescaled.update(links.rescaled(before, doc))
        return grown.new_balloons(self, doc)

    def balloons_back(self, doc, vid, found):
        """Balloons whose part is elsewhere in view `vid` now, back on it, those partpick.rejoin says with their bubble on a free spot."""
        from sheet2d.partpick import put_back
        drawing = DrawingDocument.from_dict(doc)
        put_back(drawing, vid, found)
        return self._bubbles_clear(drawing.to_dict(), vid, found.get('', ()))

    def _bubbles_clear(self, doc, vid, ids):
        """The balloons `ids` of view `vid`, each with its bubble on a free spot near its part."""
        from sheet2d.canvas import balloon_radius
        from sheet2d.model import item_of
        from sheet2d.partpick import balloon_tip
        sheet, el = links.find_view(doc, vid)
        for b in [b for b in sheet['elements'] if b.get('type') == 'balloon' and b['id'] in ids and not b.get('off')]:
            drawing = DrawingDocument.from_dict(doc)
            x, y = balloon_tip(drawing, b)
            b['x'], b['y'] = self._bubble_spot(doc, sheet['id'], el, x, y, balloon_radius(item_of(drawing, b['bom_key']) or ''), b['id'])
        return grown.with_room(doc, vid, ids)

    @staticmethod
    def _fit(doc, el):
        if el.get('kind') not in ('section', 'exploded'):
            return
        sheet, el = links.find_view(doc, el['id'])
        cx, cy = links.centre(el)
        links._resize(doc, sheet, el)
        el['x'], el['y'] = round(cx - float(el['w']) / 2.0, 4), round(cy - float(el['h']) / 2.0, 4)

    def _add_detail(self, doc, a):
        """add_detail_view: a circle (cx, cy, r in sheet mm) on view `parent`, drawn enlarged around (x, y) on the open
        sheet with the next free letter. scale: its own, else twice its parent's."""
        if self.step is None:
            raise ValueError('a detail is drawn from the model: open the design in Fusion, then click Rebuild')
        psheet, parent = links.find_view(doc, a.get('parent'))
        if view_geometry(parent.get('geom')) is None:
            raise ValueError('%s has no lines yet' % (parent.get('label') or parent['id']))
        from sheet2d.annotate import scale_value
        from sheet2d.detail import resolve_scale
        ps = links._shown_scale(doc, psheet, parent)
        scale = a.get('scale') or resolve_scale({}, scale_label(ps), None)
        ds = scale_value(scale)
        if not ds:
            raise ValueError('scale must be a ratio like 2:1')
        r, x, y = float(a['r']), float(a['x']), float(a['y'])
        if r < 1.0:
            raise ValueError('the circle is too small: draw it larger')
        side = round(2.0 * r * ds / ps, 4)
        out = execute(doc, 'add_detail_view', {
            'sheet': a.get('sheet') or self.sheet_id, 'parent': parent['id'], 'boundary': 'circle', 'cx': a['cx'],
            'cy': a['cy'], 'r': r, 'scale': scale, 'x': round(x - side / 2.0, 4), 'y': round(y - side / 2.0, 4),
            'w': side, 'h': side})
        doc = out['document']
        self._sync_sections(doc)
        _s, el = links.find_view(doc, out['result']['id'])
        el['link'] = dict(links.FREE)
        el['label'] = 'Detail %s' % el['letter']
        # Dropped low, its caption would print over the title block: it moves just clear (ADR-190).
        from sheet2d.layoutcheck import clear_of_blocks
        dx, dy = clear_of_blocks(DrawingDocument.from_dict(doc), el)
        el['x'], el['y'] = round(float(el['x']) + dx, 4), round(float(el['y']) + dy, 4)
        moved = self._balloons_off_mark(doc, psheet['id'], el)
        return doc, {'id': el['id'], 'letter': el['letter'], 'scale': scale, 'balloons_moved': moved}

    def _detail_of_step(self, doc, view_id):
        """add_step_detail: the detail Checks asks for on a step too small to read, in the empty place nearest the middle of
        the view's sheet (ADR-248)."""
        from sheet2d.smallsteps import detail_for
        spot = detail_for(DrawingDocument.from_dict(doc), view_id)
        if spot is None:
            raise ValueError('every step in this view can be read now')
        sheet, _parent = links.find_view(doc, view_id)
        self.sheet_id = sheet['id']
        doc, made = self._add_detail(doc, dict(spot, parent=view_id, sheet=sheet['id'], x=0.0, y=0.0))
        _s, el = links.find_view(doc, made['id'])
        cx, cy = free_centre(self, doc, el)
        el['x'], el['y'] = round(cx - float(el['w']) / 2.0, 4), round(cy - float(el['h']) / 2.0, 4)
        return doc, made

    def _balloons_off_mark(self, doc, sheet_id, detail):
        """Balloons already on the sheet that the new detail's circle or letter lands on go to the nearest free place, their
        leader tips stay (ADR-234). One with no free place stays. Returns the ids moved."""
        from sheet2d.canvas import balloon_radius
        from sheet2d.model import item_of
        from sheet2d.partpick import balloon_tip, on_detail_mark
        sheet = next(s for s in doc['sheets'] if s['id'] == sheet_id)
        moved = []
        for b in [e for e in sheet['elements'] if e.get('type') == 'balloon']:
            d = DrawingDocument.from_dict(doc)
            radius = balloon_radius(item_of(d, b.get('bom_key')) or '')
            if not on_detail_mark([detail], float(b['x']), float(b['y']), radius):
                continue
            view = next((e for e in sheet['elements'] if e.get('id') == (b.get('view') or detail['parent'])), None)
            if view is None:
                continue
            x, y = balloon_tip(d, b)
            bx, by = self._bubble_spot(doc, sheet_id, view, x, y, radius, skip=b['id'])
            if not on_detail_mark([detail], bx, by, radius):
                b['x'], b['y'] = round(bx, 4), round(by, 4)
                moved.append(b['id'])
        return moved

    def _set_detail(self, doc, a):
        """set_detail: a detail view's scale; its frame keeps its centre and its circle on the parent."""
        from sheet2d.annotate import scale_value
        sheet, el = links.find_view(doc, a.get('id'))
        if el.get('kind') != 'detail':
            raise ValueError('%s is not a detail view' % (el.get('label') or el['id']))
        ds = scale_value(a.get('scale'))
        if not ds:
            raise ValueError('scale must be a ratio like 2:1')
        cx, cy = links.centre(el)
        k = ds / links._shown_scale(doc, sheet, el)
        w, h = round(float(el['w']) * k, 4), round(float(el['h']) * k, 4)
        out = execute(doc, 'add_detail_view', {'id': el['id'], 'scale': a['scale'], 'scale_mode': 'custom', 'w': w, 'h': h,
                                               'x': round(cx - w / 2.0, 4), 'y': round(cy - h / 2.0, 4)})
        doc = out['document']
        self._sync_sections(doc)
        return doc, {'id': el['id'], 'scale': a['scale']}

    # ---- section views drawn in the editor (ADR-140, builds ADR-117) ----
    def _add_section(self, doc, a):
        """add_section_view: a section of view `parent` along `cut` (sheet mm on the parent; 3+ points is a
        stepped cut), centred at sheet mm (x, y) on the open sheet, with the next free letter. It is cut from the
        model at once and its frame fits its lines. flip and mark as place_view takes them."""
        from sheet2d.commands import _used_letters
        from sheet2d.detail import next_letter
        if self.step is None:
            raise ValueError('a section is cut from the model: open the design in Fusion, then click Rebuild')
        _ps, parent = links.find_view(doc, a.get('parent'))
        if parent.get('kind') == 'exploded':
            raise ValueError('an exploded view cannot be cut; cut a standard view')
        if view_geometry(parent.get('geom')) is None:
            raise ValueError('%s has no lines yet to cut' % (parent.get('label') or parent['id']))
        try:
            cx, cy = float(a['x']), float(a['y'])
        except (KeyError, TypeError, ValueError):
            raise ValueError('x and y (sheet mm) are where the section goes')
        drawing = DrawingDocument.from_dict(doc)
        letter = (str(a.get('letter') or '').strip().upper()) or next_letter(_used_letters(drawing))
        args = {'sheet': a.get('sheet') or self.sheet_id, 'kind': 'section', 'parent': parent['id'],
                'cut': a.get('cut'), 'letter': letter, 'label': 'Section %s-%s' % (letter, letter),
                'flip': bool(a.get('flip')), 'x': cx, 'y': cy, 'w': 1.0, 'h': 1.0,
                'scale': scale_label(links._shown_scale(doc, _ps, parent)),       # as its parent (ADR-209)
                'style': parent.get('style'), 'quality': parent.get('quality')}
        if a.get('mark'):
            args['mark'] = a['mark']
        out = execute(doc, 'place_view', args)
        doc = out['document']
        self._sync_sections(doc)
        sheet, el = links.find_view(doc, out['result']['id'])
        el['link'] = dict(links.FREE)
        links._resize(doc, sheet, el)
        el['x'] = round(cx - float(el['w']) / 2.0, 4)
        el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, {'id': el['id'], 'letter': letter, 'label': el.get('label')}

    def _set_section(self, doc, a):
        """set_section: change a section view's cut, flip, letter or mark (arrow size, letter height, line style).
        A new cut or flip cuts it again from the model; its frame keeps its centre."""
        sheet, el = links.find_view(doc, a.get('id'))
        if el.get('kind') != 'section':
            raise ValueError('%s is not a section view' % (el.get('label') or el['id']))
        args = {'id': el['id']}
        for key in ('cut', 'flip', 'mark'):
            if key in a:
                args[key] = a[key]
        if a.get('letter') is not None:
            from sheet2d.commands import _used_letters
            letter = str(a['letter']).strip().upper()
            if not letter.isalpha() or len(letter) > 2:
                raise ValueError('a section letter is one or two letters')
            if letter in _used_letters(DrawingDocument.from_dict(doc), skip=el['id']):
                raise ValueError('letter %s is already used on this drawing' % letter)
            args['letter'] = letter
            args['label'] = 'Section %s-%s' % (letter, letter)
        cx, cy = links.centre(el)
        out = execute(doc, 'place_view', args)
        doc = out['document']
        if 'cut' in args or 'flip' in args:
            self._sync_sections(doc)
            sheet, el = links.find_view(doc, el['id'])
            links._resize(doc, sheet, el)
            el['x'] = round(cx - float(el['w']) / 2.0, 4)
            el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, out['result']

    def _explode_done(self, doc, a):
        """The 3D explode window's Done (ADR-129): its steps, and with `angle` ({toward, up}, model axes,
        "Use this angle", ADR-142) the view is drawn from the window's own viewing direction, in one undo step."""
        angle = a.get('angle')
        if angle:
            from sheet2d.project import direction_name
            if not a.get('id'):
                raise ValueError('Use this angle turns one exploded view; open the window from that view')
            _s, el = links.find_view(doc, a['id'])
            if el.get('sketch'):
                raise ValueError('this view has hand-drawn explode lines; delete them before turning the view')
            try:
                view = direction_name(tuple(float(c) for c in angle['toward']), tuple(float(c) for c in angle['up']))
            except (KeyError, TypeError, ValueError):
                raise ValueError('angle: {toward: [x, y, z], up: [x, y, z]} with up not along toward')
            doc, _r = self._turn_exploded(doc, a['id'], view)
        return self.explode.set_steps(doc, a)

    def _turn_exploded(self, doc, vid, view):
        out = execute(doc, 'place_view', {'id': vid, 'view': view})
        doc = out['document']
        self._sync_sections(doc)
        sheet, el = links.find_view(doc, vid)
        cx, cy = links.centre(el)
        links._resize(doc, sheet, el)
        el['x'] = round(cx - float(el['w']) / 2.0, 4)
        el['y'] = round(cy - float(el['h']) / 2.0, 4)
        return doc, out['result']

    def _scaled(self, doc, result, scale, **what):
        """The engineer gave the sheet or one view a scale: a Rebuild leaves it (grown.fit_again), unless it follows the sheet again."""
        return self._rescaled(grown.scaled_by_hand(doc, scale, **what), result)

    def _rescaled(self, doc, result):
        """After a scale change: details are drawn again at their new scale (ADR-165)."""
        if any(el.get('kind') in ('detail', 'auxiliary') for s in doc.get('sheets') or [] for el in links.views(s)):
            doc = _reanchored(doc)          # their circles on the parent first
            self._sync_sections(doc)
        return doc, result

    def _real_threads(self, doc, vid, on):
        """A section's switch goes to its details and the sections cut from it too (ADR-209)."""
        ids = [vid]
        for i in ids:
            ids += [el['id'] for s in doc.get('sheets') or [] for el in links.views(s) if el['id'] not in ids
                    and (family.driver_of(el) == i or (el.get('kind') == 'detail' and el.get('parent') == i))]
        result = None
        for i in ids:
            _s, el = links.find_view(doc, i)
            out = execute(doc, 'add_detail_view' if el.get('kind') == 'detail' else 'place_view',
                          {'id': i, 'real_threads': on})
            doc, result = out['document'], result or out['result']
        self._sync_sections(doc)
        return doc, result

    def _project(self, doc, vid, side):
        """A projected view, shown as its parent is (ADR-209)."""
        _s, parent = links.find_view(doc, vid)
        look = {k: parent.get(k) for k in ('style', 'quality')}
        return links.project_view(doc, vid, side, lambda name, key=None: self.make_geometry(
            name, key, dict(NEW_VIEW_FRAME, **look)))

    def _set_view_display(self, a):
        """One view's display mode and quality, and with it the views that follow it (ADR-209); their lines are
        made again to match. Undo puts the old lines back."""
        kept = {}

        def change(doc):
            out = execute(doc, 'set_view_style', a)
            doc = out['document']
            due = out['result']['redraw']
            if due:
                for vid in due:
                    _s, el = links.find_view(doc, vid)
                    self._own_geometry(doc, el)
                    kept[el['geom']] = view_geometry(el['geom'])
                try:
                    self._sync_views(doc, only=due)
                except Exception:  # the view keeps its old display and its old lines, which match it
                    for key, geom in kept.items():
                        if geom is not None:
                            register_view_geometry(key, geom)
                    raise
            return doc, out['result']
        result = self._edit(change)
        self.geom_undo[-1] = dict(self.old_lines, **kept) or None
        return result

    def _set_view_options(self, a):
        """The drawing's view options. A new small-part cutoff (ADR-114) draws every view again from the model;
        undo puts the old lines back."""
        kept = {}

        def change(doc):
            out = execute(doc, 'set_view_options', self._engine_args('set_view_options', a))
            doc = out['document']
            for vid in out['result'].get('update_needed') or []:
                _s, el = links.find_view(doc, vid)
                kept[el['geom']] = view_geometry(el['geom'])
            if kept:
                try:
                    self._sync_views(doc)
                except Exception:
                    for key, geom in kept.items():
                        if geom is not None:
                            register_view_geometry(key, geom)
                    raise
            return doc, out['result']
        result = self._edit(change)
        self.geom_undo[-1] = dict(self.old_lines, **kept) or None
        return result

    def _edit(self, change, drawn=True):
        """drawn: the engineer changes the drawing, so it is on its way to its next issue and takes the current callout
        placement (ADR-263); False for a step that only records an answer or an approval."""
        before = self.doc
        self.old_lines = {}
        doc, result = change(copy.deepcopy(before))
        if drawn and any(el.get('type') == 'part_dims' for sheet in doc.get('sheets') or [] for el in sheet.get('elements') or []):
            next_issue(doc['properties'])
        doc = _reanchored(doc)
        self._keep(before, self.old_lines, self._made_from())
        self.doc = doc
        self.dirty = True
        return result

    def _engine(self, name, args, drawn=True):
        def change(doc):
            out = execute(doc, name, args)
            self._sync_sections(out['document'])
            return out['document'], out['result']
        return self._edit(change, drawn)

    def take_approvals(self):
        """A rev is approved in sparkCAD: ask sparkCAD now and write each approval date into its rev-log row (ADR-148, ADR-178).
        Done when a drawing opens and before anything that goes by the open rev: a released rev never shows as a draft that can
        be removed (ADR-306). It is no step to undo, and the steps before it have it too. Answers why it could not ask, or ''."""
        waiting = [str(r.get('rev')) for r in self.doc.get('revlog') or [] if r.get('draft')]
        pn = str((self.doc.get('properties') or {}).get('pn') or '').strip()
        if not waiting or not pn:
            return ''
        from srdp_lifecycle import vault_client
        try:
            client = self._client_now()
            if client is None:
                return ''
            dates = client.release_dates(pn)
        except vault_client.VaultError as e:
            return 'Rev %s: sparkCAD could not be asked whether it is approved (%s)' % (waiting[-1], e)
        if any(rev in dates for rev in waiting):
            self.doc = _approved(self.doc, dates)
            self.undo_stack = [_approved(doc, dates) for doc in self.undo_stack]
            self.redo_stack = [(_approved(doc, dates), lines, made_from) for doc, lines, made_from in self.redo_stack]
        return ''

    def _next_letter(self):
        """(the letter New rev gives, '' for the next one in the table; why New rev is not for this change, or ''; the changed
        words the engineer must explain first). A letter needs a changed model, material, BOM part number or quantity
        (ADR-153, ADR-318), or something the shop must follow that changed on the drawing (ADR-319). Said here, before the
        engineer draws the rev (ADR-191)."""
        from srdp_lifecycle import flow, vault_client
        client = self._client_now()
        if not self.work or client is None:
            return '', '', []
        try:
            self._ask_rev(client, flow.released_model(self.work, client))
        except vault_client.VaultError as e:
            return '', 'No new rev: %s. Click New rev again.' % e, []
        need = self._rev_need()
        if need is None:
            return '', '', []
        if need['ask']:
            return '', 'Say what the changed words mean, then click New rev.', need['ask']
        if need['letter'] != self._newest_letter():
            return need['letter'], '', []
        if need['needed']:
            return '', '', []
        # One line of the status bar: a longer one is cut off there.
        return '', 'No new rev: the model is the same as Rev %s. Click Save to vault; layout and spelling release as %s.' % (
            need['last'], need['decimal']), []

    def _client_now(self):
        """The vault to ask, or None: nothing waits for a sign-in."""
        from srdp_lifecycle import vault_client
        from .access import AccessError
        try:
            return self.access.vault_client() if self.access is not None else self.vault_client
        except (AccessError, vault_client.VaultError):
            return None

    def _ask_rev(self, client, was):
        """Compare with the drawing sparkCAD released last (ADR-319), then take sparkCAD's word on which rev this change is
        (ADR-318); both are kept for the Checks tab. sparkCAD may not be able to say. Raises VaultError when the released
        drawing cannot be read."""
        from sheet2d.bomlink import typed_beside, typed_mfr
        from srdp_lifecycle import flow
        self.released = self.rev_said = None
        then = flow.released_drawing(self.work, client)
        if was or then:
            self.released = {'number': flow.item_number(self.work), 'rev': (was or {}).get('rev') or '',
                             'same': bool(was and (was['same'] or was.get('renamed'))), 'drawing': then}
        doc = DrawingDocument.from_dict(self.doc)
        self.rev_said = flow.next_rev(self.work, client, was, typed_mfr(doc), typed_beside(doc))
        return self.rev_said

    def _changed(self):
        """drawingdiff.compare of this drawing with the released one, or None when there is nothing to compare with."""
        from sheet2d.drawingdiff import compare
        there = self.released
        if not there or there['drawing'] is None:
            return None
        return compare(there['drawing'], DrawingDocument.from_dict(self.doc), there['same'])

    def _letter_says(self, change=None):
        """The words of the save record about the drawing itself: why it takes a full letter, or that it does not."""
        from sheet2d.drawingdiff import CLERICAL, reason_text
        change = change or self._changed()
        out = {'letter_reason': reason_text(change, self.doc.get('properties'))}
        if out['letter_reason'] == CLERICAL and change['words']:
            out['letter_words'] = change['words']
        return out

    def _rev_need(self):
        """Which rev this change is, by sparkCAD's last answer (the model and the BOM) and by the drawing as it stands now: {'letter', 'needed', 'what':
        what changed, 'ask': changed words nobody explained yet and nothing else takes a letter, 'last': the released rev,
        'decimal'}. None when neither says, or for an item never released."""
        from sheet2d.drawingdiff import SAID, UNKNOWN, meaning, reasons, sentence
        from sheet2d.revs import base_letter, next_letter
        from srdp_lifecycle import flow
        if not self.work:
            return None
        rev, there, number = self.rev_said, self.released, flow.item_number(self.work)
        rev = rev if rev and rev.get('partNumber') in (None, number) else None
        there = there if there and there['number'] == number else None
        last = (rev or {}).get('releasedRev') or (there or {}).get('rev') or ''
        if rev and rev.get('status') == 'new' or not last:
            return None
        change, props = self._changed() if there else None, self.doc.get('properties')
        theirs = bool(rev and rev.get('needsLetter'))
        ours = reasons(change, props) if change else [UNKNOWN] if there else []
        model = rev is None and not there['same']
        ask = change['words'] if change and not (theirs or ours or model) and not meaning(props, change['words']) else []
        needed = bool(theirs or ours or model or ask)
        _letter, _dot, tens = last.partition('.')
        said = (rev or {}).get('changes') or '' if theirs else ''
        # sparkCAD can name one of the drawing's own words only, such as a thread, or nothing, when the shape changed with it.
        reshaped = bool(theirs and there and there['rev'] and not there['same'])
        what = ['the model'] if model or reshaped and (not said or said in SAID.values()) else []
        what += ([said] if said else []) + [SAID[r] for r in ours if r in SAID and SAID[r] != said]
        return {'needed': needed, 'ask': ask, 'last': last, 'what': sentence(what),
                'unknown': UNKNOWN in ours and not theirs and not model,
                'decimal': (rev or {}).get('nextDecimal') or '%s.%02d' % (base_letter(last), int(tens or 0) + 1),
                'letter': rev['drawingLetter'] if theirs else
                ((rev or {}).get('nextLetter') or next_letter(base_letter(last))) if needed else base_letter(last)}

    def _look_at_rev(self):
        """Ask sparkCAD after a Rebuild, so Checks says at once that the change needs a new rev letter."""
        from srdp_lifecycle import flow, vault_client
        self.take_approvals()
        client = self._client_now()
        if self.work and client is not None:
            try:
                self._ask_rev(client, flow.released_model(self.work, client))
            except vault_client.VaultError:
                pass            # New rev and Save to vault ask again, and say so

    def _newest_letter(self):
        from sheet2d.revmarks import logged_letters
        return (logged_letters(DrawingDocument.from_dict(self.doc)) or [''])[-1]

    def rev_problem(self):
        """One line when the revision table does not end with the letter this change is, or '' (ADR-318, ADR-319)."""
        from sheet2d.revmarks import open_letter
        need, newest = self._rev_need(), self._newest_letter()
        if need is None or newest in ('', need['letter']):
            return ''
        wanted, last = need['letter'], need['last']
        started = open_letter(DrawingDocument.from_dict(self.doc))
        away = 'click Remove beside Rev %s on the Sheet tab' % started if started and started != 'A' else ''
        if not need['needed']:
            return 'Rev %s is not needed. Nothing that takes a letter changed since Rev %s, so the drawing keeps that letter: %s' % (
                started, last, away) if away else ''
        then = '%sclick New rev' % (away + ', then ' if away else '')
        if need['ask']:
            return 'The words of a note changed since Rev %s: %s and say what they mean' % (last, then)
        if need['unknown']:
            return 'sparkCAD has no editable drawing of Rev %s to compare with, so this is Rev %s: %s' % (last, wanted, then)
        if not need['what']:
            return 'This change is Rev %s: %s' % (wanted, then)
        return '%s changed since Rev %s, so this is Rev %s: %s' % (need['what'][:1].upper() + need['what'][1:], last, wanted, then)

    # ---- balloons on parts (ADR-131, ADR-100) ----
    def _part_at(self, a):
        from sheet2d.model import item_of
        from sheet2d.partpick import part_at
        if self.step is None:
            raise ValueError('open the drawing with its model to put balloons on parts')
        sheet, el = links.find_view(self.doc, a['view'])
        doc = DrawingDocument.from_dict(self.doc)
        got = part_at(self.step, doc, el, float(a['x']), float(a['y']))
        got['item'] = item_of(doc, got['bom_key']) if got['bom_key'] else None
        got['sheet'] = sheet.get('id')
        return got

    def _balloon_part(self, a):
        """A balloon on the part under (x, y) on a view: its leader tip there, its number the part's BOM item,
        its bubble at (bx, by) (default up and to the right). The balloon stays linked to the part."""
        from sheet2d.partpick import link_for
        from sheet2d.viewsheet import view_geometry
        got = self._part_at(a)
        if got['solid'] is None:
            raise ValueError('no part there: click on a part of the view')
        if not got['bom_key']:
            raise ValueError('%s has no BOM row, so a balloon on it would have no item number'
                             % (got['name'] or 'this part'))
        _s, el = links.find_view(self.doc, a['view'])
        link = link_for(DrawingDocument.from_dict(self.doc), el, view_geometry(el.get('geom')), got['solid'], got['u'], got['v'])
        x, y = float(a['x']), float(a['y'])
        if a.get('bx') is not None and a.get('by') is not None:
            bx, by = float(a['bx']), float(a['by'])
        else:
            from sheet2d.canvas import balloon_radius
            bx, by = self._bubble_spot(self.doc, got['sheet'], el, x, y, balloon_radius(got['item'] or ''))
        args = {'sheet': got['sheet'], 'bom_key': got['bom_key'], 'view': a['view'],
                'x': bx, 'y': by, 'ax': x, 'ay': y, 'link': link}
        if a.get('id'):             # its leader was put on another part: the number follows, as in SOLIDWORKS
            args['id'] = a['id']
        made = self._engine('place_balloon', args)
        return dict(made, name=got['name'])

    def _bubble_spot(self, doc, sheet_id, el, x, y, radius, skip=None):
        """Where a bubble goes for a leader tip at (x, y) on view `el`: out past the drawing, clear of the parts and the
        other balloons. skip: the balloon being moved, which is not in its own way."""
        from sheet2d.canvas import balloon_radius
        from sheet2d.commands import _balloon_blockers
        from sheet2d.model import item_of, size_of
        from sheet2d.partpick import bubble_spot
        d = DrawingDocument.from_dict(doc)
        sheet = next(s for s in d.sheets if s.get('id') == sheet_id)
        sheet['elements'] = [e for e in sheet.get('elements') or [] if skip is None or e.get('id') != skip]
        taken = [(float(e['x']), float(e['y']), balloon_radius(item_of(d, e.get('bom_key')) or ''))
                 for e in sheet['elements'] if e.get('type') == 'balloon']
        frames = [(float(e['x']), float(e['y']), float(e['x']) + float(e['w']), float(e['y']) + float(e['h']))
                  for e in sheet['elements'] if e.get('type') == 'view']
        blocked = [r for r in _balloon_blockers(d, sheet, None) if r not in frames]   # views are not blockers
        spec = size_of(d, sheet.get('size') or 'B')
        bounds = (10.0, 10.0, float(spec['width']) - 10.0, float(spec['height']) - 10.0)
        return bubble_spot(self.step, d, el, x, y, radius=radius, taken=taken, blocked=blocked, bounds=bounds)

    # ---- commands ----
    def command(self, name, args=None):
        """Run one command; returns its result. Raises ValueError for a bad command or bad arguments."""
        args = dict(args or {})
        if self.access is not None:
            self.access.check(name)      # ADR-128: only sparkCAD Engineers change anything
            if name == 'sign_in':
                return self._sign_in(args)
            if name == 'sign_out':          # on this PC, for Fusion and every editor window (ADR-212)
                self.vault_client = None
                return {'signed_out': self.access.sign_out()}
        if self.views.updating and name not in LOOKS + AGENT_READS:
            raise ValueError('The views are being drawn again from the model. Try again when they are done.')
        drawing = self.views.busy() if name in ('save_to_vault', 'export_pdf') else []
        if drawing:
            raise ValueError('Still drawing %s. Try again when it is done.' % ', '.join(drawing))
        try:
            out = self._command(name, args)
            if self.undo_stack:
                self._draft_again()
            return out
        except (KeyError, TypeError) as exc:
            raise ValueError('%s: %s' % (type(exc).__name__, exc))
        finally:
            self.views.kick()

    def _owner(self):
        """The title block's top row for the page: {'name', 'picture': its name or '', 'spark'}."""
        from sheet2d.formats import owner_of
        owner = owner_of(self.doc)
        return {'name': owner['name'], 'picture': (owner['logo'] or {}).get('name') or '', 'spark': owner['spark']}

    @staticmethod
    def _set_customer(doc, a):
        """set_customer: `name` marks the drawing as a customer's design ('' makes it Spark's again, with the locked Spark
        logo); `data` (PNG or SVG data URI) and `picture` its name set their logo; `clear` drops it (ADR-204)."""
        from sheet2d.formats import picture_kind
        now = dict(doc['properties'].get('customer') or {})
        if 'name' in a:
            now['name'] = str(a['name'] or '').strip()[:60]
        if not now.get('name'):
            if a.get('data'):
                raise ValueError('A Spark design keeps the Spark logo. Type the customer first')
            doc['properties'].pop('customer', None)
            return doc, {}
        if a.get('data'):
            picture_kind(a['data'])
            now['logo'] = {'name': a.get('picture') or 'logo', 'data': a['data']}
        elif a.get('clear'):
            now['logo'] = None
        doc['properties']['customer'] = now
        return doc, {}

    def _command(self, name, a):
        if name in agent.AGENT_COMMANDS:
            # The agent helpers (ADR-144): a batch of these same commands, and read-only questions about the sheet.
            return agent.run(self, name, a)
        if name == 'drag_view':
            result = self._edit(lambda d: self._by_hand(*links.drag_view(d, a['id'], a['dx'], a['dy']), ids=[a['id']]))
            self.selected_view = a['id']
            return result
        if name == 'move_items':
            return self._edit(lambda d: self._by_hand(*arrange.move_items(d, a['ids'], a['dx'], a['dy']), ids=a['ids']))
        if name == 'delete_items':
            result = self._edit(lambda d: arrange.delete_items(d, a['ids']))
            if self.selected_view in result['removed']:
                self.selected_view = None
            return result
        if name == 'line_up':
            return self._edit(lambda d: self._by_hand(*arrange.line_up(d, a['ids'], a['how']), ids=a['ids']))
        if name == 'views_to_sheet':
            to = a['sheet']
            result = self._edit(lambda d: arrange.views_to_sheet(d, a['ids'], to, lambda now: (
                agent._sheet_frame(self, to)[1], [b[:4] for b in agent._boxes(self, now, to)])))
            self.sheet_id = to
            self.selected_view = result['ids'][0] if len(result['ids']) == 1 else None
            return result
        if name == 'break_link':
            return self._edit(lambda d: links.break_link(d, a['id']))
        if name == 'delete_view':
            result = self._edit(lambda d: links.delete_view(d, a['id']))
            if self.selected_view == a['id']:
                self.selected_view = None
            return result
        if name == 'place_model_view':
            made = self._edit(lambda d: self.panel.place(d, a))
            self.selected_view = made['id']
            return made
        if name == 'explode_plan':
            # The explode planner's answer from the page (ADR-123): kept for the panel, not a drawing edit.
            if a.get('error'):
                failed = self.explode.plan_failed(a['error'])
                if not self.views.updating:             # what waited for the exploded view goes on another one
                    self.doc = grown.new_balloons(self, copy.deepcopy(self.doc))
                return failed
            got = self.explode.set_plan(a.get('plan'))
            added = first_explode.add(self) if self.explode.planned() else None
            if not (self.views.updating or self.model_changed() or self.view_only()) and any(row.get(grown.NEW) for row in self.doc['bom']):
                self.doc, self.dirty = grown.new_balloons(self, copy.deepcopy(self.doc)), True      # only names changed: no view is drawn again
            return dict(got, added=added) if added else got
        if name == 'place_exploded_view':
            made = self._edit(lambda d: self.explode.place(d, a))
            self.selected_view = made['id']
            return made
        if name == 'replan_exploded':
            return self._replan_exploded()
        if name == 'explode_editor_data':
            # The 3D explode window (ADR-129) opens on one exploded view or a saved explode state: read-only.
            return self.explode.editor_data(self.doc, a.get('id'), a.get('state'))
        if name == 'rename_explode_state':
            return self._edit(lambda d: self.explode.rename_state(d, a))
        if name == 'delete_explode_state':
            return self._edit(lambda d: self.explode.delete_state(d, a))
        if name == 'set_explode_steps':
            return self._edit(lambda d: self._explode_done(d, a))
        if name == 'part_at':
            # Which part, and which BOM item, is under a point on a view (ADR-131): read-only.
            return self._part_at(a)
        if name == 'balloon_part':
            return self._balloon_part(a)
        if name == 'set_explode_lines':
            _s, el = links.find_view(self.doc, a['id'])
            if el.get('kind') != 'exploded':
                raise ValueError('explode lines are for exploded views')
            return self._engine('place_view', {'id': a['id'], 'explode_lines': a.get('lines')})
        if name == 'set_explode_direction':
            _s, el = links.find_view(self.doc, a['id'])
            if el.get('kind') != 'exploded':
                raise ValueError('the direction is set here for exploded views only')
            if el.get('sketch'):
                raise ValueError('this view has hand-drawn explode lines; delete them before turning the view')
            return self._edit(lambda d: self._turn_exploded(d, a['id'], a.get('view')))
        if name == 'add_section_view':
            made = self._edit(lambda d: self._add_section(d, a))
            self.selected_view = made['id']
            return made
        if name == 'add_detail_view':
            made = self._edit(lambda d: self._add_detail(d, a))
            self.selected_view = made['id']
            return made
        if name == 'add_step_detail':
            made = self._edit(lambda d: self._detail_of_step(d, a.get('id')))
            self.selected_view = made['id']
            return made
        if name == 'set_detail':
            return self._edit(lambda d: self._set_detail(d, a))
        if name == 'set_section':
            return self._edit(lambda d: self._set_section(d, a))
        if name == 'project_view':
            made = self._edit(lambda d: self._project(d, a['id'], a['side']))
            self.selected_view = made
            return {'id': made}
        if name == 'set_sheet_scale':
            sheet = a.get('sheet') or self.sheet_id
            return self._edit(lambda d: self._scaled(*links.set_sheet_scale(d, sheet, a['scale']), a['scale'], sheet_id=sheet))
        if name == 'set_view_scale':
            return self._edit(lambda d: self._scaled(*links.set_view_scale(d, a['id'], a['scale']), a['scale'], vid=a['id']))
        if name == 'add_sheet':
            made = self._edit(links.add_sheet)
            self.sheet_id = made
            return {'id': made}
        if name == 'remove_sheet':
            sid = a.get('sheet') or self.sheet_id
            result = self._edit(lambda d: links.remove_sheet(d, sid))
            if self.sheet_id == sid:
                self.sheet_id = self.doc['sheets'][0]['id']
            return result
        if name == 'set_real_threads':
            # "Show real threads" on a detail or section view (ADR-114). A detail draws them over its own lines
            # (ADR-165); a section is cut again from the model (ADR-117).
            _s, el = links.find_view(self.doc, a['id'])
            if el.get('kind') not in ('detail', 'section'):
                raise ValueError('Show real threads is for detail and section views')
            return self._edit(lambda d: self._real_threads(d, a['id'], bool(a.get('on'))))
        if name == 'set_view_options' and 'small_part_pct' in a:
            return self._set_view_options(a)
        if name == 'new_rev_info':
            # New Rev's dialog (ADR-098, ADR-148): the next letter, and the engineer's initials to start the BY box with.
            note = self.take_approvals()
            info = execute(copy.deepcopy(self.doc), name, a)['result']
            wanted, keeps, ask = ('', '', []) if info.get('blocked') else self._next_letter()
            if keeps:
                info.update(blocked=True, reason=keeps, ask_words=ask)
            elif wanted:
                info['next'] = wanted
            elif info.get('blocked'):
                info['reason'] = note or ('%s. Approve it in sparkCAD, then click New rev again.' % info['reason'])
            info['by'] = self.initials()
            return info
        if name == 'new_rev':
            self.take_approvals()
            wanted, keeps, _ask = self._next_letter()
            if keeps:
                raise ValueError(keeps)
            a = dict({k: v for k, v in a.items() if k != 'rev'}, **({'rev': wanted} if wanted else {}))
        if name == 'words_mean':        # the engineer explains the words of a note that changed since the release (ADR-319)
            from sheet2d.drawingdiff import answer
            if self.released is None:
                self._look_at_rev()
            change = self._changed()
            if not change or not change['words']:
                raise ValueError('no words changed since the released drawing')

            def said(doc):
                answer(doc.setdefault('properties', {}), change['words'], a.get('meaning'))
                return doc, {}
            return self._edit(said, drawn=False)
        if name == 'set_view_preset':
            was = self.panel.wanted_display()
            result = self._engine(name, a)
            if self.panel.wanted_display() != was and self.views.on():
                self.panel.start()          # the pictures show what a dragged view will look like
            return result
        if name == 'set_sheet_size':            # an exploded view too large for the new sheet steps down (ADR-231)
            def change(doc):
                out = execute(doc, name, a)
                fitted, _ids = links.fit_lone_views(out['document'])
                self._sync_sections(fitted)
                return self._rescaled(fitted, out['result'])
            return self._edit(change)
        if name in ENGINE_EDITS:
            return self._engine(name, self._engine_args(name, a))
        if name in READ_ONLY:
            return execute(copy.deepcopy(self.doc), name, self._engine_args(name, a))['result']
        if name == 'rebuild':
            if self.view_only():
                raise ValueError(self._look_only())
            return self.rebuild.start()
        if name in ('bom_offer', 'take_bom'):
            if not self._list_waits():
                raise ValueError('the parts list goes by files already')
            if name == 'bom_offer':
                return bom_change.offer(self.doc, self.new_list)
            def swap(doc):
                doc, said = bom_change.take(doc, self.new_list, self.step, self._bubble_spot)
                return self.explode.by_list(doc), said
            got = self._edit(swap)
            if not self.explode.planned():
                self.rebuild_from = self.undo_stack[-1]     # the exploded view follows in a moment, in this same step
            if self.sheet_id not in [s['id'] for s in self.doc['sheets']]:
                self.sheet_id = self.doc['sheets'][0]['id']     # a BOM sheet left empty is gone
            return got
        if name == 'update_views':
            return self._update_views()
        if name == 'set_customer':
            return self._edit(lambda d: self._set_customer(d, a))
        if name == 'set_sheet':
            if a.get('sheet') not in [s['id'] for s in self.doc['sheets']]:
                raise ValueError('no sheet %r' % a.get('sheet'))
            self.sheet_id = a['sheet']
            self.selected_view = None
            return {'sheet': self.sheet_id}
        if name == 'select_view':
            if a.get('id') is not None:
                links.find_view(self.doc, a['id'])
            self.selected_view = a.get('id')
            return {'id': self.selected_view}
        if name == 'select_bom_row':
            key = a.get('key')
            if key and key not in [r.get('key') for r in self.doc.get('bom') or []]:
                raise ValueError('no BOM row %r' % key)
            self.selected_row = key
            return {'key': key}
        if name == 'edit_bom_mfr':
            # The one typed BOM cell (ADR-134): engineers only, one undo step.
            return self._engine('edit_bom_row', {'key': a.get('key') or self.selected_row, 'mfr': a.get('mfr')})
        if name == 'set_view_display':
            return self._set_view_display(a)
        if name == 'undo':
            if not self.undo_stack:
                return {'undone': False}
            lines = self.geom_undo.pop() or {}
            self.redo_stack.append((self.doc, {k: view_geometry(k) for k in lines} or None, self._made_from()))
            self._go_to(self.undo_stack.pop(), lines, self.from_undo.pop())
            return {'undone': True}
        if name == 'redo':
            if not self.redo_stack:
                return {'redone': False}
            doc, lines, made_from = self.redo_stack.pop()
            self.undo_stack.append(self.doc)
            self.geom_undo.append({k: view_geometry(k) for k in lines or {}} or None)
            self.from_undo.append(self._made_from())
            self._go_to(doc, lines, made_from)
            return {'redone': True}
        if name == 'save':
            return self._save(a.get('path') or self.path)
        if name == 'open':
            path = a.get('path')
            if not path or not os.path.isfile(path):
                raise ValueError('no drawing file at %r' % (path,))
            opened = docio.open_file(path)
            owner = self._in_place_of(path, opened['document'])
            if owner:
                raise ValueError(OTHER_PART % (os.path.basename(path), (opened['document'].get('properties') or {}).get('pn') or
                                               'another part', owner))
            self.path = path
            self.source = opened['source']
            self.doc = opened['document']
            self._take_context()
            self._open_doc(opened['document'])
            self._follow_model()
            self.take_approvals()
            self._start_model()
            return {'path': path}
        if name == 'export_pdf':
            # A check print from the editor always says DRAFT (Dan Z1b, ADR-139); only the vault copy is clean.
            # A released rev opened to look at and not changed is no draft (ADR-319).
            check_doc = self.doc if self._shows_released() else dict(self.doc, draft=self.doc.get('draft') or 1)
            out = exports.export_pdf(check_doc, a.get('path') or self._beside('.pdf'))
            self.exports['pdf'] = out['path']
            return out
        if name == 'save_to_vault':
            return self._save_to_vault(a)
        if name == 'open_from_vault':
            return self._open_from_vault(a)
        if name == 'model_opening':
            return self._model_opening(a)
        if name == 'vault_items':
            return self._vault_items(a)
        if name == 'open_vault_window':
            return self._open_vault_window()
        if name == 'set_part_type':
            return self._set_part_type(a)
        raise ValueError('unknown command %r' % (name,))

    # ---- sign-in (ADR-128) ----
    def _sign_in(self, a):
        from srdp_lifecycle import vault_client
        state = self.access.sign_in(a.get('email') or '', a.get('password') or '')
        self.vault_client = None
        if self.access.can_edit():
            self.version_note = vault_client.engine_check(self.access.client)['message']   # ADR-115: at sign-in
            vault_client.keep_logo(self.access.client)
            self.vault_client = self.access.client
            self._refresh_part_types()
            self.take_approvals()
        return {'signed_in': state}

    def can_view(self):
        return self.access is None or self.access.can_view()

    # ---- Save to vault: the engineer presses it when the drawing is ready ----
    def _vault(self, a):
        from sr_fusion_common import settings
        from srdp_lifecycle import vault_client
        if self.access is not None:
            # ADR-128: the editor's own sign-in is the one login; the server decides it is an Engineer.
            client = self.access.vault_client()
            if client is not self.vault_client:
                self.vault_client = client
                self.version_note = vault_client.engine_check(client)['message']   # ADR-115: at sign-in
                vault_client.keep_logo(client)
                self._refresh_part_types()
            return client
        if self.vault_client is not None:
            return self.vault_client
        cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
        client = vault_client.from_settings(cfg, settings.settings_dir())
        if isinstance(client, vault_client.HttpVault):
            if not a.get('password'):
                raise ValueError('log in to the vault first (sparkCAD email and password)')
            client.login(a.get('user') or '', a['password'])
            self.version_note = vault_client.engine_check(client)['message']   # ADR-115: at sign-in
            vault_client.keep_logo(client)
        self.vault_client = client
        self._refresh_part_types()
        return client

    def _session_gone(self, error):
        """The vault asked for a new sign-in: the gate signs out, so the page asks for the password again."""
        from .access import AccessError
        if self.access is not None and 'log in first' in str(error):
            self.access.lost_session()
            raise AccessError(self.access.state()['message'])

    def _refresh_part_types(self, client=None):
        """Read sparkCAD's Part type list once signed in and keep it for offline use (ADR-109). A failure keeps the
        list already shown."""
        from sr_fusion_common import settings
        from srdp_lifecycle import vault_client
        client = client or self.vault_client
        if client is None or not hasattr(client, 'part_types'):
            return
        try:
            types = client.part_types()
        except vault_client.VaultError:
            return
        if types:
            self._types = types
            vault_client.save_part_types_cache(settings.settings_dir(), types, getattr(client, 'base_url', ''))

    def _vault_items(self, a):
        """The items Open from vault can pick from (ADR-185). Nothing is checked out until one is opened."""
        from srdp_lifecycle import vault_client
        try:
            client = self._vault(a)
            return {'items': client.items() if hasattr(client, 'items') else []}
        except vault_client.VaultUnavailable as e:
            self._session_gone(e)
            raise ValueError(str(e))
        except vault_client.VaultError as e:
            raise ValueError(str(e))

    def _open_vault_window(self):
        """The Save to vault window is about to open: read sparkCAD's list now (ADR-162). A sign-in handed over by
        Fusion had not read it before, so the window showed whatever this PC had kept."""
        client = self.access.client if self.access is not None else self.vault_client
        if client is not None and getattr(client, 'live', lambda: True)():
            self._refresh_part_types(client)
            self._vault_note = self._newer_in_vault(client)
            self._checkout = self._checkout_note(client)
            self._look_at_rev()
            self._confirm = vaultwindow.to_confirm(self, client)
            self._twin = vaultwindow.twin(self, client)
        return {}

    def _checkout_note(self, client):
        """For the Save to vault window: {'text', 'url'} when the item must be checked out in sparkCAD first (ADR-202)."""
        from srdp_lifecycle import flow, vault_client
        number = flow.item_number(self.work) if self.work else ''
        try:
            text = flow.checkout_problem(client, number)
        except vault_client.VaultError:
            text = ''                       # Save to vault asks again and says what is wrong
        return {'text': text, 'url': client.item_url(number) if text and hasattr(client, 'item_url') else ''}

    def _newer_in_vault(self, client):
        """The line for the Save to vault window when sparkCAD's drawing is not the one this drawing came from."""
        from srdp_lifecycle import existing, vault_client
        pn = (self.doc.get('properties') or {}).get('pn') or ''
        if not pn or not hasattr(client, 'find_drawing'):
            return ''
        try:
            vault = client.find_drawing(pn)
        except vault_client.VaultError:
            return ''
        link, _gone = existing.local(pn, '')
        mine = vault_client.sha256_file(self.path) if self.path and os.path.isfile(self.path) else None
        return existing.newer(link, vault, mine)

    def _part_types(self):
        """sparkCAD's Part type list: read this session, else the cache from the last sign-in, else the seed copy."""
        if getattr(self, '_types', None) is None:
            from sr_fusion_common import settings
            from srdp_lifecycle import vault_client
            url = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS).get('url') or ''
            self._types = vault_client.load_part_types_cache(settings.settings_dir(), url.strip().rstrip('/')) or []
        return self._types

    def _kind(self):
        """The item's kind (PRT, ASY, ...) from the hand-over record, or None."""
        if getattr(self, '_item_kind', None) is None:
            from srdp_lifecycle import flow
            kind = ''
            try:
                kind = flow.handover_record(self.work).get('kind') or ''
            except Exception:  # noqa: BLE001 - shown as a flag instead
                records = (self.work or {}).get('records') or []     # a bad file name still has a known kind
                if records:
                    from srdp_lifecycle.part_numbers import classify
                    kind = classify(records[0]).get('kind') or ''
            self._item_kind = kind
        return self._item_kind or None

    def initials(self):
        """The engineer's initials: from who is signed in to sparkCAD, else this PC's own setting; '' when unknown."""
        from sheet2d.settings import bad_initials, initials_from, read_initials
        if self.access is not None and self.access.email:
            got = initials_from(self.access.name, self.access.email)
            if got:
                return got
        mine = read_initials()
        return '' if bad_initials(mine) else mine.upper()

    def _first_rev(self):
        """A drawing's first save to the vault starts its rev log by itself: rev A, "Initial", signed by the engineer. A
        drawing released with an empty rev log says nothing about who drew it or when, and has no row for the approval date
        (ADR-306)."""
        from sheet2d.revmarks import logged_letters
        d = DrawingDocument.from_dict(self.doc)
        if logged_letters(d):
            return
        by = self.initials() or (d.properties.get('drawn') or '')
        if not by and self.access is None:
            return              # used as a library: nobody is signed in and nobody can be asked
        if not by:
            raise ValueError('Not saved to the vault: the drawing needs your initials. Click New rev and type them in By.')
        a, need = {'by': by}, self._rev_need()
        if need:
            a['rev'] = need['letter']                         # a new drawing of an item sparkCAD released before
        self._engine('new_rev', a, drawn=False)               # a save never moves a callout unseen

    def _drawn_by(self):
        """DRAWN BY is never blank on what goes to the vault (Daniel 2026-12-24, ADR-306): who saves it signs it."""
        d = DrawingDocument.from_dict(self.doc)
        if resolved_title(d, d.sheets[0], 1, len(d.sheets)).get('drawn'):
            return
        by = self.initials()
        if by:
            self._engine('set_title', {'field': 'drawn', 'value': by}, drawn=False)
        elif self.access is not None:
            raise ValueError('Not saved to the vault: DRAWN BY is blank. Put your first and last name in your sparkCAD account, then save again.')

    def _save_to_vault(self, a):
        from srdp_lifecycle import flow, package, shopfiles, vault_client
        if self.view_only():        # Daniel 2026-12-24: checked out first, then opened from the vault (ADR-303)
            return {'vault': self._refused_item(self._save_client(a), self.view_only()['number'], self._look_only())}
        if not self.work:
            raise ValueError('this drawing was not made by SR Drawing from a Fusion design, so it has no model '
                             'to send to the vault; open the design in Fusion, then click Rebuild')
        from .sheetchecks import blank_views, on_blocks, overlap_stops, vault_stops
        stops = vault_stops(DrawingDocument.from_dict(self.doc))
        if stops:       # Daniel 2026-12-23: no part goes to the vault without a number (ADR-227)
            raise ValueError('Not saved to the vault: %s.' % '; '.join(stops))
        client = self._save_client(a)
        refused = self._not_checked_out(client, flow.item_number(self.work))
        if refused:
            return {'vault': refused}
        from sheet2d.annotate import tol_units_mismatch
        from sheet2d.model import tol_mismatch_text
        d = DrawingDocument.from_dict(self.doc)
        if tol_units_mismatch(d.properties):
            # ADR-150 (from handbuilt-cad 2026-12-16): a tolerance note in other units than the sheet never ships.
            raise ValueError('Not saved to the vault: %s.' % tol_mismatch_text(d.properties))
        from sheet2d.sheetmetal import release_problems
        metal = release_problems(d.properties)
        if metal:
            # ADR-158 (rule 99): a sheet metal draft or as-modeled drawing is not a release drawing.
            raise ValueError('Not saved to the vault: %s.' % '; '.join(metal))
        if self.model_unknown():
            raise ValueError('Not saved to the vault: this drawing does not say which model its views were drawn from. Click '
                             'Rebuild, look the drawing over, then save again.')
        if self.outside():
            raise ValueError('Not saved to the vault: %s. Look the drawing over, then save again.' % OUTSIDE % self._how())
        changed = self.rebuild.changed_since()
        if changed:
            raise ValueError('Not saved to the vault: %s in Fusion changed since this drawing read it. Click Rebuild, look the drawing over, '
                             'then save again.' % ('a part number or a description' if changed == 'words' else 'the model'))
        said, item = str(d.properties.get('pn') or '').strip(), flow.item_number(self.work)
        if item and said != item:        # sparkCAD never gets a drawing with another number on it (ADR-319)
            raise ValueError('Not saved to the vault: the title block says %s, but this is %s. Click Rebuild, look the drawing over, then '
                             'save again.' % (said or 'no part number', item))
        for field, value in self._model_says().items():     # and none that says something else than the data card (ADR-319)
            shown = d.properties.get(field) or ''
            if field in TITLE_WORDS and shown != value and (value or field == 'material'):
                raise ValueError('Not saved to the vault: the title block says the %s is %s, but the model says %s. Click Rebuild, look the '
                                 'drawing over, then save again.' % (TITLE_WORDS[field], shown or 'blank', value or 'nothing'))
        lost = self.model_checks()
        if lost:
            # ADR-135: a dimension whose model edge is gone would print a wrong size; fix it before the vault.
            raise ValueError('Not saved to the vault: %s' % '; '.join(lost))
        blank = [line for _sheet, _el, line in blank_views(d)]
        if blank:
            raise ValueError('Not saved to the vault: %s. Wait until it is drawn again. If it stays, click Rebuild, or delete the view.'
                             % '; '.join(blank))
        over = overlap_stops(on_blocks(d))      # rev A fills the rev table's empty row, so the table stays as tall
        if over:
            raise ValueError('Not saved to the vault: %s.' % over[0])    # handbuilt-cad DRAWING-RULES 13a (ADR-289)
        writing = vaultwindow.confirmed(self, client, a)
        if writing:
            return {'vault': writing}
        self.take_approvals()      # an approved rev's row goes with its own date, never the next approval's (ADR-306)
        was = flow.released_model(self.work, client) if client is not None else None
        if client is not None:
            try:
                self._ask_rev(client, was)
            except vault_client.VaultError as e:
                raise ValueError('Not saved to the vault: %s. Save again.' % e)
            need = self._rev_need()
            if need and need['ask'] and self._newest_letter() == need['last'].partition('.')[0]:
                return {'vault': {'uploaded': False, 'ask_words': need['ask'],
                                  'message': 'Not saved to the vault: %s.' % self.rev_problem()}}
        self._first_rev()
        self._drawn_by()
        from sheet2d.revmarks import missing
        gaps = missing(DrawingDocument.from_dict(self.doc))
        if gaps:
            # ADR-148 (Daniel 2026-12-15): a drawing never goes to the vault with a rev that has no rev marker.
            raise ValueError('Not saved to the vault: no rev marker for rev %s. Click Rev marker and put one '
                             'beside each thing that changed.' % ', '.join(gaps))
        d = DrawingDocument.from_dict(self.doc)
        shop = self._shop(prove=True)            # before anything is written, and before the released STEP takes this one's place
        for line in shopfiles.blockers(shop):
            raise ValueError('Not saved to the vault: %s.' % line)
        work, wrong, letter = self.work, self.rev_problem(), self._letter_says()
        if wrong:
            raise ValueError('Not saved to the vault: %s, then save again.' % wrong)
        if was and was['same'] and was['step'] != work['step']:
            from sheet2d.drawingfile import model_fingerprint
            work = dict(work, step=was['step'])
            self.source = {'step_name': os.path.basename(was['step']), 'step_sha256': was['sha256'],
                           'model_sha256': model_fingerprint(was['step'])}
        wanted = ['drawing_pdf', 'drawing_source']      # always both (ADR-112, ADR-339): no item goes without its drawing
        if self._kind() in ('ASY', 'SUB'):
            wanted.append('parts_list')          # an assembly never goes without its parts list (ADR-202)
        attachments = {'dxf': shop['path']} if shop and shop['path'] else {}
        wanted += attachments
        files = {}
        # First, so a numbered draft is renamed before the PDF is named beside it.
        if self.path and docio.is_srdrawing(self.path):
            files['drawing_source'] = self._save(self.path)['path']
        else:
            files['drawing_source'] = numbered_path(self._beside('.srdrawing'), self.doc)
            docio.save(self.doc, files['drawing_source'], source=self.source)
        # ADR-139 (Daniel 2026-12-14, W7a): the vault's PDF carries no "DRAFT n, NOT RELEASED" band or watermark.
        # sparkCAD shows Draft or Approved and the release stamp fills REV and APPROVED BY, so a released PDF must
        # not say draft. The .srdrawing keeps its draft number; the PDF and its stamp map are made without it.
        # ADR-148: a rev-log date still New Rev's draft date prints blank; sparkCAD stamps the approval date there.
        from sheet2d.bomlink import typed_beside, typed_mfr
        from sheet2d.revmarks import vault_copy
        vault_doc = vault_copy(dict(self.doc, draft=None))
        # Every save has its own PDF, which says what it was made from: a change no view shows would give the same file for two
        # models, and sparkCAD refuses a PDF it has for another one (ADR-319).
        step = work.get('step')         # without one flow.save_to_vault says so and sends nothing
        files['drawing_pdf'] = exports.export_pdf(vault_doc, self._beside('.pdf'), {
            'Title': item, 'Subject': 'Made from STEP SHA-256 %s' % vault_client.sha256_file(step) if step else '',
            'Keywords': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')})['path']
        self.exports['pdf'] = files['drawing_pdf']
        if 'parts_list' in wanted:
            files['parts_list'] = exports.write_parts_list(vault_doc, self._beside('.parts-list.csv'))['path']
        note = self._explode_pair(files, was['sha256'] if was and was['same'] else None)
        out_root = os.path.join(self.work['folder'], 'packages')
        try:
            res = flow.save_to_vault(work, files, wanted, attachments, out_root, client,
                                     part_type=self._part_type(), shop_files=shop and shop['answer'], stamp_map=stampmap.stamp_map(
                                         DrawingDocument.from_dict(vault_doc)), typed_numbers=typed_mfr(d),
                                     typed_beside=typed_beside(d), letter=letter)
        except vault_client.VaultUnavailable as e:
            self._session_gone(e)
            raise ValueError('Not saved to the vault: %s' % e)
        except vault_client.NotCheckedOut as e:
            return {'vault': self._refused_item(client, flow.item_number(work), str(e))}
        except (package.PackageError, vault_client.VaultError) as e:
            raise ValueError('Not saved to the vault: %s' % e)
        out = {'folder': res['folder'], 'message': res['message'] + note, 'uploaded': res['upload'] is not None}
        if out['uploaded']:
            self._remember(vault_sha256=vault_client.sha256_file(files['drawing_source']))
            self._vault_note = ''
            out.update(self._open_in_sparkcad(client, (res.get('handover') or {}).get('part_number')))
        return {'vault': out}

    def _not_checked_out(self, client, number):
        """The answer when this item is not the engineer's to change (ADR-202), None when it is. Asked before anything is
        written: a refused save leaves the drawing as it was."""
        from srdp_lifecycle import flow, vault_client
        try:
            problem = flow.checkout_problem(client, number)
        except vault_client.VaultUnavailable as e:
            self._session_gone(e)
            raise ValueError('Not saved to the vault: %s' % e)
        except vault_client.VaultError as e:
            raise ValueError('Not saved to the vault: %s' % e)
        return self._refused_item(client, number, problem) if problem else None

    def _refused_item(self, client, number, problem):
        """sparkCAD wants the item checked out first (ADR-202): say so and open it there, where that is one press."""
        return dict({'message': problem, 'uploaded': False, 'opened': False}, **self._open_in_sparkcad(client, number))

    def _save_client(self, a):
        from srdp_lifecycle import vault_client
        try:
            return self._vault(a)
        except vault_client.VaultUnavailable as e:
            self._session_gone(e)
            raise ValueError('Not saved to the vault: %s' % e)
        except vault_client.VaultError as e:
            raise ValueError('Not saved to the vault: %s' % e)

    def _open_in_sparkcad(self, client, number):
        """ADR-170: after a save the work goes on in sparkCAD (check in, Submit), so its page opens on the item by
        itself; also when the item must be checked out first (ADR-202). Returns the address for the window's own button and whether a browser took it. The save is done
        either way, so a browser that does not open is never an error."""
        url = client.item_url(number) if hasattr(client, 'item_url') else ''
        if not url:
            return {}
        try:
            opened = bool(self.open_web and self.open_web(url))
        except Exception:  # noqa: BLE001 - the button in the window opens it
            opened = False
        return {'sparkcad_url': url, 'opened': opened}

    def _explode_pair(self, files, sent_sha=None):
        """ADR-136: the drawing's named explode states and the 3D copy they were made on go with Save to vault, so
        sparkCAD's viewer can play them. Adds them to `files`; returns a note for the message ('' when sent or when
        the drawing has no state)."""
        from drawing_editor import explode_export
        from drawing_editor.explode_panel import states_of
        if not states_of(self.doc):
            return ''
        panel = self.explode
        if panel.state == 'building':
            panel.wait()
        if not panel.copy or not panel.sha:
            return ' Explode states not sent to sparkCAD: the 3D copy of the model is not ready (%s).' % (
                panel.error or panel.state)
        from srdp_lifecycle import flow
        base = self.work and flow.item_number(self.work) or os.path.splitext(os.path.basename(files['drawing_pdf']))[0]
        pair = explode_export.write_pair(self.doc, panel.copy, panel.sha,
                                         os.path.join(os.path.dirname(files['drawing_pdf']), 'explode'), base, sent_sha)
        if not pair:
            return ' Explode states not sent to sparkCAD: none was made on this version of the model.'
        files.update(pair)
        return ''

    def _open_from_vault(self, a):
        """Open from vault (T4a, ADR-112). what: 'drawing' (its .srdrawing and STEP come down and open here), 'model' (Fusion
        opens the engineers' own file) or 'both'. An item that is not checked out to the engineer opens view only, at the
        version sparkCAD shows them (ADR-338)."""
        from sr_fusion_common import settings
        from srdp_lifecycle import flow, package, vault_client
        try:
            client = self._vault(a)
            what = a.get('what') or 'drawing'
            answer = flow.ask_vault(client, a.get('part_number'))
            if what == 'model':
                return {'vault': dict({'message': flow.model_wanted(answer)['view_only'], 'opened': False},
                                      **self._open_model(answer))}
            res = flow.open_from_vault(client, answer['number'], os.path.join(settings.settings_dir(), flow.OPEN_ROOT),
                                       answer=answer)
        except vault_client.VaultUnavailable as e:
            self._session_gone(e)
            raise ValueError('Not opened from the vault: %s' % e)
        except vault_client.NotCheckedOut as e:
            number = (a.get('part_number') or '').strip().upper()
            return {'vault': self._refused_item(client, number, 'Not opened from the vault: %s' % e)}
        except (package.PackageError, vault_client.VaultError) as e:
            raise ValueError('Not opened from the vault: %s' % e)
        opened = docio.open_file(res['drawing'])
        if res['view_only']:
            if (opened['document'].get('properties') or {}).get(flow.NOT_DRAWN):
                raise ValueError('Not opened from the vault: %s has no drawing yet. Open its Fusion model.' % answer['number'])
            self.looks.append(res['work'])
            opened['document']['properties'][flow.VIEW_ONLY] = res['view_only']       # before it is shown, and in the file
            opened['document'] = self._as_released(opened['document'], client)
            docio.save(opened['document'], res['drawing'], source=opened['source'])
        elif (opened['document'].get('properties') or {}).get(flow.NOT_DRAWN):
            # Saved from inside an assembly's file (ADR-184): this is its first drawing.
            from generate_sheet import build_drawing
            from sheet2d.drawingfile import write_drawing_file
            write_drawing_file(res['drawing'], build_drawing(res['work']), step_path=res['step'])
            res['message'] = res['message'].replace('Opened', 'Started the first drawing of', 1)
        opened = docio.open_file(res['drawing'])
        opened['source'].pop('outside', None)       # its bytes are the ones sparkCAD holds: what SR Drawing saved
        vault_work = flow.load_work(res['work'])
        if self._in_place_of(res['drawing'], opened['document']):
            raise ValueError('Not opened from the vault: the drawing sparkCAD holds for %s is the drawing of %s. Open the design of %s '
                             'in Fusion, click SR Drawing and save it to the vault.' % (
                                 flow.item_number(vault_work), opened['document']['properties'].get('pn'), flow.item_number(vault_work)))
        self.work = vault_work
        self.path = res['drawing']
        self.out_dir = res['work']
        self.source = opened['source']
        self.doc = opened['document']
        self._take_context()      # the design is open in Fusion: its model now, not the vault's older copy (ADR-173)
        self._open_doc(opened['document'])
        self._follow_model()
        self._remember(vault_sha256=vault_client.sha256_file(self.path))
        self._look_at_rev()
        self._start_model()
        message = res['message']
        if opened['source'].get('step_sha256') and \
                opened['source']['step_sha256'] != vault_work['handover'].get('step_sha256'):
            message += ' Note: this drawing file records another STEP than the one saved with it.'
        if getattr(self, 'version_note', ''):
            message += ' Note: %s' % self.version_note
        out = {'path': self.path, 'vault': {'message': message, 'opened': True}}
        if what == 'both':
            out['vault'].update(self._open_model(answer))
        return out

    def drop_looks(self):
        """The editor closes: what was only looked at leaves nothing on the PC (ADR-303). A copy saved with Save as is elsewhere."""
        from srdp_lifecycle import looks
        for folder in self.looks:
            looks.drop(folder)
        self.looks = []

    def _open_model(self, answer):
        """Have Fusion open the item's model (ADR-303, SRDrawing/vault_open.py): {'model': the id to ask how it goes with}, or
        {'model_problem'}. Never waits for the model to be there."""
        import secrets
        from srdp_lifecycle import flow, vault_client
        try:
            wanted = flow.model_wanted(answer)
            this = secrets.token_hex(8)
            got = fusion_link.ask('open_model', dict(wanted, id=this))
        except vault_client.VaultError as e:
            return {'model_problem': str(e)}
        except fusion_link.Closed:
            return {'model_problem': 'The model was not opened: Fusion is not open, or SR Tools is not running in it. Start '
                                     'Fusion, then open it from the vault again'}
        except fusion_link.Held:            # a box in Fusion holds it up; the request is there and runs once that is answered
            return {'model': this}
        if got.get('started'):
            return {'model': this}
        return {'model_problem': got.get('problem') or
                'The model was not opened: Fusion is busy or shows a window. Finish it there, then open it from the vault again'}

    @staticmethod
    def _model_opening(a):
        """How opening the model goes: {'state': 'reading' | 'held' (Fusion waits for an answer) | 'done' | 'failed' | ''
        (nobody knows), 'text'}."""
        try:
            stands = fusion_link.ask('status', {'id': a.get('id')}, timeout=3.0)
        except fusion_link.Held:
            stands = {'state': 'held', 'text': fusion_link.HELD}
        except fusion_link.Closed:
            stands = {}
        return {'state': stands.get('state') or '', 'text': stands.get('text') or ''}

    def _set_part_type(self, a):
        """Save to vault's Part type (ADR-092, list from sparkCAD ADR-109): kept in the drawing
        (properties.part_type), one undo step. It sets the default output ticks."""
        from srdp_lifecycle import package
        value = package.check_part_type(a.get('part_type'), self._kind(), self._part_types())

        def change(doc):
            doc.setdefault('properties', {})['part_type'] = value
            return doc, {'part_type': value}
        return self._edit(change, drawn=False)

    def _shop(self, process=None, prove=False):
        """The part's cut file for this save (shopfiles.state), None when the item is no part. Only the engineer's own
        process note counts: the suggestion is a guess, and it may not be read yet when Save to vault is pressed."""
        if self._kind() != 'PRT':
            return None
        from srdp_lifecycle import shopfiles
        props, process = self.doc.get('properties') or {}, process or self._process()
        return shopfiles.state(self.work, process and (process.get('text') or ''), bool(props.get('sheet_metal')), prove)

    def _shop_panel(self, process):
        from srdp_lifecycle import shopfiles
        shop = self._shop(process)
        if not shop:
            return None
        return {'file': os.path.basename(shop['path']), 'from': shop['from'], 'kept': shop['kept'],
                'problem': (shopfiles.blockers(shop) or [''])[0]}

    def _part_type(self):
        """The item's part type key: the engineer's pick kept in the drawing when sparkCAD still offers it for this kind,
        else the kind's own type. None for a drawing not made from Fusion."""
        if not self.work:
            return None
        from srdp_lifecycle import package
        kind, types = self._kind(), self._part_types()
        picked = (self.doc.get('properties') or {}).get('part_type')
        if picked in [t['key'] for t in package.part_types_for(kind, types)]:
            return picked
        return package.default_part_type(kind, types)

    def _model_record(self):
        """The part's own record from Fusion (name, description, material), or {}."""
        records = (self.work or {}).get('records') or []
        return records[0] if records and not records[0].get('has_children') else {}

    def _process(self):
        """How the part is made, a drawing note (ADR-166): its text now, and what the model suggests while there is none.
        None for an assembly and a weldment. A sheet metal part answers how it is cut on its own, so here it only adds
        what else is done to it, such as milling after the bends (ADR-314)."""
        props = self.doc.get('properties') or {}
        part = self._kind() == 'PRT' if self.work else not self.doc.get('bom')
        if not part or props.get('weldment'):
            return None
        from sheet2d.model import process_steps, process_text
        from sheet2d.processes import kind, split
        from srdp_lifecycle import processnote
        from sheet2d.model import process_open
        text, own = process_text(DrawingDocument.from_dict(self.doc))
        # a part's first drawing asks how it is made until the engineer says so (ADR-221)
        ask = {'ask': process_open(props), 'choices': [list(c) for c in processnote.CHOICES],
               'steps': process_steps(DrawingDocument.from_dict(self.doc))}
        if props.get('sheet_metal'):
            ask['also'] = True
            ask['choices'] = [c for c in ask['choices'] if kind(c[0]) == 'machined']
        if text:
            return dict({'text': text, 'own': own, 'suggested': '', 'why': ''}, **ask)
        if props.get('sheet_metal'):
            return dict({'text': '', 'own': False, 'suggested': '', 'why': ''}, **ask)
        box = self._features.get(self.step)          # read in the background; never waited for here
        found = processnote.suggest(self._model_record(), ((box and box['value']) or {}).get('flat')) or {}
        ask['steps'] = split(found.get('text'))
        ask['reading'] = bool(not found and box and not box['done'].is_set())     # the shape may still say: the page asks again
        return dict({'text': '', 'own': False, 'suggested': found.get('text', ''), 'why': found.get('why', '')}, **ask)

    def vault_panel(self, over=()):
        """What the page needs for the Save to vault button. over: `sheetchecks.on_blocks` of the drawing."""
        if not self.work:
            return None
        from sheet2d.processes import kind
        from srdp_lifecycle import flow, package, part_numbers, processnote
        ptype, types, process = self._part_type(), self._part_types(), self._process()
        printed = bool(process and kind(process['text'] or process['suggested']) == 'printed')
        from .sheetchecks import listed_parts, overlap_stops, vault_stops
        doc = DrawingDocument.from_dict(self.doc)
        model = flow.vault_blockers(self.work)
        return {'confirm': getattr(self, '_confirm', None),
                'blocked': model + [t for t in [getattr(self, '_twin', '')] if t] + vault_stops(doc) + overlap_stops(over),      # shown when the window opens, not after pressing
                'fix_in_fusion': bool(model),       # the rest is put right on the drawing
                'rename': flow.fix_note(self.work),
                'material_warning': processnote.material_warning(self._model_record(), printed),
                'flags': flow.flags(self.work, listed_parts(doc, self.work.get('records') or [])) + [n for n in [getattr(self, '_vault_note', '')] if n],
                'checkout': getattr(self, '_checkout', {'text': '', 'url': ''}),
                'bought': part_numbers.counted_as_bought(self.work.get('records') or []),
                'shop_files': self._shop_panel(process),
                'part_type': ptype,
                'part_types': [[t['key'], t['label']] for t in package.part_types_for(self._kind(), types)]}

    def _save(self, path):
        """Write the drawing. A DRAFT-<title>.srdrawing whose drawing now has a part number is saved as
        <part number>.srdrawing and the draft file goes (ADR-075); another drawing's file is never overwritten."""
        if not path:
            raise ValueError('choose where to save the drawing (Save as)')
        vaults = (self.work or {}).get('folder') if self.view_only() else ''
        if vaults and os.path.normcase(os.path.dirname(os.path.abspath(path))) == os.path.normcase(os.path.abspath(vaults)):
            raise ValueError('This drawing is open view only. Save as keeps a copy of your own.')
        target = numbered_path(path, self.doc, self.was_number)
        if target != path and os.path.exists(target):
            raise ValueError('not saved: %s is already there (another drawing with this part number); '
                             'save this one under another name (Save as)' % os.path.basename(target))
        self._draft_again()             # a copy of a released drawing is the engineer's own
        docio.save(self.doc, target, source=self.source)
        out = {'path': target}
        if target != path:
            if os.path.isfile(path):
                os.remove(path)
            out['renamed_from'] = path
        self.path, was, self.was_number = target, self.was_number, ''
        self.dirty = False
        self._remember()
        if was:
            from srdp_lifecycle import existing
            existing.forget(was, path)
        return out

    def _beside(self, ext):
        if self.path:
            return os.path.splitext(self.path)[0] + ext
        folder = self.out_dir or os.path.join(tempfile.gettempdir(), 'sr-drawing-editor')
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, 'drawing' + ext)

    # ---- the model's holes and the model-changed check (ADR-135) ----
    def start_features(self):
        """Read the model's holes in the background so the smart dimension tool can name them. The STEP is read
        in a spawned process, as the Model views panel does: the STEP reader is not safe beside a second read
        in the same process."""
        import threading
        step = self.step
        if step is None or step in self._features:
            return
        box = self._features[step] = {'done': threading.Event(), 'value': None}

        def work():
            try:
                box['value'] = _features_elsewhere(step)
            except Exception:  # noqa: BLE001 - no hole finder: holes are dimensioned as plain circles
                box['value'] = None
            box['done'].set()
        threading.Thread(target=work, name='srdp-features', daemon=True).start()

    def model_features(self, wait=False):
        if self.step is None:
            return None
        self.start_features()
        box = self._features[self.step]
        if wait:
            box['done'].wait(120)
        return box['value'] if box['done'].is_set() else None

    def model_changed(self, bytes_only=False):
        """True when the model the editor has is not the one the views were drawn from. A STEP Fusion wrote again from an
        unchanged model has other bytes (the time is in it) but the same geometry, so it does not count (ADR-173)."""
        recorded = (self.source or {}).get('step_sha256')
        if self.step is None or not recorded or not os.path.isfile(self.step):
            return False
        st = os.stat(self.step)
        stamp = (self.step, st.st_size, st.st_mtime)
        if self._fingerprint.get('stamp') != stamp:
            from sheet2d.drawingfile import step_fingerprint
            self._fingerprint = {'stamp': stamp, 'sha': step_fingerprint(self.step)}
        if self._fingerprint['sha'] == recorded or bytes_only:
            return self._fingerprint['sha'] != recorded
        if not self.source.get('model_sha256'):
            return True
        if 'model' not in self._fingerprint:
            from sheet2d.drawingfile import model_fingerprint
            self._fingerprint['model'] = model_fingerprint(self.step)
        return self._fingerprint['model'] != self.source['model_sha256']

    def model_unknown(self):
        """The drawing has views but no record of the model they came from, so nobody can say that it matches (ADR-298)."""
        return bool(self.step and not (self.source or {}).get('step_sha256') and view_jobs.lines_of(self.doc))

    def model_checks(self):
        """Drawing checks about the model link (ADR-135): annotations that lost their model edge, a model unit
        that could not be read, a model newer than the views."""
        from sheet2d.anchors import anchor_warnings
        drawing = DrawingDocument.from_dict(self.doc)
        out = anchor_warnings(drawing)
        if drawing.properties.get('units_from') == 'unknown' or not drawing.properties.get('units'):
            out.append("the model's length unit could not be read; the UNITS box is %s: check it"
                       % (drawing.properties.get('units') or 'blank'))
        if any(sheet.get('id') == 'dims' for sheet in self.doc.get('sheets') or []):
            from sheet2d.tapped import unplaced
            lost = unplaced(self.model_features(), self.doc.get('properties'))
            if lost:
                out.append('%d tapped hole%s in Fusion match%s no hole read from the model: check the hole callouts'
                           % ((lost, '', 'es') if lost == 1 else (lost, 's', '')))
        if self.metal_unread:
            out.append(self.metal_unread)
        if self.misplaced and not self._heals():
            out.append(MISPLACED % (drawing.properties.get('pn') or 'another part', self.misplaced, self.misplaced))
        if self.model_changed() or self.left_behind() or self.rebuild.behind():
            out.append(MODEL_CHANGED)
        elif self.views_old():
            out.append(OLD_VIEWS % (UPDATE_THEM if self.step else FROM_FUSION))
        elif self.outside():
            out.append(OUTSIDE % self._how())
        return out

    def _how(self):
        return UPDATE_THEM if self._heals() else FROM_FUSION

    def views_old(self):
        """The views were drawn by a version whose sizes can be wrong (ADR-264)."""
        from sheet2d.viewsheet import outdated_views
        return bool(outdated_views(self.doc))

    def part_checks(self):
        """What a part's own sheets leave open, for the Checks tab (ADR-160, ADR-221): holes with no callout, the process
        question, everything the sheet metal checks (ADR-269) and the weldment checks say (ADR-161). They only tell: a save is
        stopped elsewhere. A colon would read as a part's name in the Checks list. A face with no size is in sheet_checks, with the view a click selects (ADR-234)."""
        from sheet2d.model import PROCESS_OPEN, process_open
        from sheet2d.partdims import warnings as part_warnings
        from sheet2d.sheetmetal import warnings as metal_warnings
        from sheet2d.weldment import warnings as weld_warnings
        drawing = DrawingDocument.from_dict(self.doc)
        from sheet2d.modelrule import outside_threads
        from srdp_lifecycle.shopfiles import blockers
        shop = [t + '. Save to vault waits for it' for t in blockers(self._shop())] if not self.view_only() else []
        said = (([PROCESS_OPEN] if process_open(drawing.properties) else shop) + metal_warnings(drawing.properties, drawing) +
                weld_warnings(drawing) + part_warnings(drawing, faces=False) +
                outside_threads(drawing))
        said += [t for t in [self.rev_problem()] if t]
        return [t[:1].upper() + t[1:].replace(': ', '; ') for t in said]

    def _update_views(self):
        """Model changed: draw every view again from the model where it stands and find its notes again.
        One undo step, the old lines included."""
        if self.step is None:
            raise ValueError('open the drawing with its model to update the views')
        if self.views.on():
            self.views.update()
            return {'started': True}
        old = {}
        for sheet in self.doc.get('sheets') or []:
            for el in links.views(sheet):
                if el.get('geom'):
                    old[el['geom']] = view_geometry(el['geom'])

        def change(doc):
            out = execute(doc, 'update_views', {'step': self.step, 'features': self.model_features(wait=True)})
            return self._uncovered(out['document'], out['result']), out['result']
        was = self._texts(self.doc)
        result = self._edit(change)
        result['sizes'] = self._new_sizes(was, self._texts(self.doc))
        self._views_in(old, result)
        return result

    @staticmethod
    def _texts(doc):
        """{id: what it prints} of every dimension and hole callout, with the view lines registered now."""
        from sheet2d.smartdim import text_of
        d = DrawingDocument.from_dict(doc)
        return {el['id']: ' / '.join(text_of(d, sheet, el).split('\n')) for sheet in d.sheets for el in sheet['elements']
                if el.get('type') in ('dim', 'hole')}

    @staticmethod
    def _new_sizes(was, now):
        """[[what a size said, what it says now]] of the ones the model changed, for the line after a Rebuild (ADR-319)."""
        return [[was[k], now[k]] for k in was if k in now and was[k] != now[k]]

    def views_updated(self, doc, result, lines):
        """Every view is drawn again in the background (ADR-176): one undo step, the old lines included."""
        old, was = view_jobs.lines_of(self.doc), self._texts(self.doc)
        for key, geom in lines.items():
            register_view_geometry(key, geom)
        self._edit(lambda _doc: (self._uncovered(doc, result), result))
        result['sizes'] = self._new_sizes(was, self._texts(self.doc))
        self._views_in(old, result)

    def _uncovered(self, doc, result):
        """The drawing with its generated views clear of each other, every automatic bubble clear of the parts and near its own, and a
        balloon on what is new."""
        bubbles = result.pop('bubbles', {})
        far = grown.distances(doc)
        doc, moved = grown.lay_out(doc)
        doc = grown.sizes_clear(self, _reanchored(doc))
        for vid in moved:
            doc = grown.balloons_round(self, doc, vid, far)
        for vid, ids in bubbles.items():
            if vid not in moved:
                doc = self._bubbles_clear(doc, vid, ids)
        return grown.new_balloons(self, doc)

    @staticmethod
    def _by_hand(doc, result, ids):
        return grown.by_hand(doc, ids), result

    def _views_in(self, old, result):
        """Every view is drawn from the model now. After a Rebuild the views and the model's data are one step."""
        self.geom_undo[-1] = old
        if self.join:
            del self.undo_stack[-1], self.geom_undo[-2], self.from_undo[-1]
        self.join, self.rebuild_from = False, self.undo_stack[-1]
        self.rescaled = links.rescaled(self.rebuild_from, self.doc)
        self._drawn_from_model(result)
        if self.explode.planned() and not self.in_batch:        # Rebuild after an undo: the page has planned this model already
            self._replan_exploded()

    def _replan_exploded(self):
        """The page planned the model again: the exploded views take the new plan. After a Rebuild that belongs to the last
        step to undo, as the plan comes a moment later, by itself."""
        after = any(doc is self.rebuild_from for doc in self.undo_stack)
        self.old_lines = {}
        doc, result = self.explode.replan(copy.deepcopy(self.doc))
        lines = self.old_lines
        if not result['updated']:
            return result
        self.refit = grown.clear(self.doc, result['updated'])
        if not self.views.on():
            for vid in result['updated']:
                self._fit(doc, links.find_view(doc, vid)[1])
                doc = self._exploded_in(_reanchored(doc), vid)
        self._edit(lambda _doc: (doc, result))
        self.geom_undo[-1] = lines or None
        if after and not self.in_batch:
            agent.one_step(self, len(self.undo_stack) - 2)
        return result

    def _drawn_from_model(self, result):
        from sheet2d.drawingfile import model_fingerprint
        still = {'outside': True} if self.outside() and not self._heals() else {}       # its title, BOM and threads are not read again
        self.source = dict({'step_name': os.path.basename(self.step), 'step_sha256': result['step_sha256'],
                            'model_sha256': model_fingerprint(self.step)}, **still)

    def _engine_args(self, name, a):
        if name in SAID:
            a = {k: v for k, v in a.items() if k in SAID[name]}
        if name == 'part_dimensions' and not a.get('id'):
            raise ValueError('id is required')
        if name in ('smart_dimension', 'snap_at', 'smart_preview'):
            a = {k: v for k, v in a.items() if k not in ('features', 'step')}
            a.setdefault('sheet', self.sheet_id)
            if self.step is not None:
                a['features'] = self.model_features(wait=(name == 'smart_dimension'))
        if name == 'weldment' and a.get('on') and self.step is not None:
            a = dict(a, step=self.step)
        if name in ('place_text_note', 'place_rev_mark', 'place_weld', 'add_note', 'place_note_flag') and not a.get('sheet'):
            a = dict(a, sheet=self.sheet_id)
        if name == 'move_bom' and not a.get('max_height'):
            layout = layout_bom(DrawingDocument.from_dict(self.doc))
            seg = next((s for s in layout['segments'] if s.get('id') == a.get('id')), None)
            if seg is not None and float(seg['ytop']) - float(seg['bottom']) > 0:
                a['max_height'] = round(float(seg['ytop']) - float(seg['bottom']), 3)
        elif name == 'split_table':
            for key, value in SPLIT_AT.items():
                a.setdefault(key, value)
            if 'row' not in a and self.selected_row:
                a['row'] = self.selected_row
        elif name == 'accept_suggestion':
            n = sum(1 for s in self.doc['sheets'] for el in s.get('elements') or []
                    if el.get('type') == 'view' and el.get('kind') == 'detail')
            x, y, w, h = DETAIL_SLOTS[min(n, len(DETAIL_SLOTS) - 1)]
            for key, value in (('sheet', self.sheet_id), ('x', x), ('y', y), ('w', w), ('h', h)):
                a.setdefault(key, value)
        return a

    # ---- what the page draws ----
    def scene(self, result=None):
        if not self.can_view():
            # ADR-128: before a sign-in, or with no sparkCAD access, the page gets the sign-in card and no drawing.
            return {'locked': True, 'access': self.access.state(), 'result': result}
        from .sheetchecks import on_blocks, sheet_checks
        printed = []
        scene = build_scene(self.doc, self.sheet_id, self.selected_row, look=lambda doc, drawn: printed.extend(on_blocks(doc, drawn)))
        sheet = next(s for s in self.doc['sheets'] if s['id'] == self.sheet_id)
        from sheet2d.engines import QUALITIES, VIEW_STYLES, display_of, mode_label
        frames = []
        projection = links.projection(self.doc)
        for el in links.views(sheet):
            style, quality = display_of(el)
            frames.append({
                'id': el['id'], 'label': el.get('label') or el['id'], 'kind': el.get('kind') or 'standard',
                'x': float(el['x']), 'y': float(el['y']), 'w': float(el['w']), 'h': float(el['h']),
                'name': links.view_name(el), 'link': links.link_of(el), 'follows': family.driver_of(el),
                'sides': links.projectable_sides(el, projection),
                'style': style, 'quality': quality,
                'real_threads': bool(el.get('real_threads')),
                'explode_lines': el.get('explode_lines') or 'simple' if el.get('kind') == 'exploded' else None,
                'hand_lines': len(el.get('sketch') or []),
                'direction': el.get('view') if el.get('kind') == 'exploded' else None,
                'section': _section_info(el) if el.get('kind') == 'section' else None,
                'detail': {'letter': el.get('letter') or '', 'scale': scale_label(links._shown_scale(self.doc, sheet, el))}
                if el.get('kind') == 'detail' else None,
            })
        scene['frames'] = frames
        scene['display_options'] = {
            'style': [[v, mode_label(v)] for v in VIEW_STYLES],
            'quality': [[v, mode_label(v)] for v in QUALITIES],
        }
        from sheet2d.section import MARK_DEFAULTS, MARK_LINES, MARK_RANGE
        scene['section_options'] = {'lines': [[k, v] for k, v in MARK_LINES.items()], 'defaults': MARK_DEFAULTS,
                                    'range': MARK_RANGE}
        from sheet2d.richtext import DEFAULT_H, SYMBOLS
        scene['note_options'] = {'symbols': [list(x) for x in SYMBOLS], 'default_h': DEFAULT_H,
                                 'sizes': [2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0]}
        scene['selected_view'] = self.selected_view
        scene['can_undo'] = self.can_undo()
        scene['can_redo'] = bool(self.redo_stack)
        scene['first_sheet'] = self.doc['sheets'][0]['id']
        scene['model'] = self.step is not None
        scene['rebuild'] = self.rebuild.summary()
        scene['model_changed'] = self.model_changed() or self.left_behind() or scene['rebuild']['changed']
        scene['view_only'] = dict(self.view_only(), text=self._look_only()) if self.view_only() else None
        scene['from_vault'] = self.from_vault
        scene['views_old'] = self.step is not None and not scene['model_changed'] and not self.view_only() and self.views_old()
        # the editor says a changed model and old views in its own bar, with the button (ADR-197, ADR-264)
        in_bar = (MODEL_CHANGED, OLD_VIEWS % UPDATE_THEM)
        scene['model_checks'] = [c for c in self.model_checks() if c not in in_bar] + self.part_checks()
        scene['sheet_checks'] = sheet_checks(self, printed)
        scene['units'] = self.doc.get('properties', {}).get('units') or 'mm'
        scene['owner'] = self._owner()
        scene['units_read'] = bool(self.doc.get('properties', {}).get('units'))
        scene['projection'] = projection
        scene['scale_box'] = _scale_box_of(template_for(DrawingDocument.from_dict(self.doc), sheet.get('size') or 'B',
                                                       continuation=sheet is not self.doc['sheets'][0]))
        scene['file'] = {'path': self.path or '', 'name': os.path.basename(self.path) if self.path else '',
                         'dirty': self.dirty}
        scene['exports'] = dict(self.exports)
        scene['vault'] = self.vault_panel(printed)
        scene['process'] = self._process()
        from sheet2d.bomlink import review_list
        scene['bom_review'] = review_list(DrawingDocument.from_dict(self.doc))
        scene['bom_note'] = self.bom_note
        scene['bom_waits'] = self._list_waits()
        from sheet2d.sheetmetal import summary
        scene['sheet_metal'] = summary(self.doc.get('properties'), DrawingDocument.from_dict(self.doc))
        scene['model_views'] = self.panel.summary(self.doc)
        scene['explode'] = self.explode.summary(self.doc)
        scene['drawing'] = self.views.summary()
        from . import window
        scene['window_note'] = window.note()
        scene['access'] = self.access.state() if self.access is not None else None
        scene['result'] = result
        return scene


def _scale_box_of(template):
    """[x, y, w, h] (sheet mm) of a format's SCALE box, or None."""
    return next(([float(b[k]) for k in ('x', 'y', 'w', 'h')] for b in template.get('boxes') or []
                 if b.get('field') == 'scale'), None)


def _approved(doc, dates):
    """The drawing with the approval date in the row of each rev sparkCAD released, which is no draft any more."""
    for row in doc.get('revlog') or []:
        if row.get('draft') and row.get('rev') in dates:
            doc = execute(copy.deepcopy(doc), 'approve_rev', {'rev': row['rev'], 'date': dates[row['rev']]})['document']
    return doc


def _section_info(el):
    """What the page needs to show and edit a section view's cut (ADR-140)."""
    from sheet2d.section import mark_of
    return {'parent': el.get('parent'), 'cut': el.get('cut') or [], 'flip': bool(el.get('flip')),
            'letter': el.get('letter') or '', 'mark': mark_of(el)}


def _reanchored(doc):
    """The drawing with every annotation tied to a view put where its view now shows it (ADR-135)."""
    from sheet2d.anchors import reanchor
    drawing = DrawingDocument.from_dict(doc)
    reanchor(drawing)
    return drawing.to_dict()


def _features_job(step, out):
    """In a spawned process: the model's holes (vieweng.features3d) as JSON into `out`."""
    import json
    try:
        from vieweng.features3d import model_features
        got = {'features': model_features(step)}
    except Exception as e:  # noqa: BLE001 - reported to the editor, which then names holes as plain circles
        got = {'error': '%s: %s' % (type(e).__name__, e)}
    with open(out, 'w', encoding='utf-8') as handle:
        json.dump(got, handle, default=list)


def _features_elsewhere(step):
    import json
    import multiprocessing as mp
    fd, out = tempfile.mkstemp(prefix='srdp-features-', suffix='.json')
    os.close(fd)
    try:
        proc = mp.get_context('spawn').Process(target=_features_job, args=(step, out), name='model-holes',
                                               daemon=True)
        proc.start()
        proc.join(600)
        with open(out, encoding='utf-8') as handle:
            text = handle.read()
    finally:
        if os.path.exists(out):
            os.remove(out)
    got = json.loads(text) if text else {}
    if 'features' not in got:
        raise RuntimeError(got.get('error') or 'the hole reader stopped')
    return got['features']
