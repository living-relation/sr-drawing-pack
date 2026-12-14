"""A small MCP server over the drawing editor's agent helpers (ADR-144).

Runs beside an open drawing editor and talks to it at http://127.0.0.1:<port>/api/command, so every call goes
through the editor's own sign-in (Engineers only, ADR-128), checks and undo. It opens nothing on its own: start the
editor first (SR Drawing, or `python -m drawing_editor.server`), sign in, then point the agent at this server.

    python -m drawing_editor.mcp_server [--port 8770]

MCP over stdio: one JSON-RPC message per line in, one per line out. Standard library only.
Tools: drawing_query, drawing_apply, drawing_render (the sheet as a PNG image), drawing_check, drawing_commands.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

DEFAULT_PORT = 8770
SERVER_INFO = {'name': 'sr-drawing-editor', 'version': '1.0'}
PROTOCOLS = ('2025-06-18', '2025-11-25', '2026-07-28')

QUERY_WHAT = ['summary', 'views', 'geometry', 'holes', 'notes', 'dimensions', 'free_space']

TOOLS = [
    {'name': 'drawing_query',
     'description': 'What is on the open drawing sheet, as JSON with stable ids. what=summary (sheet size, inside of '
                    'the border, views), views, geometry (a view\'s corners, circles and straight edges; needs view), '
                    'holes (from the model), notes, dimensions, free_space (empty rectangles, biggest first). Sheet '
                    'positions are mm from the bottom left; u, v are true model units.',
     'inputSchema': {'type': 'object', 'properties': {
         'what': {'type': 'string', 'enum': QUERY_WHAT},
         'view': {'type': 'string', 'description': 'view id, for what=geometry'},
         'limit': {'type': 'integer', 'description': 'most items per list (default 200)'},
         'min_w': {'type': 'number'}, 'min_h': {'type': 'number'}}}},
    {'name': 'drawing_apply',
     'description': 'Run editor commands in order as ONE undo step (the engineer\'s Undo takes the whole batch back). '
                    'A failing command stops the batch and keeps nothing. dry_run=true runs them and puts the drawing '
                    'back. Use drawing_commands for the command names and their arguments.',
     'inputSchema': {'type': 'object', 'required': ['commands'], 'properties': {
         'commands': {'type': 'array', 'items': {'type': 'object', 'required': ['name'], 'properties': {
             'name': {'type': 'string'}, 'args': {'type': 'object'}}}},
         'dry_run': {'type': 'boolean'}}}},
    {'name': 'drawing_render',
     'description': 'A picture (PNG) of a sheet of the open drawing, to look at the layout.',
     'inputSchema': {'type': 'object', 'properties': {
         'sheet': {'type': 'string', 'description': 'sheet id (default: the sheet shown)'},
         'dpi': {'type': 'integer', 'description': '30 to 300, default 100'}}}},
    {'name': 'drawing_check',
     'description': 'The drawing checks: the PDF export\'s warnings, the model-link checks, and views or notes '
                    'overlapping each other or the BOM table.',
     'inputSchema': {'type': 'object', 'properties': {}}},
    {'name': 'drawing_commands',
     'description': 'The editor commands drawing_apply can run, each with what it does and its arguments.',
     'inputSchema': {'type': 'object', 'properties': {}}},
]

AGENT_NAMES = {'drawing_query': 'agent_query', 'drawing_apply': 'agent_apply', 'drawing_render': 'agent_render',
               'drawing_check': 'agent_check'}


class EditorError(Exception):
    pass


def post(port, command, args):
    """One editor command; returns its result, or raises EditorError with the editor's message."""
    req = urllib.request.Request('http://127.0.0.1:%d/api/command' % port,
                                 data=json.dumps({'command': command, 'args': args}).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        try:
            msg = json.loads(exc.read().decode('utf-8')).get('error')
        except ValueError:
            msg = None
        if exc.code == 403:
            raise EditorError('the drawing editor needs a sparkCAD Engineer sign-in: %s' % (msg or 'sign in first'))
        raise EditorError(msg or 'the drawing editor answered %d' % exc.code)
    except (urllib.error.URLError, OSError) as exc:
        raise EditorError('no drawing editor on port %d (open a drawing in SR Drawing first): %s' % (port, exc))
    return body.get('result')


def commands_list():
    """The commands a batch may hold, with what each takes (no editor needed to read them)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if here not in sys.path:
        sys.path.insert(0, here)
    from drawing_editor.agent import NOT_IN_A_BATCH, command_docs
    return {'commands': command_docs(), 'not_in_a_batch': sorted(NOT_IN_A_BATCH),
            'points': 'x, y are sheet mm from the bottom left; drawing_query geometry gives them for each edge, '
                      'circle and corner'}


def call_tool(port, name, args):
    """MCP tools/call result for one tool."""
    args = dict(args or {})
    try:
        if name == 'drawing_commands':
            return _text(commands_list())
        if name not in AGENT_NAMES:
            return _text('unknown tool %r' % name, error=True)
        result = post(port, AGENT_NAMES[name], args)
    except EditorError as exc:
        return _text(str(exc), error=True)
    if name == 'drawing_render':
        data = result.pop('png_base64')
        return {'content': [{'type': 'image', 'data': data, 'mimeType': 'image/png'},
                            {'type': 'text', 'text': json.dumps(result)}], 'isError': False}
    return _text(result)


def _text(value, error=False):
    text = value if isinstance(value, str) else json.dumps(value, indent=1)
    return {'content': [{'type': 'text', 'text': text}], 'isError': bool(error)}


def handle(port, msg):
    """The answer to one JSON-RPC message, or None for a notification."""
    method, mid = msg.get('method'), msg.get('id')
    params = msg.get('params') or {}
    if mid is None:
        return None
    if method == 'initialize':
        asked = params.get('protocolVersion')
        result = {'protocolVersion': asked if asked in PROTOCOLS else PROTOCOLS[-1],
                  'capabilities': {'tools': {}}, 'serverInfo': SERVER_INFO,
                  'instructions': 'Drives the open SR Drawing editor. Query first, apply in batches, render to '
                                  'look, check before you finish. The engineer reviews and saves.'}
    elif method == 'ping':
        result = {}
    elif method == 'tools/list':
        result = {'tools': TOOLS}
    elif method == 'tools/call':
        result = call_tool(port, params.get('name'), params.get('arguments'))
    else:
        return {'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'method not found: %s' % method}}
    return {'jsonrpc': '2.0', 'id': mid, 'result': result}


def serve(port, stdin=None, stdout=None):
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            out = {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32700, 'message': 'parse error'}}
        else:
            out = handle(port, msg) if isinstance(msg, dict) else \
                {'jsonrpc': '2.0', 'id': None, 'error': {'code': -32600, 'message': 'one request per line'}}
        if out is not None:
            stdout.write(json.dumps(out) + '\n')
            stdout.flush()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--port', type=int, default=int(os.environ.get('SRDRAWING_EDITOR_PORT') or DEFAULT_PORT))
    serve(ap.parse_args(argv).port)


if __name__ == '__main__':
    main()
