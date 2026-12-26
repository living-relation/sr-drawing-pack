"""Keep docs/DECISIONS.md short: rules held by code and a test move, word for word, to docs/DECISIONS-ARCHIVE.md (ADR-321).

    python tools/decisions/decisions.py            report: what would move, what stays and why, what nobody sorted yet
    python tools/decisions/decisions.py move       move every sorted entry and write the short list again
    python tools/decisions/decisions.py check      exit 1 when an entry is lost, doubled or its line is out of date

`sort.json` beside this file says where each entry belongs:
    covered    code does it and the named tests fail when it stops doing it
    replaced   a later entry took its place
    finished   a one-time job that is over
    stays      why the entry stays in full (nothing tests it, or part of it is not built)
A later entry that changes an older one is found by its heading; `changed_by` names one whose heading does not say so.
An entry nobody sorted stays in full. New entries go at the end of docs/DECISIONS.md in full, as before.
"""
import json
import os
import re
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHORT = os.path.join('docs', 'DECISIONS.md')
ARCHIVE = os.path.join('docs', 'DECISIONS-ARCHIVE.md')
SORT = os.path.join('tools', 'decisions', 'sort.json')
GUIDE = 'AGENTS.md'
# The role table's row of the archive, word for word: the session start reads from it that the archive is opened by entry.
# "every session" in it would make every agent read the whole archive again.
ARCHIVE_ROW = ('| Decisions archive | `docs/DECISIONS-ARCHIVE.md` (full text of decisions moved out of the log, word for word, '
               'still binding; the log keeps a line with each one\'s ID) | only the entries your work touches: open each before '
               'changing what it covers, never the whole file |')
BEGIN = '<!-- short list: written by tools/decisions/decisions.py, never by hand -->'
END = '<!-- end of the short list -->'

ARCHIVE_HEAD = """# Decisions, full text of the ones on the short list

Open only the entry you need: before you change what a rule on the short list in `DECISIONS.md` says, read its entry here.
Never read this file from top to bottom. These entries bind as much as the ones in `DECISIONS.md`; where two differ, the
later number wins. Never edit an entry: a change is a new entry in `DECISIONS.md` that names the one it changes.
"""

LIST_HEAD = """## Short list

One line per decision whose full text is in [DECISIONS-ARCHIVE.md](DECISIONS-ARCHIVE.md). Every line binds; where it names a
later decision, the later one wins. Before you change what a line says, read that entry there (search for `## ADR-<number>:`).
The decisions below this list are in full because no test holds them yet, or because they are new."""

ENTRY = re.compile(r'(?m)^(?=## ADR-\d+)')
NUMBER = re.compile(r'## ADR-(\d+)')
LINE = re.compile(r'(?m)^- ADR-(\d+): ')
TEST = re.compile(r'tests/([\w/]*test_\w+\.py)')


class Problem(Exception):
    pass


def split(text):
    """(what stands before the first entry, [(number, entry text)]) in the file's own order."""
    head, *entries = ENTRY.split(text)
    return head, [(int(NUMBER.match(e).group(1)), e) for e in entries]


def read(root, rel):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return ''
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def load(root):
    """{number: (kind, value)} from sort.json; an entry sorted twice is an error."""
    out = {}
    for kind, entries in json.loads(read(root, SORT)).items():
        for number, value in entries.items():
            if int(number) in out:
                raise Problem('ADR-%s is sorted twice in %s' % (number, SORT))
            out[int(number)] = (kind, value)
    return out


def title(entry):
    """The heading without its number and without the closing brackets that hold the date and the history."""
    text = re.sub(r'^## ADR-\d+:?\s*', '', entry.split('\n', 1)[0]).strip()
    return re.sub(r'\s*\((?:[^()]|\([^()]*\))*20\d\d-\d\d-\d\d.*$', '', text)


def changed_by(entries):
    """{number: later numbers that say in their heading or Supersedes line that they change or replace it}."""
    out = {}
    verbs = r'(?:replac|supersed|withdraw|chang|amend|narrow|refin)\w*'
    for number, entry in entries:
        lines = entry.split('\n', 1)[0] + '\n' + '\n'.join(re.findall(r'(?m)^- Supersedes:.*', entry))
        for part in re.split(r'[;\n]', lines):
            found = re.search(verbs + r'(.*)', part, re.I)
            for old in re.findall(r'ADR-(\d+)', found.group(1)) if found else ():
                if int(old) < number:
                    out.setdefault(int(old), set()).add(number)
    return out


def names(numbers):
    return ', '.join('ADR-%03d' % n for n in sorted(numbers))


def line(number, entry, kind, value, later):
    """The short list's line of one entry."""
    text = title(entry)
    if kind == 'covered':
        text = value.get('rule', text)
        later = later | set(value.get('changed_by', ()))
        note = 'Changed in part by %s.' % names(later) if later else ''
    elif kind == 'replaced':
        note = 'Replaced by %s.' % names(value)
    else:
        note = 'Finished.'
    text = text.rstrip('.') + '.'
    return '\n'.join(textwrap.wrap('- ADR-%03d: %s %s' % (number, text, note), 130, subsequent_indent='  ',
                                   break_long_words=False, break_on_hyphens=False))


def short_list(archived, everything, sort):
    later = changed_by(everything)
    out = [BEGIN, LIST_HEAD, '']
    for heading, kinds in (('### Rules that code and a test hold', ('covered',)),
                           ('### Replaced or finished: kept as history', ('replaced', 'finished'))):
        rows = [line(n, e, *sort[n], later.get(n, set())) for n, e in sorted(archived) if sort[n][0] in kinds]
        out += [heading, ''] + rows + ['']
    moved = {n for n, _ in archived}
    for n, (kind, value) in sort.items():
        if kind == 'stays' and isinstance(value, dict):
            later.setdefault(n, set()).update(value['changed_by'])
    changed = ['ADR-%03d by %s' % (n, names(later[n])) for n, _ in sorted(everything) if n in later and n not in moved]
    if changed:
        out += ['### In full below, but changed in part by a later one', '',
                textwrap.fill('; '.join(changed) + '.', 130, break_on_hyphens=False), '']
    return '\n'.join(out + [END]) + '\n\n'


def without_list(head):
    if BEGIN not in head:
        return head
    before, rest = head.split(BEGIN, 1)
    return before + rest.split(END, 1)[1].lstrip('\n')


def tidy(entries):
    return ''.join(e.rstrip('\n') + '\n\n' for _, e in entries).rstrip('\n') + '\n' if entries else ''


def state(root):
    head, full = split(read(root, SHORT))
    archive_head, archived = split(read(root, ARCHIVE))
    numbers = [n for n, _ in full + archived]
    twice = sorted({n for n in numbers if numbers.count(n) > 1})
    if twice:
        raise Problem('%s stand more than once in %s and %s' % (names(twice), SHORT, ARCHIVE))
    return head, full, archived, load(root)


def built(root):
    """The two files as they must be after a move: {path: text}. Checks that no entry changed or got lost."""
    head, full, archived, sort = state(root)
    moving = [(n, e) for n, e in full if sort.get(n, ('stays',))[0] != 'stays']
    staying = [(n, e) for n, e in full if sort.get(n, ('stays',))[0] == 'stays']
    unknown = [n for n, _ in archived if sort.get(n, ('stays',))[0] == 'stays']
    if unknown:
        raise Problem('%s: in %s, but %s does not say why' % (names(unknown), ARCHIVE, SORT))
    archive = archived + moving
    if not archive:
        return {}
    short = without_list(head).rstrip('\n') + '\n\n' + short_list(archive, full + archived, sort) + tidy(staying)
    out = {SHORT: short, ARCHIVE: ARCHIVE_HEAD + '\n' + tidy(archive)}
    before = {n: e.rstrip('\n') for n, e in full + archived}
    after = {n: e.rstrip('\n') for text in out.values() for n, e in split(text)[1]}
    if before != after:
        raise Problem('entries would change: %s' % names(n for n in before if before[n] != after.get(n)))
    return out


def check(root):
    """What is wrong with the two files and sort.json, as lines of text. Moves nothing."""
    try:
        head, full, archived, sort = state(root)
        errors = []
        have = {n for n, _ in full + archived}
        gone = sorted(set(sort) - have)
        if gone:
            errors.append('%s: in neither file, but sorted in %s: an entry got lost' % (names(gone), SORT))
        for n, (kind, value) in sorted(sort.items()):
            if kind not in ('covered', 'replaced', 'finished', 'stays'):
                errors.append('ADR-%03d: unknown kind "%s" in %s' % (n, kind, SORT))
            if kind == 'covered':
                missing = [t for t in value['tests'] if not os.path.exists(os.path.join(root, 'tests', t))]
                if missing or not value['tests']:
                    errors.append('ADR-%03d: its test is gone (%s): name the one that holds the rule now in %s, or say there '
                                  'why the entry stays' % (n, ', '.join(missing) or 'none named', SORT))
            if kind == 'replaced' and [b for b in value if b <= n or b not in have]:
                errors.append('ADR-%03d: replaced by an entry that is not a later one' % n)
        if archived and ARCHIVE_ROW not in read(root, GUIDE).splitlines():
            errors.append('%s: the role table needs this row, word for word: %s' % (GUIDE, ARCHIVE_ROW))
        listed = {int(n) for n in LINE.findall(head)}
        if listed != {n for n, _ in archived}:
            errors.append('%s: on the short list or in %s, not in both' % (names(listed ^ {n for n, _ in archived}), ARCHIVE))
        elif archived:
            # Entries still to move are fine; the lines of the moved ones must be up to date.
            want = short_list(archived, full + archived, sort).strip()
            if BEGIN not in head or BEGIN + head.split(BEGIN, 1)[1].split(END, 1)[0] + END != want:
                errors.append('the short list in %s is out of date: run python tools/decisions/decisions.py move' % SHORT)
        return errors
    except Problem as e:
        return [str(e)]


def move(root):
    for rel, text in built(root).items():
        if read(root, rel) != text:
            with open(os.path.join(root, rel), 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)


def report(root):
    _, full, archived, sort = state(root)
    size = {n: len(e.encode('utf-8')) for n, e in full + archived}
    print('%d entries in full (%d KB), %d in the archive (%d KB)' % (
        len(full), sum(size[n] for n, _ in full) // 1024, len(archived), sum(size[n] for n, _ in archived) // 1024))
    for kind in ('covered', 'replaced', 'finished'):
        rows = [n for n, _ in full if sort.get(n, ('',))[0] == kind]
        print('to move, %s: %d (%d KB)' % (kind, len(rows), sum(size[n] for n in rows) // 1024))
    print('stay in full:')
    for n, _ in sorted(full):
        if sort.get(n, ('',))[0] == 'stays':
            why = sort[n][1]
            print('  ADR-%03d %s' % (n, why['why'] if isinstance(why, dict) else why))
    print('not sorted yet, so they stay in full:')
    for n, e in full:
        if n not in sort:
            print('  ADR-%03d %s (tests it names: %s)' % (n, title(e), ', '.join(sorted(set(TEST.findall(e)))) or 'none'))
    later = changed_by(full + archived)
    late = {n: later[n] for n, (kind, _) in sort.items() if kind == 'stays' and n in later}
    print('stay in full but a later entry changes them:')
    for n in sorted(late):
        print('  ADR-%03d by %s' % (n, names(late[n])))


def main(argv, root=ROOT):
    command = argv[0] if argv else 'report'
    if command == 'check':
        errors = check(root)
        for e in errors:
            print('FAIL', e)
        return 1 if errors else 0
    if command not in ('report', 'move'):
        print(__doc__)
        return 2
    try:
        (move if command == 'move' else report)(root)
    except Problem as e:
        print('FAIL', e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
