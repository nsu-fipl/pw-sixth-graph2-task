import argparse
import html
import random
import sqlite3
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bootstrap

DB = None
DELAY = 0.0
REQUESTS = 0
LOCK = threading.Lock()
RNG = random.Random(0)
PAGE_IDS = []
BASE = ""


def db():
    return sqlite3.connect(DB, check_same_thread=False)


def fetch_page(page_id):
    con = db()
    try:
        row = con.execute("SELECT title FROM pages WHERE id = ?", (page_id,)).fetchone()
        if row is None:
            return None
        links = con.execute(
            "SELECT p.id, p.title FROM links l JOIN pages p ON p.id = l.dst "
            "WHERE l.src = ? ORDER BY l.ord",
            (page_id,),
        ).fetchall()
        return row[0], links
    finally:
        con.close()


def render(page_id):
    page = fetch_page(page_id)
    if page is None:
        return None
    title, links = page
    anchor = "".join(
        '<a href="%s/wiki/%d">%s</a> ' % (BASE, dst, html.escape(dst_title))
        for dst, dst_title in links
    )
    return (
        "<!DOCTYPE html><html><head>"
        "<title>%s — Википедия</title>" % html.escape(title)
        + "</head><body>"
        '<div class="mw-content-ltr mw-parser-output">'
        + anchor
        + "</div></body></html>"
    )


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        global REQUESTS
        path = urllib.parse.urlparse(self.path).path

        with LOCK:
            REQUESTS += 1

        if DELAY:
            time.sleep(DELAY)

        if path == "/_stats":
            self._send(200, '{"requests": %d, "pages": %d}' % (REQUESTS, len(PAGE_IDS)),
                       "application/json")
            return
        if path == "/_reset":
            with LOCK:
                REQUESTS = 0
            self._send(200, '{"ok": true}', "application/json")
            return
        if path == "/wiki/random":
            with LOCK:
                target = RNG.choice(PAGE_IDS)
            self._send(302, "", extra={"Location": "%s/wiki/%d" % (BASE, target)})
            return
        if path.startswith("/wiki/"):
            raw = urllib.parse.unquote(path[len("/wiki/"):])
            try:
                page_id = int(raw)
            except ValueError:
                con = db()
                row = con.execute("SELECT id FROM pages WHERE title = ?", (raw,)).fetchone()
                con.close()
                if row is None:
                    self._send(404, "not found")
                    return
                page_id = row[0]
            body = render(page_id)
            if body is None:
                self._send(404, "not found")
                return
            self._send(200, body)
            return
        self._send(404, "not found")


def main():
    global DB, DELAY, BASE, PAGE_IDS
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="wiki.sqlite")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--delay", type=float, default=0.0, help="секунд на запрос (эмуляция сети)")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    if a.db == "wiki.sqlite":
        bootstrap.ensure_database()

    # Если на порту висит прошлый запуск нашего сервера — снимаем его,
    # иначе bind упадёт с "Address already in use".
    if not bootstrap.free_port(a.port):
        raise SystemExit(
            f"порт {a.port} занят другим приложением. Освободите его и запустите снова."
        )

    DB, DELAY = a.db, a.delay
    BASE = "http://127.0.0.1:%d" % a.port
    RNG.seed(a.seed)
    con = db()
    try:
        PAGE_IDS = [r[0] for r in con.execute("SELECT id FROM starts")]
    except sqlite3.OperationalError:
        PAGE_IDS = []
    if not PAGE_IDS:
        PAGE_IDS = [r[0] for r in con.execute("SELECT id FROM pages")]
    con.close()
    if not PAGE_IDS:
        raise SystemExit("в %s нет страниц: файл повреждён или пуст" % DB)

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print("localwiki: %d страниц из %s на %s (delay=%ss)" % (len(PAGE_IDS), DB, BASE, DELAY))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
