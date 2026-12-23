"""Would an IAP server take this engine? (ADR-242) The IAP's scripts/deploy_scad_drawing_worker.sh refuses a pinned
release whose explode planner copy was built from other sparkCAD planner files than the IAP checkout holds. This is
the same comparison, run before a release instead of after it:

    python tools/release/check_planner.py <IAP checkout>

On a match it writes release/planner-check.json: the engine version, the IAP commit and the sha256 of each planner
file. Commit it with the release commit. build_engine.py builds no release without a record that fits its VERSION and
its planner copy. A difference names the files: rebuild with tools/explode_bundle/build.sh and check again."""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COPY = os.path.join(ROOT, 'SRDrawing', 'drawing_editor', 'static', 'explode-planner.js')
RECORD = os.path.join(ROOT, 'release', 'planner-check.json')
DATA = os.path.join('apps', 'spark_cad', 'src', 'features', 'viewer3d', 'data')
FILES = ('cad-model.ts', 'explode-plan.ts', 'explode-groups.ts', 'explode-file.ts', 'explode-steps.ts', 'view-copy.ts')
LINE = re.compile(r'//   ([0-9a-f]{64})  (\S+)')    # the server matches this whole line, two spaces and no '*'


def copy_sums(path=COPY):
    """{file: sha256} as the server reads them: whole lines in the first 12 lines of the planner copy."""
    with open(path, encoding='utf-8') as f:
        head = [f.readline().rstrip('\n') for _ in range(12)]
    return {m.group(2): m.group(1) for m in map(LINE.fullmatch, head) if m}


def platform_sums(checkout):
    """{file: sha256} of sparkCAD's planner files, line ends as on the server."""
    out = {}
    for name in FILES:
        with open(os.path.join(checkout, DATA, name), 'rb') as f:
            out[name] = hashlib.sha256(f.read().replace(b'\r', b'')).hexdigest()
    return out


def different(want, have):
    return [name for name in FILES if want.get(name) != have.get(name)]


def record_problem(version, record=RECORD, copy=COPY):
    """Why this version may not be released, or None."""
    how = ' Run tools/release/check_planner.py <IAP checkout> and commit release/planner-check.json.'
    if not os.path.exists(record):
        return 'no planner check for %s.' % version + how
    with open(record, encoding='utf-8') as f:
        got = json.load(f)
    if got.get('version') != version:
        return 'the planner check is for %s, not %s.' % (got.get('version'), version) + how
    wrong = different(got.get('files') or {}, copy_sums(copy))
    return 'the planner copy changed after the check: %s.' % ', '.join(wrong) + how if wrong else None


def main(checkout):
    sys.path.insert(0, os.path.join(ROOT, 'SRDrawing'))
    import engine_version
    want = platform_sums(checkout)
    wrong = different(want, copy_sums())
    if wrong:
        raise SystemExit('A server would refuse this engine. Its explode planner copy was built from other sparkCAD '
                         'files: %s. Rebuild it with tools/explode_bundle/build.sh.' % ', '.join(wrong))
    commit = subprocess.run(['git', '-C', checkout, 'rev-parse', 'HEAD'], check=True, capture_output=True,
                            text=True).stdout.strip()
    version = engine_version.read()
    with open(RECORD, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'version': version, 'iap_commit': commit, 'files': want}, f, indent=2)
        f.write('\n')
    print('planner copy matches the IAP at %s; wrote %s for %s' % (commit[:8], os.path.relpath(RECORD, ROOT), version))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('usage: check_planner.py <IAP checkout>')
    main(sys.argv[1])
