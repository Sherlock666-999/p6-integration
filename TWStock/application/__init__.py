from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import re
from flask import Flask, abort, jsonify, request, render_template
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException
import mysql.connector
from config import BASE, settings
from . import db

TAIPEI = timezone(timedelta(hours=8))


class APIJSON(DefaultJSONProvider):
    ensure_ascii = False
    sort_keys = False

    @staticmethod
    def default(value):
        if isinstance(value, datetime):
            return (value if value.tzinfo else value.replace(tzinfo=TAIPEI)).isoformat()
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Decimal):
            return format(value, "f")
        return DefaultJSONProvider.default(value)


def create_app(*, demo_host=None, demo_expires=None):
    app = Flask(__name__)
    app.config.update(settings())
    if demo_host:
        if (not re.fullmatch(r"[a-z0-9-]+[.]trycloudflare[.]com", demo_host)
                or demo_expires is None or demo_expires.tzinfo is None):
            raise ValueError("無效的展示網址或期限。")
        app.config.update(TRUSTED_HOSTS=[demo_host], DEMO_HOST=demo_host,
                          DEMO_EXPIRES=demo_expires, SESSION_COOKIE_SECURE=True)
    app.json = APIJSON(app)
    app.teardown_appcontext(db.close_db)
    from .routes import ai_news, auth, market, predictions, main

    @app.before_request
    def limit_demo():
        if not demo_host:
            return None
        if datetime.now(timezone.utc) >= demo_expires:
            abort(410, description=("DEMO_EXPIRED", "一週展示期限已結束。"))
        if (request.path.startswith(("/local/", "/api/v1/ai-news/usage"))
                or request.path in {"/readyz", "/readyz/"}):
            abort(404)
        return None

    session_file = "demo-session.key" if demo_host else "workspace-session.key"
    auth.configure(app, BASE / ".private" / session_file)

    for bp in [main.bp, market.bp, predictions.bp, ai_news.bp]:
        app.register_blueprint(bp)

    @app.after_request
    def protect(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(Exception)
    def handle(error):
        code, key, reason = 500, "SERVER_ERROR", "服務暫時無法使用。"
        if isinstance(error, HTTPException):
            code = error.code
            if isinstance(error.description, tuple):
                key, reason = error.description
            else:
                key = error.name.upper().replace(" ", "_")
                reason = {
                    400: "查詢格式不正確。",
                    404: "找不到這個頁面或資料。",
                    405: "請使用 GET 查詢。",
                }.get(code, reason)
        elif isinstance(error, mysql.connector.Error):
            code, key, reason = (
                503,
                "DATABASE_UNAVAILABLE",
                "無法讀取CORE 庫，請檢查 MySQL 連線及資料表。",
            )
        if code >= 500:
            app.logger.error(
                "request failed: %s %s", request.endpoint, type(error).__name__
            )
        if request.path.startswith(("/api/", "/readyz", "/healthz", "/local/")):
            return jsonify(
                error=dict(code=key, message=reason, field_errors={}),
                status=key.lower(),
            ), code
        return render_template("error.html", code=code, reason=reason), code

    return app
