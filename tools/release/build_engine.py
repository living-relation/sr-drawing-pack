"""Build the engine-only release asset: dist/sr-drawing-engine-vX.Y.Z.tar.gz (ADR-115).

The tarball holds SRDrawing/ without the Fusion add-in glue and the Windows per-user Python setup, plus LICENSE.
Its bytes depend only on the files (sorted names, fixed times and owners), so the same commit gives the same sha256.
A -dev version is refused unless --dev is given (CI's proof builds one).

    python tools/release/build_engine.py [--dev] [--out dist]
"""
import argparse
import gzip
import io
import os
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'SRDrawing')
# Fusion add-in glue, the Windows per-user Python and the editor's own window: never on the server.
LEFT_OUT = {'SRDrawing.py', 'SRDrawing.manifest', 'ScriptIcon.svg', 'resources', 'fusion_read.py',
            'lifecycle_fusion.py', 'window_engine.py', 'own_window', 'runtime_python.py', 'runtime-requirements.txt', os.path.join('vieweng', 'fusion.py')}
SKIP_DIRS = {'__pycache__', '.pytest_cache'}


def engine_files():
    """(path on disk, path in the tarball) of every engine file, sorted."""
    out = []
    for root, dirs, files in os.walk(SRC):
        rel_root = os.path.relpath(root, SRC)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS
                         and os.path.normpath(os.path.join(rel_root, d)) not in LEFT_OUT)
        for name in sorted(files):
            rel = os.path.normpath(os.path.join(rel_root, name))
            if rel in LEFT_OUT or name.endswith(('.pyc', '.pyo')):
                continue
            out.append((os.path.join(root, name), 'SRDrawing/' + rel.replace(os.sep, '/')))
    out.append((os.path.join(ROOT, 'LICENSE'), 'LICENSE'))
    return sorted(out, key=lambda p: p[1])


def build(out_dir, allow_dev=False):
    sys.path.insert(0, SRC)
    import engine_version
    version = engine_version.read()
    if engine_version.is_dev(version) and not allow_dev:
        raise SystemExit('VERSION is %s: a release needs MAJOR.MINOR.PATCH (set it in the release commit)' % version)
    if not engine_version.is_dev(version):
        import check_planner
        problem = check_planner.record_problem(version)
        if problem:
            raise SystemExit('No release: ' + problem)
    stem = 'sr-drawing-engine-v' + version
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for disk, arc in engine_files():
            info = tarfile.TarInfo(stem + '/' + arc)
            info.size = os.path.getsize(disk)
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, '', ''
            info.mode = 0o644
            with open(disk, 'rb') as f:
                tar.addfile(info, f)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, stem + '.tar.gz')
    with open(path, 'wb') as f:
        with gzip.GzipFile(filename='', fileobj=f, mode='wb', mtime=0) as gz:
            gz.write(raw.getvalue())
    return path


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--dev', action='store_true', help='allow a -dev VERSION (CI proof only)')
    ap.add_argument('--out', default=os.path.join(ROOT, 'dist'))
    a = ap.parse_args()
    print(build(a.out, a.dev))
