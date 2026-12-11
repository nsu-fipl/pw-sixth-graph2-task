import os
import socket
import ssl
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(ROOT, "wiki.sqlite")
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"

DB_URL = "https://github.com/nsu-fipl/pw-sixth-graph2-task/releases/download/v1/wiki.sqlite"

REQUIREMENTS = ["scrapy"]


def force_utf8_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def ensure_dependencies():
    missing = []
    for module in REQUIREMENTS:
        try:
            __import__(module)
        except ImportError:
            missing.append(module)
    if not missing:
        return
    print("Устанавливаю: " + ", ".join(missing) + " (один раз)...")
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--user"] + missing,
        check=True,
    )


def ssl_context():
    try:
        import certifi
    except ImportError:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "--user", "certifi"],
            check=False,
        )
        try:
            import certifi
        except ImportError:
            return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


def ensure_database():
    if os.path.exists(DB_PATH):
        return
    if not DB_URL.startswith("http"):
        sys.exit(
            "Нет файла wiki.sqlite рядом с main.py.\n"
            "Скачайте архив со статьями по ссылке из задания и положите wiki.sqlite "
            "в эту папку."
        )

    print(f"Скачиваю статьи в {DB_PATH} ...")
    tmp = DB_PATH + ".part"

    try:
        with urllib.request.urlopen(DB_URL, timeout=60, context=ssl_context()) as resp, \
                open(tmp, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total:
                    sys.stdout.write(
                        f"\r  {done / 1e6:6.1f} / {total / 1e6:.0f} МБ "
                        f"({100.0 * done / total:4.1f}%)")
                else:
                    sys.stdout.write(f"\r  {done / 1e6:6.1f} МБ")
                sys.stdout.flush()
    except Exception as exc:
        if os.path.exists(tmp):
            os.remove(tmp)
        sys.exit(
            f"Не удалось скачать архив статей: {exc}\n"
            "Если ошибка про сертификат — выполните:\n"
            f"    {sys.executable} -m pip install --user certifi"
        )
    sys.stdout.write("\n")
    os.replace(tmp, DB_PATH)


def port_in_use(port):
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _pids_on_port(port):
    """PID-ы процессов, слушающих порт. Пустое множество, если не определить."""
    if os.name == "nt":
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"],
                             capture_output=True, text=True).stdout
        pids = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
                pids.add(parts[4])
        return pids
    try:
        out = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                             capture_output=True, text=True).stdout
        return {p for p in out.split() if p.isdigit()}
    except FileNotFoundError:
        return set()


def _command_of(pid):
    if os.name == "nt":
        return subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                              capture_output=True, text=True).stdout
    return subprocess.run(["ps", "-p", str(pid), "-o", "command="],
                          capture_output=True, text=True).stdout


def _kill(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
    else:
        subprocess.run(["kill", str(pid)], capture_output=True)


def free_port(port):
    """Освобождает порт, если на нём висит наш же localwiki.py.

    Чужие процессы не трогаем: убивать что-то постороннее молча — плохо.
    Возвращает True, если порт в итоге свободен.
    """
    if not port_in_use(port):
        return True

    for pid in _pids_on_port(port):
        if "localwiki" not in _command_of(pid):
            continue
        print(f"Порт {port} занят прошлым запуском сервера (pid {pid}) — останавливаю его.")
        _kill(pid)

    for _ in range(50):
        if not port_in_use(port):
            return True
        time.sleep(0.1)
    return not port_in_use(port)


def server_alive():
    try:
        with urllib.request.urlopen(f"{BASE}/_stats", timeout=1):
            return True
    except Exception:
        return False
