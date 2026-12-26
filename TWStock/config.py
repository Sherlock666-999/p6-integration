"""Only a local, explicitly configured CORE database is allowed."""

from pathlib import Path
from dotenv import dotenv_values

BASE = Path(__file__).resolve().parent
DB = "twstock_core"


def settings():
    opts = dotenv_values(BASE / ".env", encoding="utf-8-sig", interpolate=False)
    if opts.get("DB_HOST") != "127.0.0.1" or opts.get("DB_NAME") != DB:
        raise ValueError("請設定 .env，僅接受本機 twstock_core 專用庫。")
    user = opts.get("DB_USER", "").strip()
    password = opts.get("DB_PASSWORD")
    if not user or user != "core_reader" or not password:
        raise ValueError("請設定本機專用庫的唯讀帳號與密碼，勿使用 root。")
    port, web = int(opts.get("DB_PORT", 3306)), int(opts.get("PORT", 8126))
    if (
        not (1024 <= web <= 65535 and 1 <= port <= 65535)
        or port != 33319
        or web in (8125, port)
    ):
        raise ValueError("請另選可用連接埠，避開原站與原資料庫。")
    return dict(
        PORT=web,
        WORKSPACE_USER=(opts.get("WORKSPACE_USER") or "user").strip() or "user",
        WORKSPACE_PASSWORD=opts.get("WORKSPACE_PASSWORD") or "0000",
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
        DATABASE=dict(
            host="127.0.0.1",
            database=DB,
            port=port,
            user=user,
            password=password,
            charset="utf8mb4",
            connection_timeout=4,
            read_timeout=6,
            write_timeout=6,
            autocommit=True,
        ),
    )
