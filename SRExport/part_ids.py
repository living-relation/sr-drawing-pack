"""Which component is which part (ADR-310). Fusion's component id is not enough: a file made with Save As, or copied in the
hub, keeps the ids of the file it came from, so two different files in one assembly can show the same id. A part is its
component id plus the Fusion file it lives in. Plain Python, no adsk.
SR Drawing and SR Export each keep a copy: every add-in folder stands alone."""


def _file(comp):
    """The lasting id of the Fusion file a component lives in, '' when there is none yet or Fusion cannot say."""
    try:
        found = comp.parentDesign.parentDocument.dataFile.id
    except Exception:  # noqa: BLE001 - a design that was never saved has no file
        return ''
    return found if isinstance(found, str) and found.startswith('urn:') else ''


def ids_in(root):
    """A function that gives each component of the design its id. root: the design's root component. What lives in the
    design's own file keeps Fusion's plain id, so a first save changes nothing; what comes from another file carries that
    file's id after an '@'."""
    home = _file(root)

    def part_id(comp):
        away = _file(comp)
        return comp.id if away in ('', home) else '%s@%s' % (comp.id, away.rsplit(':', 1)[-1])
    return part_id
