"""The window opens at once and turns into the editor when the sheet is ready (ADR-195)."""
import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing'))

import waitpage  # noqa: E402

GET = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


@pytest.fixture
def page():
    opened = []
    p = waitpage.WaitPage(opener=opened.append)
    p.start('ASY-0007', 'HANGER <FUEL>')
    assert opened == [p.url]
    yield p
    p.finish(limit=0) if p._told else p._httpd.shutdown()


def _next(stream):
    for line in stream:
        if line.startswith(b'data: '):
            return json.loads(line[6:].decode('utf-8'))


def test_the_window_says_what_is_being_made_and_how_far_it_is(page):
    text = GET(page.url, timeout=5).read().decode('utf-8')
    assert 'ASY-0007' in text and 'HANGER &lt;FUEL&gt;' in text and waitpage.BALLOONS in text
    with GET(page.url + 'state', timeout=5) as stream:
        assert _next(stream) == {'step': 0}
        page.say(waitpage.BALLOONS)
        assert _next(stream) == {'step': 1}


def test_the_same_window_goes_on_to_the_editor(page):
    with GET(page.url + 'state', timeout=5) as stream:
        assert _next(stream) == {'step': 0}
        assert waitpage.hand_on(page.url, 'http://127.0.0.1:8770/') is True
        assert _next(stream) == {'url': 'http://127.0.0.1:8770/'}
    page.finish(limit=5)


def test_a_closed_window_lets_the_editor_open_its_own(page):
    assert waitpage.hand_on(page.url, 'http://127.0.0.1:8770/') is False
    page.finish(limit=5)
    assert waitpage.hand_on(page.url, 'http://127.0.0.1:8770/') is False      # nobody there any more
    assert waitpage.hand_on(None, 'http://127.0.0.1:8770/') is False


def test_it_only_sends_the_window_to_this_pc(page):
    with GET(page.url + 'state', timeout=5) as stream:
        _next(stream)
        with pytest.raises(urllib.error.HTTPError):
            GET(page.url + 'ready', data=b'https://example.com/', timeout=5)
        with pytest.raises(urllib.error.HTTPError):
            GET(page.url.rsplit('/', 2)[0] + '/ready', data=b'http://127.0.0.1:1/', timeout=5)


def test_a_failure_is_shown_not_swallowed(tmp_path, monkeypatch):
    import generate_sheet
    seen, opened = [], threading.Event()

    def watch(url):
        def read():
            with GET(url + 'state', timeout=5) as stream:
                while not seen or 'bad' not in seen[-1]:
                    seen.append(_next(stream))
            opened.set()
        threading.Thread(target=read, daemon=True).start()

    def broken(*_a, **_k):
        raise ValueError('the STEP is empty')
    made = waitpage.WaitPage(opener=watch)
    monkeypatch.setattr(waitpage, 'WaitPage', lambda: made)
    monkeypatch.setattr(generate_sheet, 'generate', broken)
    with pytest.raises(ValueError):
        generate_sheet.main(['generate_sheet.py', str(tmp_path)])
    assert opened.wait(5) and 'the STEP is empty' in seen[-1]['bad']


def test_an_existing_drawing_opens_without_the_waiting_window(tmp_path, monkeypatch):
    import generate_sheet
    monkeypatch.setattr(generate_sheet, 'signed_in_client', lambda: (None, None))
    monkeypatch.setattr(generate_sheet, 'open_existing', lambda *a: {'drawing': 'x', 'existing': True})
    made = waitpage.WaitPage(opener=lambda url: pytest.fail('opened a window'))
    assert generate_sheet.generate(str(tmp_path), open_editor=True, wait=made)['existing']
    assert made.url is None
    made.finish(limit=0)
