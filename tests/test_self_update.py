"""SR Tools updates itself once Fusion is closed (ADR-159)."""
import os
import subprocess
import sys

import pytest

import self_update as su

DAY = 86400


def git(folder, *args):
    subprocess.run(['git', '-C', str(folder), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                    '-c', 'commit.gpgsign=false'] + list(args), check=True, stdout=subprocess.PIPE,
                   stderr=subprocess.STDOUT)


def commit(folder, text):
    (folder / 'VERSION').write_text(text)
    git(folder, 'add', '.')
    git(folder, 'commit', '-m', text)


@pytest.fixture
def pc(tmp_path):
    """(GitHub, this PC's clone, the state folder) with one newer version on GitHub."""
    hub, clone = tmp_path / 'hub', tmp_path / 'clone'
    hub.mkdir()
    git(hub, 'init', '-b', 'main')
    commit(hub, 'one')
    subprocess.run(['git', 'clone', '-q', str(hub), str(clone)], check=True)
    commit(hub, 'two')
    return hub, clone, str(tmp_path / 'state')


def version(clone):
    return (clone / 'VERSION').read_text()


def closed(_pid, _seconds):
    return True


def test_files_change_only_after_fusion_and_the_editor_close(pc):
    _hub, clone, state = pc
    seen = []

    def wait(_pid, _seconds):
        seen.append(version(clone))
        return True

    def busy(_clone):
        seen.append(version(clone))
        return len(seen) < 3

    assert su.helper(str(clone), 1, state, busy=busy, wait=wait, sleep=lambda s: None) == 'up to date'
    assert seen == ['one'] * 4 and version(clone) == 'two'


def test_a_version_released_while_fusion_is_open_needs_one_restart(pc):
    hub, clone, state = pc

    def wait(_pid, _seconds):
        commit(hub, 'three')
        return True

    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=wait) == 'up to date'
    assert version(clone) == 'three'


def test_offline_when_fusion_closes_still_applies_the_last_download(pc):
    hub, clone, state = pc

    def wait(_pid, _seconds):
        os.rename(str(hub), str(hub) + '-gone')
        return True

    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=wait) == 'up to date'
    assert version(clone) == 'two'


def test_fusion_started_again_during_the_last_download_is_waited_for(pc):
    _hub, clone, state = pc
    answers, seen = [False, True, True, False, False], []

    def busy(_clone):
        seen.append(version(clone))
        return answers.pop(0)

    assert su.helper(str(clone), 1, state, busy=busy, wait=closed, sleep=lambda s: None) == 'up to date'
    assert answers == [] and set(seen) == {'one'} and version(clone) == 'two'


def test_a_version_released_while_fusion_stays_open_for_days_is_picked_up(pc):
    hub, clone, state = pc
    days = []

    def wait(_pid, seconds):
        assert seconds == DAY
        days.append(1)
        if len(days) == 1:
            commit(hub, 'three')
        return len(days) == 3

    su.helper(str(clone), 1, state, busy=lambda c: False, wait=wait)
    assert version(clone) == 'three'


def test_wait_for_exit_sees_a_process_end():
    p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
    assert su.wait_for_exit(p.pid, 0.3) is False
    p.kill()
    p.wait()
    assert su.wait_for_exit(p.pid, 5) is True


def test_a_developer_branch_is_left_alone(pc):
    _hub, clone, state = pc
    git(clone, 'checkout', '-b', 'work')
    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=closed) == 'not on main'
    assert version(clone) == 'one'


def test_local_edits_are_never_overwritten_and_the_reason_is_kept(pc):
    _hub, clone, state = pc
    (clone / 'VERSION').write_text('mine')
    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=closed) == 'refused'
    assert version(clone) == 'mine' and su.load_state(state)['problem']


def test_only_one_helper_runs(pc):
    _hub, clone, state = pc
    lock = su._only_one(state)
    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=closed) == 'already running'
    lock.close()
    assert su.helper(str(clone), 1, state, busy=lambda c: False, wait=closed) == 'up to date'


def test_notice_only_after_days_of_failure_once_a_day_and_gone_after_success(pc):
    hub, clone, state = pc
    os.rename(str(hub), str(hub) + '-gone')
    assert not su.download(str(clone), state, now=0)
    assert not su.download(str(clone), state, now=4 * DAY)
    assert su.notice(str(clone), state, now=DAY) == ''
    text = su.notice(str(clone), state, now=4 * DAY)
    assert 'pull.cmd' in text and str(clone) in text
    assert su.notice(str(clone), state, now=4 * DAY + 60) == ''
    os.rename(str(hub) + '-gone', str(hub))
    assert su.download(str(clone), state, now=9 * DAY)
    assert su.notice(str(clone), state, now=9 * DAY) == ''


@pytest.mark.parametrize('listing, expected', [
    ('5|Fusion360.exe|x\nEND', True),
    ('6|python.exe|"C:\\Py\\python.exe" {root}/SRDrawing/drawing_editor/app.py\nEND', True),
    ('7|python.exe|python {root}/SRDrawing/self_update.py {root}\nEND', False),
    ('8|python.exe|python {root}-other/tool.py\nEND', False),
    ('END', False),
    ('', True),
])
def test_in_use(tmp_path, listing, expected):
    root = str(tmp_path / 'sr-tools')
    assert su.in_use(root, run=lambda cmd: (0, listing.replace('{root}', root)), me=1) is expected


def test_in_use_waits_when_windows_does_not_answer(tmp_path):
    assert su.in_use(str(tmp_path), run=lambda cmd: (1, 'END')) is True


def test_start_never_waits_and_says_at_once_when_a_pc_can_never_update(pc, tmp_path, monkeypatch):
    _hub, clone, _state = pc
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    calls = []
    zipped = str(tmp_path / 'zip' / 'SRDrawing')
    text = su.start(zipped, popen=lambda *a, **k: calls.append(a))
    assert 'downloaded as a zip' in text and su.GUIDE in text
    assert su.start(zipped, popen=lambda *a, **k: calls.append(a)) == ''            # once a day
    os.remove(os.path.join(su.state_dir(), su.STATE_FILE))
    text = su.start(str(clone / 'SRDrawing'), popen=lambda *a, **k: calls.append(a), which=lambda name: None)
    assert 'Git is not installed' in text and 'git-scm.com' in text
    assert calls == []
    assert su.start(str(clone / 'SRDrawing'), popen=lambda *a, **k: calls.append(a)) == ''
    assert len(calls) == 1 and calls[0][0][-2:] == [str(clone), str(os.getpid())]


def test_an_update_that_waits_for_the_editor_tells_it_and_says_so_after_three_days(pc):
    """ADR-223: tried on the work PC 2026-12-22: an editor closed with changes not saved held the update up all day."""
    _hub, clone, state = pc
    seen = []

    def busy(_clone):
        seen.append(su.waiting(state))
        return len(seen) < 3

    assert su.helper(str(clone), 1, state, busy=busy, wait=closed, sleep=lambda s: None) == 'up to date'
    assert seen == [False, True, True, True]        # told from the first wait on, once the version was downloaded
    assert not su.waiting(state) and 'waiting_since' not in su.load_state(state) and version(clone) == 'two'
    su.set_waiting(True, state, now=1000.0)
    assert su.notice(str(clone), state, now=1000.0 + 2 * 86400) == ''
    text = su.notice(str(clone), state, now=1000.0 + 3 * 86400)
    assert 'has been waiting since' in text and 'close every SR Drawing editor window' in text
    assert su.notice(str(clone), state, now=1000.0 + 3 * 86400 + 60) == ''      # once a day


def test_a_waiting_note_left_by_a_dead_helper_is_not_believed_for_ever(tmp_path):
    state = str(tmp_path)
    su.set_waiting(True, state)
    assert su.waiting(state) and not su.waiting(state, now=__import__('time').time() + 3 * 86400)
