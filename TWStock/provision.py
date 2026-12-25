"""One-time, explicit setup for a new machine. No grant or quota creation."""

from pathlib import Path
import argparse
import os
import json
import sys
import subprocess
from sources import ROOT, DATA, STOCKS, now, dt


def database(exe):
    from server_db import start

    if (DATA / "runtime.json").exists() or (ROOT / ".env").exists():
        raise RuntimeError("Existing configuration. Stop and review.")
    if not exe.is_file() or not str(exe).isascii():
        raise ValueError("Pass an ASCII path to mysqld")
    DATA.mkdir(parents=True, exist_ok=True)
    config = {"mysqld": str(exe.absolute()), "alias": ""}
    if os.name == "nt":
        alias = next(c + ":" for c in "TUVWXYZ" if not Path(c + ":/").exists())
        work = ROOT.parents[1]
        subprocess.run(["subst", alias, str(work)], check=True)
        os.environ["CORE_DB_HOME"] = str(
            Path(alias + "/") / DATA.relative_to(work) / "mysql"
        )
        config["alias"] = alias
    start(exe, True)
    (DATA / "runtime.json").write_text(json.dumps(config))


def minute_review(env, ledger, history):
    from dotenv import dotenv_values
    import sqlite3
    from contextlib import closing

    sys.path.insert(0, str(ROOT.parent))
    from market.services.fugle_readonly_control import account_id

    if not env.is_file() or not ledger.is_file():
        raise ValueError("Local environment or shared control missing")
    account = account_id(dotenv_values(env, interpolate=False)["FUGLE_API_KEY"])
    with closing(
        sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True)
    ) as con:
        if con.execute("SELECT account FROM control WHERE id=1").fetchone() != (
            account,
        ):
            raise ValueError("Account mismatch")
    print(
        "Confirm verified personal rights for",
        list(STOCKS),
        "intraday, close, local retention and research. History:",
        history,
    )
    if input("Type VERIFIED to record seven days from now: ") != "VERIFIED":
        return
    at = now()
    doc = dict(
        approved=at.isoformat(),
        expires=(at + dt.timedelta(days=7)).isoformat(),
        symbols=list(STOCKS),
        uses=["intraday", "close", "local_retention", "private_research"],
        account=account,
        config=str(env.resolve()),
        ledger=str(ledger.resolve()),
        history=history,
    )
    path = DATA / "minute-grant.json"
    if path.exists():
        with (DATA / ("grant-" + at.strftime("%Y%m%d%H%M%S") + ".json")).open(
            "xb"
        ) as f:
            f.write(path.read_bytes())
    path.write_text(json.dumps(doc))


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    choices = args.add_subparsers(dest="cmd", required=True)
    choices.add_parser("database").add_argument("mysqld", type=Path)
    g = choices.add_parser("review")
    g.add_argument("config", type=Path)
    g.add_argument("ledger", type=Path)
    g.add_argument("--history", action="store_true")
    choices.add_parser("bootstrap").add_argument("--history", action="store_true")
    opts = args.parse_args()
    if opts.cmd == "database":
        database(opts.mysqld)
    elif opts.cmd == "review":
        minute_review(opts.config, opts.ledger, opts.history)
    else:
        from sources import refresh, sync_public, verified
        from storage import bootstrap
        from minutes import collect_history

        refresh()
        sync_public()
        if opts.history:
            collect_history(dt.date.fromisoformat(verified("2330")), 12)
        bootstrap()
