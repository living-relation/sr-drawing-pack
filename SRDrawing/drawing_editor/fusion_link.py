"""Rebuild: one click brings the open drawing up to date with its model in Fusion (ADR-298).

The editor asks the SR Tools add-in (fusion_door.py) to read the design in front in Fusion, saved or not, with the same steps
as a click on SR Drawing. Then the session takes the read: properties, BOM and views in one undo step (Session.rebuilt).
The page stays free meanwhile; the drawing can be changed while Fusion reads.

`Rebuild.watch` also hears when the design was saved in Fusion and when a read is older than the model, so the page can say
so. It never rebuilds by itself. Standard library only.
"""
import json
import secrets
import threading
import time
import urllib.request

POLL_S = 0.5
WATCH_S = 4.0
ANSWER_S = 15.0         # the add-in answers within 12 s, also when Fusion is busy
STATUS_S = 4.0          # SR Tools says at once where a Rebuild stands, unless Fusion holds it up
HELD_S = 3600.0         # then one question waits for the answer; many short ones fill the line, and Windows refuses the next
LOST = 6                # answers missed in a row before the Rebuild is given up
CLOSED = 'Fusion is not open, or SR Tools is not running in it. Open %s in Fusion, then click Rebuild.'
BUSY = 'Fusion is busy or shows a window. Finish it there, then click Rebuild.'
HELD = 'Fusion does not answer yet. Look there: it may wait for your answer'
STILL = 'Rebuild is running already.'


class Closed(Exception):
    """No SR Tools add-in answers on this PC."""


class Held(Exception):
    """SR Tools is there but cannot answer: a question in Fusion, or a long step of Fusion's own, stops everything in it."""


def ask(what, body, timeout=ANSWER_S, folder=None, opener=None):
    """One question to the add-in in Fusion; its answer as a dict. Raises Closed when nobody listens, Held when
    somebody does and no answer comes."""
    from sr_fusion_common import settings
    found = settings.load('fusion', {'port': 0, 'token': ''}, folder)
    if not found['port']:
        raise Closed()
    req = urllib.request.Request('http://127.0.0.1:%d/%s' % (int(found['port']), what),
                                 json.dumps(dict(body, token=found['token'])).encode('utf-8'),
                                 {'Content-Type': 'application/json'})
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({})).open     # never through a proxy
    try:
        with opener(req, timeout=timeout) as answer:
            return json.loads(answer.read().decode('utf-8'))
    except (OSError, ValueError) as e:
        if isinstance(e, TimeoutError) or isinstance(getattr(e, 'reason', None), TimeoutError):
            raise Held() from e
        raise Closed() from e


class Rebuild(object):
    def __init__(self, session, ask=ask, sleep=time.sleep):
        self.session, self.ask, self.sleep = session, ask, sleep
        self.words = None
        self.lock = None            # the server's lock while the editor runs; None: a script or a test, all at once
        self.now = ''               # what is happening, for the page; '' when nothing runs
        self.count = 0              # goes up when a Rebuild ends, so the page loads the drawing again
        self.report = None          # what the last one did: {'said': text} or {'problem': text}
        self.saved = ''             # the stamp of the design when it was last saved in Fusion
        self._stopped = threading.Event()

    def start(self, words=None):
        """The Rebuild button. In the editor it runs in the background. words: {'number', 'description'} confirmed in the Save to
        vault window (ADR-339): SR Tools writes them into Fusion first, and the drawing takes them with the new read."""
        if self.now:
            raise ValueError(STILL)
        self.now, self.report, self.words = 'Asking Fusion', None, words
        if self.lock is None:
            self._run()
            return dict(self.report)
        threading.Thread(target=self._run, name='rebuild', daemon=True).start()
        return {'started': True}

    def summary(self):
        return {'now': self.now, 'count': self.count, 'report': self.report, 'changed': bool(self.behind())}

    def behind(self):
        """What in Fusion is newer than the read the drawing has, as far as anyone told: 'model', 'words' (only a part number or a
        description, model_stamp.differs) or ''."""
        return 'model' if self.session.read_moved() else self._newer(self.saved)

    def _newer(self, stamp):
        from model_stamp import differs
        return differs(self.session.read_stamp(), stamp)

    def changed_since(self):
        """Before a save to the vault: what in the design changed since it was read, saved or not (`behind`)? Asks Fusion now. When
        Fusion is closed, or the design is, what it told last counts. Raises ValueError while Fusion is open but cannot answer: the
        drawing and the model always go to the vault as one pair."""
        if self.now:
            raise ValueError('Rebuild is still running. Save again when it is done.')
        design = self.session.fusion_design()
        try:
            look = secrets.token_hex(8)
            got = self.ask('stamp', dict(design, look=look))
            while got.get('reading'):       # a big assembly is read in slices
                got = self.ask('stamp', dict(design, look=look))
            if got.get('busy') or got.get('problem'):
                raise Held()
            self.saved = self.ask('saved', design).get('stamp') or self.saved
        except Held:
            raise ValueError('Fusion is busy or shows a window, so SR Drawing cannot check that the model still matches. '
                             'Finish it there, then save again.') from None
        except Closed:
            got = {}
        if not got.get('stamp'):
            return self.behind()
        return 'model' if self.session.read_moved() else self._newer(got['stamp'])

    # ---- the background ----
    def _run(self):
        asked = self.session.fusion_design()
        try:
            folder = self._read(asked)
            report = self._hold(lambda: self.session.rebuilt(folder, asked['drawing'], self.words))
        except Closed:
            report = self._without_fusion(CLOSED % (asked['file'] or 'the design'))
        except Held:
            report = self._without_fusion(BUSY)
        except ValueError as e:
            report = self._without_fusion(str(e))
        except Exception as e:      # noqa: BLE001 - never leave the page waiting
            report = {'problem': 'The drawing could not be rebuilt (%s: %s).' % (type(e).__name__, e)}
        self.report, self.now = report, ''
        self.count += 1

    def _without_fusion(self, why):
        """Fusion gave no new read. What the last read still has to bring onto the drawing is done anyway."""
        did = self._hold(self.session.catch_up)
        return {'problem': why + (' ' + did if did else '')}

    def _hold(self, run):
        if self.lock is None:
            return run()
        with self.lock:
            try:
                return run()
            finally:
                self.session.views.kick()

    def _read(self, asked):
        """Have Fusion read the design; the folder of the read. Raises ValueError with what to do."""
        this = secrets.token_hex(8)
        answer = self.ask('rebuild', dict(asked, id=this, **({'words': self.words} if self.words else {})))
        if answer.get('busy'):
            raise ValueError(BUSY)
        if not answer.get('started'):
            raise ValueError(answer.get('problem') or BUSY)
        missed, wait = 0, STATUS_S
        while not self._stopped.is_set():
            try:
                stands = self.ask('status', {'id': this}, timeout=wait)
            except Held:                # the read goes on once the question in Fusion is answered (ADR-298)
                missed, wait, self.now = 0, HELD_S, HELD
                self.sleep(POLL_S)
                continue
            except Closed:
                stands = {}
            wait = STATUS_S
            missed = 0 if stands else missed + 1
            if missed >= LOST:      # Fusion was closed, or SR Tools was started anew in it
                raise Closed()
            if stands.get('state') == 'done' and stands.get('folder'):
                return stands['folder']
            if stands.get('state') == 'failed':
                raise ValueError(stands.get('text') or BUSY)
            text = stands.get('text') or ''
            self.now = text[:1].upper() + text[1:] or self.now
            self.sleep(POLL_S)
        raise ValueError('The editor was closed.')

    def watch(self, tell):
        """While the editor runs: tell() when the design was saved in Fusion with changes this drawing does not have."""
        def run():
            said = None
            while not self._stopped.wait(WATCH_S):
                if self.now:
                    continue
                try:
                    self.saved = self.ask('saved', self.session.fusion_design(), timeout=3.0).get('stamp') or ''
                except Closed:
                    pass
                except Exception:   # noqa: BLE001 - only a notice
                    continue
                if self.behind() and self.saved != said:
                    said = self.saved
                    tell()
        threading.Thread(target=run, name='fusion-watch', daemon=True).start()

    def stop(self):
        self._stopped.set()
