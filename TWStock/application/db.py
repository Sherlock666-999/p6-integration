"""Request scoped MySQL reads. A demo account needs SELECT only."""

from flask import current_app, g
import mysql.connector

TABLES = {
    "stocks",
    "daily_prices",
    "minute_prices",
    "fundamentals",
    "monthly_revenues",
    "institutional",
    "predictions",
    "news",
    "settlements",
    "update_log",
}


def query(sql, args=()):
    if "connection" not in g:
        g.connection = mysql.connector.connect(**current_app.config["DATABASE"])
        with g.connection.cursor() as c:
            c.execute("SET SESSION TRANSACTION READ ONLY")
            c.execute("SET SESSION time_zone = '+08:00'")
    with g.connection.cursor(dictionary=True) as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall()


def close_db(_exc=None):
    conn = g.pop("connection", None)
    if conn is not None:
        conn.close()


def check():
    rows = query(
        "SELECT table_name AS t FROM information_schema.tables WHERE table_schema=DATABASE()"
    )
    missing = TABLES - {r["t"] for r in rows}
    if missing:
        raise ValueError(
            "請確認 schema.sql 與 SELECT 權限，缺少 " + ", ".join(sorted(missing))
        )
    if not query("SELECT stock_id FROM stocks WHERE stock_id=%s", ("2330",)):
        raise ValueError("找不到追蹤標的，請確認日線 已匯入。")
    return True
