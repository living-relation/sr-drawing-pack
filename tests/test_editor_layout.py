"""ADR-163 (Daniel, 2026-12-21): the editor's screen stays put. A fixed tool ribbon and side tabs, icons with short
names, no paragraphs in the side panel, and no link lines drawn over the sheet."""
import os
import re

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing', 'drawing_editor', 'static')


def read(name):
    with open(os.path.join(STATIC, name), encoding='utf-8') as f:
        return f.read()


def block(html, start, end):
    return html[html.index(start):html.index(end, html.index(start))]


def test_side_tabs_are_five_and_each_has_its_pane():
    html = read('index.html')
    tabs = re.findall(r'data-tab="(\w+)"', html)
    assert tabs == ['views', 'props', 'bom', 'sheet', 'checks']
    assert re.findall(r'data-pane="(\w+)"', html) == tabs


def test_every_ribbon_tool_has_an_icon_and_a_short_name_and_is_never_hidden():
    ribbon = block(read('index.html'), 'id="ribbon"', '</nav>')
    buttons = re.findall(r'<button([^>]*)>(.*?)</button>', ribbon, re.S)
    assert len(buttons) >= 16
    for attrs, inside in buttons:
        assert '<use href="#i-' in inside, attrs
        assert len(re.search(r'<span>([^<]+)</span>', inside).group(1).split()) <= 2, inside
        assert ' hidden' not in attrs, attrs


def test_every_icon_used_is_in_the_page():
    html, js = read('index.html'), read('editor.js')
    have = set(re.findall(r'<symbol id="i-([\w-]+)"', html))
    used = set(re.findall(r'href="#i-([\w-]+)"', html)) | set(re.findall(r"\bicon\('([\w-]+)'", js))
    assert used <= have, used - have


def test_the_side_panel_has_no_paragraphs():
    side = block(read('index.html'), 'id="side-tabs"', '<footer')
    side = re.sub(r'<div[^>]*id="explode-window".*', '', side, flags=re.S)
    texts = [t.strip() for t in re.findall(r'>([^<>]+)<', side)]
    assert not [t for t in texts if len(t) > 60]


def test_no_link_lines_over_the_sheet():
    assert 'vlink' not in read('index.html') and 'vlink' not in read('editor.js')


def test_there_is_no_choice_of_window():
    """ADR-274: a drawing always opens in SR Drawing's own window."""
    assert 'Open as' not in read('index.html') and 'editor-window' not in read('index.html') + read('editor.js')


def test_a_failed_command_shows_over_the_sheet():
    assert re.search(r'#status\.bad \{[^}]*position: fixed', read('index.html'))
