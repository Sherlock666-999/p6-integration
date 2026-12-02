import re
from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET


def _selected_stock(request):
    symbol = request.GET.get("symbol", "2330").strip().upper()
    market = request.GET.get("market", "TWSE").strip().upper()
    valid = bool(re.fullmatch(r"[A-Z0-9._-]{1,12}", symbol)) and market in {"TWSE", "TPEX"}
    return symbol, market, valid


@require_GET
def home(request):
    symbol, market, valid = _selected_stock(request)
    return render(request, "market/home.html", {
        "intraday_quote_mode": settings.INTRADAY_QUOTE_MODE,
        "readonly_acceptance": getattr(settings, "INTRADAY_READ_ONLY_CACHE", False),
        "selected_symbol": symbol if valid else "2330",
        "selected_market": market if valid else "TWSE",
    })


@require_GET
def research(request):
    symbol, market, valid = _selected_stock(request)
    query = urlencode({"symbol": symbol, "market": market}) if valid else ""
    return render(request, "market/research.html", {
        "research_symbol": symbol[:12],
        "research_market": market,
        "research_selection_valid": valid,
        "market_url": reverse("home") + ("?" + query if query else ""),
    }, status=200 if valid else 400)
