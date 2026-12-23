"""SR-Tools-Setup.cmd (ADR-225): the one setup file for an engineer's PC, run here in a clean, made-up Windows user
folder. Nothing outside tmp_path is touched: USERPROFILE, APPDATA and LOCALAPPDATA point into it, SR Tools is
"downloaded" from a small local repo, and Git is never installed (the runs that lack Git are check-only)."""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETUP = os.path.join(ROOT, 'SR-Tools-Setup.cmd')
MARK = '#POWER' + 'SHELL-PART'
SHELL = shutil.which('pwsh') or shutil.which('powershell')
GOOD = {'mode': 'http', 'url': 'https://vault.example.test', 'api_key': 'k'}

# Fusion's own layout of its add-in list (tabs, CRLF), with one add-in of its own.
FUSION_LIST = ('{\r\n\t"loadedScripts":\t[{\r\n\t\t\t"name":\t"parts4cad",\r\n\t\t\t"path":\t"_INTERNAL_ADDINS_PATH_'
               'parts4cad/parts4cad.py",\r\n\t\t\t"location":\t4,\r\n\t\t\t"isRemoved":\tfalse,\r\n\t\t\t"isFavorite":'
               '\tfalse,\r\n\t\t\t"runOnStartup":\ttrue\r\n\t\t}%s]\r\n}')


def entry(path, removed=False, startup=True):
    return (', {\r\n\t\t\t"name":\t"SRDrawing",\r\n\t\t\t"path":\t"%s",\r\n\t\t\t"location":\t3,\r\n\t\t\t"isRemoved":\t%s,'
            '\r\n\t\t\t"isFavorite":\tfalse,\r\n\t\t\t"runOnStartup":\t%s\r\n\t\t}'
            % (path, str(removed).lower(), str(startup).lower()))


def text():
    with open(SETUP, 'rb') as f:
        return f.read()


def test_the_file_is_plain_and_cmd_stops_before_the_powershell_part():
    raw = text()
    raw.decode('ascii')                                 # Windows PowerShell 5.1 reads a file without a BOM as ANSI
    head = raw.split(MARK.encode())[0].decode()
    lines = [l.strip() for l in head.splitlines() if l.strip()]
    assert lines[0] == '@echo off' and lines[-1].startswith('exit /b')
    assert not any(l.startswith(':') or l.lower().startswith('goto') for l in lines)    # still runs with LF line ends
    assert b'api_key' not in raw                        # the connection file's key is never read out or shown


pytestmark_shell = pytest.mark.skipif(not SHELL, reason='needs PowerShell')


class Pc:
    """A made-up Windows user folder with the setup file saved in its Downloads folder."""

    def __init__(self, tmp, fusion=True, opened=True, listed=''):
        self.home = tmp / 'user'
        self.roaming = self.home / 'AppData' / 'Roaming'
        self.local = self.home / 'AppData' / 'Local'
        self.down = self.home / 'Downloads'
        for d in (self.roaming, self.local, self.down):
            d.mkdir(parents=True)
        shutil.copy(SETUP, self.down / 'SR-Tools-Setup.cmd')
        self.clone = self.home / 'Projects' / 'sr-tools'
        self.wanted = str(self.clone / 'SRDrawing' / 'SRDrawing.py').replace('\\', '/')
        self.list = self.roaming / 'Autodesk' / 'Autodesk Fusion 360' / 'ABC123' / 'JSLoadedScriptsinfo'
        self.placed = self.roaming / 'SRDrawing' / 'vault.json'
        if fusion:
            build = self.local / 'Autodesk' / 'webdeploy' / 'production' / 'abc'
            build.mkdir(parents=True)
            (build / 'Fusion360.exe').write_bytes(b'')
        if opened:
            self.list.parent.mkdir(parents=True)
            self.list.write_bytes((FUSION_LIST % listed).encode())
        self.source = tmp / 'source'
        (self.source / 'SRDrawing').mkdir(parents=True)
        (self.source / 'SRDrawing' / 'SRDrawing.manifest').write_text('{}')
        (self.source / 'SRDrawing' / 'SRDrawing.py').write_text('')
        git = ['git', '-C', str(self.source), '-c', 'user.name=t', '-c', 'user.email=t@example.test',
               '-c', 'commit.gpgsign=false']
        subprocess.run(['git', 'init', '-q', str(self.source)], check=True)
        subprocess.run(git + ['add', '-A'], check=True)
        subprocess.run(git + ['commit', '-q', '--no-verify', '-m', 'x'], check=True)

    def beside(self, cfg, name='vault.json'):
        (self.down / name).write_text(cfg if isinstance(cfg, str) else json.dumps(cfg))

    def run(self, *words, git=True):
        mine = dict(USERPROFILE=str(self.home), APPDATA=str(self.roaming), LOCALAPPDATA=str(self.local),
                    SRT_SETUP_FILE=str(self.down / 'SR-Tools-Setup.cmd'), SRT_SETUP_ARGS=' '.join(words),
                    SRT_SETUP_SOURCE=str(self.source), ProgramFiles=str(self.home / 'none'))
        # Windows names are not case sensitive (PROGRAMFILES): the made-up value must replace the real one.
        env = {k: v for k, v in os.environ.items() if k.upper() not in {m.upper() for m in mine}}
        env.update(mine)
        path = next(k for k in env if k.upper() == 'PATH')
        if not git:
            def has_git(folder):        # git.exe, git.cmd, a shim: any program PowerShell would find as git
                try:
                    return any(n.lower().split('.')[0] in ('git', 'winget') for n in os.listdir(folder))
                except OSError:
                    return False
            keep = [p for p in env[path].split(os.pathsep) if p and not has_git(p)]
            env[path] = os.pathsep.join(keep)     # the shell is started by its full path, so its folder may go too
        body = text().decode().split(MARK, 2)[-1].split('\n', 1)[1]
        script = self.home / 'body.ps1'
        script.write_text(body)
        done = subprocess.run([SHELL, '-NoProfile', '-File', str(script)], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=300)
        return done.returncode, done.stdout + done.stderr

    def linked(self):
        raw = self.list.read_bytes()
        assert not raw.startswith(b'\xef\xbb\xbf')      # Fusion's list has no BOM
        return [e for e in json.loads(raw)['loadedScripts'] if e['name'] == 'SRDrawing']


@pytestmark_shell
def test_a_clean_pc_gets_everything_but_the_sign_in(tmp_path):
    pc = Pc(tmp_path)
    pc.beside(GOOD)
    code, out = pc.run()
    assert code == 0, out
    assert (pc.clone / '.git').is_dir() and (pc.clone / 'SRDrawing' / 'SRDrawing.manifest').is_file()
    assert json.loads(pc.placed.read_text()) == GOOD
    assert pc.linked() == [{'name': 'SRDrawing', 'path': pc.wanted, 'location': 3, 'isRemoved': False,
                            'isFavorite': False, 'runOnStartup': True}]
    assert pc.list.read_bytes().startswith((FUSION_LIST % '').encode()[:-6])    # Fusion's own entries are untouched
    assert 'This PC is ready' in out and 'sign in once' in out and 'vault.example.test' in out
    assert GOOD['api_key'] + '"' not in out and 'TO DO' not in out
    before = pc.list.read_bytes()
    code, out = pc.run()                                # a second double-click changes nothing
    assert code == 0 and pc.list.read_bytes() == before and 'keeps itself up to date' in out


@pytestmark_shell
def test_check_only_changes_nothing_and_lists_what_is_missing(tmp_path):
    pc = Pc(tmp_path, fusion=False, opened=False)
    # Windows hands every new program the real Program Files folder, so Git cannot be hidden there: on Windows this
    # run only shows the other two lines.
    code, out = pc.run('check', git=False)
    assert code == 1
    assert 'not connected to sparkCAD yet' in out and 'Fusion is not installed' in out
    assert os.name == 'nt' or 'Git is missing' in out
    assert 'LEFT TO DO' in out
    assert not pc.clone.exists() and not pc.placed.exists()
    pc.beside(GOOD)
    code, out = Pc.run(pc, 'check')
    assert code == 1 and not pc.clone.exists() and not pc.placed.exists()
    assert 'not downloaded yet' in out and 'not in place yet' in out


@pytestmark_shell
def test_fusion_never_opened_is_said_and_the_rest_is_done(tmp_path):
    pc = Pc(tmp_path, opened=False)
    pc.beside(GOOD)
    code, out = pc.run()
    assert code == 1 and 'Open Fusion once' in out
    assert (pc.clone / '.git').is_dir() and pc.placed.is_file()


@pytestmark_shell
def test_a_connection_file_named_txt_is_put_in_place_under_the_right_name(tmp_path):
    pc = Pc(tmp_path)
    pc.beside(GOOD, 'vault.json.txt')
    code, out = pc.run()
    assert code == 0, out
    assert json.loads(pc.placed.read_text()) == GOOD and not (pc.placed.parent / 'vault.json.txt').exists()


@pytestmark_shell
def test_a_bad_connection_file_is_not_put_in_place(tmp_path):
    pc = Pc(tmp_path)
    pc.beside('{"mode": "local"}')
    code, out = pc.run()
    assert code == 1 and 'does not hold the sparkCAD connection' in out and not pc.placed.exists()
    pc.beside('not json')
    code, out = pc.run()
    assert code == 1 and 'does not hold the sparkCAD connection' in out and not pc.placed.exists()


@pytestmark_shell
def test_the_connection_in_place_is_kept_until_the_engineer_says_replace(tmp_path):
    pc = Pc(tmp_path)
    old = dict(GOOD, url='https://test.example.test')
    pc.placed.parent.mkdir(parents=True)
    pc.placed.write_text(json.dumps(old))
    code, out = pc.run()                                # nothing beside: the one in place is fine
    assert code == 0 and 'connected to sparkCAD at https://test.example.test' in out
    pc.beside(GOOD)
    code, out = pc.run()
    assert code == 1 and json.loads(pc.placed.read_text()) == old
    assert 'stays connected to https://test.example.test' in out and 'https://vault.example.test' in out
    code, out = pc.run('replace')
    assert code == 0 and json.loads(pc.placed.read_text()) == GOOD and 'Sign in again' in out


@pytestmark_shell
def test_sr_drawing_linked_from_another_folder_is_left_alone(tmp_path):
    other = entry('C:/Users/x/Projects/old-clone/SRDrawing/SRDrawing.py')
    pc = Pc(tmp_path, listed=other)
    pc.beside(GOOD)
    before = pc.list.read_bytes()
    code, out = pc.run()
    assert code == 1 and pc.list.read_bytes() == before
    assert 'another folder' in out and 'old-clone' in out and 'Unlink' in out


@pytestmark_shell
def test_a_link_that_was_removed_or_switched_off_comes_back_once(tmp_path):
    pc = Pc(tmp_path)
    pc.list.write_bytes((FUSION_LIST % entry(pc.wanted, removed=True, startup=False)).encode())
    pc.beside(GOOD)
    code, out = pc.run()
    assert code == 0, out
    assert [(e['isRemoved'], e['runOnStartup'], e['path']) for e in pc.linked()] == [(False, True, pc.wanted)]


@pytestmark_shell
def test_a_zip_copy_and_an_old_copy_in_fusions_folder_are_reported(tmp_path):
    pc = Pc(tmp_path)
    pc.beside(GOOD)
    (pc.clone / 'SRDrawing').mkdir(parents=True)        # a zip or a copied folder: no .git
    (pc.roaming / 'Autodesk' / 'Autodesk Fusion 360' / 'API' / 'AddIns' / 'SRDrawing').mkdir(parents=True)
    before = pc.list.read_bytes()
    code, out = pc.run()
    assert code == 1 and pc.list.read_bytes() == before
    assert 'is a zip or a copy' in out and 'loads twice' in out
    assert (pc.clone / 'SRDrawing').is_dir() and not (pc.clone / '.git').exists()       # nothing was deleted


@pytest.mark.skipif(os.name != 'nt', reason='the double-click itself needs Windows')
def test_the_real_double_click_on_windows(tmp_path):
    pc = Pc(tmp_path)
    pc.beside(GOOD)
    env = dict(os.environ, USERPROFILE=str(pc.home), APPDATA=str(pc.roaming), LOCALAPPDATA=str(pc.local),
               SRT_SETUP_SOURCE=str(pc.source), SRT_SETUP_NO_PAUSE='1')
    done = subprocess.run(['cmd', '/c', str(pc.down / 'SR-Tools-Setup.cmd')], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout + done.stderr
    assert 'This PC is ready' in done.stdout
    assert json.loads(pc.placed.read_text()) == GOOD and len(pc.linked()) == 1
    done = subprocess.run(['cmd', '/c', str(pc.down / 'SR-Tools-Setup.cmd'), 'check'], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=600)
    assert done.returncode == 0 and 'check only' in done.stdout


@pytestmark_shell
def test_the_newest_download_from_sparkcad_is_taken_and_named(tmp_path):
    pc = Pc(tmp_path)
    older = dict(GOOD, url='https://older.example.test')
    pc.beside(older)
    pc.beside(GOOD, 'vault (1).json')
    os.utime(pc.down / 'vault.json', (1700000000, 1700000000))
    pc.beside('{}', 'vault-notes.json')                 # not a connection file name: never looked at
    code, out = pc.run()
    assert code == 0, out
    assert json.loads(pc.placed.read_text()) == GOOD
    assert '2 connection files found; using the newest' in out and 'vault (1).json' in out


@pytestmark_shell
def test_no_connection_file_points_at_the_plug_button_in_sparkcad(tmp_path):
    pc = Pc(tmp_path)
    code, out = pc.run()
    assert code == 1 and 'click the plug button in the header' in out and 'platform admin' in out
