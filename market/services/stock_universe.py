"""Selection scope only. A listed stock is not a licensed or trained stock."""
import re

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


DEFAULT_STOCK = ("2330", "TWSE", "台積電")
# Product order. Do not infer capture, research or forecast permissions here.
FOCUS_STOCKS = (
    DEFAULT_STOCK,
    ("2303", "TWSE", "聯電"),
    ("6770", "TWSE", "力積電"),
    ("2454", "TWSE", "聯發科"),
    ("3711", "TWSE", "日月光投控"),
)


def stock_choices():
    """No database or network I/O when rendering the shell."""
    configured = getattr(settings, "P6_STOCK_UNIVERSE", (DEFAULT_STOCK,))
    if not isinstance(configured, (tuple, list)) or not 1 <= len(configured) <= 5:
        raise ImproperlyConfigured("P6_STOCK_UNIVERSE requires one to five stocks")
    choices = []
    seen = set()
    for row in configured:
        if (not isinstance(row, (tuple, list)) or len(row) != 3
                or not all(isinstance(part, str) for part in row)):
            raise ImproperlyConfigured("Expected (symbol, market, name) stock tuples")
        symbol, market, name = row
        # Existing quote adapters use a symbol key. Reject ambiguous codes even
        # if the duplicates would have distinct exchange-qualified identities.
        if (not re.fullmatch(r"[0-9]{4}", symbol) or symbol in seen
                or market not in {"TWSE", "TPEX"} or not name.strip()
                or (not choices and tuple(row) != DEFAULT_STOCK)):
            raise ImproperlyConfigured("Invalid, ambiguous, or non-default first stock")
        seen.add(symbol)
        choices.append({"symbol": symbol, "market": market, "name": name})
    return choices


def selected_stock(params, choices):
    """Infer a missing exchange, never reinterpret a mismatched exchange."""
    if any(len(params.getlist(key)) > 1 for key in ("symbol", "market")):
        return None
    symbol = params.get("symbol", DEFAULT_STOCK[0]).strip().upper()
    return next((row for row in choices if row["symbol"] == symbol
                 and params.get("market", row["market"]).strip().upper() == row["market"]), None)
