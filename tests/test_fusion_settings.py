"""ADR-211: SR Tools puts back the Fusion preferences sparkCAD needs on every connection and checks that they held."""
import types

from srdp_lifecycle import fusion_settings as fs

NS = types.SimpleNamespace
RIGHT = {'defaultDesignType': 0, 'isAutomaticSaveOnCloseEnabled': False, 'isAllowReferencesDuringEditInPlace': True}


class Group(object):
    """A Fusion preference group. `stuck` names preferences Fusion refuses to change."""

    def __init__(self, stuck=(), **values):
        object.__setattr__(self, 'values', dict(values))
        object.__setattr__(self, 'stuck', set(stuck))
        object.__setattr__(self, 'written', [])

    def __getattr__(self, name):
        try:
            return self.values[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name, value):
        self.written.append(name)
        if name not in self.stuck:
            self.values[name] = value


def prefs(general=None, design=None, stuck=()):
    g = Group(stuck, defaultDesignType=2, isAutomaticSaveOnCloseEnabled=True, userInterfaceTheme=1, panZoomOrbitShortcuts=3)
    d = Group(stuck, isAllowReferencesDuringEditInPlace=False, isJointPreviewAnimated=True)
    g.values.update(general or {})
    d.values.update(design or {})
    return NS(generalPreferences=g, productPreferences=NS(itemByName=lambda name: d if name == 'Design' else None)), g, d


def states(results):
    return {r['key']: r['state'] for r in results}


def test_wrong_settings_are_put_back_and_read_back():
    p, g, d = prefs()
    assert states(fs.enforce(p)) == {'design_type': 'put_back', 'save_on_close': 'put_back', 'edit_in_place': 'put_back'}
    assert {k: v for k, v in dict(g.values, **d.values).items() if k in RIGHT} == RIGHT


def test_the_engineers_own_look_and_mouse_are_never_written():
    p, g, d = prefs()
    fs.enforce(p)
    assert set(g.written + d.written) == set(RIGHT)
    assert (g.userInterfaceTheme, g.panZoomOrbitShortcuts, d.isJointPreviewAnimated) == (1, 3, True)


def test_right_settings_are_left_alone():
    p, g, d = prefs(general={'defaultDesignType': 0, 'isAutomaticSaveOnCloseEnabled': False},
                    design={'isAllowReferencesDuringEditInPlace': True})
    assert set(states(fs.enforce(p)).values()) == {'ok'}
    assert g.written == d.written == []


def test_a_setting_fusion_does_not_keep_is_a_failure_not_a_success():
    p, _g, _d = prefs(stuck=['isAutomaticSaveOnCloseEnabled'])
    results = fs.enforce(p)
    assert states(results)['save_on_close'] == 'failed'
    assert 'kept True' in [r for r in results if r['key'] == 'save_on_close'][0]['why']
    assert states(results)['design_type'] == 'put_back'        # one failure never stops the others


def test_an_older_fusion_without_the_setting_is_reported():
    p, g, _d = prefs()
    del g.values['defaultDesignType']
    results = fs.enforce(p)
    assert states(results) == {'design_type': 'failed', 'save_on_close': 'put_back', 'edit_in_place': 'put_back'}
    text = fs.message(results)
    assert 'could not set a Fusion preference' in text and 'Default design type = Part Design' in text


def test_assembly_as_the_default_design_type_is_left_alone_and_hybrid_is_not():
    p, g, _d = prefs(general={'defaultDesignType': 1})
    assert states(fs.enforce(p))['design_type'] == 'ok' and g.defaultDesignType == 1
    p, g, _d = prefs(general={'defaultDesignType': fs.HYBRID})
    assert states(fs.enforce(p))['design_type'] == 'put_back' and g.defaultDesignType == 0


def test_fusion_without_design_preferences_is_reported():
    p, _g, _d = prefs()
    p.productPreferences = NS(itemByName=lambda name: None)
    assert states(fs.enforce(p))['edit_in_place'] == 'failed'


def test_every_connection_checks_again_and_a_lost_setting_comes_back():
    p, g, _d = prefs()
    watch = fs.Watch(lambda: p)
    first = watch.check()
    assert 'put them back' in first and 'Your other preferences were not touched' in first
    assert watch.check() == ''                                  # all right now: nothing to say
    g.values['defaultDesignType'] = 2                           # Fusion lost it after an update
    assert watch.check() == ''                                  # told once per Fusion session,
    assert g.defaultDesignType == 0                             # but put back every time
    assert states(watch.last)['design_type'] == 'put_back'


def test_a_failure_is_told_once_and_tried_every_time():
    p, g, _d = prefs(stuck=['defaultDesignType'])
    watch = fs.Watch(lambda: p)
    assert 'by hand' in watch.check()
    assert watch.check() == ''
    assert g.written.count('defaultDesignType') == 2
    g.stuck.clear()
    assert 'put it back' in watch.check() and g.defaultDesignType == 0     # the good news is said once too


def test_message_words():
    one = fs.message([{'key': 'k', 'where': 'Preferences > X', 'value': 'off', 'state': 'put_back'}])
    assert one.startswith('Fusion had a preference sparkCAD needs set differently. SR Tools put it back:')
    assert fs.message([{'key': 'k', 'where': 'W', 'value': 'v', 'state': 'ok'}]) == ''
