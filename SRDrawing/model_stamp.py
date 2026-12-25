"""A short text that changes when a Fusion design changes (ADR-298).

Fusion gives every component a revision id that is new after any change to it (Component.revisionId). Where parts sit, and
which are hidden, belong to the design too, so they go in as well. Comparing two stamps says whether a drawing was read
from the design as it stands now, without exporting it.
"""
import hashlib

WRITES = ('rename', 'number', 'split', 'solids')      # the steps of SR Drawing that write into the design themselves


def stamp(design):
    """The stamp of a design as it stands in Fusion, saved or not; '' when Fusion does not give one."""
    try:
        digest = hashlib.sha256()
        for component in design.allComponents:
            digest.update(('%s %s|' % (component.id, component.revisionId)).encode('utf-8'))
        for occurrence in design.rootComponent.allOccurrences:
            digest.update(b'1' if occurrence.isLightBulbOn else b'0')
        return digest.hexdigest()
    except Exception:       # noqa: BLE001 - no stamp: nothing is claimed about the model
        return ''


class Steady(object):
    """Watches that the design stays the same while SR Drawing reads it in many steps: Fusion is free in between, and a
    change half way would pair the parts of one model with the shape of another. What SR Drawing writes itself is no change."""

    def __init__(self, look):
        self.look, self.seen, self.moved = look, None, False

    def before(self, phase):
        if self.seen is None:
            self.seen = self.look()
        elif phase in WRITES:
            self._compare()

    def after(self, phase):
        if phase in WRITES:
            self.seen = self.look()

    def end(self):
        """(the design's stamp now, True when the engineer changed it during the read)."""
        self._compare()
        return self.seen, self.moved

    def _compare(self):
        now = self.look()
        self.moved = self.moved or now != self.seen
        self.seen = now
