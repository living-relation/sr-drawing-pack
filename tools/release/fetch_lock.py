"""Download every file in a server-wheels.txt lock into one folder and check each sha256 (ADR-115).

    python tools/release/fetch_lock.py release/server-wheels.txt <folder>

Wheels go to <folder>/wheels, .deb files to <folder>/debs. A file whose sha256 differs from the lock is deleted and
the run fails. Standard library only.
"""
import hashlib
import os
import sys
import urllib.request


def read_lock(path):
    rows = []
    with open(path, encoding='utf-8') as f:
        for n, ln in enumerate(f, 1):
            parts = ln.split()
            if not parts:
                continue
            if len(parts) != 3 or len(parts[1]) != 64 or not parts[2].startswith('https://'):
                raise SystemExit('%s line %d is not "<file> <sha256> <https url>"' % (path, n))
            rows.append(tuple(parts))
    return rows


def fetch(lock, folder):
    bad = []
    for name, sha, url in read_lock(lock):
        sub = os.path.join(folder, 'debs' if name.endswith('.deb') else 'wheels')
        os.makedirs(sub, exist_ok=True)
        dest = os.path.join(sub, name)
        h = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=300) as resp, open(dest, 'wb') as out:
            for block in iter(lambda: resp.read(1 << 20), b''):
                h.update(block)
                out.write(block)
        if h.hexdigest() != sha:
            os.remove(dest)
            bad.append(name)
    if bad:
        raise SystemExit('sha256 differs from the lock: ' + ', '.join(bad))


if __name__ == '__main__':
    fetch(sys.argv[1], sys.argv[2])
