"""Bootstrap an isolated MySQL 8.4 data directory, loopback only. Never touch 33308."""

import secrets
import subprocess
import sys
import time
import socket
from pathlib import Path
from sources import DATA, ROOT
import mysql.connector as mysql

PORT = 33319


def listening():
    try:
        with socket.create_connection(("127.0.0.1", PORT), 1):
            return True
    except OSError:
        return False


def start(exe, init=False):
    home = DATA / "mysql"
    if sys.platform == "win32":
        import os

        if not os.environ.get("CORE_DB_HOME"):
            raise ValueError("Set ASCII CORE_DB_HOME")
        home = Path(os.environ["CORE_DB_HOME"])
    if listening():
        if init:
            raise RuntimeError("occupied")
        return
    cmd = [
        str(Path(exe).absolute()),
        "--no-defaults",
        "--datadir=" + str(home),
        "--mysqlx=0",
        "--bind-address=127.0.0.1",
        "--port=" + str(PORT),
        "--innodb-buffer-pool-size=64M",
        "--max-connections=32",
        "--secure-file-priv=NULL",
        "--skip-log-bin",
        "--local-infile=OFF",
    ]
    if init:
        if home.exists() or (ROOT / ".env").exists():
            raise RuntimeError("Refusing existing installation")
        home.mkdir(parents=True)
        subprocess.run(cmd + ["--initialize-insecure"], check=True)
        admin, reader, writer = (secrets.token_hex(24) for _ in range(3))
        (DATA / "admin").write_text(admin)
        boot = home.parent / "first.sql"
        boot.write_text(
            "ALTER USER 'root'@'localhost' IDENTIFIED BY '" + admin + "';\n"
        )
        cmd.append("--init-file=" + str(boot))
    elif (home.parent / "first.sql").exists():
        raise RuntimeError("Incomplete initialisation")
    elif not (home / "auto.cnf").exists():
        raise RuntimeError("Initialize dedicated data directory first")
    with (DATA / "db.log").open("ab") as out:
        proc = subprocess.Popen(
            cmd + ["--console"],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    for _ in range(90):
        if listening():
            break
        if proc.poll() != None:
            raise RuntimeError("MySQL startup failed")
        time.sleep(0.5)
    else:
        raise TimeoutError()
    if init:
        boot.unlink()
        with mysql.connect(
            host="127.0.0.1", port=PORT, user="root", password=admin
        ) as db:
            cur = db.cursor()
            cur.execute("SELECT @@datadir,@@port")
            path, port = cur.fetchone()
            if not Path(path).samefile(home) or port != PORT:
                raise RuntimeError("identity")
            cur.execute("CREATE DATABASE twstock_core CHARACTER SET utf8mb4")
            script = (ROOT / "database/schema.sql").read_text(encoding="utf-8-sig")
            for sql in "\n".join(
                l for l in script.splitlines() if not l.startswith("--")
            ).split(";"):
                if sql.strip():
                    cur.execute(sql)
            for user, password, priv in [
                ("core_reader", reader, "SELECT"),
                ("core_ingest", writer, "SELECT, INSERT"),
            ]:
                cur.execute(
                    "CREATE USER %s@'localhost' IDENTIFIED BY %s", (user, password)
                )
                cur.execute(
                    "GRANT " + priv + " ON twstock_core.* TO %s@'localhost'", (user,)
                )
            for table in [
                "stocks",
                "daily_prices",
                "minute_prices",
                "fundamentals",
                "institutional",
                "monthly_revenues",
                "news",
            ]:
                cur.execute(
                    "GRANT UPDATE ON twstock_core."
                    + table
                    + " TO 'core_ingest'@'localhost'"
                )
        (ROOT / ".env").write_text(
            f"DB_HOST=127.0.0.1\nDB_PORT={PORT}\nDB_USER=core_reader\nDB_PASSWORD={reader}\nDB_NAME=twstock_core\nPORT=8126\n"
        )
        (DATA / "ingest").write_text(writer)
    print("MySQL local CORE ready", PORT)


if __name__ == "__main__":
    start(sys.argv[1], "--init" in sys.argv)
