"""Command API for the sheet editor.

Every function takes a drawing dict (or None for a new drawing) and keyword
arguments, and returns {'document': <drawing dict>, 'result': <json>}.
The dict you pass is not changed. Keep the returned document and pass it
next time. That dict is ordinary JSON, so it survives a fresh import.

execute(document, command, args) is the same API with the command name in a
string, which is what an agent sends.

Inside Fusion, call SRDrawing.editor_api() and use that module. Do not
put the add-in folder on sys.path yourself.
"""
import json
import math
import re

from .model import (
    BUILTIN_SIZES,
    TITLE_FIELDS,
    DrawingDocument,
    _observe,
    alloc_id,
    document_warnings,
    find_element,
    item_of,
    layout_bom as bom_layout,
    home_sheet,
    note_number,
    resolved_title,
    sheet_by_id,
    sheet_scale,
    size_of,
)
from .revs import (
    drawn_by,
    format_rev,
    parse_rev,
    read_revlog,
    release_entries,
    table_rows,
    write_revlog,
)
from .settings import check_initials
from .annotate import VIEW_KINDS, normalize_tol
from .annotate import view_caption as caption_lines
from .annotate import block_text, block_tiers, normalize_tiers, scale_value
from .detail import next_letter, normalize_detail
from .suggest import CLUSTER_MM, MIN_CLUSTER, SMALL_MM, find_candidates, status_bar
from .model import BOM_ANCHORS, PROCESS_PREFIX, bom_regions, process_note, process_steps, props_with_process, resolved_view

# names: the model's part names on the row (ADR-131); boxes: where its parts sit, for a name on more than one row (ADR-292);
# mat_default: the design's default material, where the part shows it
ROW_LINKS = ('thumbnail', 'component', 'name', 'names', 'boxes', 'mat_default', 'sub')
from .formats import owner_of
from .processes import split as split_steps
from .render import dimension_text, export_pdf as write_document_pdf, hole_lines

API_ID = 'srDrawingPdfSheetApi'

from .revmarks import COMMANDS as _REV_COMMANDS, DOCS as _REV_DOCS, follow as _follow_rev_marks

COMMAND_DOCS = {
    'list_commands': 'Names and one-line summaries of every command.',
    'add_sheet': 'Add a sheet (same size as the others). Pass id to make a retry return the same sheet.',
    'remove_sheet': 'Remove a sheet and the items on it. Missing id is a no-op.',
    'reorder_sheets': 'Put the sheets in this order. The list must be every sheet id once.',
    'add_sheet_size': 'Register another sheet size on this drawing. Size B is built in.',
    'set_title': 'Set one linked title field. Every sheet reads it on the next export.',
    'title_block': 'The title-block values one sheet will draw, including sheet n of m.',
    'add_revision': 'Add or update a rev-log row. Clerical .01 revs are refused. Rev A sets DRAWN.',
    'revision_table': 'The rows the sheet-1 table will draw (newest window, no clerical revs).',
    'load_revlog': 'Replace the rev log with a REVLOG.md file.',
    'save_revlog': 'Write the rev log to a REVLOG.md file.',
    'set_draft': 'Set or clear the draft number. Does not change the rev letter or the log.',
    'add_bom_row': 'Add a BOM row (builders: the model, samples, tests). An existing key keeps its locked cells (ADR-134).',
    'edit_bom_row': 'Type a MFR P/N on a BOM row (the only typed cell, ADR-134; every other cell is locked to the part file). Row links (thumbnail, component) may be set too.',
    'reset_bom_mfr': 'Reset to linked: the row gets the part\'s own MFR P/N back (ADR-134).',
    'refresh_bom': 'Refresh every locked BOM cell from the model\'s component list; typed MFR P/N stay; added, changed and removed rows are flagged for the engineer (ADR-134).',
    'check_bom_row': 'The engineer has checked a flagged BOM row (key), a removed-row note (removed), or all flags (neither).',
    'remove_bom_row': 'Remove a BOM row. Missing key is a no-op. Balloons keep the key.',
    'renumber_bom': 'Give the rows item numbers in list order. Balloons follow the keys.',
    'load_bom_components': 'Load BOM rows from plain component records (part number, description, material, qty).',
    'bom_from_components': 'Build the BOM from the assembly component list (one row per part, qty summed) and place it. Anchor bottom_left, or above_title. continue_sheets: stop above the views on this sheet and add sheets for the rows that do not fit.',
    'auto_balloons': 'Balloons with leaders on one view (trimetric unless view is set). Item numbers match the BOM. Layout follows SOLIDWORKS Auto Balloon.',
    'place_bom': 'Place or move a BOM region. Rows flow into regions and continue when one fills.',
    'move_bom': 'Move a BOM region. Same fields as place_bom; id is required.',
    'remove_bom': 'Remove a BOM region. Missing id is a no-op. Rows stay on the drawing.',
    'layout_bom': 'Which rows land in each region, and which do not fit.',
    'place_balloon': 'Place or move an item balloon. It stores a BOM key, not a frozen number.',
    'move_balloon': 'Move a balloon. id is required.',
    'delete_balloon': 'Delete a balloon. Missing id is a no-op.',
    'add_note': 'Add a numbered note, or replace its text when key already exists. sheet: the sheet it is for (default the general notes, ADR-180); a notes block is placed there when it has none.',
    'edit_note': 'Replace a note\'s text.',
    'delete_note': 'Delete a note and its flags. Missing key is a no-op. Later notes get new numbers.',
    'set_process': 'The process note, how the part is made: "MJF, PA12", or processes: ["LASER CUT", "CNC MILLED"]. Added, changed, or removed when empty.',
    'place_notes': 'Place or move the notes block on a sheet.',
    'move_notes': 'Move the notes block. id is required.',
    'delete_notes': 'Remove a notes block. Missing id is a no-op. The notes stay.',
    'place_text_note': 'A rich-text note on the sheet (ADR-141, SOLIDWORKS Note): paras [{bullet, runs: [{t, b, i, u, sup, sub, h}]}] or plain text, x, y (top left, sheet mm), width (wrap; 0 none), h (text height, default 3). Optional leader tip ax, ay: snapped to the view under it and tied to the model; leader false removes it.',
    'move_text_note': 'Move or change a rich-text note. id is required; fields as place_text_note.',
    'delete_text_note': 'Delete a rich-text note. Missing id is a no-op.',
    'place_note_flag': 'Place or move a note-flag balloon. It stores a note key.',
    'move_note_flag': 'Move a note flag. id is required.',
    'delete_note_flag': 'Delete a note flag. Missing id is a no-op.',
    'place_view': 'Place or move a view frame (style, projection link). A section view (kind section) takes parent, cut (2+ points, sheet mm on the parent; 3+ points is a stepped cut whose legs run square to the arrows, ADR-140), flip, real_threads and mark {arrow, letter (sheet mm), line chain, ends or thick}; its lines and hatch are cut from the model (ADR-117). A detail view is added with add_detail_view, not here.',
    'move_view': 'Move or change a view frame. id is required.',
    'add_explode_line': 'Draw one explode line on an exploded view (ADR-123): from a to b, sheet mm. It is bent to the nearest model axis and kept when the view redraws.',
    'delete_explode_line': 'Delete one hand-drawn explode line of an exploded view by its index.',
    'explode_lines_to_hand': 'Edit an exploded view\'s smart explode lines by hand: copy the lines it shows into hand-drawn lines and turn the smart lines off.',
    'delete_view': 'Delete a view frame. Its projected children become free views. Missing id is a no-op.',
    'view_caption': 'The caption lines a view will print (empty at the sheet scale).',
    'set_view_scale': 'Set a view\'s scale (\'1:30\', \'2:1\', any ratio) or \'sheet\' to follow the sheet. Its projected views and sections follow it. Generated views are laid out again.',
    'set_sheet_scale': 'Set one sheet\'s scale (title block; every sheet when none is named). Every view on it moves the same number of steps up or down the scale list. Generated views are laid out again.',
    'set_view_options': 'Small-line rules for generated views: min_line_mm (smallest line on paper), small_feature_mm (smaller features keep only their outline) and small_part_pct (a part smaller than this percent of the model\'s longest side draws as its outline, ADR-114; default 2). 0 turns one off. A new small_part_pct says the views need an update.',
    'set_view_preset': 'What every new view starts at: preset (quality, draft or high, ADR-077), style (display mode) and scale (ADR-177). A view\'s own quality overrides it; views already placed keep theirs.',
    'add_detail_view': 'Engineer-only: add or edit a detail view (SOLIDWORKS Detail View options). Never added automatically.',
    'suggest_details': 'Flag places that may want a detail view (section features, crowded small features). Changes no sheet.',
    'add_suggestion': 'Record one suggestion from an outside AI pass. Changes no sheet.',
    'list_suggestions': 'All suggestions with their status.',
    'status_bar': 'What the app status bar shows: a yellow ! while any suggestion is open.',
    'accept_suggestion': 'Engineer accepts a suggestion: adds the detail view it describes.',
    'dismiss_suggestion': 'Engineer dismisses a suggestion.',
    'set_tolerance_tiers': 'Set the block tolerance tiers (by decimals) and angle tolerance. Printed in the title block.',
    'split_table': 'Split a BOM piece above or below a row. The new piece keeps its header and can be moved.',
    'merge_tables': 'Merge a split piece back into the piece before it.',
    'select_bom_row': 'A BOM row\'s thumbnail and the balloons and views to highlight for it.',
    'place_dimension': 'Place or move a linear dimension. Optional tol (pm, dev, limits, basic, ref); none uses the general tolerance.',
    'move_dimension': 'Move a dimension or change its tolerance. id is required.',
    'delete_dimension': 'Delete a dimension. Missing id is a no-op.',
    'place_hole_callout': 'Place or move a hole callout (count, dia or thread, tap drill, depth).',
    'move_hole_callout': 'Move or change a hole callout. id is required.',
    'delete_hole_callout': 'Delete a hole callout. Missing id is a no-op.',
    'sheet_marks': 'Balloons and note flags on one sheet, with the numbers they show now.',
    'set_drawing_units': 'The drawing\'s units from the model (ADR-135): units as Fusion or the STEP file names them, source fusion, step or engineer. mm, cm and m draw in mm; inches and feet in inches. An unreadable unit is flagged under Drawing checks.',
    'move_annotation': 'Drag a dimension\'s or hole callout\'s text to x, y (sheet mm): a length dimension\'s line goes through that spot, other notes put their text there. Model points stay (ADR-135).',
    'smart_dimension': 'Smart dimension (ADR-135, ADR-137): picks (1 or 2 sheet points on one view) and at (the text spot). It snaps to corners, circles, arcs, edges, tangent and silhouette lines and works out the dimension. One pick: hole callout, diameter, radius or chamfer only (a plain edge or corner waits for a second pick; the same edge twice is its length). Two picks: an angle for two lines that are not parallel (side by at, or side_at), else a distance (circle centres unless a pick has cond min or max). True model size, tied to the model. Optional orient, measure (auto, diameter, radius), tol, decimals, alt_units, alt_decimals, step or features (model holes).',
    'smart_preview': 'What smart_dimension would place for these picks and at, as SVG for the editor\'s live preview (ADR-137). Changes nothing; wait says why when a second pick is needed.',
    'set_arc_condition': 'Where a distance dimension meets a circle or arc (ADR-137, SOLIDWORKS arc condition): id, end p1 or p2, cond center, min (near side) or max (far side).',
    'snap_at': 'What a smart-dimension click at x, y would pick (sheet mm), what it is recognised as and whether one pick is enough (alone). Changes nothing.',
    'place_center_mark': 'Put a center mark (a small cross) on the circle or arc at x, y of a view.',
    'set_dimension_tol': 'The engineer\'s own tolerance on a dimension or a hole callout (ADR-146, ADR-295), part for one number of a callout: tol null for the general tolerance, or {kind: pm (value), dev (plus, minus), limits (plus, minus or upper, lower), basic, ref, fit (cls like H7, g6 or H7/g6; show fit, fit_tol or tol_only; upper and lower signed deviations, typed)}; optional decimals.',
    'place_bolt_circle': 'Bolt circle centerline (ADR-145): picks, 3 or more sheet points [{x, y}] on holes of one view; a chain circle through their centres, a centre cross and a radial chain line through each hole. Follows the view.',
    'delete_bolt_circle': 'Delete a bolt circle centerline. Args: id.',
    'delete_center_mark': 'Delete a center mark. Missing id is a no-op.',
    'set_dimension_text': 'Own text round a dimension or hole callout (ADR-190): before, after (on the value\'s line) and below (its own line). Only the fields given change; an empty one is removed. The value itself always comes from the model.',
    'set_dimension_units': 'A dimension\'s alternate unit in brackets (alt_units mm, in or null) with its alt_decimals, and the decimals of any size (id, and part as in set_dimension_tol): decimals adds zeros to the model\'s own number for a tighter row of the tolerance block, 0 to 5, null for the model\'s. Fewer than the model\'s is refused. Only when the engineer asks (ADR-326).',
    'update_views': 'The model changed (step: the new STEP): draw every view again in place (position, scale and settings kept), find each annotation again on the new lines and flag the ones that lost their geometry. Returns kept, moved and lost per annotation.',
    'check': 'Warnings: rev letter, initials, BOM overflow, dangling balloons, view letters, hole tolerance. Export still works.',
    'export_pdf': 'Write the PDF. Returns the path, page count, and warnings.',
    'save': 'Save the drawing JSON.',
    'load': 'Replace this drawing with a JSON file.',
    'set_sheet_size': 'Change the size of every sheet. All sheets share one size.',
    'set_projection': 'First- or third-angle projection for the whole drawing. Generated views are laid out again.',
    'set_view_style': 'A view\'s display (ADR-074): style shaded (shaded with edges), shaded_plain (shaded, no lines), visible (hidden lines removed), hidden_dashed (hidden lines visible) or wireframe; quality draft or high. A setting left out keeps its value. Says when its lines need an update.',
    'save_drawing_file': 'Write the editable drawing file (<part number>.srdrawing): the drawing, every view\'s lines, and the STEP fingerprint.',
    'open_drawing_file': 'Replace this drawing with a .srdrawing file. Its view lines are loaded, so no STEP is needed.',
}
COMMAND_DOCS.update(_REV_DOCS)
COMMAND_DOCS['sheet_metal'] = (
    'Sheet metal part (ADR-158). Answer a question: key stock (sheet or bar), gauge, cut, mode, flat_side (same, opposite or unknown, asked when the drawing cannot tell) or grain (x or y, never asked), and value (null clears it). '
    'notes (part or flat), note and text reword a generated note (empty drops it, null restores it); no note adds one. '
    'facts: what the Fusion model says (fusion_read); step: the bent model, unfolded once (ADR-268), or again with unfold_again true (a changed model). Adds or refreshes the FLAT PATTERN sheet. Returns the questions, '
    'the answers and the model problems.')
COMMAND_DOCS['accept_limit'] = (
    'Accept one sheet metal shape limit (hole, flange or bend relief) as designed (ADR-255): check and where as sheet_metal '
    'reports them, by (initials), reason; on false takes it back. The engineer\'s own answer: no agent batch may hold it.')

COMMAND_DOCS['weldment'] = (
    'Weldment (ADR-161). on true marks the assembly as welded (step: the model, read for the cut list), false takes it '
    'back; process (ISO 4063 number) and quality (such as ISO 5817-C) are the engineer\'s and print only when given; notes true with note and text rewords '
    'a generated note as sheet_metal does. Returns the cut list and the settings.')
COMMAND_DOCS['place_weld'] = (
    'Place or change a weld symbol on a weldment drawing, ISO 2553 system B (ADR-161): x, y where the reference line '
    'starts, ax, ay the joint, kind fillet, square, V or bevel, side arrow, other or both, letter z, a or s, size, '
    'other_size, length, count, gap, places (drawing units), all_around, field, flat, process (ISO 4063 number).')
COMMAND_DOCS['move_weld'] = 'Move or change a weld symbol. id is required.'
COMMAND_DOCS['delete_weld'] = 'Delete a weld symbol. Missing id is a no-op.'
COMMAND_DOCS['part_dimensions'] = (
    'Dimensions sheet of a part drawing (ADR-160). step: make or refresh it from the model (ordinates, hole callouts, '
    'hole tables, slots and radii, and a view square to each angled face with holes, ADR-305). Or edit one ordinate: id, axis u or v, at (its distance in mm), name (null restores '
    'ours), hidden.')


def execute(document, command, args=None):
    """Apply one command.

    document: a drawing dict from a previous result, or None to start a new one.
    command: a name from list_commands.
    args: a dict of arguments, or None.

    Returns {'document': <drawing dict>, 'result': <json value>}.
    """
    if not isinstance(command, str) or command not in COMMANDS:
        known = ', '.join(COMMANDS)
        raise ValueError('unknown command %r (known: %s)' % (command, known))
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise ValueError('args must be a dict')
    doc = DrawingDocument.from_dict(document)
    result = COMMANDS[command](doc, args)
    _process_said(doc, command)
    # Annotations tied to a view follow it after any change (ADR-135).
    from .anchors import reanchor
    reanchor(doc)
    from .modelrule import settle
    settle(doc)               # nothing typed stands in for the model's own number (ADR-319)
    _follow_rev_marks(doc)    # rev markers follow what they mark (ADR-148)
    return {'document': doc.to_dict(), 'result': result}


def _process_said(doc, command):
    """On a drawing that asks how the part is made: a process typed as a note is the engineer's answer, and taking the process
    away opens the question again (ADR-301, `model.process_open`)."""
    if 'process_confirmed' not in doc.properties:
        return
    if not process_steps(doc):
        doc.properties['process_confirmed'] = False
    elif command in ('add_note', 'edit_note', 'place_text_note', 'move_text_note'):
        doc.properties['process_confirmed'] = True


def _sheet_info(doc, sheet, index):
    return {
        'id': sheet['id'],
        'name': sheet.get('name') or '',
        'size': sheet.get('size') or 'B',
        'scale': sheet.get('scale'),
        'index': index,
    }


def _cmd_list(doc, args):
    return {'commands': [{'name': name, 'summary': COMMAND_DOCS[name]} for name in COMMANDS]}


def _cmd_add_sheet(doc, args):
    sid = args.get('id')
    if sid:
        for i, sheet in enumerate(doc.sheets):
            if sheet.get('id') == sid:
                return _sheet_info(doc, sheet, i)
    shared = (doc.sheets[0].get('size') or 'B') if doc.sheets else None
    size = args.get('size') or shared or 'B'
    if shared and size != shared:
        raise ValueError('all sheets share one size (%s); change it for every sheet with set_sheet_size' % shared)
    size_of(doc, size)
    if not sid:
        sid = alloc_id(doc, 'sheet')
    else:
        _observe(doc, sid)
    sheet = {
        'id': sid,
        'name': args.get('name') or ('Sheet %d' % (len(doc.sheets) + 1)),
        'size': size,
        'scale': _scale_text(args.get('scale')),
        'elements': [],
    }
    doc.sheets.append(sheet)
    return _sheet_info(doc, sheet, len(doc.sheets) - 1)


def _cmd_remove_sheet(doc, args):
    sid = args.get('id')
    for i, sheet in enumerate(doc.sheets):
        if sheet.get('id') == sid:
            del doc.sheets[i]
            doc.notes[:] = [n for n in doc.notes if n.get('sheet') != sid]      # a sheet's own notes go with it
            return {'removed': True, 'id': sid}
    return {'removed': False, 'id': sid}


def _cmd_reorder(doc, args):
    order = list(args.get('order') or [])
    have = [s.get('id') for s in doc.sheets]
    if sorted(order) != sorted(have) or len(order) != len(have):
        raise ValueError('order must list each sheet id once')
    by_id = {s['id']: s for s in doc.sheets}
    doc.sheets = [by_id[i] for i in order]
    return {'order': [s['id'] for s in doc.sheets]}


def _cmd_set_sheet_size(doc, args):
    size = args.get('size')
    if not size:
        raise ValueError('size is required')
    size_of(doc, size)
    from .model import _sheet_wh
    from .viewsheet import carry_free, fit_sheet
    problems, moved = [], []
    for sheet in doc.sheets:
        changed = (sheet.get('size') or 'B') != size
        was = _sheet_wh(doc, sheet)
        before = {el.get('id'): (float(el['x']), float(el['y'])) for el in sheet.get('elements') or []
                  if el.get('type') == 'view' and el.get('x') is not None and el.get('y') is not None}
        sheet['size'] = size
        if changed:                             # the generated views take the new room (ADR-221)
            problems += fit_sheet(doc, sheet.get('id'))
            moved += carry_free(doc, sheet, was, before)    # and the rest keeps its corner (ADR-228)
    return {'size': size, 'sheets': [s['id'] for s in doc.sheets], 'problems': problems, 'moved': moved}


def _cmd_set_projection(doc, args):
    """Third or first angle. Generated views move, and a linked top or right view of a front view
    takes the side that projection puts it on."""
    from .viewsheet import PROJECTED_SIDE, check_projection, relayout, view_geometry
    if not args.get('projection'):
        raise ValueError('projection is required')
    projection = check_projection(args['projection'])
    doc.properties['projection'] = projection
    problems = []
    for sheet in doc.sheets:
        problems += relayout(doc, sheet.get('id'))
        names = {el.get('id'): (view_geometry(el.get('geom')) or {}).get('name')
                 for el in sheet.get('elements') or [] if el.get('type') == 'view'}
        for el in sheet.get('elements') or []:
            link = el.get('link') or {}
            side = PROJECTED_SIDE[projection].get(names.get(el.get('id')))
            if side and link.get('linked') and names.get(link.get('parent')) == 'front':
                el['link'] = dict(link, side=side)
    return {'projection': projection, 'problems': problems}


def _cmd_add_size(doc, args):
    name = args.get('name')
    if not name or name == 'B':
        raise ValueError('choose a size name other than B')
    if name in BUILTIN_SIZES:
        raise ValueError('size %r is built in' % name)
    zones = args.get('zones') or [8, 4]
    doc.sizes[name] = {
        'width': float(args['width']),
        'height': float(args['height']),
        'label': args.get('label') or name,
        'zones': [int(zones[0]), int(zones[1])],
    }
    return {'name': name, 'size': doc.sizes[name]}


def _cmd_set_title(doc, args):
    field = args.get('field')
    if field not in TITLE_FIELDS:
        raise ValueError('unknown title field %r' % field)
    value = args.get('value')
    if field == 'rev' and value not in (None, ''):
        letter, clerical = parse_rev(value)
        value = format_rev(letter, clerical)
    if field in ('drawn', 'approved') and value not in (None, ''):
        value = check_initials(value)
    if field == 'tol' and value == '':
        value = None
    if field == 'scale':
        value = _scale_text(value)              # a ratio, never words such as AS SHOWN (ADR-332)
    doc.properties[field] = value
    return {'field': field, 'value': doc.properties[field]}


def _cmd_title_block(doc, args):
    index, sheet = sheet_by_id(doc, args.get('sheet'))
    info = resolved_title(doc, sheet, index + 1, len(doc.sheets))
    return {
        'company': owner_of(doc)['name'],
        'project': info.get('project') or '',
        'title': info.get('title') or '',
        'pn': info.get('pn') or '',
        'rev': info.get('rev') or '',
        'material': info.get('material') or '',
        'scale': info.get('scale') or '',
        'units': info.get('units') or '',
        'size': info.get('size') or '',
        'size_label': info.get('size_label') or '',
        'tol_block': info.get('tol') or '',
        'sheet': '%d OF %d' % (index + 1, len(doc.sheets)),
        'drawn': info.get('drawn') or '',
        'approved': info.get('approved') or '',
        'approved_date': info.get('approved_date') or '',
        'source': info.get('source') or '',
        'draft': doc.draft,
        'mark': ('DRAFT %d, NOT RELEASED' % doc.draft) if doc.draft else '',
    }


def _cmd_add_revision(doc, args):
    by = args.get('by')
    if not by:
        raise ValueError('by is required (initials of the person who asked for the change)')
    by = check_initials(by)
    letter, _clerical = parse_rev(args.get('rev'))
    doc.revlog = release_entries(doc.revlog, args.get('rev'), args.get('desc') or '', by, args.get('date'))
    current = doc.properties.get('rev') or ''
    try:
        current_letter = parse_rev(current)[0] if current else ''
    except ValueError:
        current_letter = ''
    if current_letter != letter:
        doc.properties['rev'] = letter
    if letter == 'A':
        doc.properties['drawn'] = by
    return {
        'rev': doc.properties.get('rev') or '',
        'drawn': doc.properties.get('drawn') or '',
        'rows': [{'rev': e.rev, 'desc': e.desc, 'by': e.by, 'date': e.date} for e in doc.revlog],
    }


def _cmd_revision_table(doc, args):
    rows = table_rows(doc.revlog)
    return {'rows': [{'rev': e.rev, 'desc': e.desc, 'by': e.by, 'date': e.date} for e in rows]}


def _cmd_load_revlog(doc, args):
    entries = read_revlog(args['path'])
    doc.revlog = entries
    rows = table_rows(entries)
    if rows and not doc.properties.get('rev'):
        doc.properties['rev'] = rows[-1].rev
    if not doc.properties.get('drawn'):
        who = drawn_by(entries)
        if who:
            doc.properties['drawn'] = who
    return {'rows': len(entries), 'rev': doc.properties.get('rev') or '', 'drawn': doc.properties.get('drawn') or ''}


def _cmd_save_revlog(doc, args):
    title = args.get('title') or doc.properties.get('pn') or ''
    write_revlog(args['path'], doc.revlog, title)
    return {'path': args['path'], 'rows': len(doc.revlog)}


def _cmd_set_draft(doc, args):
    n = args.get('n', None)
    if n in (None, ''):
        doc.draft = None
    else:
        n = int(n)
        if n < 1:
            raise ValueError('draft number must be 1 or more')
        doc.draft = n
    return {'draft': doc.draft}


def _row_from_args(args, key, item):
    shown = args.get('shown', True)
    return {
        'key': key,
        'item': item,
        'qty': _qty(args.get('qty', 1)),
        'pn': args.get('pn') or '',
        'desc': args.get('desc') or '',
        'mfr': args.get('mfr') or '',
        'mat': args.get('mat') or '',
        'shown': bool(shown) if shown is not None else True,
    }


def _qty(value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value == int(value) else value
    text = str(value).strip()
    if text == '':
        return 1
    try:
        number = float(text)
    except ValueError:
        return text
    return int(number) if number == int(number) else number


def _cmd_add_bom_row(doc, args):
    key = args.get('key')
    if key:
        for row in doc.bom:
            if row.get('key') == key:
                # An existing row's cells are locked to the part file (ADR-134): only links and MFR P/N change.
                from .bomlink import refuse_locked, set_mfr
                refuse_locked({f: args[f] for f in args if f in ('qty', 'pn', 'desc', 'mat', 'shown', 'item')
                               and args[f] is not None
                               and (_qty(args[f]) if f == 'qty' else args[f]) != row.get(f)})
                if 'mfr' in args and (args['mfr'] or '') != (row.get('mfr') or ''):
                    set_mfr(row, args['mfr'])
                for field in ROW_LINKS:
                    if args.get(field) is not None:
                        row[field] = args[field]
                return {'key': key, 'item': row.get('item')}
    else:
        key = alloc_id(doc, 'bom')
    _observe(doc, key)
    if 'item' in args and args['item'] is not None:
        item = args['item']
    else:
        item = 1 + max([r.get('item') or 0 for r in doc.bom] or [0])
    row = _row_from_args(args, key, item)
    for field in ROW_LINKS:
        if args.get(field) is not None:
            row[field] = args[field]
    doc.bom.append(row)
    return {'key': key, 'item': item}


def _bom_row_by_key(doc, key):
    for row in doc.bom:
        if row.get('key') == key:
            return row
    raise ValueError('no BOM row %r' % key)


def _cmd_edit_bom_row(doc, args):
    """Only MFR P/N is typed on a drawing (ADR-134); every other cell is locked to the part file."""
    from .bomlink import refuse_locked, set_mfr
    refuse_locked(args)
    row = _bom_row_by_key(doc, args.get('key'))
    if 'mfr' in args:
        set_mfr(row, args['mfr'])
    for field in ('thumbnail', 'component'):
        if field in args:
            row[field] = args[field]
    return {'key': row.get('key'), 'item': row.get('item'), 'mfr': row.get('mfr') or '',
            'mfr_edited': bool(row.get('mfr_edited'))}


def _cmd_reset_bom_mfr(doc, args):
    from .bomlink import reset_mfr
    row = _bom_row_by_key(doc, args.get('key'))
    reset_mfr(row)
    return {'key': row.get('key'), 'mfr': row.get('mfr') or '', 'mfr_edited': False}


def _cmd_refresh_bom(doc, args):
    """Locked cells from the model again (ADR-134). components: the same records bom_from_components takes."""
    from .bomlink import refresh
    from .callouts import rollup_components
    rows, _targets = rollup_components(args.get('components') or [])
    report = refresh(doc, rows)
    if report['added'] and bom_regions(doc):
        report['added_sheets'] = _continue_bom_sheets(doc)
    return report


def _cmd_check_bom_row(doc, args):
    from .bomlink import mark_checked
    return {'checked': mark_checked(doc, args.get('key'), args.get('removed'))}


def _cmd_remove_bom_row(doc, args):
    key = args.get('key')
    for i, row in enumerate(doc.bom):
        if row.get('key') == key:
            del doc.bom[i]
            return {'removed': True, 'key': key}
    return {'removed': False, 'key': key}


def _cmd_renumber(doc, args):
    n = int(args.get('start') or 1)
    items = []
    for row in doc.bom:
        row['item'] = n
        items.append({'key': row.get('key'), 'item': n})
        n += 1
    return {'items': items}


def _take_rows(doc, rows, replace):
    if replace:
        doc.bom = []
    made = []
    for rec in rows:
        item = rec.get('item')
        if item in (None, ''):
            item = None
        else:
            item = _qty(item)
        key = rec.get('key') or None
        result = _cmd_add_bom_row(doc, {
            'key': key,
            'item': item,
            'qty': rec.get('qty', 1),
            'pn': rec.get('pn') or rec.get('part_number') or '',
            'desc': rec.get('desc') or rec.get('description') or '',
            'mfr': rec.get('mfr') or rec.get('mfr_pn') or '',
            'mat': rec.get('mat') or rec.get('material') or '',
            'shown': rec.get('shown', True),
            'thumbnail': rec.get('thumbnail'),
            'component': rec.get('component'),
            'name': rec.get('name'),
            'names': list(rec.get('names') or []) or None,
            'boxes': rec.get('boxes') or None,
            'mat_default': rec.get('mat_default') or None,
            'sub': rec.get('sub') or None,
        })
        made.append(result)
    return {'count': len(made), 'rows': made}


def _cmd_load_components(doc, args):
    rows = []
    for rec in args.get('components') or []:
        rows.append({
            'key': rec.get('key'),
            'item': rec.get('item'),
            'qty': rec.get('qty', 1),
            'pn': rec.get('part_number', rec.get('pn', '')),
            'desc': rec.get('description', rec.get('desc', '')),
            'mfr': rec.get('mfr_pn', rec.get('mfr', '')),
            'mat': rec.get('material', rec.get('mat', '')),
            'shown': rec.get('shown', True),
            'thumbnail': rec.get('thumbnail'),
            'component': rec.get('component', rec.get('entity_token')),
        })
    return _take_rows(doc, rows, bool(args.get('replace', True)))


def _upsert(doc, sheet_id, kind, id_, fields, required):
    sheet_index, sheet = sheet_by_id(doc, sheet_id)
    del sheet_index
    if id_:
        owner, el = find_element(doc, id_)
        if el is not None:
            if el.get('type') not in (None, kind):
                raise ValueError('id %r is a %s, not a %s' % (id_, el.get('type'), kind))
            if owner is not sheet:
                owner['elements'].remove(el)
                sheet['elements'].append(el)
            el['type'] = kind
            el.update(fields)
            return el
    else:
        id_ = alloc_id(doc, kind[:4] or 'el')
    missing = [name for name in required if name not in fields]
    if missing:
        raise ValueError('%s is required' % missing[0])
    _observe(doc, id_)
    el = {'id': id_, 'type': kind}
    el.update(fields)
    sheet['elements'].append(el)
    return el


def _bom_fields(args, existing):
    fields = {}
    if 'anchor' in args and args['anchor'] is not None:
        if args['anchor'] not in BOM_ANCHORS:
            raise ValueError('anchor must be one of %s' % ', '.join(BOM_ANCHORS))
        fields['anchor'] = args['anchor']
    for key in ('x1', 'ytop', 'max_height', 'text_h'):
        if key in args and args[key] is not None:
            fields[key] = float(args[key])
    if 'colw' in args and args['colw'] is not None:
        from .canvas import BOM_HEADS
        fields['colw'] = [float(c) for c in args['colw']]
        if len(fields['colw']) != len(BOM_HEADS):
            raise ValueError('colw needs %d widths, one per BOM column' % len(BOM_HEADS))
    if 'max_height' in fields and fields['max_height'] <= 0:
        raise ValueError('max_height must be greater than 0')
    if existing is None:
        if 'anchor' not in fields:
            fields['anchor'] = 'free' if ('x1' in fields or 'ytop' in fields) else 'bottom_left'
        if fields['anchor'] == 'free':
            for key in ('x1', 'ytop', 'max_height'):
                if key not in fields:
                    raise ValueError('%s is required for a free table' % key)
    elif fields.get('anchor') == 'free' or ('anchor' not in fields and ('x1' in fields or 'ytop' in fields)):
        # Dragging a piece makes it free; keep its height limit.
        fields['anchor'] = 'free'
        if not existing.get('max_height') and 'max_height' not in fields:
            raise ValueError('max_height is required when a table becomes free')
    return fields


def _cmd_place_bom(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    el = _upsert(doc, sheet_id, 'bom', args.get('id'), _bom_fields(args, existing), ())
    layout = bom_layout(doc)
    segment = next(seg for seg in layout['segments'] if seg['id'] == el['id'])
    return {'id': el['id'], 'segment': segment, 'overflow': layout['overflow']}


def _cmd_move_bom(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_bom(doc, args)


def _delete_element(doc, element_id, kind):
    for sheet in doc.sheets:
        elements = sheet.get('elements') or []
        for i, el in enumerate(elements):
            if el.get('id') == element_id and el.get('type') == kind:
                del elements[i]
                return {'removed': True, 'id': element_id}
    return {'removed': False, 'id': element_id}


def _cmd_remove_bom(doc, args):
    return _delete_element(doc, args.get('id'), 'bom')


def _cmd_layout(doc, args):
    return bom_layout(doc)


def _num_fields(args, names):
    out = {}
    for name in names:
        if name in args and args[name] is not None:
            out[name] = float(args[name])
    return out


def _cmd_place_balloon(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'ax', 'ay'))
    if 'bom_key' in args and args['bom_key'] is not None:
        fields['bom_key'] = args['bom_key']
    if args.get('view'):
        fields['view'] = args['view']
    if 'auto' in args and args['auto'] is not None:
        fields['auto'] = bool(args['auto'])
    if 'link' in args:
        fields['link'] = _balloon_link(args['link'])
    if existing is None and 'bom_key' not in fields:
        raise ValueError('bom_key is required')
    el = _upsert(doc, sheet_id, 'balloon', args.get('id'), fields, ('x', 'y', 'ax', 'ay', 'bom_key'))
    if 'ax' in fields or 'link' in fields:
        el.pop('off', None)             # its leader points somewhere else now (partpick.rejoin)
    owner, _el = find_element(doc, el['id'])
    _bind_points(doc, owner, el, args, ('a', 'ax', 'ay'))
    return {'id': el['id'], 'bom_key': el.get('bom_key'), 'item': item_of(doc, el.get('bom_key'))}


def _balloon_link(link):
    """A balloon's part link (ADR-131): {view, solid, u, v}, the point on the part in the view's model mm
    without its explode move; None unlinks the balloon (its tip stays where it is)."""
    if link is None:
        return None
    try:
        out = {'view': str(link['view']), 'solid': int(link['solid']),
               'u': float(link['u']), 'v': float(link['v'])}
    except (KeyError, TypeError, ValueError):
        raise ValueError('a balloon link needs view, solid, u and v')
    if out['solid'] < 0 or not all(math.isfinite(out[k]) for k in ('u', 'v')):
        raise ValueError('bad balloon link')
    return out


def _cmd_bom_from_components(doc, args):
    """One BOM row per part, then the table. Default anchor is the bottom-left corner."""
    from .callouts import rollup_components
    rows, _targets = rollup_components(args.get('components') or [])
    loaded = _take_rows(doc, rows, bool(args.get('replace', True)))
    sheet_id = args.get('sheet')
    if not sheet_id:
        return loaded
    anchor = args.get('anchor') or 'bottom_left'
    if anchor not in ('bottom_left', 'above_title'):
        raise ValueError('anchor must be bottom_left or above_title')
    place = {'id': args.get('id') or 'bom', 'sheet': sheet_id, 'anchor': anchor}
    if args.get('continue_sheets'):
        room = _room_below_views(doc, sheet_id, anchor)
        if room is not None:
            place['max_height'] = room
        if args.get('max_height') is not None:
            place['max_height'] = float(args['max_height'])
    placed = _cmd_place_bom(doc, place)
    loaded['id'] = placed['id']
    loaded['anchor'] = anchor
    loaded['segment'] = placed['segment']
    if args.get('continue_sheets'):
        loaded['added_sheets'] = _continue_bom_sheets(doc)
        loaded['overflow'] = bom_layout(doc)['overflow']
    return loaded


BOM_GAP = 4.0


def _room_below_views(doc, sheet_id, anchor):
    """Height a bottom-left BOM may grow on this sheet before it reaches a view frame above it, or None when no
    view sits over it. Only the bottom-left anchor is limited."""
    from .canvas import BOM_COLS_COMPACT
    from .model import FRAME_MARGIN
    if anchor != 'bottom_left':
        return None
    _index, sheet = sheet_by_id(doc, sheet_id)
    x0, x1 = FRAME_MARGIN, FRAME_MARGIN + sum(BOM_COLS_COMPACT)
    floors = [float(el['y']) for el in sheet.get('elements') or []
              if el.get('type') == 'view' and float(el['x']) < x1 and float(el['x']) + float(el['w']) > x0]
    if not floors:
        return None
    return max(min(floors) - FRAME_MARGIN - BOM_GAP, 1.0)


def take_new_words(doc):
    """This version's words from here on (`savedwords`). A parts list that takes more room by it goes on on another sheet."""
    fitted = not bom_layout(doc)['overflow']
    doc.words = {}
    if fitted:
        _continue_bom_sheets(doc)


def _continue_bom_sheets(doc):
    """While rows do not fit, add a sheet holding two BOM columns from the top (left and right; one when the sheet
    is too narrow for two). Returns the ids of the sheets added. Stops when a new sheet takes no row."""
    from .canvas import BOM_COLS
    from .layoutcheck import keepouts
    from .model import FRAME_MARGIN
    added = []
    while bom_layout(doc)['overflow']:
        before = len(bom_layout(doc)['overflow'])
        sheet_id = _cmd_add_sheet(doc, {})['id']
        spec = size_of(doc, doc.sheets[-1].get('size') or 'B')
        width, height = float(spec['width']), float(spec['height'])
        # A column that shares any width with the sheet's title strip (or a saved format's blocks) stops above it.
        blocks = [rect for _name, rect in keepouts(doc, doc.sheets[-1], len(doc.sheets) - 1, width, height)]
        table_w = sum(BOM_COLS)
        columns = [FRAME_MARGIN + table_w]
        if width - FRAME_MARGIN - table_w >= columns[0]:
            columns.append(width - FRAME_MARGIN)
        for x1 in columns:
            room = height - 2 * FRAME_MARGIN
            tops = [r[3] for r in blocks if x1 > r[0] and x1 - table_w < r[2]]
            if tops:
                room -= max(tops) - FRAME_MARGIN + BOM_GAP
            _cmd_place_bom(doc, {'sheet': sheet_id, 'anchor': 'free', 'x1': x1,
                                 'ytop': height - FRAME_MARGIN, 'max_height': room})
        added.append(sheet_id)
        if len(bom_layout(doc)['overflow']) >= before:
            break
    return added


def _view_by_id(sheet, view_id):
    for el in sheet.get('elements') or []:
        if el.get('type') == 'view' and el.get('id') == view_id:
            return el
    return None


def _trimetric_view(sheet):
    views = [el for el in (sheet.get('elements') or []) if el.get('type') == 'view']
    for el in views:
        label = '%s %s' % (el.get('label') or '', el.get('id') or '')
        if 'trimetric' in label.lower():
            return el
    return None


def _balloon_blockers(doc, sheet, view):
    """Rectangles balloons must stay clear of, including every view frame."""
    from .layoutcheck import bom_rect, keepouts
    spec = size_of(doc, sheet.get('size') or 'B')
    index = next((i for i, s in enumerate(doc.sheets) if s is sheet), 0)
    rects = [rect for _name, rect in keepouts(doc, sheet, index, float(spec['width']), float(spec['height']))]
    for seg in bom_layout(doc)['segments']:
        if seg.get('sheet') != sheet.get('id') or not seg.get('rows'):
            continue
        rects.append(bom_rect(seg))
    for el in sheet.get('elements') or []:
        if el.get('type') == 'view':
            rects.append((float(el['x']), float(el['y']),
                          float(el['x']) + float(el['w']), float(el['y']) + float(el['h'])))
            # its SCALE / SECTION caption too, so no balloon sits on the words
            from .layoutcheck import caption_box
            cap = caption_box(doc, sheet, el)
            if cap:
                rects.append(cap)
        elif el.get('type') == 'balloon' and view is not None and not (el.get('auto') and el.get('view') == view.get('id')):
            # the ones on other views, and the engineer's own (ADR-292); a single bubble looks at them itself (view None)
            from .layoutcheck import element_box
            rects.append(element_box(doc, el))
        elif el.get('type') in ('dim', 'hole'):
            # dimensions and hole callouts placed first keep their place (ADR-121)
            from .layoutcheck import element_box
            box = element_box(doc, el)
            if box:
                rects.append(box)
    return rects


def _view_outline(doc, sheet, view):
    """The outline round a view's lines on the sheet (callouts.hull), or None while it has none."""
    from .annotate import scale_value
    from .autodraft import view_transform
    from .callouts import hull
    from .viewsheet import view_geometry
    geom = view_geometry(view.get('geom'))
    if geom is None:
        return None
    shown = resolved_view(doc, sheet, view)
    to_sheet = view_transform(shown, geom, float(scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0))
    pts = []
    for line in geom.get('lines') or []:
        if line.get('kind') in ('circle', 'arc', 'ellipse'):
            (u, v), rx = line['c'], line.get('rx') or line.get('r') or 0.0
            r = max(rx, line.get('ry') or 0.0)
            pts += [(u + r * math.cos(k * math.pi / 6), v + r * math.sin(k * math.pi / 6)) for k in range(12)]
        else:
            pts += line.get('pts') or []
    outline = hull([to_sheet(float(u), float(v)) for u, v in pts])
    return outline if len(outline) > 2 else None


def _settled(doc, sheet, view, placements, radius, own, only=None):
    """`callouts.settle` for balloons of `view` at `placements`. own: the engineer's balloons on that view."""
    from .callouts import CLEAR, settle
    from .layoutcheck import caption_box
    from .partpick import balloon_tip
    spec = size_of(doc, sheet.get('size') or 'B')
    x, y = float(view['x']), float(view['y'])
    return settle(placements, caption_box(doc, sheet, view), _balloon_blockers(doc, sheet, view),
                  (float(spec['width']), float(spec['height'])), max(CLEAR, radius + 1.2),
                  (x, y, x + float(view['w']), y + float(view['h'])), _view_outline(doc, sheet, view),
                  [(float(b['x']), float(b['y'])) + tuple(balloon_tip(doc, b)) for b in own], only)


def make_room(doc, view_id, ids):
    """The program's balloons `ids` of a view that are on another balloon or its line, because no spot was free for them: each gets
    a clean place, and its neighbors move for it (ADR-345). The engineer's stay. doc: a DrawingDocument."""
    from .callouts import _through, crosses
    from .canvas import balloon_radius
    from .partpick import balloon_tip
    sheet, view = find_element(doc, view_id)
    all_ = [b for b in sheet.get('elements') or [] if b.get('type') == 'balloon' and b.get('view') == view_id and not b.get('off')]
    ours = [b for b in all_ if b.get('auto') and not b.get('by_hand')]
    own = [b for b in all_ if b not in ours]
    at = {b['id']: (float(b['x']), float(b['y'])) + tuple(balloon_tip(doc, b)) for b in all_}
    size = {b['id']: balloon_radius(item_of(doc, b.get('bom_key')) or '') for b in all_}

    def bad(b):
        p, r = at[b['id']], size[b['id']]
        return any(math.hypot(p[0] - q[0], p[1] - q[1]) < r + size[k] or _through(p, q, size[k]) or _through(q, p, r) or crosses(p[:2], p[2:], q[:2], q[2:])
                   for k, q in at.items() if k != b['id'])
    only = [i for i, b in enumerate(ours) if b['id'] in ids and bad(b)]
    if only:
        for b, p in zip(ours, _settled(doc, sheet, view, [at[b['id']] for b in ours], max(size.values()), own, only)):
            if p != at[b['id']]:
                b['x'], b['y'] = round(p[0], 4), round(p[1], 4)


def _cmd_auto_balloons(doc, args):
    """Leaders on one view. Item numbers are the BOM item numbers."""
    from .callouts import LAYOUTS, layout_balloons, rollup_components
    sheet_id = args.get('sheet')
    if not sheet_id and doc.sheets:
        sheet_id = doc.sheets[0].get('id')
    _index, sheet = sheet_by_id(doc, sheet_id)
    del _index
    view = _view_by_id(sheet, args.get('view')) if args.get('view') else _trimetric_view(sheet)
    if view is None:
        raise ValueError('no view to balloon; pass view (default is the trimetric view)')
    pattern = args.get('layout') or 'square'
    if pattern not in LAYOUTS:
        raise ValueError('layout must be one of %s' % ', '.join(LAYOUTS))
    ignore = True if args.get('ignore_multiple') is None else bool(args.get('ignore_multiple'))
    reverse = bool(args.get('reverse'))
    magnetic = bool(args.get('magnetic')) and pattern != 'circular'
    rows = [row for row in doc.bom if row.get('shown', True)]
    _rolled, targets = rollup_components(args.get('components') or [])
    del _rolled
    if args.get('tips'):            # {BOM row key: {'x', 'y'}}: read from the view itself
        targets = {key: [{'x': float(t['x']), 'y': float(t['y'])}] for key, t in args['tips'].items()}
    jobs = []
    skip = bool(args.get('skip_untargeted'))
    for row in rows:
        tips = list(targets.get(row.get('key')) or [None])
        if skip:
            tips = [tip for tip in tips if tip is not None]
        if ignore:
            tips = tips[:1] if skip else (tips[:1] or [None])
        for index, tip in enumerate(tips):
            jobs.append((row, tip, index))
    frame = (float(view['x']), float(view['y']), float(view['w']), float(view['h']))
    spec = size_of(doc, sheet.get('size') or 'B')
    from .canvas import balloon_radius
    radius = max([balloon_radius(row.get('item')) for row, _tip, _i in jobs] or [0.0])
    placements, lines = layout_balloons(
        frame, [tip for _row, tip, _i in jobs], pattern, reverse,
        _balloon_blockers(doc, sheet, view), (float(spec['width']), float(spec['height'])), magnetic, radius)
    if not magnetic:
        own = [el for el in sheet.get('elements') or [] if el.get('type') == 'balloon' and el.get('view') == view.get('id') and not el.get('auto')]
        placements = _settled(doc, sheet, view, placements, radius, own)
    kept = []
    for el in sheet.get('elements') or []:
        if el.get('auto') and el.get('view') == view.get('id') and el.get('type') in ('balloon', 'magline'):
            continue
        kept.append(el)
    sheet['elements'] = kept
    made = []
    for (row, _tip, index), (x, y, ax, ay) in zip(jobs, placements):
        bid = 'ab-%s-%s-%d' % (view.get('id'), row.get('key'), index)
        bid = bid.replace(':', '-')
        result = _cmd_place_balloon(doc, {
            'id': bid, 'sheet': sheet_id, 'bom_key': row.get('key'),
            'x': x, 'y': y, 'ax': ax, 'ay': ay, 'view': view.get('id'), 'auto': True,
        })
        made.append(result)
    mag_ids = []
    for n, (x1, y1, x2, y2) in enumerate(lines):
        mid = 'mag-%s-%d' % (view.get('id'), n)
        _upsert(doc, sheet_id, 'magline', mid, {
            'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2, 'view': view.get('id'), 'auto': True,
        }, ('x1', 'y1', 'x2', 'y2'))
        mag_ids.append(mid)
    return {
        'view': view.get('id'),
        'layout': pattern,
        'reverse': reverse,
        'ignore_multiple': ignore,
        'magnetic': magnetic,
        'balloons': made,
        'lines': mag_ids,
    }


def _cmd_move_balloon(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    _sheet, el = find_element(doc, args['id'])
    at = el and (el.get('x'), el.get('y'))
    out = _cmd_place_balloon(doc, args)
    _sheet, el = find_element(doc, args['id'])
    if at and at != (el.get('x'), el.get('y')):
        el['by_hand'] = True            # the engineer chose this spot: the bubble stays with its part (partpick.rejoin)
    return out


def _cmd_delete_balloon(doc, args):
    return _delete_element(doc, args.get('id'), 'balloon')


def _cmd_add_note(doc, args):
    key = args.get('key')
    text = args.get('text') or ''
    if key:
        for note in doc.notes:
            if note.get('key') == key:
                note['text'] = text
                return {'key': key, 'number': note_number(doc, key)}
    else:
        key = alloc_id(doc, 'note')
    _observe(doc, key)
    note = {'key': key, 'text': text}
    where = args.get('sheet')
    if where:
        sheet = next((s for s in doc.sheets if s.get('id') == where), None)
        if sheet is None:
            raise ValueError('no sheet %r' % (where,))
        if where != home_sheet(doc):
            note['sheet'] = where
    doc.notes.append(note)
    if where and not any(el.get('type') == 'notes' for el in sheet.get('elements') or []):
        from .weldment import notes_spot
        _cmd_place_notes(doc, dict(notes_spot(doc, sheet), sheet=where))
    _raise_notes(doc)
    return {'key': key, 'number': note_number(doc, key)}


def _raise_notes(doc):
    """A notes block that grew past the bottom border moves up just enough."""
    from .model import FRAME_MARGIN
    from .weldment import _notes_height
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'notes':
                need = FRAME_MARGIN + 2.0 + _notes_height(doc, float(el.get('width') or 136), sheet)
                if float(el['y']) < need:
                    el['y'] = round(need, 3)


def _cmd_edit_note(doc, args):
    key = args.get('key')
    for note in doc.notes:
        if note.get('key') == key:
            note['text'] = args.get('text') or ''
            if note.pop('processes', None):         # the engineer typed over the words: read the steps again
                note['processes'] = split_steps(note['text'])
            _raise_notes(doc)
            return {'key': key, 'number': note_number(doc, key)}
    raise ValueError('no note %r' % key)


def _cmd_delete_note(doc, args):
    key = args.get('key')
    for i, note in enumerate(doc.notes):
        if note.get('key') == key:
            del doc.notes[i]
            where = note.get('sheet')
            for sheet in doc.sheets:        # its flags go with it, and so does the block of a sheet's last own note
                drop = ('notes',) if where and sheet.get('id') == where and not any(
                    n.get('sheet') == where for n in doc.notes) else ()
                sheet['elements'] = [e for e in sheet.get('elements') or [] if e.get('type') not in drop
                                     and not (e.get('type') == 'note_flag' and e.get('note_key') == key)]
            return {'removed': True, 'key': key}
    return {'removed': False, 'key': key}


def _cmd_set_process(doc, args):
    """The process note (ADR-166). A drawing with no notes block gets one on its first sheet, where part notes go.
    processes: the steps ticked, each kept on its own beside the printed words (ADR-314, `model.process_steps`).
    confirm: the engineer said so; the first drawing of a part asks until then (ADR-221, `model.process_open`)."""
    steps = [s for s in (' '.join(str(p).split()) for p in args.get('processes') or []) if s]
    if steps:
        args = dict(args, text=', '.join(steps))
    text = ' '.join(str(args.get('text') or '').split())
    if args.get('confirm') and text:
        doc.properties['process_confirmed'] = True
    if re.fullmatch(r'PROCESS(ES)?\s*:?', text, re.I):
        text = ''
    if text and not re.match(r'PROCESS(ES)?\b', text, re.I):
        text = PROCESS_PREFIX + text
    note = process_note(doc)
    if not text:
        return _cmd_delete_note(doc, {'key': note['key']}) if note else {'removed': False, 'key': None}
    out = _cmd_edit_note(doc, {'key': note['key'], 'text': text}) if note else _cmd_add_note(doc, {'text': text})
    if not any(el.get('type') == 'notes' for sh in doc.sheets for el in sh.get('elements') or []):
        _cmd_place_notes(doc, {'sheet': doc.sheets[0]['id'], 'x': 14.0, 'y': 62.0, 'width': 128.0})
    process_note(doc)['processes'] = steps or split_steps(text)
    return out


def _cmd_place_notes(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'width', 'text_h'))
    el = _upsert(doc, sheet_id, 'notes', args.get('id'), fields, ('x', 'y'))
    return {'id': el['id']}


def _cmd_move_notes(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_notes(doc, args)


def _cmd_delete_notes(doc, args):
    return _delete_element(doc, args.get('id'), 'notes')


def _cmd_place_flag(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'ax', 'ay'))
    if 'note_key' in args and args['note_key'] is not None:
        fields['note_key'] = args['note_key']
    if existing is None and 'note_key' not in fields:
        raise ValueError('note_key is required')
    el = _upsert(doc, sheet_id, 'note_flag', args.get('id'), fields, ('x', 'y', 'ax', 'ay', 'note_key'))
    owner, _el = find_element(doc, el['id'])
    _bind_points(doc, owner, el, args, ('a', 'ax', 'ay'))
    return {'id': el['id'], 'note_key': el.get('note_key'), 'number': note_number(doc, el.get('note_key'))}


def _cmd_move_flag(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_flag(doc, args)


def _cmd_delete_flag(doc, args):
    return _delete_element(doc, args.get('id'), 'note_flag')


def _cmd_place_text_note(doc, args):
    """A rich-text note (ADR-141): paras (or plain text), x, y its top left, width (wrap, 0 none), h (text height),
    and an optional leader tip ax, ay that is snapped to the view's edges and tied to the model."""
    from .richtext import DEFAULT_H, H_RANGE, normalize_paras, plain_text
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'width', 'ax', 'ay'))
    if args.get('h') is not None:
        h = float(args['h'])
        if not H_RANGE[0] <= h <= H_RANGE[1]:
            raise ValueError('text height must be %g to %g mm' % H_RANGE)
        fields['h'] = h
    if 'paras' in args or 'text' in args or existing is None:
        fields['paras'] = normalize_paras(args.get('paras'), args.get('text'))
    el = _upsert(doc, sheet_id, 'text_note', args.get('id'), fields, ('x', 'y', 'paras'))
    el.setdefault('h', DEFAULT_H)
    if args.get('leader') is False:
        for key in ('ax', 'ay', 'anchors', 'bind'):
            el.pop(key, None)
    owner, _el = find_element(doc, el['id'])
    if el.get('ax') is not None:
        _bind_points(doc, owner, el, args, ('a', 'ax', 'ay'))
    return {'id': el['id'], 'text': plain_text(el['paras']), 'tied': bool(el.get('anchors'))}


def _cmd_move_text_note(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_text_note(doc, args)


def _cmd_delete_text_note(doc, args):
    return _delete_element(doc, args.get('id'), 'text_note')


def _cmd_place_view(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'w', 'h'))
    if 'label' in args and args['label'] is not None:
        fields['label'] = args['label']
    if 'scale' in args:
        fields['scale'] = _scale_text(args['scale'])
    if 'kind' in args and args['kind'] is not None:
        if args['kind'] not in VIEW_KINDS:
            raise ValueError('view kind must be one of %s' % ', '.join(VIEW_KINDS))
        if args['kind'] == 'detail' and (existing is None or existing.get('kind') != 'detail'):
            raise ValueError('a detail view is added with add_detail_view (SOLIDWORKS Detail View options)')
        fields['kind'] = args['kind']
    if 'letter' in args:
        fields['letter'] = (str(args['letter']).strip().upper() or None) if args['letter'] is not None else None
    if 'show_label' in args and args['show_label'] is not None:
        fields['show_label'] = bool(args['show_label'])
    if 'components' in args:
        fields['components'] = list(args['components'] or [])
    kind = args.get('kind') or (existing or {}).get('kind')
    if kind == 'exploded':
        # An exploded view (ADR-123): the planner's moves and smart lines for one variant, the direction it looks
        # from, which smart lines it shows, and the engineer's hand lines. Its lines are drawn from the model.
        from .exploded import LINE_MODES
        from .project import is_view_name
        if args.get('view') is not None:
            if not is_view_name(args['view']):
                raise ValueError('view must be a standard view or a direction name')
            fields['view'] = args['view']
        if args.get('explode') is not None:
            ex = args['explode']
            if not isinstance(ex, dict) or not isinstance(ex.get('moves'), dict) or not ex.get('step'):
                raise ValueError("explode must be {'variant', 'moves', 'step', ...} from the explode planner")
            fields['explode'] = ex
            if 'label' not in fields and ex.get('label'):
                fields['label'] = str(ex['label'])
        if args.get('explode_lines') is not None:
            if args['explode_lines'] not in LINE_MODES:
                raise ValueError('explode_lines must be one of %s' % ', '.join(LINE_MODES))
            fields['explode_lines'] = args['explode_lines']
    if kind == 'section':
        # A section view is linked: its parent view and cut line (sheet mm on the parent), never a frozen picture
        # (ADR-114). Its lines and hatch are cut from the model (ADR-117); flip turns the arrows round.
        if args.get('parent') is not None:
            _ps, pel = find_element(doc, args['parent'])
            if pel is None or pel.get('type') != 'view' or args['parent'] == args.get('id'):
                raise ValueError('parent must be another view id')
            fields['parent'] = args['parent']
        if args.get('cut') is not None:
            cut = [[float(p[0]), float(p[1])] for p in args['cut']]
            if len(cut) < 2:
                raise ValueError('cut is a line of 2 or more points, sheet mm on the parent view')
            fields['cut'] = cut
        if args.get('real_threads') is not None:
            fields['real_threads'] = bool(args['real_threads'])
        if args.get('flip') is not None:
            fields['flip'] = bool(args['flip'])
        if 'mark' in args:
            # The cut line's look on the parent: arrow size, letter height, line style (ADR-140).
            from .section import normalize_mark
            mark = dict((existing or {}).get('mark') or {}, **(args['mark'] or {})) if args['mark'] else {}
            fields['mark'] = normalize_mark(mark) or None
    if args.get('style') is not None or args.get('quality') is not None:
        style, quality = _check_display(args)
        for field, value in (('style', style), ('quality', quality)):
            if args.get(field) is not None:
                fields[field] = value
    if existing is None and args.get('quality') is None:
        # A new view starts at the drawing's View quality (ADR-077); absent means high.
        from .engines import DEFAULT_DISPLAY, default_quality
        quality = default_quality(doc.properties)
        if quality != DEFAULT_DISPLAY['quality']:
            fields['quality'] = quality
    if 'link' in args:
        fields['link'] = _view_link(doc, args.get('id'), args['link'])
    if 'geom' in args:
        # Key of the view's lines in sheet2d.viewsheet. The lines are not in the
        # drawing dict; the drawing file keeps them in its views table.
        fields['geom'] = str(args['geom']) if args['geom'] else None
    el = _upsert(doc, sheet_id, 'view', args.get('id'), fields, ('x', 'y', 'w', 'h'))
    el.setdefault('kind', 'standard')
    if el['kind'] == 'section' and not el.get('geom'):
        el['geom'] = 'section:%s' % el['id']  # its lines, cut from the model (ADR-117)
    if el['kind'] == 'exploded' and not el.get('geom'):
        el['geom'] = 'exploded:%s' % el['id']  # its lines, drawn from the model with the parts moved (ADR-123)
    owner, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, owner, el)
    return {'id': el['id'], 'label': el.get('label') or '', 'caption': caption_lines(shown, sheet_scale(doc, owner))}


def _exploded_view(doc, args):
    _sheet, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'view' or el.get('kind') != 'exploded':
        raise ValueError('id must be an exploded view')
    return el


def _cmd_add_explode_line(doc, args):
    from .exploded import add_hand_line
    el = _exploded_view(doc, args)
    a, b = args.get('a'), args.get('b')
    if not a or not b:
        raise ValueError('a and b (sheet mm) are required')
    return {'id': el['id'], 'index': add_hand_line(doc, el, a, b), 'count': len(el.get('sketch') or [])}


def _cmd_delete_explode_line(doc, args):
    el = _exploded_view(doc, args)
    sketch = el.get('sketch') or []
    index = int(args.get('index', -1))
    if not 0 <= index < len(sketch):
        raise ValueError('no hand-drawn explode line %d' % index)
    del sketch[index]
    return {'id': el['id'], 'count': len(sketch)}


def _cmd_explode_lines_to_hand(doc, args):
    from .exploded import lines_to_hand
    el = _exploded_view(doc, args)
    return {'id': el['id'], 'copied': lines_to_hand(el), 'count': len(el.get('sketch') or [])}


def _cmd_move_view(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_view(doc, args)


def _view_link(doc, view_id, link):
    """A projected view's link (SPEC "Views"): {'parent', 'side', 'linked'}; None frees the view."""
    from .viewsheet import FREE_LINK, LINK_SIDES
    if link is None:
        return dict(FREE_LINK)
    if not isinstance(link, dict):
        raise ValueError("link must be {'parent', 'side', 'linked'} or null")
    parent = link.get('parent') or None
    side = link.get('side') or None
    if parent is None:
        return dict(FREE_LINK)
    if parent == view_id:
        raise ValueError('a view cannot be its own parent')
    _ps, pel = find_element(doc, parent)
    if pel is None or pel.get('type') != 'view':
        raise ValueError('link parent must be a view id')
    if side not in LINK_SIDES:
        raise ValueError('link side must be one of %s' % ', '.join(LINK_SIDES))
    return {'parent': parent, 'side': side, 'linked': bool(link.get('linked', True))}


def _check_display(args):
    from .engines import check_display
    return check_display(args.get('style'), args.get('quality'))


def _cmd_set_view_style(doc, args):
    """A view's display (ADR-074): mode and quality. A setting left out keeps its value. Its projected views and
    sections take it too (ADR-209)."""
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'view':
        raise ValueError('no view %r' % args.get('id'))
    if el.get('kind') == 'detail':
        raise ValueError('a detail view draws its parent view\'s lines; set the display on the parent')
    from . import family
    family.refuse_driven(doc, el)
    from .engines import display_of
    have = dict(zip(('style', 'quality'), display_of(el)))
    want = {k: (args.get(k) if args.get(k) is not None else have[k]) for k in have}
    style, quality = _check_display(want)
    el['style'], el['quality'] = style, quality
    el.pop('tangent', None)         # a setting of older drawings (ADR-164)
    from .viewsheet import view_geometry
    followed = family.follow_display(doc, el['id'])
    due = [vid for vid in [el['id']] + followed
           if display_of(view_geometry(find_element(doc, vid)[1].get('geom'))) != (style, quality)
           or view_geometry(find_element(doc, vid)[1].get('geom')) is None]
    return {'id': el['id'], 'style': style, 'quality': quality, 'followed': followed, 'redraw': due,
            'update_needed': bool(due)}


def _cmd_delete_view(doc, args):
    """Delete a view. Its projected children stay, as free views (ADR-037)."""
    from .viewsheet import FREE_LINK
    from . import auxview, cutview
    old = find_element(doc, args.get('id'))[1]
    if old is not None and auxview.is_aux(old):         # its callouts and hole places go with it (ADR-305)
        auxview.drop(doc, old)
        return {'removed': True, 'id': old['id'], 'freed': []}
    if cutview.is_cut(old):                             # and so does the callout in a section along a hole (ADR-309)
        cutview.drop(doc, old)
        return {'removed': True, 'id': old['id'], 'freed': []}
    out = _delete_element(doc, args.get('id'), 'view')
    freed = []
    if out['removed']:
        from .anchors import unbind_view
        unbind_view(doc, args.get('id'))
        for sheet in doc.sheets:
            for el in sheet.get('elements') or []:
                if el.get('type') == 'view' and (el.get('link') or {}).get('parent') == args.get('id'):
                    el['link'] = dict(FREE_LINK)
                    freed.append(el['id'])
    out['freed'] = freed
    return out


def _cmd_view_caption(doc, args):
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'view':
        raise ValueError('no view %r' % args.get('id'))
    sc = sheet_scale(doc, owner)
    shown = resolved_view(doc, owner, el)
    return {'id': el['id'], 'sheet_scale': sc, 'caption': caption_lines(shown, sc)}


def _scale_text(value):
    from .annotate import scale_value
    from .viewsheet import scale_label
    if value in (None, '', 'sheet', 'SHEET'):
        return None
    v = scale_value(value)
    if v is None:
        raise ValueError('scale must be a ratio like 1:30 or 2:1, got %r' % (value,))
    return scale_label(v)


def _cmd_set_view_scale(doc, args):
    """A view's scale. Its projected views and sections take it too, on any sheet (ADR-209)."""
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'view':
        raise ValueError('no view %r' % args.get('id'))
    if el.get('kind') == 'detail':
        raise ValueError('a detail view scale is set with add_detail_view')
    from . import family
    from .viewsheet import relayout
    text = _scale_text(args.get('scale'))
    followed = family.set_view_scale(doc, owner, el, text)
    problems = relayout(doc, owner.get('id'))
    shown = resolved_view(doc, owner, el)
    return {'id': el['id'], 'scale': el['scale'], 'followed': followed,
            'caption': caption_lines(shown, sheet_scale(doc, owner)), 'problems': problems}


def _cmd_set_sheet_scale(doc, args):
    """The scale of one sheet (every sheet when none is named): every view on it moves the same number of steps up or
    down the scale list (ADR-209)."""
    text = _scale_text(args.get('scale'))
    if text is None:
        raise ValueError('scale is required')
    sheet_id = args.get('sheet')
    sheets = [sh for sh in doc.sheets if sheet_id in (None, sh.get('id'))]
    if not sheets:
        raise ValueError('no sheet %r' % sheet_id)
    from . import family
    from .viewsheet import relayout
    problems = []
    for sh in sheets:
        family.set_sheet_scale(doc, sh, text)
        problems += relayout(doc, sh.get('id'))
    return {'scale': text, 'problems': problems}


def _cmd_set_view_options(doc, args):
    out = {}
    for key in ('min_line_mm', 'small_feature_mm'):
        if key in args:
            if args[key] in (None, ''):
                doc.properties.pop(key, None)
            else:
                v = float(args[key])
                if v < 0:
                    raise ValueError('%s must be 0 or more' % key)
                doc.properties[key] = v
    if 'small_part_pct' in args:
        from .engines import small_part_pct
        if args['small_part_pct'] in (None, ''):
            doc.properties.pop('small_part_pct', None)
        else:
            doc.properties['small_part_pct'] = small_part_pct(args['small_part_pct'])
    from .engines import small_part_pct
    from .viewsheet import geometry_pct, min_line_mm, small_feature_mm, view_geometry
    out['min_line_mm'] = min_line_mm(doc.properties)
    out['small_feature_mm'] = small_feature_mm(doc.properties)
    pct = small_part_pct(doc.properties.get('small_part_pct'))
    out['small_part_pct'] = pct
    out['update_needed'] = [el['id'] for sheet in doc.sheets for el in sheet.get('elements') or []
                            if el.get('type') == 'view' and el.get('kind') != 'detail'
                            and view_geometry(el.get('geom')) is not None
                            and geometry_pct(view_geometry(el.get('geom'))) != pct]
    return out


def _cmd_set_view_preset(doc, args):
    """What every new view starts at: its quality (ADR-077), and its display mode and scale when set (ADR-177; '' goes
    back to the standard mode and the sheet scale). Views already on the drawing keep theirs, so nothing is redrawn."""
    from .engines import check_display, check_preset, default_quality, engine_for_preset
    preset = check_preset(args.get('preset') or default_quality(doc.properties))
    for key, check in (('style', lambda v: check_display(v)[0]), ('scale', _scale_text)):
        if key in args:
            if args[key]:
                doc.properties['new_view_' + key] = check(args[key])
            else:
                doc.properties.pop('new_view_' + key, None)
    engine, mode, note = engine_for_preset(preset)
    doc.properties['view_preset'] = preset
    return {'preset': preset, 'style': doc.properties.get('new_view_style') or '',
            'scale': doc.properties.get('new_view_scale') or '', 'engine': engine.name, 'mode': mode, 'note': note}


def _owner_sheet(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    return sheet_id, existing


def _no_size_on_3d(doc, sheet_id, args, existing, *points):
    """A new size, or one given new points, is refused on a view that looks along no model axis (ADR-302). The text of a
    size an older drawing has there can still be moved."""
    from .anchors import NO_SIZE, is_pictorial, view_at, view_place, views_of
    if args.get('free') or (existing is not None and 'view' not in args and not any(f in args for p in points for f in p)):
        return
    views = views_of(doc)
    hits = [views[args['view']]] if args.get('view') in views else []
    if not hits:
        _i, sheet = sheet_by_id(doc, sheet_id)
        at = [[float(args[f] if args.get(f) is not None else (existing or {}).get(f, 1e9)) for f in p] for p in points]
        hits = [(sheet, el) for el in (view_at(doc, sheet, x, y, margin=0.5) for x, y in at) if el is not None]
    for sheet, el in hits:
        place = view_place(doc, sheet, el)
        if place is not None and is_pictorial(place):
            raise ValueError(NO_SIZE)


def _cmd_place_dimension(doc, args):
    sheet_id, existing = _owner_sheet(doc, args)
    _no_size_on_3d(doc, sheet_id, args, existing, ('x1', 'y1'), ('x2', 'y2'))
    fields = _num_fields(args, ('x1', 'y1', 'x2', 'y2', 'offset', 'tx', 'ty'))
    if 'orient' in args and args['orient'] is not None:
        if args['orient'] not in ('h', 'v', 'aligned'):
            raise ValueError("orient must be 'h', 'v' or 'aligned'")
        fields['orient'] = args['orient']
    for key in ('value', 'prefix', 'view'):
        if key in args:
            fields[key] = args[key]
    if 'decimals' in args:
        fields['decimals'] = None if args['decimals'] is None else int(args['decimals'])
    if 'tol' in args:
        fields['tol'] = normalize_tol(args['tol'])
    if args.get('alt_units') is not None:
        from .units import units_of
        fields['alt_units'] = units_of(args['alt_units'])
    if 'alt_decimals' in args:
        fields['alt_decimals'] = None if args['alt_decimals'] is None else int(args['alt_decimals'])
    el = _upsert(doc, sheet_id, 'dim', args.get('id'), fields, ('x1', 'y1', 'x2', 'y2'))
    owner, _el = find_element(doc, el['id'])
    _bind_points(doc, owner, el, args, ('p1', 'x1', 'y1'), ('p2', 'x2', 'y2'))
    return {'id': el['id'], 'text': dimension_text(doc, owner, el), 'tol': el.get('tol')}


def _bind_points(doc, sheet, el, args, *points):
    """Tie an annotation to the view it points at (ADR-135): each attach point given in args is snapped to the
    view's lines and kept in model units, so it follows the view's moves, scale and model changes."""
    from .anchors import bind
    given = [key for key, fx, fy in points if fx in args or fy in args]
    if args.get('free'):
        el.pop('bind', None)
        el.pop('anchors', None)
        return
    if given or el.get('bind') or 'view' in args:
        bind(doc, sheet, el, given=given, view_id=args.get('view'), plain=bool(args.get('exact')))
    else:
        from .anchors import _snapshot, view_place, views_of
        # Text moved only: the sheet fields are new spots on the same view placement.
        hit = views_of(doc).get((el.get('bind') or {}).get('view'))
        place = view_place(doc, hit[0], hit[1]) if hit else None
        if place is not None:
            el['bind'] = _snapshot(place)


def _cmd_move_dimension(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_dimension(doc, args)


def _cmd_delete_dimension(doc, args):
    return _delete_element(doc, args.get('id'), 'dim')


def _cmd_place_hole(doc, args):
    sheet_id, existing = _owner_sheet(doc, args)
    _no_size_on_3d(doc, sheet_id, args, existing, ('ax', 'ay'))
    fields = _num_fields(args, ('x', 'y', 'ax', 'ay'))
    for key in ('dia', 'thread', 'tap_drill', 'depth', 'thread_depth', 'drill_depth', 'extra', 'view'):
        if key in args:
            fields[key] = args[key]
    if 'count' in args:
        fields['count'] = int(args['count'] or 1)
    if 'tol' in args:
        fields['tol'] = normalize_tol(args['tol'])
    if existing is None and not (fields.get('dia') not in (None, '') or fields.get('thread')):
        raise ValueError('dia or thread is required')
    el = _upsert(doc, sheet_id, 'hole', args.get('id'), fields, ('x', 'y', 'ax', 'ay'))
    owner, _el = find_element(doc, el['id'])
    _bind_points(doc, owner, el, args, ('a', 'ax', 'ay'))
    return {'id': el['id'], 'lines': hole_lines(doc, el)}


def _cmd_move_hole(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_hole(doc, args)


def _cmd_delete_hole(doc, args):
    return _delete_element(doc, args.get('id'), 'hole')


def _cmd_set_tiers(doc, args):
    if args.get('clear'):
        doc.properties['tol_tiers'] = None
        doc.properties['tol_angle'] = None
    else:
        if args.get('tiers') is not None:
            doc.properties['tol_tiers'] = normalize_tiers(args['tiers'])
        if 'angle' in args:
            a = args['angle']
            if a not in (None, '') and float(a) <= 0:
                raise ValueError('angle must be greater than 0')
            doc.properties['tol_angle'] = None if a in (None, '') else float(a)
    props = props_with_process(doc)
    return {'tiers': block_tiers(props), 'text': block_text(props)}


def _used_letters(doc, skip=None):
    out = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'view' and el.get('letter') and el.get('id') != skip:
                out.append(el['letter'])
    return out


def _cmd_add_detail(doc, args):
    existing_sheet, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    if existing is not None and existing.get('type') != 'view':
        raise ValueError('id %r is a %s, not a view' % (args.get('id'), existing.get('type')))
    sheet_id = args.get('sheet') or (existing_sheet.get('id') if existing_sheet else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    parent = args.get('parent') or (existing or {}).get('parent')
    _ps, pel = find_element(doc, parent)
    if pel is None or pel.get('type') != 'view':
        raise ValueError('parent must be a view id')
    fields = _num_fields(args, ('x', 'y', 'w', 'h'))
    fields['kind'] = 'detail'
    fields['parent'] = parent
    fields['detail'] = normalize_detail(args, (existing or {}).get('detail'))
    letter = args.get('letter') or (existing or {}).get('letter')
    used = _used_letters(doc, skip=args.get('id'))
    if letter:
        letter = str(letter).strip().upper()
    else:
        letter = next_letter(used)
    fields['letter'] = letter
    if 'label' in args:
        fields['label'] = args['label']
    if args.get('real_threads') is not None:
        # "Show real threads" (ADR-114, Daniel T8a): off draws the thread symbol, on the realistic thread.
        fields['real_threads'] = bool(args['real_threads'])
    el = _upsert(doc, sheet_id, 'view', args.get('id'), fields, ('x', 'y', 'w', 'h'))
    owner, _el = find_element(doc, el['id'])
    shown = resolved_view(doc, owner, el)
    return {'id': el['id'], 'letter': letter, 'scale': shown.get('scale'),
            'caption': caption_lines(shown, sheet_scale(doc, owner)), 'detail': el['detail'],
            'real_threads': bool(el.get('real_threads'))}


def _view_scales(doc):
    out = {}
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'view':
                shown = resolved_view(doc, sheet, el)
                out[el['id']] = scale_value(shown.get('scale') or sheet_scale(doc, sheet)) or 1.0
    return out


def _store_suggestions(doc, found):
    added = []
    for sug in found:
        key = (sug.get('view'), tuple(sug.get('features') or []), sug.get('reason'))
        if any((o.get('view'), tuple(o.get('features') or []), o.get('reason')) == key for o in doc.suggestions):
            continue
        sug = dict(sug)
        sug['id'] = sug.get('id') or alloc_id(doc, 'sug')
        _observe(doc, sug['id'])
        sug.setdefault('status', 'open')
        doc.suggestions.append(sug)
        added.append(sug)
    return added


def _cmd_suggest_details(doc, args):
    found = find_candidates(
        args.get('features') or [], _view_scales(doc),
        small_mm=float(args.get('small_mm') or SMALL_MM), cluster_mm=float(args.get('cluster_mm') or CLUSTER_MM),
        min_cluster=int(args.get('min_cluster') or MIN_CLUSTER))
    added = _store_suggestions(doc, found)
    return {'added': added, 'status_bar': status_bar(doc.suggestions)}


def _cmd_add_suggestion(doc, args):
    sug = {k: args.get(k) for k in ('id', 'kind', 'reason', 'view', 'features', 'cx', 'cy', 'r', 'scale', 'text')
           if args.get(k) is not None}
    sug.setdefault('kind', 'detail_view')
    sug.setdefault('reason', 'ai')
    if not sug.get('text'):
        raise ValueError('text is required (what the engineer should look at)')
    added = _store_suggestions(doc, [sug])
    return {'added': added, 'status_bar': status_bar(doc.suggestions)}


def _cmd_list_suggestions(doc, args):
    return {'suggestions': [dict(s) for s in doc.suggestions]}


def _cmd_status_bar(doc, args):
    return status_bar(doc.suggestions)


def _find_suggestion(doc, sid):
    for sug in doc.suggestions:
        if sug.get('id') == sid:
            return sug
    raise ValueError('no suggestion %r' % sid)


def _cmd_accept_suggestion(doc, args):
    sug = _find_suggestion(doc, args.get('id'))
    if sug.get('status') != 'open':
        raise ValueError('suggestion %s is %s' % (sug['id'], sug.get('status')))
    if sug.get('kind') != 'detail_view' or not sug.get('view') or sug.get('r') is None:
        raise ValueError('only a detail-view suggestion with a circle can be accepted here')
    detail_args = {
        'id': args.get('view_id'), 'sheet': args.get('sheet'), 'parent': sug['view'],
        'x': args.get('x'), 'y': args.get('y'), 'w': args.get('w'), 'h': args.get('h'),
        'cx': sug['cx'], 'cy': sug['cy'], 'r': sug['r'],
        'scale_mode': 'custom', 'scale': args.get('scale') or sug.get('scale'),
        'letter': args.get('letter'), 'style': args.get('style'), 'outline': args.get('outline'),
    }
    result = _cmd_add_detail(doc, {k: v for k, v in detail_args.items() if v is not None})
    sug['status'] = 'accepted'
    sug['detail_view'] = result['id']
    return {'suggestion': sug['id'], 'view': result, 'status_bar': status_bar(doc.suggestions)}


def _cmd_dismiss_suggestion(doc, args):
    sug = _find_suggestion(doc, args.get('id'))
    sug['status'] = 'dismissed'
    return {'suggestion': sug['id'], 'status_bar': status_bar(doc.suggestions)}


def _cmd_split_table(doc, args):
    key = args.get('row')
    where = args.get('where') or 'below'
    if where not in ('above', 'below'):
        raise ValueError("where must be 'above' or 'below'")
    keys = [r.get('key') for r in doc.bom]
    if key not in keys:
        raise ValueError('no BOM row %r' % key)
    layout = bom_layout(doc)
    seg = next((s for s in layout['segments'] if key in s['rows']), None)
    if seg is None:
        raise ValueError('row %r is not drawn in any table piece' % key)
    i = seg['rows'].index(key)
    first_new = i if where == 'above' else i + 1
    if first_new <= 0 or first_new >= len(seg['rows']):
        raise ValueError('nothing to split: the piece would be empty')
    start_key = seg['rows'][first_new]
    _osheet, source = find_element(doc, seg['id'])
    sheet_id = args.get('sheet') or seg['sheet']
    _i, sheet = sheet_by_id(doc, sheet_id)
    new_id = args.get('id') or alloc_id(doc, 'bom')
    _observe(doc, new_id)
    piece = {'id': new_id, 'type': 'bom', 'start_key': start_key}
    for k in ('text_h', 'colw'):
        if source.get(k) is not None:
            piece[k] = source[k]
    anchor = args.get('anchor') or 'above_title'
    if anchor not in BOM_ANCHORS:
        raise ValueError('anchor must be one of %s' % ', '.join(BOM_ANCHORS))
    piece['anchor'] = anchor
    for k in ('x1', 'ytop', 'max_height'):
        if args.get(k) is not None:
            piece[k] = float(args[k])
    if anchor == 'free' and not all(k in piece for k in ('x1', 'ytop', 'max_height')):
        raise ValueError('a free piece needs x1, ytop and max_height')
    elements = sheet['elements']
    if source in elements:
        elements.insert(elements.index(source) + 1, piece)
    else:
        elements.append(piece)
    layout = bom_layout(doc)
    return {'id': new_id, 'start_key': start_key, 'segments': layout['segments'], 'overflow': layout['overflow']}


def _cmd_merge_tables(doc, args):
    owner, el = find_element(doc, args.get('id'))
    if el is None or el.get('type') != 'bom':
        raise ValueError('no BOM piece %r' % args.get('id'))
    regions = [e for _s, e in bom_regions(doc)]
    if regions.index(el) == 0:
        raise ValueError('the first piece has nothing to merge into')
    owner['elements'].remove(el)
    layout = bom_layout(doc)
    return {'removed': el['id'], 'segments': layout['segments'], 'overflow': layout['overflow']}


def _cmd_select_row(doc, args):
    key = args.get('key')
    row = next((r for r in doc.bom if r.get('key') == key), None)
    if row is None:
        raise ValueError('no BOM row %r' % key)
    highlight = []
    for sheet in doc.sheets:
        for el in sheet.get('elements') or []:
            if el.get('type') == 'balloon' and el.get('bom_key') == key:
                highlight.append({'sheet': sheet['id'], 'element': el['id'], 'type': 'balloon'})
            elif el.get('type') == 'view':
                comps = el.get('components') or []
                if key in comps or (row.get('component') and row['component'] in comps):
                    highlight.append({'sheet': sheet['id'], 'element': el['id'], 'type': 'view'})
    piece = next((s['id'] for s in bom_layout(doc)['segments'] if key in s['rows']), None)
    from .bomlink import linked_mfr
    return {'key': key, 'item': row.get('item'), 'pn': row.get('pn') or '', 'table_piece': piece,
            'thumbnail': row.get('thumbnail'), 'component': row.get('component'), 'highlight': highlight,
            'desc': row.get('desc') or '', 'qty': row.get('qty'), 'mat': row.get('mat') or '',
            'mfr': row.get('mfr') or '', 'mfr_edited': bool(row.get('mfr_edited')), 'mfr_linked': linked_mfr(row),
            'review': row.get('review')}


def _cmd_marks(doc, args):
    _index, sheet = sheet_by_id(doc, args.get('sheet'))
    balloons = []
    flags = []
    for el in sheet.get('elements') or []:
        if el.get('type') == 'balloon':
            from .partpick import balloon_tip
            ax, ay = balloon_tip(doc, el)
            balloons.append({
                'id': el.get('id'),
                'bom_key': el.get('bom_key'),
                'item': item_of(doc, el.get('bom_key')),
                'x': el.get('x'),
                'y': el.get('y'),
                'ax': ax,
                'ay': ay,
                'link': el.get('link'),
            })
        elif el.get('type') == 'note_flag':
            flags.append({
                'id': el.get('id'),
                'note_key': el.get('note_key'),
                'number': note_number(doc, el.get('note_key')),
                'x': el.get('x'),
                'y': el.get('y'),
                'ax': el.get('ax'),
                'ay': el.get('ay'),
            })
    return {'balloons': balloons, 'note_flags': flags}


def _cmd_check(doc, args):
    return {'warnings': document_warnings(doc)}


def _cmd_export(doc, args):
    path = args['path']
    pages, missing = write_document_pdf(doc, path)
    warnings = document_warnings(doc)
    if missing:
        warnings.append('font has no glyph for: %s' % ''.join(missing))
    return {'path': path, 'pages': pages, 'warnings': warnings}


def _cmd_save(doc, args):
    path = args['path']
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc.to_dict(), f, indent=1)
        f.write('\n')
    return {'path': path}


def _cmd_load(doc, args):
    with open(args['path'], encoding='utf-8') as f:
        loaded = DrawingDocument.from_dict(json.load(f))
    doc.__dict__.clear()
    doc.__dict__.update(loaded.__dict__)
    return {'path': args['path'], 'sheets': len(doc.sheets)}


def _cmd_save_drawing_file(doc, args):
    from .drawingfile import write_drawing_file
    return write_drawing_file(args['path'], doc.to_dict(), step_sha256=args.get('step_sha256'),
                              step_name=args.get('step_name'), step_path=args.get('step'))


def _cmd_open_drawing_file(doc, args):
    from .drawingfile import read_drawing_file
    info = read_drawing_file(args['path'])
    loaded = DrawingDocument.from_dict(info['document'])
    doc.__dict__.clear()
    doc.__dict__.update(loaded.__dict__)
    return {'path': args['path'], 'sheets': len(doc.sheets), 'views': len(info['views']),
            'source': info['source']}


def _bolt(name):
    def run(doc, args):
        from . import boltcircle
        return getattr(boltcircle, name)(doc, args)
    run.__name__ = name
    return run


def _smart(name):
    def run(doc, args):
        from . import smartdim
        return getattr(smartdim, name)(doc, args)
    run.__name__ = name
    return run


def _cmd_update_views(doc, args):
    from .modelchange import update_views
    if not args.get('step'):
        raise ValueError('step (the changed model) is required')
    return update_views(doc, args['step'], features=args.get('features'))


def _cmd_sheet_metal(doc, args):
    """Answer a sheet metal question (key, value), or just report the state (ADR-158)."""
    from . import flatsheet, formedpart, sheetmetal
    before = sheetmetal.state(doc.properties)
    if args.get('facts'):
        sheetmetal.set_facts(doc, args['facts'])
    if args.get('step') and sheetmetal.data_of(doc.properties) and (
            args.get('unfold_again') or not sheetmetal.data_of(doc.properties).get('unfolded')):
        from vieweng.unfold import unfold_step
        sheetmetal.set_unfolded(doc, unfold_step(args['step'], sheetmetal.state(doc.properties)['k']))
    if args.get('unfold_again'):
        sheetmetal.forget_side(doc)
    flatsheet.follow_bends(doc, before)
    if args.get('key'):
        sheetmetal.answer(doc, args['key'], args.get('value'))
    if args.get('notes'):
        sheetmetal.set_note(doc, args['notes'], args.get('note'), args.get('text'))
    if doc.sheets:
        flatsheet.build(doc)
        formedpart.follow(doc)
    return sheetmetal.summary(doc.properties, doc)


def _cmd_accept_limit(doc, args):
    from . import flatsheet, sheetmetal
    sheetmetal.accept(doc, args)
    if doc.sheets:
        flatsheet.build(doc)
    return sheetmetal.summary(doc.properties, doc)


def _cmd_weldment(doc, args):
    """Mark an assembly as welded and set it up, or just report the state (ADR-161)."""
    from . import weldment
    if 'on' in args:
        cuts = args.get('cuts')
        if args['on'] and cuts is None and args.get('step'):
            from vieweng.cutlist import cuts_of
            cuts = cuts_of(args['step'])
        weldment.mark(doc, bool(args['on']), cuts)
        old = {s.get('id') for s in doc.sheets}
        if any(e.get('type') == 'bom' for s in doc.sheets for e in s.get('elements') or []):
            _continue_bom_sheets(doc)       # the cut list may be longer than the BOM it stands in for
            if args['on']:
                from .viewsheet import clear_parts_list
                clear_parts_list(doc)       # and taller
        if args['on']:
            d = weldment.data_of(doc.properties)
            new = [s['id'] for s in doc.sheets if s.get('id') not in old]
            doc.properties[weldment.KEY] = dict(d, sheets=list(d.get('sheets') or []) + new)
            weldment.place_extras(doc, lambda: _cmd_add_sheet(doc, {'name': 'Weld notes'})['id'])
    if 'process' in args:
        weldment.set_process(doc, args['process'])
    if 'quality' in args:
        weldment.set_quality(doc, args['quality'])
    if 'weld_table' in args:        # W1, W2 in the symbols' tails and one row per weld (ADR-221)
        weldment.set_table(doc, bool(args['weld_table']), lambda: _cmd_add_sheet(doc, {'name': 'Weld table'})['id'])
    if args.get('notes'):
        weldment.set_note(doc, args.get('note'), args.get('text'))
    return weldment.summary(doc)


def _cmd_place_weld(doc, args):
    from . import weldment
    if weldment.data_of(doc.properties) is None:
        raise ValueError('weld symbols go on a weldment drawing: mark the assembly as welded first')
    owner, existing = find_element(doc, args.get('id')) if args.get('id') else (None, None)
    sheet_id = args.get('sheet') or (owner.get('id') if owner else None)
    if not sheet_id:
        raise ValueError('sheet is required')
    fields = _num_fields(args, ('x', 'y', 'ax', 'ay'))
    fields.update(weldment.clean_symbol(args, doc.properties))
    merged = dict(existing or {}, **fields)
    if (merged.get('kind') or 'fillet') == 'fillet' and not merged.get('size'):
        raise ValueError('a fillet weld needs a size')
    if merged.get('count') and not merged.get('length'):
        raise ValueError('intermittent welds need a length')
    el = _upsert(doc, sheet_id, 'weld', args.get('id'), fields, ('x', 'y', 'ax', 'ay'))
    owner, _el = find_element(doc, el['id'])
    _bind_points(doc, owner, el, args, ('a', 'ax', 'ay'))
    if (el.get('angle') or el.get('root_gap')) and not weldment.table_on(doc.properties):
        # a groove angle or root gap prints in the weld table only, so the table comes with it (handbuilt-cad rule 103)
        weldment.set_table(doc, True, lambda: _cmd_add_sheet(doc, {'name': 'Weld table'})['id'])
    return {'id': el['id'], 'tied': bool(el.get('anchors'))}


def _cmd_move_weld(doc, args):
    if not args.get('id'):
        raise ValueError('id is required')
    return _cmd_place_weld(doc, args)


def _cmd_delete_weld(doc, args):
    return _delete_element(doc, args.get('id'), 'weld')


def _cmd_part_dimensions(doc, args):
    """Make or refresh a part drawing's dimensions sheet from its model, or edit one ordinate (ADR-160)."""
    from . import partdims
    from .letters import boxes
    from .tapped import with_threads
    from .tapsymbol import mark_open
    if args.get('id'):
        return partdims.edit(doc, args)
    features, rounds, steps = args.get('features'), args.get('rounds'), args.get('steps')
    if args.get('step'):
        from vieweng.features3d import model_features
        from vieweng.holes import round_faces_of, step_faces_of
        features = features or model_features(args['step'])
        rounds = rounds if rounds is not None else round_faces_of(args['step'])
        steps = steps if steps is not None else step_faces_of(args['step'], letters=boxes(doc.properties))
    if features is None:
        raise ValueError('step (the model) is required')
    mark_open(doc.properties, features)
    features = with_threads(features, doc.properties)
    behind = partdims.views_behind(doc, args['step'], features, rounds) if args.get('step') else None
    made = partdims.build(doc, features, rounds, overall=bool(args.get('overall')), steps=steps, behind=behind, step=args.get('step'))
    return {'sheet': partdims.SHEET if made else None}


COMMANDS = {
    'list_commands': _cmd_list,
    'sheet_metal': _cmd_sheet_metal,
    'accept_limit': _cmd_accept_limit,
    'part_dimensions': _cmd_part_dimensions,
    'weldment': _cmd_weldment,
    'place_weld': _cmd_place_weld,
    'move_weld': _cmd_move_weld,
    'delete_weld': _cmd_delete_weld,
    'add_sheet': _cmd_add_sheet,
    'remove_sheet': _cmd_remove_sheet,
    'reorder_sheets': _cmd_reorder,
    'add_sheet_size': _cmd_add_size,
    'set_title': _cmd_set_title,
    'title_block': _cmd_title_block,
    'add_revision': _cmd_add_revision,
    'revision_table': _cmd_revision_table,
    'load_revlog': _cmd_load_revlog,
    'save_revlog': _cmd_save_revlog,
    'set_draft': _cmd_set_draft,
    'add_bom_row': _cmd_add_bom_row,
    'edit_bom_row': _cmd_edit_bom_row,
    'reset_bom_mfr': _cmd_reset_bom_mfr,
    'refresh_bom': _cmd_refresh_bom,
    'check_bom_row': _cmd_check_bom_row,
    'remove_bom_row': _cmd_remove_bom_row,
    'renumber_bom': _cmd_renumber,
    'load_bom_components': _cmd_load_components,
    'bom_from_components': _cmd_bom_from_components,
    'auto_balloons': _cmd_auto_balloons,
    'place_bom': _cmd_place_bom,
    'move_bom': _cmd_move_bom,
    'remove_bom': _cmd_remove_bom,
    'layout_bom': _cmd_layout,
    'place_balloon': _cmd_place_balloon,
    'move_balloon': _cmd_move_balloon,
    'delete_balloon': _cmd_delete_balloon,
    'add_note': _cmd_add_note,
    'edit_note': _cmd_edit_note,
    'delete_note': _cmd_delete_note,
    'set_process': _cmd_set_process,
    'place_notes': _cmd_place_notes,
    'move_notes': _cmd_move_notes,
    'delete_notes': _cmd_delete_notes,
    'place_note_flag': _cmd_place_flag,
    'move_note_flag': _cmd_move_flag,
    'delete_note_flag': _cmd_delete_flag,
    'place_text_note': _cmd_place_text_note,
    'move_text_note': _cmd_move_text_note,
    'delete_text_note': _cmd_delete_text_note,
    'place_view': _cmd_place_view,
    'add_explode_line': _cmd_add_explode_line,
    'delete_explode_line': _cmd_delete_explode_line,
    'explode_lines_to_hand': _cmd_explode_lines_to_hand,
    'set_view_scale': _cmd_set_view_scale,
    'set_sheet_scale': _cmd_set_sheet_scale,
    'set_view_options': _cmd_set_view_options,
    'set_view_preset': _cmd_set_view_preset,
    'move_view': _cmd_move_view,
    'delete_view': _cmd_delete_view,
    'view_caption': _cmd_view_caption,
    'add_detail_view': _cmd_add_detail,
    'suggest_details': _cmd_suggest_details,
    'add_suggestion': _cmd_add_suggestion,
    'list_suggestions': _cmd_list_suggestions,
    'status_bar': _cmd_status_bar,
    'accept_suggestion': _cmd_accept_suggestion,
    'dismiss_suggestion': _cmd_dismiss_suggestion,
    'set_tolerance_tiers': _cmd_set_tiers,
    'split_table': _cmd_split_table,
    'merge_tables': _cmd_merge_tables,
    'select_bom_row': _cmd_select_row,
    'place_dimension': _cmd_place_dimension,
    'move_dimension': _cmd_move_dimension,
    'delete_dimension': _cmd_delete_dimension,
    'place_hole_callout': _cmd_place_hole,
    'move_hole_callout': _cmd_move_hole,
    'delete_hole_callout': _cmd_delete_hole,
    'sheet_marks': _cmd_marks,
    'smart_dimension': _smart('cmd_smart_dimension'),
    'snap_at': _smart('cmd_snap_at'),
    'smart_preview': _smart('cmd_smart_preview'),
    'set_arc_condition': _smart('cmd_set_arc_condition'),
    'place_center_mark': _smart('cmd_place_center_mark'),
    'set_dimension_tol': _smart('cmd_set_dimension_tol'),
    'place_bolt_circle': _bolt('cmd_place_bolt_circle'),
    'delete_bolt_circle': _bolt('cmd_delete_bolt_circle'),
    'delete_center_mark': _smart('cmd_delete_center_mark'),
    'set_dimension_text': _smart('cmd_set_dimension_text'),
    'set_dimension_units': _smart('cmd_set_dimension_units'),
    'move_annotation': _smart('cmd_move_annotation'),
    'set_drawing_units': _smart('cmd_set_drawing_units'),
    'update_views': _cmd_update_views,
    'check': _cmd_check,
    'export_pdf': _cmd_export,
    'save': _cmd_save,
    'load': _cmd_load,
    'set_sheet_size': _cmd_set_sheet_size,
    'set_projection': _cmd_set_projection,
    'set_view_style': _cmd_set_view_style,
    'save_drawing_file': _cmd_save_drawing_file,
    'open_drawing_file': _cmd_open_drawing_file,
}
COMMANDS.update(_REV_COMMANDS)   # New Rev and rev markers (ADR-098, ADR-148)


def _bind(name):
    def fn(document, **kwargs):
        return execute(document, name, kwargs)
    fn.__name__ = name
    fn.__doc__ = COMMAND_DOCS[name]
    return fn


list_commands = _bind('list_commands')
add_sheet = _bind('add_sheet')
remove_sheet = _bind('remove_sheet')
reorder_sheets = _bind('reorder_sheets')
add_sheet_size = _bind('add_sheet_size')
set_title = _bind('set_title')
title_block = _bind('title_block')
add_revision = _bind('add_revision')
revision_table = _bind('revision_table')
load_revlog = _bind('load_revlog')
save_revlog = _bind('save_revlog')
set_draft = _bind('set_draft')
add_bom_row = _bind('add_bom_row')
edit_bom_row = _bind('edit_bom_row')
reset_bom_mfr = _bind('reset_bom_mfr')
refresh_bom = _bind('refresh_bom')
check_bom_row = _bind('check_bom_row')
remove_bom_row = _bind('remove_bom_row')
renumber_bom = _bind('renumber_bom')
load_bom_components = _bind('load_bom_components')
bom_from_components = _bind('bom_from_components')
auto_balloons = _bind('auto_balloons')
place_bom = _bind('place_bom')
move_bom = _bind('move_bom')
remove_bom = _bind('remove_bom')
layout_bom = _bind('layout_bom')
place_balloon = _bind('place_balloon')
move_balloon = _bind('move_balloon')
delete_balloon = _bind('delete_balloon')
add_note = _bind('add_note')
edit_note = _bind('edit_note')
delete_note = _bind('delete_note')
set_process = _bind('set_process')
place_notes = _bind('place_notes')
move_notes = _bind('move_notes')
delete_notes = _bind('delete_notes')
place_note_flag = _bind('place_note_flag')
move_note_flag = _bind('move_note_flag')
delete_note_flag = _bind('delete_note_flag')
place_text_note = _bind('place_text_note')
move_text_note = _bind('move_text_note')
delete_text_note = _bind('delete_text_note')
place_view = _bind('place_view')
add_explode_line = _bind('add_explode_line')
delete_explode_line = _bind('delete_explode_line')
explode_lines_to_hand = _bind('explode_lines_to_hand')
move_view = _bind('move_view')
delete_view = _bind('delete_view')
view_caption = _bind('view_caption')
set_view_scale = _bind('set_view_scale')
set_sheet_scale = _bind('set_sheet_scale')
set_view_options = _bind('set_view_options')
set_view_preset = _bind('set_view_preset')
add_detail_view = _bind('add_detail_view')
suggest_details = _bind('suggest_details')
add_suggestion = _bind('add_suggestion')
list_suggestions = _bind('list_suggestions')
status_bar_info = _bind('status_bar')
accept_suggestion = _bind('accept_suggestion')
dismiss_suggestion = _bind('dismiss_suggestion')
set_tolerance_tiers = _bind('set_tolerance_tiers')
split_table = _bind('split_table')
merge_tables = _bind('merge_tables')
select_bom_row = _bind('select_bom_row')
place_dimension = _bind('place_dimension')
move_dimension = _bind('move_dimension')
delete_dimension = _bind('delete_dimension')
place_hole_callout = _bind('place_hole_callout')
move_hole_callout = _bind('move_hole_callout')
delete_hole_callout = _bind('delete_hole_callout')
sheet_marks = _bind('sheet_marks')
smart_dimension = _bind('smart_dimension')
snap_at = _bind('snap_at')
smart_preview = _bind('smart_preview')
set_arc_condition = _bind('set_arc_condition')
place_center_mark = _bind('place_center_mark')
set_dimension_tol = _bind('set_dimension_tol')
place_bolt_circle = _bind('place_bolt_circle')
delete_bolt_circle = _bind('delete_bolt_circle')
delete_center_mark = _bind('delete_center_mark')
set_dimension_text = _bind('set_dimension_text')
set_dimension_units = _bind('set_dimension_units')
update_views = _bind('update_views')
check = _bind('check')
export_pdf = _bind('export_pdf')
save = _bind('save')
load = _bind('load')
set_sheet_size = _bind('set_sheet_size')
set_projection = _bind('set_projection')
set_view_style = _bind('set_view_style')
save_drawing_file = _bind('save_drawing_file')
open_drawing_file = _bind('open_drawing_file')
new_rev = _bind('new_rev')
new_rev_info = _bind('new_rev_info')
edit_rev_desc = _bind('edit_rev_desc')
approve_rev = _bind('approve_rev')
place_rev_mark = _bind('place_rev_mark')
move_rev_mark = _bind('move_rev_mark')
delete_rev_mark = _bind('delete_rev_mark')
rev_marks = _bind('rev_marks')
