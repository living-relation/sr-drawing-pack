"""An unchanged copy never becomes a second listing (ADR-342, Daniel 2026-12-25: "Duplicates need to be prevented"). sparkCAD compares: the measured shape
(vieweng.shapeprint), the material, the threads and sheet metal data, and an assembly's parts and quantities. A part without a value in either place is
no duplicate, and sparkCAD not answering stops nothing."""
from .vault_client import VaultError

MADE = ('PRT', 'ASY', 'SUB')


def with_shape(record, step):
    """The hand-over record with the measured shape of its model; without one when it can't be measured."""
    from vieweng.shapeprint import shape_print
    value = shape_print(step)
    record.pop('shape_sha256', None)
    if value:
        record['shape_sha256'] = value
    return record


def duplicate(record, step, client):
    """What stops a new part number whose model is in sparkCAD already, or ''. record: the hand-over record of the save."""
    number = record.get('part_number') or ''
    if record.get('kind') not in MADE or not hasattr(client, 'same_model'):
        return ''
    try:
        if client.checkout_state(number).get('known') or not with_shape(record, step).get('shape_sha256'):
            return ''
        there = client.same_model(record)
    except VaultError:
        return ''
    return words(there) if there and there.get('part_number') not in ('', None, number) else ''


def words(there):
    said = ' '.join(t for t in (there['part_number'], there.get('description')) if t)
    state, held = there.get('state'), there.get('held_by')
    if state == 'obsolete':
        said, then = said + ', which is obsolete', 'To use it again, recover it in sparkCAD.'
    else:
        said += ', released as Rev %s' % there['rev'] if state == 'released' and there.get('rev') else ', checked out by %s' % held if held else ''
        then = 'Use that part, or change the model first.'
    return 'This is the same model as %s. A copy that is not changed can\'t be a new part. %s If only the finish is different, choose a material in Fusion ' \
           'whose name says it, such as "Aluminum 6061, black anodized"' % (said, then)
