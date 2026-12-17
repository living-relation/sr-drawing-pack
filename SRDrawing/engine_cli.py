"""SR Drawing engine command line for unattended jobs on the IAP server (ADR-103, ADR-115).

One JSON object in on stdin, one JSON object out on stdout; exit code 0 when the answer has "ok": true, else 1.
No Fusion import, no screen, no network, no database: the IAP worker runs it and does all vault work itself.

Commands (more come later: "apply" for ADR-094 chat edits, "redraw" for a changed model):
    {"command": "version"}
        -> {"ok": true, "version": "0.1.0", "tag": "v0.1.0", "dev": false, "handover_schema_version": 2,
            "commands": [...], "ocp": "8.0.1.1.0" or null}
    {"command": "reexport", "drawing": "<path>.srdrawing", "out_folder": "<folder>",
     "title": {"rev": "B", "approved": "DG", "approved_date": "2026-12-09"}, "draft": false}
        -> {"ok": true, "drawing": "<out>/<name>.srdrawing", "pdf": "<out>/<name>.pdf",
            "pages": 2, "missing_glyphs": [], "engine_version": "0.1.1"}
       A re-export for chat edits and redraws (ADR-082, ADR-115; not used at release, ADR-126): the title fields given
       are filled, then the drawing file and the PDF are written to out_folder. The views' lines come from the
       drawing file, so no STEP and no OCP are needed. Only the title fields in REEXPORT_TITLE may be set.
       The engine writes no DXF (ADR-127): a request with a "dxf" key other than null is refused.
       Optional "revlog_dates": {"B": "2026-12-20"}: sparkCAD approved those revs on those dates (ADR-148); each
       row takes its approval date and stops being a draft date, so the next New Rev keeps it.

Run: python SRDrawing/engine_cli.py < request.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

COMMANDS = ('version', 'reexport')
REEXPORT_TITLE = ('rev', 'approved', 'approved_date', 'date', 'drawn', 'drawn_date')


class CliError(Exception):
    """A request the engine cannot do; its text goes back as "error"."""


def _version(_req):
    import engine_version
    from srdp_lifecycle.handover import SCHEMA_VERSION
    v = engine_version.read()
    return {'version': v, 'tag': engine_version.tag_of(v), 'dev': engine_version.is_dev(v),
            'handover_schema_version': SCHEMA_VERSION, 'commands': list(COMMANDS), 'ocp': _installed('cadquery-ocp')}


def _installed(dist):
    """The installed version of a package, or None (read from its metadata; nothing is imported)."""
    try:
        from importlib.metadata import PackageNotFoundError, version
    except ImportError:
        return None
    try:
        return version(dist)
    except PackageNotFoundError:
        return None


def _reexport(req):
    import engine_version
    from drawing_editor import docio, exports
    src = req.get('drawing') or ''
    if not docio.is_srdrawing(src) or not os.path.isfile(src):
        raise CliError('"drawing" must be an existing .srdrawing file')
    out = req.get('out_folder') or ''
    if not out:
        raise CliError('"out_folder" is required')
    if req.get('dxf') is not None:
        raise CliError('the engine writes no DXF (ADR-127); the shop DXF is the one Fusion exports')
    title = req.get('title') or {}
    if not isinstance(title, dict):
        raise CliError('"title" must be an object')
    bad = sorted(k for k in title if k not in REEXPORT_TITLE)
    if bad:
        raise CliError('title fields %s cannot be set here (allowed: %s)' % (', '.join(bad), ', '.join(REEXPORT_TITLE)))
    opened = docio.open_file(src)
    doc = opened['document']
    props = doc.setdefault('properties', {})
    for key, value in title.items():
        props[key] = '' if value is None else str(value)
    dates = req.get('revlog_dates') or {}
    if not isinstance(dates, dict):
        raise CliError('"revlog_dates" must be an object of rev letter to date')
    if dates:
        from sheet2d.commands import execute
        for rev, date in dates.items():
            try:
                doc = execute(doc, 'approve_rev', {'rev': rev, 'date': date})['document']
            except ValueError as e:
                raise CliError('revlog_dates: %s' % e)
    # ADR-139: the vault's PDF has no draft mark; a request can still ask for one with "draft": true.
    doc['draft'] = True if req.get('draft') else None
    os.makedirs(out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src))[0]
    drawing = docio.save(doc, os.path.join(out, stem + docio.SRDRAWING), source=opened['source'])
    pdf = exports.export_pdf(doc, os.path.join(out, stem + '.pdf'))
    return {'drawing': drawing, 'pdf': pdf['path'], 'pages': pdf['pages'], 'missing_glyphs': pdf['missing_glyphs'],
            'engine_version': engine_version.read()}


def run(req):
    """The answer to one request (a dict). Never raises."""
    if not isinstance(req, dict):
        return {'ok': False, 'error': 'the request must be one JSON object'}
    command = req.get('command')
    handler = {'version': _version, 'reexport': _reexport}.get(command)
    if handler is None:
        return {'ok': False, 'command': command, 'error': 'unknown command %r (commands: %s)'
                % (command, ', '.join(COMMANDS))}
    try:
        answer = handler(req)
    except (CliError, ValueError, OSError) as e:
        return {'ok': False, 'command': command, 'error': str(e)}
    return dict({'ok': True, 'command': command}, **answer)


def main(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        req = json.loads(stdin.read() or '{}')
    except ValueError as e:
        answer = {'ok': False, 'error': 'the request is not JSON (%s)' % e}
    else:
        answer = run(req)
    stdout.write(json.dumps(answer) + '\n')
    stdout.flush()
    return 0 if answer.get('ok') else 1


if __name__ == '__main__':
    sys.exit(main())
