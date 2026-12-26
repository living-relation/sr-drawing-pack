"""The short list of decisions (ADR-321): an entry moves to the archive word for word, and none is ever lost."""
import json
import os
import re
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'decisions'))

import decisions as d  # noqa: E402

TEXT = """# Decisions

Append only.

## ADR-001: Old way (2026-11-19)
- Decision: draw it by hand.
## ADR-003: Lines are thin (2026-11-20, Daniel (in words); adds to ADR-001)
- Decision: 0.25 mm.

  A second paragraph, with trailing words.


## ADR-002: Every view has a scale (2026-11-20)
- Decision: always.
- Supersedes: ADR-001.

## ADR-004: Who may merge (2026-11-21; changes ADR-003)
- Decision: the owner.
"""
SORT = {'covered': {'3': {'tests': ['test_lines.py']}}, 'replaced': {'1': [2]}, 'finished': {}, 'stays': {'4': 'no test'}}


@pytest.fixture
def repo(tmp_path):
    for folder in ('docs', 'tools/decisions', 'tests'):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / 'docs/DECISIONS.md').write_text(TEXT, encoding='utf-8')
    (tmp_path / 'tests/test_lines.py').write_text('')
    (tmp_path / 'AGENTS.md').write_text('| Role | Location | Read when |\n' + d.ARCHIVE_ROW + '\n', encoding='utf-8')
    _sort(tmp_path, SORT)
    return tmp_path


def _sort(repo, sort):
    (repo / 'tools/decisions/sort.json').write_text(json.dumps(sort), encoding='utf-8')


def _entries(repo):
    out = {}
    for rel in (d.SHORT, d.ARCHIVE):
        out.update({n: e.rstrip('\n') for n, e in d.split(d.read(str(repo), rel))[1]})
    return out


def test_entries_move_word_for_word_and_one_line_stays(repo):
    before = _entries(repo)
    d.move(str(repo))
    assert _entries(repo) == before
    short, archive = d.read(str(repo), d.SHORT), d.read(str(repo), d.ARCHIVE)
    assert '- ADR-003: Lines are thin. Changed in part by ADR-004.' in short
    assert '- ADR-001: Old way. Replaced by ADR-002.' in short
    assert [n for n, _ in d.split(archive)[1]] == [1, 3]
    assert [n for n, _ in d.split(short)[1]] == [2, 4]      # nobody sorted 2, so it stays in full
    assert short.startswith('# Decisions\n\nAppend only.')


def test_an_entry_in_full_that_a_later_one_changes_is_named_on_the_list(repo):
    _sort(repo, {**SORT, 'covered': {}, 'stays': {'3': {'why': 'no test', 'changed_by': [2]}, '4': 'no test'}})
    d.move(str(repo))
    assert 'ADR-003 by ADR-002, ADR-004.' in d.read(str(repo), d.SHORT)
    assert d.check(str(repo)) == []


def test_a_second_move_changes_nothing_and_a_new_entry_can_follow_later(repo):
    d.move(str(repo))
    once = d.read(str(repo), d.SHORT), d.read(str(repo), d.ARCHIVE)
    d.move(str(repo))
    assert (d.read(str(repo), d.SHORT), d.read(str(repo), d.ARCHIVE)) == once
    with open(repo / d.SHORT, 'a', encoding='utf-8') as f:
        f.write('\n## ADR-005: Lines are thick (2026-11-22; changes ADR-003)\n- Decision: 0.5 mm.\n')
    assert any('out of date' in e for e in d.check(str(repo)))      # ADR-003's line has to name ADR-005 now
    _sort(repo, {**SORT, 'covered': {**SORT['covered'], '5': {'tests': ['test_lines.py']}}})
    d.move(str(repo))
    assert d.check(str(repo)) == []
    assert [n for n, _ in d.split(d.read(str(repo), d.ARCHIVE))[1]] == [1, 3, 5]
    assert 'Changed in part by ADR-004, ADR-005.' in d.read(str(repo), d.SHORT)


def test_the_check_finds_a_lost_a_doubled_and_an_untested_entry(repo):
    d.move(str(repo))
    archive = repo / d.ARCHIVE
    text = archive.read_text(encoding='utf-8')
    archive.write_text(re.sub(r'## ADR-003:.*', '', text, flags=re.S), encoding='utf-8')
    assert any('ADR-003' in e and 'lost' in e for e in d.check(str(repo)))
    archive.write_text(text + '\n## ADR-004: Who may merge (2026-11-21)\n', encoding='utf-8')
    assert any('ADR-004' in e and 'more than once' in e for e in d.check(str(repo)))
    archive.write_text(text, encoding='utf-8')
    (repo / 'tests/test_lines.py').unlink()
    assert any('ADR-003' in e and 'test is gone' in e for e in d.check(str(repo)))


def test_the_role_table_must_say_the_archive_is_read_by_entry(repo):
    guide = repo / 'AGENTS.md'
    right = guide.read_text(encoding='utf-8')
    guide.write_text(right.replace('only the entries your work touches', 'every session'), encoding='utf-8')
    assert d.check(str(repo)) == []         # nothing moved yet, so there is no archive to name
    d.move(str(repo))
    assert any('role table' in e for e in d.check(str(repo)))
    guide.write_text(right, encoding='utf-8')
    assert d.check(str(repo)) == []


def test_this_repos_own_decisions_split_without_a_loss(tmp_path):
    for rel in (d.SHORT, d.ARCHIVE, d.SORT):
        if os.path.exists(os.path.join(ROOT, rel)):
            os.makedirs(os.path.dirname(tmp_path / rel), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), tmp_path / rel)
    before = _entries(tmp_path)
    d.move(str(tmp_path))
    assert _entries(tmp_path) == before
    assert d.check(ROOT) == []
