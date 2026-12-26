"""Whose record does a component write to? (ADR-322). Fusion's cloud keeps the part number and description of a component in
a record. A file made with Save As, or copied in the hub, uses the record of the file it came from until it has a part number
of its own: what is written on the copy then changes the first file too, at once and with no new version. A number that another
file has ties the two files in the same way, and Fusion says nothing about it. So nothing is written to a component before
`ready` says that the record is its own and the new number is free. SR BOM writes through SR Drawing's code, so it has the same
check. SR Fastener writes only to a part it has just made."""
import json
import time

RECORD = ('{ id component { id isStandalone name { value } partNumber { value } description { value } primaryModel { id designItem { name tipRootModel { id } } } } }')
ASK = 'query($modelId: ID!) { model(modelId: $modelId) %s }' % RECORD
MODEL = '%s: model(modelId: $%s) ' + RECORD
MANY = 40       # models in one question. Fusion's cloud answers 400 above 58 of them with these fields: it counts points for
                # every field asked, so ask for more and it takes fewer (work Fusion 2026-12-26)
TAKEN = ('query($hubId: ID!, $partNumber: String!) { sharedPartNumber(hubId: $hubId, partNumber: $partNumber) { isPresent isModeled '
         'component { primaryModel { designItem { name } } } } }')
GIVE = ('mutation($input: AssignPartNumberInput!) { assignModelPartNumber(input: $input) { model { id component { id isStandalone '
        'partNumber { value } primaryModel { id } } } } }')
TEXT = 'mutation($input: UpdateComponentDescriptionInput!) { updateComponentDescription(input: $input) { id description { value } } }'
OWN_FIRST = 'Give it its own part number first.'       # ends every text about a number that another file has
WAIT = 'Fusion is still working on this file in its cloud. Try again in a minute.'
GIVEN_WAIT_S = 3    # right after a component got its own record, Fusion still writes to the old one (seen live 2026-12-24)
_given = {}         # {model id: when it got a number of its own}


def _send(query, variables):
    import adsk.core
    request = adsk.core.HttpRequest.create('mfgdm://v3', adsk.core.HttpMethods.PostMethod)
    request.setHeader('Content-type', 'application/json; charset=utf-8')
    request.data = json.dumps({'query': query, 'variables': variables})
    answer = request.executeSync()
    if answer.statusCode != 200:
        raise RuntimeError('Fusion\'s cloud answered %s' % answer.statusCode)
    data = json.loads(answer.data)
    if data.get('errors') or not data.get('data'):
        raise RuntimeError(str(((data.get('errors') or [{}])[0] or {}).get('message') or 'an empty answer'))
    return data['data']


def _hub():
    import adsk.core
    return adsk.core.Application.get().data.activeHub.mfgdmId


def _file(comp):
    """The Fusion file the component is in, None while it was never saved."""
    try:
        return comp.parentDesign.parentDocument.dataFile
    except Exception:  # noqa: BLE001 - a design with no file yet raises here
        return None


def _data(comp, design):
    """The component's entry in Fusion's cloud: the design has it for its top component, a placement for every other one
    (component.dataComponent gives an empty id, seen live 2026-12-24)."""
    root = design.rootComponent
    if root.id == comp.id:
        return design.rootDataComponent
    placed = root.allOccurrencesByComponent(comp)
    return placed.item(0).dataComponent if placed.count else None


def _state(model):
    """('own' | 'first' | 'copy' | 'split', the file whose record it is, its number). 'first': the record is this model's, others use it
    too. 'copy': it is another file's. 'split': it is that of a part inside another file. Split off an assembly, a part keeps that record,
    and it is the only thing that tells it from a copy (62 of 62 in work Fusion, 2026-12-26)."""
    record = model['component']
    text = [((record.get(k) or {}).get('value') or '') for k in ('name', 'partNumber')]
    first = record.get('primaryModel') or {}
    if first.get('id') not in (None, model['id']):
        file = first.get('designItem') or {}
        top = (file.get('tipRootModel') or {}).get('id')
        return ['split' if top and top != first['id'] else 'copy', file.get('name') or text[0], text[1]]
    return ['first' if record.get('isStandalone') is False else 'own'] + text


def on_record(design):
    """True when Fusion can say whose record a part of the design uses (Fusion before May 2024 cannot)."""
    return hasattr(design, 'rootDataComponent')


def look(comp, design, send=_send):
    """('own' | 'first' | 'copy' | 'split' | 'wait', the model's id, the file whose record it is, its number)."""
    if _file(comp) is None or not on_record(design):
        return 'own', '', '', ''        # never saved: no record yet
    data = _data(comp, design)
    model_id = data.mfgdmModelId if data is not None else ''
    if not model_id:
        return 'wait', '', '', ''
    state, name, number = _state(send(ASK, {'modelId': model_id})['model'])
    return state, model_id, name, number


def of_other_files(parts, inside, design, send=None):
    """{part id: the name of the file} of the parts whose number is another file's (ADR-344): typed by hand in Fusion, which says nothing
    and shows the other file's description from then on. parts: {part id: component} to look at. inside: every component in this
    file; one that shares with another part of the same file is not meant here. {} when Fusion's cloud does not say: `ready` asks again
    before anything is written."""
    if not parts or _file(design.rootComponent) is None or not on_record(design):
        return {}
    try:
        ours = {_model(c, design) for c in inside}
        return {part: _state(record)[1] for part, record in _records(parts, design, send).items()
                if _state(record)[0] in ('copy', 'split') and record['component']['primaryModel']['id'] not in ours}
    except Exception:  # noqa: BLE001
        return {}


def _model(comp, design):
    data = _data(comp, design)
    return data.mfgdmModelId if data is not None else ''


def _records(parts, design, send=None):
    """{part id: the cloud's record} of the parts that have one, MANY in one question. parts: {part id: component}."""
    asked, out = [(part, _model(comp, design)) for part, comp in parts.items()], {}
    asked = [(part, model_id) for part, model_id in asked if model_id]
    for at in range(0, len(asked), MANY):
        some = {'m%d' % i: pair for i, pair in enumerate(asked[at:at + MANY])}
        answer = (send or _send)('query(%s) { %s }' % (', '.join('$%s: ID!' % k for k in some), ' '.join(MODEL % (k, k) for k in some)),
                                 {k: model_id for k, (_part, model_id) in some.items()})
        out.update({part: answer[key] for key, (part, _model_id) in some.items() if answer.get(key)})
    return out


def words(parts, design, send=None):
    """{part id: [part number, description]} as Fusion shows them, in one question: 63 parts took 1.1 s, field by field 49 s, with no
    difference, also right after one was typed, and for parts without a number, which have a time stamp (work Fusion 2026-12-26). Left out,
    and so read from Fusion: a part with no entry yet (a linked one for some seconds after opening, all of them after a first save), and
    everything when the cloud does not say. Names are never taken from here: the cloud keeps the old one until the file is saved."""
    if _file(design.rootComponent) is None or not on_record(design):
        return {}
    try:
        text = {part: [((record['component'].get(k) or {}).get('value') or '') for k in ('partNumber', 'description')]
                for part, record in _records(parts, design, send).items()}
        return {part: both for part, both in text.items() if both[0]}
    except Exception:  # noqa: BLE001
        return {}


def describe(comp, design, text, send=None):
    """Write the description of a part that got its own number in this session, by Fusion's cloud and into that very record. Fusion's own
    `description` still goes to the record the part had before, so into the other file, until Fusion had about a second to itself; waiting
    by the clock does not help, and the part shows its new number all the while (work Fusion 2026-12-26). True: written. False: the
    cloud did not take it, so nothing was written. None: no such part, Fusion can write it itself."""
    send = send or _send
    try:
        model_id = _model(comp, design) if on_record(design) else ''
        if not model_id or model_id not in _given:
            return None
        model = send(ASK, {'modelId': model_id})['model']
        if _state(model)[0] not in ('own', 'first'):
            return False
        kept = send(TEXT, {'input': {'componentId': model['component']['id'], 'description': text}})['updateComponentDescription']
        return ((kept.get('description') or {}).get('value') or '') == text
    except Exception:  # noqa: BLE001 - not written is better than written into another file
        return False


def _used(send, hub, number):
    """Which file has the number, in words; '' when it is free. A file in Fusion's trash keeps its number, and the cloud
    then names no file (seen live 2026-12-24)."""
    used = send(TAKEN, {'hubId': hub(), 'partNumber': number})['sharedPartNumber']
    if used is not None and not (used.get('isPresent') or used.get('isModeled')):
        return ''
    name = ((((used or {}).get('component') or {}).get('primaryModel') or {}).get('designItem') or {}).get('name')
    return 'by the file "%s"' % name if name else 'by a file that Fusion does not name, maybe one in the trash'


def in_use(number, send=None, hub=None):
    """Which file in the hub has the number, '' when it is free or Fusion's cloud does not answer: a number is not passed
    over for that, and `ready` asks again before it is written."""
    try:
        return _used(send or _send, hub or _hub, number)
    except Exception:  # noqa: BLE001
        return ''


def _shown(comp):
    try:
        return comp.partNumber
    except Exception:  # noqa: BLE001 - Fusion has none to show
        return ''


def ready(comp, design, number='', keeps=(), had=None, send=None, hub=None, given=None, only_ask=False):
    """'' when the component's record is its own, so a write stays in this file; else why nothing may be written. number: the
    part number it is about to get. A component that shares its record takes that number first, which gives it a record of
    its own; the answer is then WAIT, and the caller asks again. With no number to give, or one that is in use, nothing is
    written. keeps: the states ('first', 'copy', 'split') in which the part may be changed under the number it shares, because the
    number is its own: others were copied from it, or it was split off an assembly. had(): True when the number is on this part or on another one in the same file already. given(): called
    once the component got the number."""
    # only_ask: nothing is given or written, so '' says only that nothing stands against it now
    send, hub = send or _send, hub or _hub
    try:
        state, model_id, name, has = look(comp, design, send)
        if state == 'wait' or time.monotonic() - _given.get(model_id, -GIVEN_WAIT_S) < GIVEN_WAIT_S:
            return WAIT
        if state in keeps and number == has:
            return ''
        if state == 'own':
            used = '' if not model_id or number in ('', has, _shown(comp)) else _used(send, hub, number)
            if used and had is not None and had():      # asked last: it reads every part of the file, one cloud question each
                return ''
            return used and 'The number %s is in use already %s. %s' % (number, used, OWN_FIRST)
        shares = 'It shares its part number with %s, so a change here would change that file too.' % (
            'a file that was copied from it' if state == 'first' else 'the file "%s"' % name if name else 'another file')
        if number in ('', has):
            return '%s %s' % (shares, OWN_FIRST)
        used = _used(send, hub, number)
        if used:
            return '%s The number %s is in use already %s. %s' % (shares, number, used, OWN_FIRST)
        if only_ask:
            return ''
        send(GIVE, {'input': {'modelId': model_id, 'partNumber': number, 'isConfigurationRuleIgnored': True}})
        if look(comp, design, send)[0] != 'own':
            return '%s Fusion did not give it the number %s.' % (shares, number)
        _given[model_id] = time.monotonic()
        if given is not None:
            given()
        return WAIT
    except Exception as e:  # noqa: BLE001 - not knowing is a reason not to write
        return 'Fusion could not say whether another file shares its part number (%s), so nothing was written.' % (
            str(e).splitlines()[0] if str(e) else type(e).__name__)
