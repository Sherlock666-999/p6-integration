import json
from collections import defaultdict, deque
from math import ceil
from threading import Lock
from time import monotonic

from django.conf import settings
from django.http import JsonResponse

_requests = defaultdict(deque)
_lock = Lock()
_METHODS = {
    "/api/v1/instruments/": "GET",
    "/api/v1/intraday/hot/": "GET",
    "/healthz": "GET",
    "/readyz": "GET",
}


def error_response(code: str, message: str, status: int, *, field_errors=None, headers=None):
    error = {"code": code, "message": message}
    if field_errors:
        error["field_errors"] = field_errors
    response = JsonResponse({"error": error}, status=status, json_dumps_params={"ensure_ascii": False})
    for name, value in (headers or {}).items():
        response[name] = value
    return response


def _has_json_error_envelope(response):
    if not response.headers.get("Content-Type", "").lower().startswith("application/json"):
        return False
    try:
        payload = json.loads(response.content)
    except (TypeError, ValueError, UnicodeDecodeError):
        return False
    return isinstance(payload, dict) and isinstance(payload.get("error"), dict)


class ApiPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        api_scope = next((prefix for prefix in ("/api/v1/", "/api/v3/") if request.path.startswith(prefix)), None)
        if api_scope:
            limited = self._rate_limit(request, api_scope)
            if limited:
                return limited
        allowed = _METHODS.get(request.path)
        parts = request.path.split("/")
        if len(parts) == 6 and parts[:1] == [""] and parts[1:3] == ["api", "v1"] and parts[3] in {"quotes", "history"} and parts[4]:
            allowed = "GET"
        if allowed and request.method != allowed:
            return error_response(
                "METHOD_NOT_ALLOWED", "不支援此 HTTP 方法。", 405,
                headers={"Allow": allowed},
            )
        response = self.get_response(request)
        if api_scope and response.status_code == 404:
            if not _has_json_error_envelope(response):
                return error_response("NOT_FOUND", "找不到此 API 路徑。", 404)
        if (api_scope or request.path in {"/healthz", "/readyz"}) and response.status_code >= 500 and response.status_code != 503:
            return error_response("INTERNAL_ERROR", "伺服器暫時無法處理請求。", 500)
        return response

    def _rate_limit(self, request, api_scope):
        now = monotonic()
        window = settings.API_RATE_LIMIT_WINDOW_SECONDS
        maximum = settings.API_RATE_LIMIT_COUNT
        client = request.META.get("REMOTE_ADDR", "unknown")
        with _lock:
            events = _requests[(api_scope, client)]
            while events and events[0] <= now - window:
                events.popleft()
            if len(events) >= maximum:
                retry_after = max(1, ceil(events[0] + window - now))
                return error_response(
                    "RATE_LIMITED", "請求過於頻繁，請稍後再試。", 429,
                    headers={"Retry-After": str(retry_after)},
                )
            events.append(now)
        return None

