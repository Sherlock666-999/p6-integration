from urllib.parse import urlencode, urlsplit

from django.conf import settings

from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from market.services.ci_status import snapshot
from market.services.local_ci_evidence import read_records
from market.services.stock_universe import selected_stock, stock_choices


def _is_local(request):
    if request.META.get("REMOTE_ADDR") not in {"127.0.0.1", "::1"}:
        return False
    if any(key in request.META for key in ("HTTP_FORWARDED", "HTTP_X_FORWARDED_FOR", "HTTP_X_FORWARDED_HOST", "HTTP_X_FORWARDED_PROTO", "HTTP_VIA")):
        return False
    try:
        return urlsplit(f"//{request.get_host()}").hostname in {"localhost", "127.0.0.1", "::1"}
    except ValueError:
        return False


@require_GET
def ci_status(request):
    if not _is_local(request):
        raise Http404
    token = settings.LOCAL_CI_STATUS_TOKEN
    if settings.LOCAL_CI_STATUS_ENABLED and token:
        result = snapshot.get(token)
    else:
        state = "not_configured" if settings.LOCAL_CI_STATUS_ENABLED else "disabled"
        result = {"state": state, "runs": [], "checked_at": None}
    response = JsonResponse({**result, "local_results": read_records(settings.BASE_DIR)})
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def home(request):
    choices = stock_choices()
    selected = selected_stock(request.GET, choices) or choices[0]
    return render(request, "market/home.html", {
        "ci_status_local": _is_local(request),
        "intraday_quote_mode": settings.INTRADAY_QUOTE_MODE,
        "readonly_acceptance": getattr(settings, "INTRADAY_READ_ONLY_CACHE", False),
        "stock_choices": choices,
        "selected_symbol": selected["symbol"],
        "selected_market": selected["market"],
    })


@require_GET
def research(request):
    choices = stock_choices()
    selected = selected_stock(request.GET, choices)
    valid = selected is not None
    symbol = selected["symbol"] if valid else ""
    market = selected["market"] if valid else ""
    query = urlencode({"symbol": symbol, "market": market}) if valid else ""
    return render(request, "market/research.html", {
        "stock_choices": choices,
        "research_symbol": symbol,
        "research_market": market,
        "research_selection_valid": valid,
        "market_url": reverse("home") + ("?" + query if query else ""),
    }, status=200 if valid else 400)
