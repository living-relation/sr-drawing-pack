"""Each bundled SR add-in uses its own sr_fusion_common in Fusion's one shared Python (ADR-138 bundle).

Found 2026-12-17 on the work PC: after SR Export loaded, SR Drawing's `settings` was SR Export's copy, so SR Drawing
read %APPDATA%\\SRExport\\vault.json and saw no vault. Also: an engine version warning stopped part numbers.
"""
import ast
import os
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRIES = ('SRDrawing/SRDrawing.py', 'SRExport/SRExport.py', 'SRBom/SRBom.py')


def _helper(entry):
    tree = ast.parse(open(os.path.join(ROOT, entry), encoding='utf-8').read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_own_common')
    ns = {'os': os, 'sys': sys}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), entry, 'exec'), ns)
    return ns['_own_common'], tree


def _addin(tmp_path, name):
    d = tmp_path / name / 'sr_fusion_common'
    d.mkdir(parents=True)
    (d / '__init__.py').write_text('')
    (d / 'settings.py').write_text(textwrap.dedent(f"APP_FOLDER = '{name}'\n"))
    return str(tmp_path / name)


def test_each_entry_takes_its_own_copy_before_importing(tmp_path, monkeypatch):
    for entry in ENTRIES:
        _own, tree = _helper(entry)
        calls = [i for i, n in enumerate(tree.body) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                 and getattr(n.value.func, 'id', '') == '_own_common']
        imports = [i for i, n in enumerate(tree.body) if isinstance(n, ast.ImportFrom) and n.module
                   and n.module.startswith('sr_fusion_common')]
        assert calls and imports and calls[0] < min(imports), entry


def test_second_addin_gets_its_own_settings(tmp_path, monkeypatch):
    own, _tree = _helper('SRDrawing/SRDrawing.py')
    a, b = _addin(tmp_path, 'SRDrawing'), _addin(tmp_path, 'SRExport')
    monkeypatch.setattr(sys, 'path', list(sys.path))
    saved = {k: v for k, v in sys.modules.items() if k.startswith('sr_fusion_common')}
    for k in saved:
        del sys.modules[k]
    try:
        own(a)
        from sr_fusion_common import settings as first
        own(b)                       # SR Export starts after SR Drawing (bundle.py) ...
        from sr_fusion_common import settings as second
        own(a)                       # ... and SR Drawing is restarted later
        from sr_fusion_common import settings as again
        assert (first.APP_FOLDER, second.APP_FOLDER, again.APP_FOLDER) == ('SRDrawing', 'SRExport', 'SRDrawing')
        assert first.APP_FOLDER == 'SRDrawing'   # a module already imported keeps its copy
    finally:
        for k in [k for k in sys.modules if k.startswith('sr_fusion_common')]:
            del sys.modules[k]
        sys.modules.update(saved)


def _load_srdrawing(monkeypatch):
    import importlib.util
    monkeypatch.setattr(sys, 'path', [os.path.join(ROOT, 'tests')] + sys.path)
    import adsk_stub
    fresh = {}
    adsk_stub.install(fresh)
    for n, m in fresh.items():          # undone after the test, so later tests see no stub
        monkeypatch.setitem(sys.modules, n, m)
    for base in ('CommandCreatedEventHandler', 'CommandEventHandler', 'CustomEventHandler'):
        if not hasattr(sys.modules['adsk.core'], base):    # handler bases the stub does not carry
            monkeypatch.setattr(sys.modules['adsk.core'], base, object, raising=False)
    spec = importlib.util.spec_from_file_location('srdrawing_entry_under_test', os.path.join(ROOT, 'SRDrawing', 'SRDrawing.py'))
    mod = importlib.util.module_from_spec(spec)
    for n in [n for n in sys.modules if n == 'sr_fusion_common' or n.startswith('sr_fusion_common.')]:
        monkeypatch.setitem(sys.modules, n, sys.modules[n])     # the entry swaps in its own copy; put back after
    spec.loader.exec_module(mod)
    return mod


def test_engine_warning_still_takes_part_numbers(monkeypatch):
    mod = _load_srdrawing(monkeypatch)
    client = object()
    monkeypatch.setattr(mod, '_vault_config', lambda: ({}, client))
    monkeypatch.setattr(mod, '_needs_login', lambda c, cfg=None: False)
    monkeypatch.setitem(mod._vault_login, 'client', client)
    warned = mod._Side(None, '', 'this is a development build of SR Drawing (0.2.1-dev); the vault runs v0.2.0')
    got, _user, note = warned.vault()
    assert got is client and 'development build' in note         # numbers still taken, warning still shown
    blocked = mod._Side(None, 'Vault login failed (bad password), so no part numbers were taken.')
    assert blocked.vault()[0] is None
