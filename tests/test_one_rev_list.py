"""ADR-319: every row of the list of ways tried has a test that exists."""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))


def test_every_way_on_the_list_has_its_test():
    with open(os.path.join(HERE, '..', 'docs', 'engine', 'one-rev-test-list.md'), encoding='utf-8') as f:
        rows = [line for line in f if re.match(r'\| \d+\.\d+ \|', line)]
    assert len(rows) >= 40
    for row in rows:
        named = re.findall(r'`(test_\w+\.py)::(test_\w+)`', row)
        assert named, row
        for name, test in named:
            with open(os.path.join(HERE, name), encoding='utf-8') as f:
                assert 'def %s(' % test in f.read(), test
