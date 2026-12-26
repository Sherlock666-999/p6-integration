"""Login for the local TWStock workspace."""

from collections import deque
from datetime import timedelta
from hmac import compare_digest
from pathlib import Path
from secrets import token_hex, token_urlsafe
from threading import Lock
from time import monotonic, sleep
from urllib.parse import unquote, urlsplit

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

bp = Blueprint("auth", __name__)
ATTEMPTS = 8
WINDOW_SECONDS = 60


def session_key(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="ascii") as f:
            f.write(token_hex(32))
    except FileExistsError:
        pass
    for _ in range(5):
        key = path.read_text(encoding="ascii").strip()
        if len(key) == 64:
            return bytes.fromhex(key)
        sleep(.025)
    raise ValueError("登入金鑰無法讀取，請檢查本機設定。")


def csrf_token():
    if "_login_csrf" not in session:
        session["_login_csrf"] = token_urlsafe(32)
    return session["_login_csrf"]


def verify_csrf():
    expected = session.get("_login_csrf", "")
    received = request.form.get("csrf_token", "")
    if not expected or not received.isascii() or not compare_digest(expected, received):
        abort(400, description=("INVALID_LOGIN_FORM", "表單已失效，請重新整理後再試。"))


def local_target(value):
    """Accept only a local path and reject ambiguous URL separators."""
    decoded = unquote(value or "")
    if (not decoded.startswith("/") or decoded.startswith("//") or
            any(c == "\\" or c.isspace() or ord(c) < 32 for c in decoded)):
        return url_for("main.home")
    try:
        parsed = urlsplit(decoded)
    except ValueError:
        return url_for("main.home")
    if parsed.netloc or parsed.scheme or parsed.path.rstrip("/") in ("/login", "/logout"):
        return url_for("main.home")
    return value


class LoginLimit:
    def __init__(self):
        self.lock = Lock()
        self.attempts = deque()

    def take(self):
        now = monotonic()
        with self.lock:
            while self.attempts and now - self.attempts[0] >= WINDOW_SECONDS:
                self.attempts.popleft()
            if len(self.attempts) >= ATTEMPTS:
                return False
            self.attempts.append(now)
            return True

    def clear(self):
        with self.lock:
            self.attempts.clear()


def configure(app, key_path):
    app.config.update(
        SECRET_KEY=session_key(key_path),
        SESSION_COOKIE_NAME="twstock_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_REFRESH_EACH_REQUEST=False,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    password_hash = generate_password_hash(app.config.pop("WORKSPACE_PASSWORD"))
    app.extensions["twstock_login"] = (password_hash, LoginLimit())
    app.jinja_env.globals["workspace_csrf"] = csrf_token
    app.register_blueprint(bp)

    @app.before_request
    def require_login():
        if request.endpoint in {"static", "auth.login", "main.health", "main.ready"}:
            return None
        if session.get("workspace_user") == app.config["WORKSPACE_USER"]:
            return None
        if request.path.startswith(("/api/", "/local/")):
            return jsonify(error={"code": "LOGIN_REQUIRED", "message": "請先登入。"},
                           status="login_required"), 401
        return redirect(url_for("auth.login", next=local_target(request.full_path.rstrip("?"))))


@bp.route("/login/", methods=["GET", "POST"])
def login():
    target = local_target(request.values.get("next", ""))
    user = current_app.config["WORKSPACE_USER"]
    if session.get("workspace_user") == user:
        return redirect(target)
    error, status = None, 200
    if request.method == "POST":
        verify_csrf()
        password_hash, limit = current_app.extensions["twstock_login"]
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        if not limit.take():
            error, status = "嘗試次數過多，請稍候一分鐘再登入。", 429
        elif len(password) > 256 or len(username) > 80:
            error, status = "帳號或密碼不正確。", 401
        elif check_password_hash(password_hash, password) and compare_digest(username.encode(), user.encode()):
            limit.clear()
            session.clear()
            session.permanent = True
            session["workspace_user"] = user
            csrf_token()
            return redirect(target, code=303)
        else:
            error, status = "帳號或密碼不正確。", 401
    return render_template("login.html", target=target, error=error), status


@bp.post("/logout/")
def logout():
    verify_csrf()
    session.clear()
    return redirect(url_for("auth.login"), code=303)
