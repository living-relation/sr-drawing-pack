"""A short text that changes when a Fusion design changes (ADR-298).

Fusion gives every component a revision id that is new after a change to its shape or material (Component.revisionId), but not after
another description (seen in work Fusion 2026-12-25), so the part number and the description go in themselves. Where parts sit,
and which are hidden, belong to the design too, so they go in as well. Comparing two stamps says whether a drawing was read
from the design as it stands now, without exporting it.
"""
import hashlib


def _typed(component, field):
    try:
        return getattr(component, field) or ''
    except Exception:       # noqa: BLE001 - a part whose file is gone gives none
        return ''


def stamp(design, inside=False):
    """The stamp of a design as it stands in Fusion, saved or not; '' when Fusion does not give one. inside: of the parts in it
    only, without the design's own mark."""
    try:
        digest = hashlib.sha256()
        own = design.rootComponent.id if inside else None
        for component in design.allComponents:
            if component.id == own:
                continue
            says = (component.id, component.revisionId, _typed(component, 'partNumber'), _typed(component, 'description'))
            digest.update(repr(says).encode('utf-8'))
        for occurrence in design.rootComponent.allOccurrences:
            digest.update(b'1' if occurrence.isLightBulbOn else b'0')
        return digest.hexdigest()
    except Exception:       # noqa: BLE001 - no stamp: nothing is claimed about the model
        return ''


class Steady(object):
    """Watches that the design stays the same while SR Drawing reads it in many steps: Fusion is free in between, and a
    change half way would pair the parts of one model with the shape of another. The engineer can only change something
    between two steps. What changes during a step is SR Drawing's own doing: a number it writes, or what Fusion works out for
    it, such as an export. One thing Fusion does later, between steps: it gives the design the new name of its file.

    look: the design's stamp; inside: that of its parts only."""

    def __init__(self, look, inside=None):
        self.look, self.inside = look, inside or look
        self.seen, self.parts, self.moved = None, None, False

    def before(self, phase, renaming=False):
        """renaming: SR Drawing waits for the new file name to show, so the design's own mark may change; a part's may not.
        What the engineer changes in the design itself then is still in the read: it goes on from here."""
        if self.seen is None:
            return
        if renaming:
            self.moved = self.moved or self.inside() != self.parts
        else:
            self._compare()

    def after(self, phase):
        self.seen = self.look()
        self.parts = self.inside() if phase == 'rename' else None       # each look costs time on a big assembly

    def end(self):
        """(the design's stamp now, True when the engineer changed it during the read)."""
        self._compare()
        return self.seen, self.moved

    def _compare(self):
        now = self.look()
        self.moved = self.moved or now != self.seen
        self.seen = now
