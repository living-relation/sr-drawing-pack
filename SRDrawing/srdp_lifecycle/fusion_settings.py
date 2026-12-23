"""The Fusion preferences sparkCAD needs, the same for every engineer on every PC (ADR-211, Daniel 2026-12-22).

Fusion loses preferences after an update and now and then for no reason, and each loss changes how files are saved
and linked. So SR Tools sets the few preferences below each time an engineer connects (Fusion start, every SR Drawing
click, every model that comes to the front), reads each one back to see that it held, and says so when one did not.
Nothing else is ever written: every preference outside this list stays the engineer's own to change, and the
Preferences window is never locked or restored as a whole.

Plain Python: `prefs` is Fusion's `Application.preferences`, or a stand-in in the tests. Only preferences Autodesk's
API documents are set here. Two more matter and have no API (DECISIONS ADR-211, "Not yet enforced").
"""

DESIGN = 'Design'       # the name of the Design workspace's group in Fusion's product preferences


def _general(prefs):
    return prefs.generalPreferences


def _design(prefs):
    found = prefs.productPreferences.itemByName(DESIGN)
    if found is None:
        raise LookupError('Fusion has no Design preferences')
    return found


HYBRID = 2      # adsk.core.DefaultDesignTypes.HybridDefaultDesignType; Part is 0, Assembly 1, the electronics types 3 and 4

# key, where it lives, Fusion's property, the values sparkCAD accepts (the first is the one set), where the engineer
# finds it, what it says there. The values are Daniel's own (his preferences file, 2026-12-22, and his words).
REQUIRED = (
    ('design_type', _general, 'defaultDesignType', (0, 1, 3, 4),
     'Preferences > General > Default design type', 'Part Design (Assembly Design is fine too, Hybrid Design is not)'),
    ('save_on_close', _general, 'isAutomaticSaveOnCloseEnabled', (False,),
     'Preferences > General > Automatic save on close', 'off'),
    ('edit_in_place', _design, 'isAllowReferencesDuringEditInPlace', (True,),
     'Preferences > General > Design > Assembly and Hybrid Designs > Default Edit-in-Place behavior', 'Associative'),
)


def enforce(prefs, required=REQUIRED):
    """Set every required preference that is not right and read it back. One result per preference:
    {'key', 'where', 'value', 'state'}; state is 'ok' (was right), 'put_back' (was wrong, now right) or 'failed'
    (Fusion did not take it, or this Fusion does not have it), then with 'why'."""
    results = []
    for key, group, name, accepted, where, value in required:
        result = {'key': key, 'where': where, 'value': value, 'state': 'ok'}
        try:
            owner = group(prefs)
            if getattr(owner, name) not in accepted:
                setattr(owner, name, accepted[0])
                now = getattr(group(prefs), name)       # asked again from Fusion, never trusted from the write
                if now not in accepted:
                    raise ValueError('Fusion kept %r' % (now,))
                result['state'] = 'put_back'
        except Exception as e:
            result.update(state='failed', why='%s: %s' % (type(e).__name__, e))
        results.append(result)
    return results


class Watch(object):
    """Enforces on every connection, silently (Daniel 2026-12-22): nothing is shown when a preference is put back. A
    preference Fusion would not take is kept in `missing`; Save to vault is stopped on it (flow.vault_blockers)."""

    def __init__(self, prefs, required=REQUIRED):
        self.prefs, self.required = prefs, required
        self.last = []

    def check(self):
        """Run now. Returns the results (enforce)."""
        self.last = enforce(self.prefs(), self.required)
        return self.last

    def missing(self):
        """One line per required preference that is not in place after the last check: 'where = value'."""
        return ['%s = %s' % (r['where'], r['value']) for r in self.last if r['state'] == 'failed']
