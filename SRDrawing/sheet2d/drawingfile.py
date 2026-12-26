"""The editable drawing file: one JSON file, `<part number>.srdrawing` (ADR-059, SPEC lifecycle step 5), or
`DRAFT-<title>.srdrawing` until the drawing has a part number (ADR-075).

It holds the drawing dict the commands work on (sheets, view frames, title
fields, rev log, BOM rows and placement, notes, dimensions, callouts,
balloons), each view's 2D lines, and the sha256 fingerprint of the STEP the
views were made from. A file opens without the STEP: the lines are in it.
The PDF is an export of it. Schema: docs/engine/srdrawing-schema.md.
"""
import hashlib
import json
import os
import re

FORMAT = 'srdrawing'
VERSION = 0
EXTENSION = '.srdrawing'
SEAL = 'seal'       # sha256 of the rest of the file (ADR-319)
DRAFT_PREFIX = 'DRAFT-'
DECIMALS = 4  # model mm: 0.1 micron
_BAD_NAME = set('<>:"/\\|?*')


def file_name(part_number, title=None):
    """'<part number>.srdrawing', or 'DRAFT-<title>.srdrawing' for a drawing with no part number yet (ADR-075).

    A part number that is not a safe file name is refused; so is a draft with no title. In a title, characters a
    file name cannot hold become '_'."""
    pn = (part_number or '').strip()
    if pn:
        if set(pn) & _BAD_NAME or pn in ('.', '..'):
            raise ValueError('part number %r cannot be a file name' % pn)
        return pn + EXTENSION
    safe = ''.join('_' if ch in _BAD_NAME or ord(ch) < 32 else ch for ch in (title or '')).strip(' .')
    if not safe:
        raise ValueError('a drawing with no part number is named by its title; this drawing has neither')
    return DRAFT_PREFIX + safe + EXTENSION


def is_draft_name(path):
    """True for a 'DRAFT-<title>.srdrawing' file."""
    name = os.path.basename(path or '')
    return name.startswith(DRAFT_PREFIX) and name.lower().endswith(EXTENSION)


def numbered_path(path, document, was=''):
    """Where a draft drawing file goes once the drawing has a part number: '<part number>.srdrawing' in the same
    folder (ADR-075). Any other file name, or a drawing still without a number, keeps its path. was: the number the drawing had
    before this one, for a file that is named by it (ADR-339)."""
    pn = ((document or {}).get('properties') or {}).get('pn')
    named = was and os.path.basename(path or '').lower() == file_name(was).lower()
    if not (named or is_draft_name(path)) or not (pn or '').strip():
        return path
    return os.path.join(os.path.dirname(path), file_name(pn))


def step_fingerprint(path):
    """sha256 of the STEP file's bytes (ADR-060). The name and date of the file do not count."""
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


# Text and comments are read in one pass, whichever starts first: an apostrophe in a comment starts no text, and /* in a
# text starts no comment. sparkCAD's vault reads the same way, because both must give one value (ADR-311).
_TEXT = re.compile(rb"'(?:[^']|'')*'|/\*.*?\*/", re.S)
_DATES = re.compile(rb'#\d+\s*=\s*(?:CALENDAR_DATE|LOCAL_TIME|DATE_AND_TIME|COORDINATED_UNIVERSAL_TIME_OFFSET)\b[^;]*;')


# A part without a description is written as $, one with it as text: PRODUCT('id','name',$,(#1)).
_NO_DESCRIPTION = re.compile(rb"(\bPRODUCT\s*\(\s*''\s*,\s*''\s*,\s*)\$")
_VERSION = re.compile(rb' v\d+(?=\'$)')


def _blank(found):
    return b"''" if found.group().startswith(b"'") else b''


def model_fingerprint(step):
    """sha256 of the STEP's geometry: its DATA section without names and dates. Fusion writes the time and the file's
    version into every export, so two exports of one unchanged model never have the same bytes."""
    with open(step, 'rb') as handle:
        data = handle.read()
    data = data[max(0, data.find(b'DATA;')):]
    data = _NO_DESCRIPTION.sub(rb"\1''", _DATES.sub(b'', _TEXT.sub(_blank, data)))
    return hashlib.sha256(data.translate(None, b' \t\r\n')).hexdigest()


_OWN = re.compile(rb"\bPRODUCT\s*\(\s*('(?:[^']|'')*')\s*,\s*('(?:[^']|'')*')\s*,\s*('(?:[^']|'')*'|\$)")


def same_model(a, b, number=''):
    """True when two STEP files are one model exported twice: the same geometry and the same names. The times do not
    count, nor the version Fusion writes behind a file's name. number: what the part of this number itself is called does not
    count either: its description was changed, not the model (ADR-339)."""
    def names(step):
        with open(step, 'rb') as handle:
            data = handle.read()
        data = _DATES.sub(b'', data[max(0, data.find(b'DATA;')):])
        own = {t for found in _OWN.findall(data) if number and found[1][1:].split(b' ')[0] == number.encode() for t in found} - {b"''"}
        return [b'' if t in own else _VERSION.sub(b'', t) for t in _TEXT.findall(data) if t.startswith(b"'")]
    return model_fingerprint(a) == model_fingerprint(b) and names(a) == names(b)


def _num(value):
    out = round(float(value), DECIMALS)
    return 0.0 if out == 0 else out


def as_saved(value):
    """JSON-ready copy, as the drawing file keeps it: tuples become lists, floats are rounded, keys starting with _
    (caches) are dropped. A value from a file is compared with a new one only through this: the same hole read again is
    not equal otherwise."""
    if isinstance(value, dict):
        return {str(k): as_saved(v) for k, v in value.items() if not str(k).startswith('_')}
    if isinstance(value, (list, tuple)):
        return [as_saved(v) for v in value]
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    try:
        return _num(value)
    except (TypeError, ValueError):
        return str(value)


def _clean_line(line):
    """as_saved for one view line, with a fast path for its point list (views can hold millions of points)."""
    out = {}
    for key, value in line.items():
        if str(key).startswith('_'):
            continue
        if key == 'pts':
            out[key] = [[_num(p[0]), _num(p[1])] for p in value]
        else:
            out[str(key)] = as_saved(value)
    return out


def _direction(name):
    """Unit vectors of a named view: toward the viewer, right and up on the paper. None for an unknown name."""
    from .project import basis_of, is_view_name
    if not is_view_name(name):
        return None
    toward, right, up = basis_of(name)
    return {'toward': list(toward), 'right': list(right), 'up': list(up)}


def _view_record(geom):
    from .engines import display_of
    style, quality = display_of(geom)
    record = as_saved({
        'name': geom.get('name'),
        'direction': _direction(geom.get('name')),
        'style': style,
        'quality': quality,
        'extent': list(geom['extent']),
        'px_per_model_mm': geom.get('px_per_model_mm'),
        'rules': geom.get('rules', 0),
    })
    if geom.get('faceted'):
        record['faceted'] = list(geom['faceted'])
    if geom.get('threads'):
        record['threads'] = as_saved(list(geom['threads']))
    if geom.get('marks'):
        record['marks'] = as_saved(list(geom['marks']))
    if geom.get('small_pct') is not None:
        record['small_pct'] = as_saved(geom['small_pct'])
    for extra in ('hatch', 'section', 'cut_sig', 'explode_lines', 'explode_sig', 'basis',   # ADR-117, ADR-123
                  'clip', 'detail_sig'):                                                    # ADR-165
        if geom.get(extra):
            record[extra] = as_saved(geom[extra])
    record['lines'] = [_clean_line(line) for line in geom['lines']]
    if geom.get('shade'):
        from .picture import to_record
        record['shade'] = as_saved(to_record(geom['shade']))
    return record


def file_dict(document, step_sha256=None, step_name=None, model_sha256=None, outside=False):
    """The file's JSON content for a drawing dict, with the lines of every view that has them."""
    from .formats import spark_logo
    from .model import DrawingDocument
    from .viewsheet import view_geometry
    doc = DrawingDocument.from_dict(document).to_dict()
    if spark_logo(doc['properties']) and not doc['properties'].get('customer'):
        doc['properties']['spark_logo'] = spark_logo(doc['properties'])     # for the server, which has no copy (ADR-204)
    views = {}
    for sheet in doc['sheets']:
        for el in sheet.get('elements') or []:
            key = el.get('geom') if el.get('type') == 'view' else None
            geom = view_geometry(key)
            if geom is not None:
                views[key] = _view_record(geom)
    out = as_saved({
        'format': FORMAT,
        'version': VERSION,
        'source': dict({'step_name': step_name, 'step_sha256': step_sha256},
                       **dict({'model_sha256': model_sha256} if model_sha256 else {},     # ADR-173
                              **({'outside': True} if outside else {}))),
        'document': doc,
    })
    out['views'] = views
    from .savedwords import for_file
    out['words'] = for_file(document)       # what it printed: a newer version prints the same (savedwords)
    out['document'].pop('words', None)
    return out


def write_drawing_file(path, document, step_sha256=None, step_name=None, step_path=None, model_sha256=None, outside=False):
    """Write the drawing file. step_path fills the fingerprint and name from the STEP itself. outside: something other than
    SR Drawing changed it and no Rebuild has put that right yet, so a save must not hide it.

    The file is written under a temporary name and renamed, so a stopped save
    never leaves half a drawing. Returns {'path', 'views', 'step_sha256'}.
    """
    if step_path:
        step_sha256 = step_fingerprint(step_path)
        step_name = os.path.basename(step_path)
        model_sha256 = model_fingerprint(step_path)
    data = file_dict(document, step_sha256, step_name, model_sha256, outside)
    # Compact: a view can hold hundreds of thousands of numbers. Sorted keys keep the bytes stable.
    text = json.dumps(data, sort_keys=True, separators=(',', ':'))
    tmp = '%s.%d.tmp' % (path, os.getpid())
    with open(tmp, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('%s,"%s":"%s"}\n' % (text[:-1], SEAL, _seal(text)))
    os.replace(tmp, path)
    return {'path': path, 'views': len(data['views']), 'step_sha256': step_sha256}


def _seal(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


_SEALED = re.compile(r',"%s":"([0-9a-f]{64})"\}\s*$' % SEAL)


def _sealed(text):
    """True when the file is as SR Drawing wrote it. A file from before the seal is not: nobody can say (ADR-319)."""
    end = _SEALED.search(text, max(0, len(text) - 120))
    return bool(end) and _seal(text[:end.start()] + '}') == end.group(1)


def read_drawing_file(path, register=True):
    """{'document', 'views', 'source'} from a drawing file.

    register=True makes each view's lines the ones the sheet draws (no STEP
    needed). A file of another format or a newer version is refused. source['outside'] is there when something other than SR
    Drawing changed the file.
    """
    from .model import DrawingDocument
    from .viewsheet import register_view_geometry
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise ValueError('%s is not a drawing file' % path)
    if data.get('version') != VERSION:
        raise ValueError('drawing file version %r is not supported (this engine reads %d)'
                         % (data.get('version'), VERSION))
    document = DrawingDocument.from_dict(data.get('document')).to_dict()
    views = data.get('views') or {}
    if register:
        from .picture import from_record
        for key, view in views.items():
            register_view_geometry(key, {'name': view.get('name'), 'lines': view.get('lines') or [],
                                         'extent': view['extent'], 'style': view.get('style'),
                                         'quality': view.get('quality'),
                                         'shade': from_record(view.get('shade')),
                                         'px_per_model_mm': view.get('px_per_model_mm'),
                                         'faceted': view.get('faceted') or [],
                                         'threads': view.get('threads') or [], 'marks': view.get('marks') or [],
                                         'small_pct': view.get('small_pct'),
                                         'rules': int(view.get('rules') or 0),
                                         'hatch': view.get('hatch') or [],
                                         'section': view.get('section'),
                                         'cut_sig': view.get('cut_sig'),
                                         'explode_lines': view.get('explode_lines'),
                                         'explode_sig': view.get('explode_sig'),
                                         'basis': view.get('basis'),
                                         'clip': view.get('clip'), 'detail_sig': view.get('detail_sig')})
    source = data.get('source') or {}
    if register:
        from .savedwords import differences
        words = differences(document, data.get('words'))
        if words:
            document['words'] = words
    return {'document': document, 'views': views,
            'source': dict({'step_name': source.get('step_name'), 'step_sha256': source.get('step_sha256')},
                           **dict({'model_sha256': source['model_sha256']} if source.get('model_sha256') else {},
                                  **({'outside': True} if source.get('outside') or not _sealed(text) else {})))}


def check_fingerprint(info, step_path):
    """'match', 'changed', or 'unknown' (the file records no fingerprint), for the STEP at step_path."""
    recorded = (info.get('source') or {}).get('step_sha256')
    if not recorded:
        return 'unknown'
    return 'match' if step_fingerprint(step_path) == recorded else 'changed'
