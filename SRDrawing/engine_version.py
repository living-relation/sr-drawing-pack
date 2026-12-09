"""The engine's version and the check against the version the IAP server runs (ADR-103, ADR-114).

The version lives in one file, `SRDrawing/VERSION`: `MAJOR.MINOR.PATCH` on a release tag (`vMAJOR.MINOR.PATCH`,
annotated, on main), and the next version with `-dev` on main between releases. The IAP server answers the tag it
runs through `scad_engine_release()` ({"tag": "vX.Y.Z"} or {"tag": null}); the add-in checks at sign-in and right
before Save to vault:
    server tag null (or no such call yet)  -> skip
    same version                           -> ok
    a -dev build, any other tag            -> warn only
    a release build, any other tag         -> block Save to vault

Pure Python. No Fusion import.
"""
import os
import re

VERSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'VERSION')
VERSION_RE = re.compile(r'^(\d+)\.(\d+)\.(\d+)(-dev)?$')
TAG_RE = re.compile(r'^v(\d+)\.(\d+)\.(\d+)$')
OUT_OF_DATE = 'SR Drawing is out of date: run pull.cmd'


def read(path=VERSION_FILE):
    """The version in the VERSION file, for example '0.1.0' or '0.1.0-dev'. A bad file raises ValueError."""
    with open(path, encoding='utf-8') as f:
        text = f.read().strip()
    if not VERSION_RE.match(text):
        raise ValueError('%s holds %r; it must be MAJOR.MINOR.PATCH or MAJOR.MINOR.PATCH-dev' % (path, text))
    return text


def is_dev(version):
    return version.endswith('-dev')


def tag_of(version):
    """The release tag of a release version ('0.1.0' -> 'v0.1.0'); None for a -dev build."""
    return None if is_dev(version) else 'v' + version


def check(server_tag, version=None):
    """What to do about the server's engine tag: {'action': skip | ok | warn | block, 'message': text}."""
    version = version or read()
    if not server_tag:
        return {'action': 'skip', 'message': ''}
    if not TAG_RE.match(server_tag):
        return {'action': 'warn', 'message': 'the vault names engine release %r, which is not a vX.Y.Z tag' % server_tag}
    if tag_of(version) == server_tag:
        return {'action': 'ok', 'message': ''}
    if is_dev(version):
        return {'action': 'warn', 'message': 'this is a development build of SR Drawing (%s); the vault runs %s'
                % (version, server_tag)}
    return {'action': 'block', 'message': '%s (this PC has v%s, the vault runs %s).' % (OUT_OF_DATE, version,
                                                                                    server_tag)}
