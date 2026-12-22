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


def test_assembly_as_the_default_design_type_is_left_alone_and_hybrid_is_not():
    p, g, _d = prefs(general={'defaultDesignType': 1})
    assert states(fs.enforce(p))['design_type'] == 'ok' and g.defaultDesignType == 1
    p, g, _d = prefs(general={'defaultDesignType': fs.HYBRID})
    assert states(fs.enforce(p))['design_type'] == 'put_back' and g.defaultDesignType == 0


def test_fusion_without_design_preferences_is_reported():
    p, _g, _d = prefs()
    p.productPreferences = NS(itemByName=lambda name: None)
    assert states(fs.enforce(p))['edit_in_place'] == 'failed'


def test_every_connection_checks_again_and_a_lost_setting_comes_back_without_a_word():
    p, g, _d = prefs()
    watch = fs.Watch(lambda: p)
    assert set(states(watch.check()).values()) == {'put_back'} and watch.missing() == []
    assert set(states(watch.check()).values()) == {'ok'}
    g.values['defaultDesignType'] = 2                           # Fusion lost it after an update
    assert states(watch.check())['design_type'] == 'put_back' and g.defaultDesignType == 0
    assert watch.missing() == []                                # nothing for the engineer: it is in place again


def test_a_preference_fusion_refuses_is_tried_every_time_and_kept_for_the_save():
    p, g, _d = prefs(stuck=['defaultDesignType'])
    watch = fs.Watch(lambda: p)
    watch.check()
    line, = watch.missing()
    assert line.startswith('Preferences > General > Default design type = Part Design')
    watch.check()
    assert g.written.count('defaultDesignType') == 2
    g.stuck.clear()
    watch.check()
    assert watch.missing() == [] and g.defaultDesignType == 0
