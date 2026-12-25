"""Local bootstrap for the market session and loopback-only web entry."""

import os
import sys
import subprocess
import urllib.request
import json
import time
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent
LOG = ROOT / ".private"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["PYTHONUTF8"] = "1"
os.chdir(ROOT)
flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
python = (
    Path(sys.executable).with_name("python.exe")
    if os.name == "nt"
    else Path(sys.executable)
)


def db():
    from server_db import start, listening

    if listening():
        return
    conf = json.loads((LOG / "runtime.json").read_text(encoding="utf-8-sig"))
    if os.name == "nt":
        alias = Path(conf["alias"] + "/")
        work = ROOT.parents[1]
        if not alias.exists():
            subprocess.run(
                ["subst", alias.drive, str(work)], check=True, creationflags=flags
            )
        if not alias.samefile(work):
            raise RuntimeError("Alias already in use")
        os.environ["CORE_DB_HOME"] = str(alias / LOG.relative_to(work) / "mysql")
    start(conf["mysqld"])


def ready():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8126/readyz", timeout=4) as res:
            return json.load(res).get("mode") == "core_live"
    except OSError:
        return False


def main():
    with (LOG / "windows.log").open("a", encoding="utf8") as stream:
        sys.stdout = sys.stderr = stream
        print(datetime.now(), "start", flush=True)
        db()
        if not ready():
            web = subprocess.Popen(
                [str(python), "-X", "utf8", "app.py"],
                creationflags=flags,
                stdout=stream,
                stderr=stream,
                stdin=subprocess.DEVNULL,
            )
            for i in range(20):
                time.sleep(0.5)
                if ready():
                    break
                if web.poll() is not None:
                    break
        if "--cycle" in sys.argv:
            from cycle import run

            run()
        if not ready():
            raise RuntimeError("8126 unavailable")
        print(datetime.now(), "complete", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        with (LOG / "windows.log").open("a", encoding="utf8") as stream:
            print(datetime.now(), "launch failed", type(e).__name__, file=stream)
        sys.exit(1)
