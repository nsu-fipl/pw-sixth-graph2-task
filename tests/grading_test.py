
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "wiki.sqlite")
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"

FOUND_RE = re.compile(r"Found Mordor in (\d+)")
PER_START_TIMEOUT = 180

STARTS = [
    ("Мордор", 0),
    ("Харон (спутник)", 1),
    ("Гэндальф", 1),
    ("Солнце", 2),
    ("Коннери, Шон", 2),
    ("Нева", 3),
    ("Домашние животные", 3),
    ("Бенгалия", None),
    ("Дацзыбао", None),
    ("Президент Исландии", None),
]


def wait_for_server(timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/_stats", timeout=2):
                return True
        except Exception:
            time.sleep(0.2)
    return False


@pytest.fixture(scope="session", autouse=True)
def server():
    if not os.path.exists(DB):
        pytest.exit(f"нет файла базы {DB} — скачайте архив статей из задания",
                    returncode=1)
    proc = subprocess.Popen(
        [sys.executable, "localwiki.py", "--db", "wiki.sqlite", "--port", str(PORT)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if not wait_for_server():
        proc.terminate()
        pytest.exit("локальный сервер не поднялся на 127.0.0.1:8765", returncode=1)
    yield BASE
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def start_id(con, title):
    row = con.execute("SELECT id FROM pages WHERE title=?", (title,)).fetchone()
    if row is None:
        pytest.exit(f"в базе нет статьи «{title}» — список стартов не совпадает с базой",
                    returncode=1)
    return row[0]


def run_solution(sid):
    env = dict(os.environ, WIKI_START=f"{BASE}/wiki/{sid}")
    p = subprocess.run(
        [sys.executable, "main.py"], cwd=ROOT, env=env,
        capture_output=True, text=True, errors="replace",
        timeout=PER_START_TIMEOUT,
    )
    return p.stdout + p.stderr


def test_grading():
    assert len(STARTS) == 10, f"в списке должно быть 10 статей, а не {len(STARTS)}"

    con = sqlite3.connect(DB)
    cases = [(title, start_id(con, title), expected) for title, expected in STARTS]
    con.close()

    print()
    print(f"{'статья':34s} {'шагов':>7s} {'эталон':>7s}   результат")
    print("-" * 76)

    failures = []
    better = 0
    for title, sid, expected in cases:
        try:
            out = run_solution(sid)
        except subprocess.TimeoutExpired:
            print(f"{title[:34]:34s} {'—':>7s} {expected if expected is not None else '—':>7s}   таймаут")
            failures.append(f"{title}: не уложилось в {PER_START_TIMEOUT} с")
            continue

        m = FOUND_RE.search(out)
        steps = int(m.group(1)) if m else None

        if expected is None:
            verdict = "ок" if steps is None else "ОШИБКА: путь, которого нет"
            print(f"{title[:34]:34s} {('—' if steps is None else steps):>7} {'—':>7}   {verdict}")
            if steps is not None:
                failures.append(f"{title}: напечатан путь, хотя до Мордора дойти нельзя")
            continue

        if steps is None:
            print(f"{title[:34]:34s} {'—':>7} {expected:>7}   ОШИБКА: пути нет")
            failures.append(f"{title}: путь не найден, хотя он есть")
        elif steps <= expected:
            note = "ок" if steps == expected else f"лучше эталона на {expected - steps}"
            if steps < expected:
                better += 1
            print(f"{title[:34]:34s} {steps:>7} {expected:>7}   {note}")
        else:
            print(f"{title[:34]:34s} {steps:>7} {expected:>7}   ОШИБКА: длиннее эталона")
            failures.append(f"{title}: {steps} шагов, эталон {expected}")

    print("-" * 76)
    solved = len(cases) - len(failures)
    print(f"пройдено {solved} из {len(cases)} статей"
          + (f"; короче эталона: {better}" if better else ""))
    assert not failures, "\n" + "\n".join(failures)
