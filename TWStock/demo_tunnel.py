"""Run a seven-day Quick Tunnel for TWStock without changing the local 8126 server."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import logging
import msvcrt
from pathlib import Path
import re
import shutil
import subprocess
from threading import Thread
from time import monotonic, sleep

from waitress import create_server

from application import create_app, db

PRIVATE = Path(__file__).resolve().parent / ".private" / "demo"
STATE = PRIVATE / "status.json"
STOP = PRIVATE / "stop.request"
HOST_PATTERN = re.compile(r"https://([a-z0-9-]+[.]trycloudflare[.]com)(?=[\s/|]|$)")
PORT = 8128


def save_status(state, **fields):
    temp = STATE.with_suffix(".tmp")
    temp.write_text(json.dumps(dict(state=state, **fields), indent=2), encoding="utf-8")
    temp.replace(STATE)


def wait_for_hostname(tunnel, log_path):
    deadline = monotonic() + 65
    while monotonic() < deadline:
        if STOP.exists() or tunnel.poll() is not None:
            break
        log = log_path.read_text(encoding="utf-8", errors="replace")
        host = HOST_PATTERN.search(log)
        if host:
            return host.group(1)
        sleep(.5)
    raise RuntimeError("未取得 Cloudflare 展示網址，請檢查 tunnel.log。")


def run_demo():
    exe = shutil.which("cloudflared")
    if not exe:
        raise RuntimeError("本機找不到 cloudflared。")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    with (PRIVATE / "running.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError("已有展示服務在執行。") from None
        STOP.unlink(missing_ok=True)
        expires = datetime.now(timezone.utc) + timedelta(days=7)
        log_path = PRIVATE / "tunnel.log"
        with log_path.open("wb") as log_file:
            tunnel = subprocess.Popen(
                [exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                stdin=subprocess.DEVNULL, stdout=log_file, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        server = None
        fields = {"expires_at": expires.isoformat(), "local_port": PORT}
        save_status("STARTING", **fields)
        try:
            hostname = wait_for_hostname(tunnel, log_path)
            app = create_app(demo_host=hostname, demo_expires=expires)
            with app.app_context():
                db.check()
            server = create_server(app, host="127.0.0.1", port=PORT, threads=6)
            thread = Thread(target=server.run, name="twstock-demo-http", daemon=True)
            thread.start()
            fields["url"] = f"https://{hostname}/"
            save_status("RUNNING", **fields)
            while (datetime.now(timezone.utc) < expires
                   and not STOP.exists() and tunnel.poll() is None and thread.is_alive()):
                sleep(1)
            state = "EXPIRED" if datetime.now(timezone.utc) >= expires else "STOPPED"
            if state == "STOPPED" and not STOP.exists():
                state = "FAILED"
        except Exception:
            save_status("FAILED", **fields)
            raise
        finally:
            if server is not None:
                server.close()
            if tunnel.poll() is None:
                tunnel.terminate()
                try:
                    tunnel.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    tunnel.kill()
                    tunnel.wait(timeout=5)
        save_status(state, **fields)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true")
    if parser.parse_args().stop:
        PRIVATE.mkdir(parents=True, exist_ok=True)
        STOP.touch()
    else:
        try:
            run_demo()
        except KeyboardInterrupt:
            save_status("STOPPED")
        except Exception:
            logging.exception("展示服務未能繼續執行")
            raise SystemExit(1)
