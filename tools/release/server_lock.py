"""Make release/server-wheels.txt, the IAP lock of everything the engine needs on the server (ADR-115).

One line per file, "<file> <sha256> <url>", in the IAP lock format: the wheels for Ubuntu 24.04, Python 3.12,
manylinux x86_64 (from release/server-requirements.txt and their dependencies), then the .deb files a bare
Ubuntu 24.04 needs for them (from release/server-debs.txt and their dependencies). The server installs from these
files only, with no internet.

Ubuntu's archive drops a .deb's URL when an update replaces it, so the lock is made again for each release and the
IAP deploy keeps the files it fetched. (snapshot.ubuntu.com URLs would never move, but the service answered 5xx on
2026-12-09, so the lock does not depend on it.)

Run it inside a clean Ubuntu 24.04 (a fresh ubuntu:24.04 container). Installing pip first would pull in python3,
libssl and more, and apt would then leave them out of the lock, so apt lists the .debs of a bare server first:
    apt-get update && apt-get install --print-uris -qq --no-install-recommends -y $(grep -v '^#' release/server-debs.txt) > /tmp/uris
    apt-get install -y python3-pip && SERVER_LOCK_URIS=/tmp/uris python3 tools/release/server_lock.py The CI proof (checks.yml, server-container-proof) installs from the
list in a fresh container with no network, so a missing file fails there.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REL = os.path.join(ROOT, 'release')
PLATFORMS = ('manylinux_2_28_x86_64', 'manylinux_2_27_x86_64', 'manylinux_2_17_x86_64', 'manylinux2014_x86_64')


def _lines(name):
    with open(os.path.join(REL, name), encoding='utf-8') as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith('#')]


def wheels():
    with tempfile.TemporaryDirectory() as tmp:
        report = os.path.join(tmp, 'report.json')
        cmd = [sys.executable, '-m', 'pip', 'install', '--dry-run', '--quiet', '--ignore-installed',
               '--only-binary=:all:', '--python-version', '3.12', '--implementation', 'cp', '--abi', 'cp312',
               '--target', os.path.join(tmp, 't'), '--report', report]
        for p in PLATFORMS:
            cmd += ['--platform', p]
        subprocess.check_call(cmd + _lines('server-requirements.txt'))
        with open(report, encoding='utf-8') as f:
            got = json.load(f)['install']
    out = []
    for item in got:
        url = item['download_info']['url']
        sha = item['download_info']['archive_info']['hashes']['sha256']
        out.append((urllib.parse.unquote(url.rsplit('/', 1)[-1]), sha, url))
    return sorted(out)


def _sha256_of(url):
    for attempt in range(7):
        try:
            h = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=120) as resp:
                for block in iter(lambda: resp.read(1 << 20), b''):
                    h.update(block)
            return h.hexdigest()
        except OSError:
            if attempt == 6:
                raise
            time.sleep(min(30, 2 ** attempt))


def debs():
    uris = os.environ.get('SERVER_LOCK_URIS')
    if uris:
        with open(uris, encoding='utf-8') as f:
            text = f.read()
    else:
        text = subprocess.check_output(['apt-get', 'install', '--print-uris', '-qq', '--no-install-recommends', '-y']
                                       + _lines('server-debs.txt'), text=True)
    out = []
    for ln in text.splitlines():
        if not ln.startswith("'"):
            continue
        url = ln.split("'")[1].replace('http://', 'https://', 1)
        out.append((urllib.parse.unquote(url.rsplit('/', 1)[-1]), _sha256_of(url), url))
    return out          # apt's order: each .deb after the ones it needs


def main():
    rows = wheels() + debs()
    path = os.path.join(REL, 'server-wheels.txt')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        for row in rows:
            f.write(' '.join(row) + '\n')
    print('%s: %d files' % (path, len(rows)))


if __name__ == '__main__':
    main()
