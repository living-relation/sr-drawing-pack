"""The first lines of the Save to vault window (ADR-339, Daniel 2026-12-25: "a good confirmation so that the user is forced to double
check the actual file they're saving before they do it"): the Fusion file, the part number, the description, the revision, and
whether it is a new part. What is changed there is written into Fusion's properties, then every file is made new from the model.
"""
from srdp_lifecycle import copies, flow, naming, package, part_numbers, twins
from srdp_lifecycle.vault_client import VaultError

NOT_SAVED = 'Not saved to the vault: '


def _root(ses):
    return (part_numbers.with_name_fields((ses.work or {}).get('records') or []) or [{}])[0]


def to_confirm(ses, client):
    """{'file', 'renamed', 'number', 'description', 'rev', 'new', 'released', 'number_open'}, or None for a drawing without a number.
    renamed: the name the file in Fusion gets, '' when it has it. number_open: nothing is saved under the number yet, so a new
    part may still take another one."""
    number, root = flow.item_number(ses.work) if ses.work else '', _root(ses)
    if not number:
        return None
    try:
        known = bool(client.checkout_state(number).get('known')) if hasattr(client, 'checkout_state') else True
    except VaultError:
        known = True            # the save asks again and says what is wrong
    text = naming.tidy(ses._model_says().get('title') or ses.doc['properties'].get('title'))
    file = part_numbers.VERSION_RE.sub('', (root.get('file_name') or root.get('fusion_name') or root.get('name') or '').strip())
    need = ses._rev_need()
    rev = ses._newest_letter() or 'A' if need is None else need['letter'] if need['needed'] else need['decimal']
    return {'file': file or ses.doc['properties'].get('source') or '', 'number': number, 'description': text, 'rev': rev,
            'renamed': naming.new_name(number, text) if _misnamed(file, number, text) else '',
            'new': not known, 'released': (need or {}).get('last') or '', 'number_open': not known}


def twin(ses, client):
    """What stops this new part because its model is in sparkCAD already (ADR-342), or ''."""
    if not ses.work or not flow.item_number(ses.work) or not ses.work.get('step'):
        return ''
    try:
        return twins.duplicate(flow.handover_record(ses.work, finished=False), ses.work['step'], client)
    except (package.PackageError, OSError):
        return ''           # the save says what is missing


def _misnamed(file, number, text):
    """True when the file in Fusion is known and does not carry the part number and the description."""
    return bool(file) and naming.tidy(file) != naming.new_name(number, text)


def confirmed(ses, client, a):
    """What the engineer confirmed in the window against what the model says. None: the same, so the save goes on. Else SR Tools
    writes it into Fusion and reads the model again; the page saves when that is done. Raises ValueError with what to do."""
    typed = a.get('confirm')
    if typed is None or client is None:
        return None
    now = to_confirm(ses, client)
    number, text = str(typed.get('number') or now['number']).strip().upper(), naming.tidy(typed.get('description'))
    if (number, text) == (now['number'], now['description']) and not now['renamed']:
        return None
    if number != now['number']:
        why = _no_number(ses, client, number, now)
        if why:
            raise ValueError(NOT_SAVED + why)
    why = naming.problem(number, text)
    if why:
        raise ValueError(NOT_SAVED + why + '.')
    words = {'number': number, 'description': text}
    if a.get('written'):        # it was written already, and Fusion says something else again
        raise ValueError(NOT_SAVED + (not_taken(ses, words) or 'the file in Fusion is still named "%s"' % now['file']))
    ses.rebuild.start(words)
    return {'uploaded': False, 'writing': True, 'message': 'Writing "%s" into Fusion, then every file is made new\u2026' %
            naming.new_name(number, text)}


def _no_number(ses, client, number, now):
    if not now['number_open']:
        return '%s is saved in sparkCAD, so it keeps its part number.' % now['number']
    try:
        why = copies.number_problem(number, part_numbers.kind_of_number(now['number']), client, ses.fusion_design()['design_id'])
    except VaultError as e:
        why = 'sparkCAD did not answer (%s)' % str(e).rstrip('.')
    return why and '%s. %s is free and kept for this part.' % (why, now['number'])


def not_taken(ses, words):
    """One line when Fusion's properties don't read back as confirmed, or ''."""
    says = ses._model_says()
    for field, key, label in (('pn', 'number', 'part number'), ('title', 'description', 'description')):
        got = says.get(field) or ''
        if naming.tidy(got) != naming.tidy(words[key]):
            why = [t for t in ses.work.get('number_problems') or [] if words[key] in str(t)]
            return 'Fusion kept the %s "%s", not "%s".%s' % (label, got, words[key], ' %s' % why[0][1] if why and isinstance(why[0], (list, tuple)) else '')
    return ''
