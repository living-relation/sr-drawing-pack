"""Parts whose own Fusion file was deleted (ADR-292). Fusion still shows such a placement in the browser, but nothing in
it can be read, and Fusion then refuses the list of every placement of the whole design. Plain Python, no adsk.
SR Drawing and SR Export each keep a copy: every add-in folder stands alone."""
from .part_ids import ids_in


def lost_parts(root):
    """[{'part', 'within', 'count'}]: each deleted part, the assembly it is placed in and how many placements there are in
    the whole design, in browser order. root: the design's root component."""
    inside, part_id = {}, ids_in(root)

    def look(comp):
        cid = part_id(comp)
        if cid in inside:
            return inside[cid]
        found = inside[cid] = {}
        items = comp.occurrences
        for i in range(items.count):
            occ = items.item(i)
            try:
                child = occ.component
            except RuntimeError:            # "referenced component is unavailable (broken or missing external reference)"
                key = (_plain(occ), comp.name)
                found[key] = found.get(key, 0) + 1
                continue
            for key, n in look(child).items():
                found[key] = found.get(key, 0) + n
        return found
    return [{'part': part, 'within': within, 'count': n} for (part, within), n in look(root).items()]


def _plain(occ):
    try:
        name = (occ.name or '').strip()
    except RuntimeError:
        name = ''
    head, _colon, number = name.rpartition(':')
    return (head if head and number.isdigit() else name) or 'a part with no description'


def lost_message(lost, tool, most=8):
    """What the engineer reads, or '' when no part is lost."""
    if not lost:
        return ''
    lines = ['- %s, %d time%s in %s' % (p['part'], p['count'], '' if p['count'] == 1 else 's', p['within']) for p in lost[:most]]
    if len(lost) > most:
        lines.append('- and %d more' % (len(lost) - most))
    return ('This design uses parts whose Fusion file was deleted, so they cannot be drawn or counted:\n\n%s\n\n'
            'Restore the file, or replace or delete those parts in the design. Then click %s again.' % ('\n'.join(lines), tool))
