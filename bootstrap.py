import os
import ssl
import subprocess
import sys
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


def server_alive():
    try:
        with urllib.request.urlopen(f"{BASE}/_stats", timeout=1):
            return True
    except Exception:
        return False
