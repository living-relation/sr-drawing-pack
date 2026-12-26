"""ADR-215: the "Work in sparkCAD" strip in Fusion shows what sparkCAD holds for the part in front.
ADR-220: its one button starts a change or checks out, by sparkCAD's own rules."""
import datetime
import json
import os
import types

import vault_strip
from srdp_lifecycle import strip, vault_client

NS = types.SimpleNamespace
UTC = datetime.timezone.utc
PDF = {'file_name': 'PRT-0036.pdf', 'stored': True}
STEP = {'file_name': 'PRT-0036.step', 'stored': True}
FLANGE = {
    'vault_id': 'PRT-0036', 'description': 'FLANGE, FUEL HANGER', 'rev': 'A', 'part_type_label': 'Part', 'customer': '',
    'customer_pn': '', 'department': 'Engineering', 'obsolete': False, 'checked_out_by': None, 'checked_out_by_name': None,
    'checked_out_by_me': False, 'checked_out_at': None, 'working': None,
    'released': {'rev': 'A', 'files': [STEP, PDF, {'file_name': 'PRT-0036.srdrawing', 'stored': True}]},
    'history': [{'action': 'Release', 'by': 'A. Approver', 'at': '2026-12-21T15:00:00+00:00'},
                {'action': 'Save', 'by': 'D. Engineer', 'at': '2026-12-21T14:05:00+00:00'}]}


def held(item, by='B. Other', mine=False):
    return dict(item, checked_out_by='uid', checked_out_by_name=by, checked_out_by_me=mine,
                checked_out_at='2026-12-22T13:30:00+00:00', working={'files': [PDF]})


# ---- the words (plain Python) ----
def test_a_released_part_nobody_has():
    card = strip.card('PRT-0036', FLANGE, 'https://x/?item=PRT-0036', zone=UTC, asked='09:15')
    assert card['mode'] == 'item' and card['rev'] == 'A' and card['state'] == {'text': 'Released Rev A', 'tone': 'ok'}
    assert card['lock']['tone'] == 'free' and card['lock']['text'] == 'Not checked out'
    assert 'Edit freely' in card['lock']['save']         # nobody is stopped from opening or editing (Daniel, C7c)
    assert card['description'] == 'FLANGE, FUEL HANGER' and card['fields'][1] == ['Customer', '']
    assert [f[0] for f in card['fields']] == [label for label, _key in strip.FIELDS]      # the rows never move
    assert card['documents'] == {'names': ['PRT-0036.pdf', 'PRT-0036.srdrawing', 'PRT-0036.step'], 'more': 0,
                                 'of': 'released'}
    assert card['last'] == {'who': 'D. Engineer', 'when': '2026-12-21 14:05', 'what': 'Save'}      # the save, not the release
    assert card['asked'] == '09:15' and card['url'].endswith('PRT-0036')


def test_who_has_it_and_since_when():
    mine = strip.card('PRT-0036', held(FLANGE, 'Me', mine=True), zone=UTC)
    assert mine['lock'] == {'text': 'Checked out by you', 'tone': 'mine', 'since': '2026-12-22 13:30',
                            'save': 'You can save changes.'}
    assert mine['state'] == {'text': 'Change open on Rev A', 'tone': 'work'} and mine['documents']['of'] == 'open change'
    other = strip.card('PRT-0036', held(FLANGE), zone=UTC)
    assert other['lock']['text'] == 'Checked out by B. Other' and other['lock']['tone'] == 'other'
    assert 'Save As' in other['lock']['save']
    assert strip.card('PRT-0036', dict(FLANGE, obsolete=True))['state']['tone'] == 'off'
    fresh = strip.card('PRT-0090', dict(held(FLANGE, 'Me', True), released=None, rev=''))
    assert fresh['state']['text'] == 'Change open, not released yet'


def test_nothing_scrolls_lists_are_cut():
    files = [{'file_name': 'f%02d.dxf' % i, 'stored': True} for i in range(11)] + [{'file_name': 'lost.pdf', 'stored': False}]
    docs = strip.card('PRT-0036', dict(FLANGE, released={'files': files}))['documents']
    assert len(docs['names']) == strip.DOCS_SHOWN and docs['more'] == 11 - strip.DOCS_SHOWN
    numbers = ['PRT-%04d' % i for i in range(1, 10)]
    items = {n: held(FLANGE) for n in numbers}
    items['PRT-0002'] = held(FLANGE, 'Me', mine=True)       # yours is not someone else's
    items['PRT-0003'] = FLANGE                              # free
    parts = strip.others(items, numbers + ['PRT-7777'], subject='PRT-0001')
    assert parts['count'] == 6 and len(parts['rows']) == strip.PARTS_SHOWN and parts['more'] == 2
    assert parts['rows'][0] == {'number': 'PRT-0004', 'who': 'B. Other'}


def test_a_number_sparkcad_does_not_have_and_names():
    assert strip.card('PRT-0099', None)['mode'] == 'new'
    assert strip.number_in('PRT-0036 flange v3') == 'PRT-0036' and strip.number_in('Bracket') == ''
    assert strip.number_in('FH-201_Flange') == ''           # not a vault number
    assert strip.when('nonsense') == '' and strip.when(None) == ''


def test_the_client_reads_one_number_or_the_whole_list_once(monkeypatch):
    v = vault_client.HttpVault('http://vault.test')
    asked = []

    def rpc(name, args):
        asked.append((name, args))
        return [dict(FLANGE), dict(FLANGE, vault_id='PRT-00360'), dict(FLANGE, vault_id='ASY-0007')]
    monkeypatch.setattr(v, '_rpc', rpc)
    assert list(v.cards([' prt-0036 '])) == ['PRT-0036'] and asked == [('scad_bundles', {'p_query': 'PRT-0036'})]
    assert sorted(v.cards(['PRT-0036', 'ASY-0007', 'PRT-9999'])) == ['ASY-0007', 'PRT-0036']
    assert asked[-1] == ('scad_bundles', {'p_query': ''}) and len(asked) == 2 and v.cards([]) == {}


# ---- the Fusion side, with stand-ins ----
class Palette:
    def __init__(self, owner):
        self.owner, self.isVisible, self.isValid, self.got, self.docked = owner, False, True, [], False

    def sendInfoToHTML(self, action, data):
        self.got.append((action, json.loads(data)))

    def setMinimumSize(self, *_a):
        pass

    def deleteMe(self):
        self.owner.made = None


class Palettes:
    def __init__(self):
        self.made, self.count = None, 0

    def itemById(self, _id):
        return self.made

    def add(self, _id, name, page, visible, close, resizable, width, height):
        assert not visible and close and name == 'sparkCAD' and page == 'file:///strip.html' and width <= 300
        self.made, self.count = Palette(self), self.count + 1
        return self.made


class Client:
    def __init__(self, items):
        self.items, self.asked = items, []

    def adopt(self, token):
        assert token == {'access_token': 't'}

    def cards(self, numbers):
        self.asked.append(list(numbers))
        if isinstance(self.items, Exception):
            raise self.items
        return {n: self.items[n] for n in numbers if n in self.items}

    def item_url(self, number):
        return 'https://iap.example/spark_cad/?item=' + number

    engineer, refuse = True, None

    def access(self):
        return 'engineer' if self.engineer else 'readonly'

    def _step(self, what, item_id):
        self.did = getattr(self, 'did', []) + [(what, item_id)]
        if self.refuse:
            raise vault_client.VaultRefused(self.refuse, 400, self.refuse)
        for number, item in self.items.items():
            if item.get('item_id') == item_id:
                self.items[number] = dict(held(item, 'Me', mine=True), item_id=item_id)

    def start_change(self, item_id):
        self._step('start', item_id)

    def check_out(self, item_id):
        self._step('checkout', item_id)


def component(name):
    return NS(name=name)


def design(name='ASY-0007 FUEL HANGER', parts=()):
    root = component(name)
    d = NS(rootComponent=root, activeComponent=root, parentDocument=NS(name=name))
    d.allComponents = [root] + [component(p) for p in parts]
    return d


def make(doc, items, token=True, lock=None):
    client = Client(items)
    ui = NS(palettes=Palettes(), activeSelections=NS(item=lambda _i: (_ for _ in ()).throw(IndexError())))
    app = NS(activeDocument=doc)
    s = vault_strip.Strip(app, ui, lock, lambda: {'access_token': 't'} if token else None, lambda: client,
                          lambda: s.ran.append('signin'), lambda d: d, 'file:///strip.html',
                          wire=lambda palette: s.ran.append('wired'),
                          dock=lambda palette: setattr(palette, 'docked', True),
                          open_url=lambda url: s.ran.append(url), clock=lambda: s.time[0], now=lambda: '09:15')
    s.ran, s.time, s.vault, s.posted = [], [0.0], client, []
    s.post = lambda what: (s.posted.append(what), s.answered(what))
    s._again = lambda: s.ran.append('timer')
    s.ask_later_real = s.ask_later

    def ask(numbers):       # the thread's work, done at once
        numbers = sorted(n for n in numbers if n)
        if s.asking or not numbers or not s.sign_in():
            return
        client.adopt(s.sign_in())
        s.asking = True
        try:
            s.answered({'numbers': numbers, 'items': client.cards(numbers), 'engineer': client.engineer})
        except vault_client.VaultError as e:
            s.answered({'numbers': numbers, 'problem': str(e)})
    s.ask_later = ask
    s.run = lambda work: work()
    s.changes = []
    s.changed = lambda: s.changes.append(1)
    return s


def shown(s):
    return s.ui.palettes.made.got[-1][1]


def test_it_opens_by_itself_for_a_vault_model_docked_right_and_asks_once():
    s = make(design(parts=['PRT-0036 FLANGE', 'PRT-0037 STRUT', 'M6 washer']),
             {'ASY-0007': dict(FLANGE, vault_id='ASY-0007', description='FUEL HANGER'), 'PRT-0036': held(FLANGE),
              'PRT-0037': dict(FLANGE, vault_id='PRT-0037')})
    s.came_up()
    palette = s.ui.palettes.made
    assert palette.isVisible and palette.docked and s.ran == ['timer', 'wired']
    assert s.vault.asked == [['ASY-0007', 'PRT-0036', 'PRT-0037']]         # one question for the model and its parts
    card = shown(s)
    assert card['number'] == 'ASY-0007' and card['subject'] == 'Open model' and card['asked'] == '09:15'
    assert card['parts'] == {'rows': [{'number': 'PRT-0036', 'who': 'B. Other'}], 'more': 0, 'count': 1}
    s.came_up()
    s.selected()
    assert len(s.vault.asked) == 1 and len(palette.got) == 1               # nothing new: no question, no redraw
    s.time[0] = 61
    s.answered({'tick': s.timer})
    assert len(s.vault.asked) == 2                                         # the minute's refresh
    s.answered({'tick': s.timer - 1})                                      # an older timer does nothing
    assert len(s.vault.asked) == 2


def test_it_follows_the_picked_part_and_the_part_edited_in_place():
    doc = design(parts=['PRT-0036 FLANGE'])
    s = make(doc, {'ASY-0007': dict(FLANGE, vault_id='ASY-0007'), 'PRT-0036': held(FLANGE, 'Me', mine=True)})
    s.came_up()
    flange = doc.allComponents[1]
    s.ui.activeSelections = NS(item=lambda _i: NS(entity=NS(assemblyContext=NS(component=flange))))
    s.selected()
    assert shown(s)['number'] == 'PRT-0036' and shown(s)['subject'] == 'Selected part'
    assert shown(s)['lock']['tone'] == 'mine' and len(s.vault.asked) == 1      # known already: no new question
    s.ui.activeSelections = NS(item=lambda _i: NS(entity=NS(assemblyContext=NS(component=doc.rootComponent))))
    s.selected()
    assert shown(s)['number'] == 'ASY-0007'
    s.ui.activeSelections = NS(item=lambda _i: (_ for _ in ()).throw(IndexError()))
    doc.activeComponent = flange
    s.selected()
    assert shown(s)['number'] == 'PRT-0036' and shown(s)['subject'] == 'Part being edited'


def test_closed_stays_closed_until_another_vault_model_comes_up():
    first, second = design('PRT-0036 FLANGE'), design('PRT-0037 STRUT')
    s = make(first, {'PRT-0036': FLANGE})
    s.came_up()
    s.ui.palettes.made.isVisible = False        # Fusion hides it when its Close is clicked
    s.closed()
    s.came_up()
    assert not s.ui.palettes.made.isVisible and not s.wanted
    s.app.activeDocument = second
    s.came_up()
    assert s.ui.palettes.made.isVisible and shown(s)['mode'] == 'new'      # sparkCAD does not have PRT-0037


def test_no_strip_without_a_vault_number_or_without_sparkcad_on_this_pc():
    s = make(design('Bracket'), {})
    s.came_up()
    assert s.ui.palettes.made is None and s.vault.asked == []
    s = make(design('PRT-0036 FLANGE'), {})
    s.client = lambda: None
    s.came_up()
    assert s.ui.palettes.made is None


def test_sign_in_no_answer_and_the_buttons():
    s = make(design('PRT-0036 FLANGE'), {'PRT-0036': FLANGE}, token=False)
    s.came_up()
    assert shown(s)['mode'] == 'signin' and s.vault.asked == []
    assert s.from_page('signin') == 'OK' and s.ran[-1] == 'signin'
    s.sign_in = lambda: {'access_token': 't'}
    s.signed_in()
    assert shown(s)['mode'] == 'item'
    s.from_page('open')
    assert s.ran[-1] == 'https://iap.example/spark_cad/?item=PRT-0036'
    s.vault.items = vault_client.VaultUnavailable('sparkCAD did not answer.')
    s.from_page('refresh')
    assert shown(s)['mode'] == 'item' and 'Shown as of 09:15' in shown(s)['stale']      # the last answer stays up
    assert len(s.vault.asked) == 2                                                      # and it does not ask in a loop
    lost = make(design('PRT-0036 FLANGE'), vault_client.VaultUnavailable('sparkCAD did not answer.'))
    lost.came_up()
    assert shown(lost)['mode'] == 'offline' and len(lost.vault.asked) == 1
    lost.from_page('ready')
    assert len(lost.ui.palettes.made.got) == 2                                          # the page asked for its card again


def test_fusion_took_the_panel_away_and_a_copy():
    s = make(design('PRT-0036 FLANGE'), {'PRT-0036': FLANGE})
    s.came_up()
    s.ui.palettes.made = None                   # a workspace switch deletes an add-in's panel
    s.show()
    assert s.ui.palettes.count == 2 and shown(s)['number'] == 'PRT-0036'
    s.start()                                   # the add-in started again: a fresh panel, wired to this run
    assert s.ui.palettes.count == 3 and s.ran.count('wired') == 3 and s.wanted
    s.stop()
    assert s.ui.palettes.made is None and not s.wanted
    for state, says in ((None, 'SR Drawing makes a new part of it'), ({'mine': True}, 'SR Drawing makes it PRT-0036')):
        lock = NS(identity=lambda d: ('PRT-0036', True), states=NS(get=lambda n, state=state: (state, '')))
        copy = make(design('PRT-0036 FLANGE'), {}, lock=lock)
        copy.wanted = True
        copy.show()
        assert shown(copy)['mode'] == 'copy' and says in shown(copy)['note'] and copy.vault.asked == []


def test_the_page_is_in_the_add_in_and_has_no_button_of_its_own_on_the_toolbar():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing')
    page = open(os.path.join(here, 'strip_page', 'strip.html'), encoding='utf-8').read()
    assert 'fusionJavaScriptHandler' in page and 'http' not in page.replace('http-equiv', '')      # nothing loaded from the web
    assert 'overflow: hidden' in page                                                               # nothing scrolls
    src = open(os.path.join(here, 'vault_strip.py'), encoding='utf-8').read()
    assert 'addButtonDefinition' not in src and 'add_command' not in src and 'commandStarting' not in src


# ---- ADR-220: Start change and Check out from the strip ----
def test_the_one_step_follows_sparkcads_rules():
    released = dict(FLANGE, item_id='i1')
    assert strip.action(released, True)['do'] == 'start' and strip.action(released, True)['sure']       # a second click
    assert strip.action(released, False) is None                                    # not a sparkCAD Engineer
    assert strip.action(dict(released, obsolete=True), True) is None
    assert strip.action(dict(released, released=None), True) is None                # never released: nothing to change
    open_change = dict(released, working={'files': [PDF]})
    assert strip.action(open_change, True) == {'do': 'checkout', 'text': 'Check out', 'item': 'i1'}
    waiting = dict(released, working={'files': [dict(PDF, approval='awaiting')]})
    assert strip.action(waiting, True) is None                                      # files wait for approval
    assert strip.action(held(released), True) is None and strip.action(held(released, 'Me', True), True) is None
    assert strip.card('PRT-0036', released, engineer=True)['action']['text'] == 'Start change'
    assert strip.card('PRT-0036', released)['action'] is None


def test_start_change_from_the_strip_checks_out_and_tells_the_lock():
    s = make(design('PRT-0036 FLANGE'), {'PRT-0036': dict(FLANGE, item_id='i1')})
    s.came_up()
    assert shown(s)['action']['do'] == 'start'
    s.from_page('checkout')                     # not the step on offer: nothing happens
    assert not hasattr(s.vault, 'did')
    s.from_page('start')
    assert s.vault.did == [('start', 'i1')] and s.changes == [1]
    assert shown(s)['lock']['tone'] == 'mine' and shown(s)['action'] is None and not shown(s)['busy']


def test_check_out_refused_by_sparkcad_is_said_in_the_strip_and_a_reader_gets_no_button():
    s = make(design('PRT-0036 FLANGE'), {'PRT-0036': dict(FLANGE, item_id='i1', working={'files': [PDF]})})
    s.came_up()
    s.vault.refuse = 'Checked out to B. Other'
    s.from_page('checkout')
    assert s.vault.did == [('checkout', 'i1')] and s.changes == []
    assert shown(s)['said'] == 'Checked out to B. Other' and shown(s)['lock']['tone'] == 'free'
    reader = make(design('PRT-0036 FLANGE'), {'PRT-0036': dict(FLANGE, item_id='i1')})
    reader.vault.engineer = False
    reader.came_up()
    assert shown(reader)['action'] is None
    reader.from_page('start')
    assert not hasattr(reader.vault, 'did')


def test_on_a_low_screen_only_the_middle_of_the_page_scrolls():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'SRDrawing', 'strip_page', 'strip.html')
    page = open(here, encoding='utf-8').read()
    middle = page[page.index('<div id="item">'):page.index('<div id="grow"')]
    assert 'overflow-y: auto' in page and "addEventListener('resize', fit)" in page
    for always_seen in ('head', 'lock', 'note', 'stale', 'act', 'open', 'refresh'):
        assert page.count('id="%s"' % always_seen) == 1 and 'id="%s"' % always_seen not in middle, always_seen


def test_the_client_uses_sparkcads_own_calls(monkeypatch):
    v = vault_client.HttpVault('http://vault.test')
    asked = []
    monkeypatch.setattr(v, '_rpc', lambda name, args: asked.append((name, args)))
    v.start_change('i1')
    v.check_out('i1')
    assert asked == [('scad_start_change', {'p_item': 'i1', 'p_comment': 'Started from Fusion'}),
                     ('scad_checkout', {'p_item': 'i1'})]
