"""One editing session: the drawing, undo, the open sheet, the file it came from and, when given, the model.

Every page action is one command. A command that changes the drawing leaves one undo step; a command that
fails leaves the drawing as it was. The screen comes from the engine (sheet2d.scene.build_scene, the same
item list as the PDF) plus the view frames and links this editor adds on top.
"""
import copy
import os
import tempfile

from sheet2d.commands import execute
from sheet2d.model import DrawingDocument, layout_bom
from sheet2d.scene import build_scene
from sheet2d.viewsheet import register_view_geometry, reproject_sharper

from . import docio, exports, links

UNDO_DEPTH = 50
# A new split BOM piece hangs under the rev table, right of the top view (as dev/sheet_demo.py places it).
SPLIT_AT = {'anchor': 'free', 'x1': 412.0, 'ytop': 245.0, 'max_height': 60.0}
# Accepted detail views: just above the section view, then to its left.
DETAIL_SLOTS = ((312.0, 176.0, 78.0, 32.0), (220.0, 176.0, 78.0, 32.0))
ENGINE_EDITS = ('move_bom', 'split_table', 'merge_tables', 'move_balloon', 'accept_suggestion',
                'dismiss_suggestion', 'set_view_options', 'set_view_preset')


class Session(object):
    def __init__(self, doc, path=None, parts=None, out_dir=None, source=None, work=None):
        """source: the STEP name and fingerprint the views come from ({'step_name', 'step_sha256'}), recorded
        when the drawing is saved as .srdrawing; None when not known. work: the SR Drawing flow's record
        (srdp_lifecycle.flow.load_work) when the drawing came from Fusion; it carries the flags shown to the
        engineer and what Save to vault needs. None for a drawing opened from a file."""
        self.work = work
        self.vault_client = None
        self.parts = parts
        self.path = path
        self.out_dir = out_dir
        self.source = dict(source) if source else dict(docio.NO_SOURCE)
        self._open_doc(doc)

    # ---- state ----
    def _open_doc(self, doc):
        doc = links.ensure_links(doc)
        if self.parts is not None:
            docio.restore_geometry(doc, self.make_geometry)
            reproject_sharper(self.parts, doc)
        self.doc = doc
        self.undo_stack = []
        self.dirty = False
        self.sheet_id = doc['sheets'][0]['id'] if doc.get('sheets') else None
        self.selected_view = None
        self.selected_row = None
        self.exports = {}

    def can_undo(self):
        return bool(self.undo_stack)

    def make_geometry(self, name, key=None):
        """Project the model for view `name` and register its lines. None without a model."""
        if self.parts is None:
            return None
        from sheet2d.project import project_view
        key = key or 'editor:%s' % name
        register_view_geometry(key, project_view(self.parts, name))
        return key

    def _edit(self, change):
        before = self.doc
        doc, result = change(copy.deepcopy(before))
        self.undo_stack.append(before)
        del self.undo_stack[:-UNDO_DEPTH]
        self.doc = doc
        self.dirty = True
        return result

    def _engine(self, name, args):
        def change(doc):
            out = execute(doc, name, args)
            return out['document'], out['result']
        return self._edit(change)

    # ---- commands ----
    def command(self, name, args=None):
        """Run one command; returns its result. Raises ValueError for a bad command or bad arguments."""
        args = dict(args or {})
        try:
            return self._command(name, args)
        except (KeyError, TypeError) as exc:
            raise ValueError('%s: %s' % (type(exc).__name__, exc))

    def _command(self, name, a):
        if name == 'drag_view':
            result = self._edit(lambda d: links.drag_view(d, a['id'], a['dx'], a['dy']))
            self.selected_view = a['id']
            return result
        if name == 'break_link':
            return self._edit(lambda d: links.break_link(d, a['id']))
        if name == 'delete_view':
            result = self._edit(lambda d: links.delete_view(d, a['id']))
            if self.selected_view == a['id']:
                self.selected_view = None
            return result
        if name == 'project_view':
            made = self._edit(lambda d: links.project_view(d, a['id'], a['side'], self.make_geometry))
            self.selected_view = made
            return {'id': made}
        if name == 'set_sheet_scale':
            result = self._edit(lambda d: links.set_sheet_scale(d, a.get('sheet') or self.sheet_id, a['scale']))
            self._sharpen()
            return result
        if name == 'set_view_scale':
            result = self._edit(lambda d: links.set_view_scale(d, a['id'], a['scale']))
            self._sharpen()
            return result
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
        if name in ENGINE_EDITS:
            return self._engine(name, self._engine_args(name, a))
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
        if name == 'undo':
            if not self.undo_stack:
                return {'undone': False}
            self.doc = self.undo_stack.pop()
            self.dirty = True
            ids = [s['id'] for s in self.doc['sheets']]
            if self.sheet_id not in ids:
                self.sheet_id = ids[0]
            return {'undone': True}
        if name == 'save':
            return self._save(a.get('path') or self.path)
        if name == 'open':
            path = a.get('path')
            if not path or not os.path.isfile(path):
                raise ValueError('no drawing file at %r' % (path,))
            opened = docio.open_file(path)
            self.path = path
            self.source = opened['source']
            self._open_doc(opened['document'])
            return {'path': path}
        if name == 'export_pdf':
            out = exports.export_pdf(self.doc, a.get('path') or self._beside('.pdf'))
            self.exports['pdf'] = out['path']
            return out
        if name == 'export_dxf':
            out = exports.export_dxf(self.doc, a.get('path') or self._beside('.dxf'))
            self.exports['dxf'] = out['paths'][0]
            return out
        if name == 'save_to_vault':
            return self._save_to_vault(a)
        raise ValueError('unknown command %r' % (name,))

    # ---- Save to vault: the engineer presses it when the drawing is ready ----
    def _vault(self, a):
        from sr_fusion_common import settings
        from srdp_lifecycle import vault_client
        if self.vault_client is not None:
            return self.vault_client
        cfg = settings.load(vault_client.SETTINGS_NAME, vault_client.DEFAULTS)
        client = vault_client.from_settings(cfg, settings.settings_dir())
        if isinstance(client, vault_client.HttpVault):
            if not a.get('password'):
                raise ValueError('log in to the vault to save (user and password)')
            client.login(a.get('user') or '', a['password'])
        self.vault_client = client
        return client

    def _save_to_vault(self, a):
        from srdp_lifecycle import flow, package, vault_client
        if not self.work:
            raise ValueError('this drawing was not made by SR Drawing from a Fusion design, so it has no model '
                             'to send to the vault; open the design in Fusion and click SR Drawing')
        wanted = [r for r in (a.get('wanted') or ['drawing_pdf']) if r in package.CHECKLIST_ROLES]
        files = {'drawing_pdf': exports.export_pdf(self.doc, self._beside('.pdf'))['path']}
        self.exports['pdf'] = files['drawing_pdf']
        if 'drawing_dxf' in wanted:
            files['drawing_dxf'] = exports.export_dxf(self.doc, self._beside('.dxf'))['paths'][0]
            self.exports['dxf'] = files['drawing_dxf']
        if 'drawing_source' in wanted:
            files['drawing_source'] = self._beside('.srdrawing')
            docio.save(self.doc, files['drawing_source'], source=self.source)
        attachments = {r: p for r, p in (a.get('attachments') or {}).items() if r in package.OUTSIDE_ROLES and p}
        out_root = os.path.join(self.work['folder'], 'packages')
        try:
            client = self._vault(a)
            res = flow.save_to_vault(self.work, files, wanted, attachments, out_root, client)
        except (package.PackageError, vault_client.VaultError) as e:
            raise ValueError('Not saved to the vault: %s' % e)
        return {'vault': {'folder': res['folder'], 'message': res['message'],
                          'uploaded': res['upload'] is not None}}

    def vault_panel(self):
        """What the page needs for the Save to vault button."""
        if not self.work:
            return None
        from srdp_lifecycle import flow, package
        kind = None
        try:
            kind = flow.handover_record(self.work).get('kind')
        except Exception:  # noqa: BLE001 - shown as a flag instead
            pass
        ptype = package.default_part_type(kind)
        return {'flags': flow.flags(self.work), 'roles': [[r, package.ROLE_LABELS[r]] for r in package.CHECKLIST_ROLES
                                                          if r not in package.OUTSIDE_ROLES],
                'attach': [[r, package.ROLE_LABELS[r]] for r in package.OUTSIDE_ROLES],
                'ticked': package.default_outputs(ptype)}

    def _save(self, path):
        if not path:
            raise ValueError('choose where to save the drawing (Save as)')
        docio.save(self.doc, path, source=self.source)
        self.path = path
        self.dirty = False
        return {'path': path}

    def _beside(self, ext):
        if self.path:
            return os.path.splitext(self.path)[0] + ext
        folder = self.out_dir or os.path.join(tempfile.gettempdir(), 'sr-drawing-editor')
        os.makedirs(folder, exist_ok=True)
        return os.path.join(folder, 'drawing' + ext)

    def _sharpen(self):
        if self.parts is not None:
            reproject_sharper(self.parts, self.doc, self.sheet_id)

    def _engine_args(self, name, a):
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
        scene = build_scene(self.doc, self.sheet_id, self.selected_row)
        sheet = next(s for s in self.doc['sheets'] if s['id'] == self.sheet_id)
        frames = []
        projection = links.projection(self.doc)
        for el in links.views(sheet):
            frames.append({
                'id': el['id'], 'label': el.get('label') or el['id'], 'kind': el.get('kind') or 'standard',
                'x': float(el['x']), 'y': float(el['y']), 'w': float(el['w']), 'h': float(el['h']),
                'name': links.view_name(el), 'link': links.link_of(el),
                'sides': links.projectable_sides(el, projection),
            })
        scene['frames'] = frames
        scene['selected_view'] = self.selected_view
        scene['can_undo'] = self.can_undo()
        scene['first_sheet'] = self.doc['sheets'][0]['id']
        scene['model'] = self.parts is not None
        scene['file'] = {'path': self.path or '', 'name': os.path.basename(self.path) if self.path else '',
                         'dirty': self.dirty}
        scene['exports'] = dict(self.exports)
        scene['vault'] = self.vault_panel()
        scene['result'] = result
        return scene
