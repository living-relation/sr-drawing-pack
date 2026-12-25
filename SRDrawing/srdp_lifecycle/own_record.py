"""Whose record does a component write to? (ADR-322). Fusion's cloud keeps the part number and description of a component in
a record. A file made with Save As, or copied in the hub, uses the record of the file it came from until it has a part number
of its own: what is written on the copy then changes the first file too, at once and with no new version. So nothing is
written to a component before `ready` says the record is its own. SR BOM writes through SR Drawing's code, so it has the same
check. SR Fastener writes only to a part it has just made."""
import json

ASK = ('query($modelId: ID!) { model(modelId: $modelId) { id component { id isStandalone name { value } partNumber { value } '
       'primaryModel { id } } } }')
TAKEN = 'query($hubId: ID!, $partNumber: String!) { sharedPartNumber(hubId: $hubId, partNumber: $partNumber) { isPresent isModeled } }'
GIVE = ('mutation($input: AssignPartNumberInput!) { assignModelPartNumber(input: $input) { model { id component { id isStandalone '
        'partNumber { value } primaryModel { id } } } } }')
OWN_FIRST = 'Give it its own part number first.'       # ends every text about a number that another file has
WAIT = 'Fusion is still putting this file in its cloud. Try again in a minute.'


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


def _state(model):
    """('own' | 'first' | 'copy', the name on the record, its number). 'first': the record is this model's, others use it too."""
    record = model['component']
    text = [((record.get(k) or {}).get('value') or '') for k in ('name', 'partNumber')]
    if (record.get('primaryModel') or {}).get('id') not in (None, model['id']):
        return ['copy'] + text
    return ['first' if record.get('isStandalone') is False else 'own'] + text


def look(comp, send=_send):
    """('own' | 'first' | 'copy' | 'wait', the model's id, the name on the record, its number)."""
    if _file(comp) is None or not hasattr(comp, 'dataComponent'):
        return 'own', '', '', ''        # never saved: no record yet. Fusion before May 2024 cannot be asked
    data = comp.dataComponent
    model_id = data.mfgdmModelId if data is not None else ''
    if not model_id:
        return 'wait', '', '', ''
    state, name, number = _state(send(ASK, {'modelId': model_id})['model'])
    return state, model_id, name, number


def ready(comp, number='', mine=False, send=None, hub=None):
    """'' when the component's record is its own, so a write stays in this file; else why nothing may be written. number: the
    part number it is about to get. A component that shares its record takes that number first, which gives it a record of
    its own. With no number to give, or one that is in use, nothing is written. mine: the number is one of ours and this file
    is the one that has it, so the file that others were copied from can still be changed."""
    send, hub = send or _send, hub or _hub
    try:
        state, model_id, name, has = look(comp, send)
        if state == 'own' or (state == 'first' and mine and number == has):
            return ''
        if state == 'wait':
            return WAIT
        shares = 'It shares its part number with %s, so a change here would change that file too.' % (
            'a file that was copied from it' if state == 'first' else 'the file "%s"' % name if name else 'another file')
        if number in ('', has):
            return '%s %s' % (shares, OWN_FIRST)
        used = send(TAKEN, {'hubId': hub(), 'partNumber': number})['sharedPartNumber']
        if used is None or used.get('isPresent') or used.get('isModeled'):
            return '%s The number %s is in use already. %s' % (shares, number, OWN_FIRST)
        send(GIVE, {'input': {'modelId': model_id, 'partNumber': number, 'isConfigurationRuleIgnored': True}})
        return '' if look(comp, send)[0] == 'own' else '%s Fusion did not give it the number %s.' % (shares, number)
    except Exception as e:  # noqa: BLE001 - not knowing is a reason not to write
        return 'Fusion could not say whether another file shares its part number (%s), so nothing was written.' % (
            str(e).splitlines()[0] if str(e) else type(e).__name__)
