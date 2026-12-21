"""The editor's server ends by itself once its page is closed, so SR Tools can update itself (ADR-159)."""
import socket
import threading
import time

from drawing_editor import server as srv


class Ses:
    dirty = False

    def can_view(self):
        return True


def test_ends_a_minute_after_the_last_page_closes_not_on_a_reload():
    now = [0.0]
    w = srv.PageWatch(clock=lambda: now[0])
    w.opened()
    now[0] = 1e6
    assert not w.over(False)
    w.closed()
    now[0] += 30
    w.opened()              # a reload
    now[0] += 100
    assert not w.over(False)
    w.closed()
    now[0] += 61
    assert w.over(False)


def test_unsaved_changes_are_kept_for_hours():
    now = [0.0]
    w = srv.PageWatch(clock=lambda: now[0])
    w.opened()
    w.closed()
    now[0] = 11 * 3600
    assert not w.over(True) and w.over(False)
    now[0] = 12 * 3600
    assert w.over(True)


def test_a_slow_browser_gets_ten_minutes():
    now = [0.0]
    w = srv.PageWatch(clock=lambda: now[0])
    now[0] = 599
    assert not w.over(False)
    now[0] = 600
    assert w.over(False)


def test_a_real_connection_keeps_the_server_and_closing_it_ends_the_server_but_not_during_a_command(monkeypatch):
    monkeypatch.setattr(srv.PageWatch, 'BEAT_S', 0.02)
    monkeypatch.setattr(srv.PageWatch, 'GRACE_S', 0.1)
    httpd = srv.make_server(Ses(), 0)
    serving = threading.Thread(target=httpd.serve_forever)
    serving.start()
    page = socket.create_connection(httpd.server_address)
    page.sendall(b'GET /api/alive HTTP/1.0\r\n\r\n')
    assert b'text/event-stream' in page.recv(400)
    threading.Thread(target=srv.end_when_closed, args=(httpd, Ses(), 0.02), daemon=True).start()
    time.sleep(0.4)
    assert serving.is_alive()
    with httpd.busy:                # a command is running
        page.close()
        time.sleep(0.6)
        assert serving.is_alive()
    serving.join(5)
    assert not serving.is_alive()
    httpd.server_close()
