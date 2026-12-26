from decimal import Decimal
from math import ceil
import re

from .config import MODELS
from .news_sources import DOMAINS

PRICES = {MODELS[0]: (2.50, 0.25, 15.00), MODELS[1]: (0.75, 0.075, 4.50)}
SEARCH_COST = 10_000  # USD microdollars per search; absent usage stays reserved.
SEARCH_CALLS = 4


class Blocked(RuntimeError):
    pass


def call(ledger, client, kind, model, prompt, instructions, cap, *, search=False, schema=None):
    inp, cached, out = (Decimal(str(rate)) for rate in PRICES[model])
    surcharge = Decimal("1.1")
    # Search content is added server side. Reserve the full mini context window.
    payload = len((prompt + instructions + str(schema or {})).encode("utf-8"))
    reserve = ceil(surcharge * (inp * (400_000 if search else payload + 2048)
                          + cap * out + (SEARCH_COST * SEARCH_CALLS if search else 0)))
    ticket, failure = ledger.reserve(kind, model, reserve)
    if failure:
        raise Blocked(failure)
    args = dict(model=model, input=prompt, instructions=instructions, store=False,
                max_output_tokens=cap, truncation="disabled", reasoning={"effort": "low"})
    if search:
        args.update(tools=[dict(type="web_search", filters={"allowed_domains": list(DOMAINS)},
                                search_context_size="low")],
                    tool_choice="required", max_tool_calls=SEARCH_CALLS)
    if schema:
        args["text"] = {"format": dict(type="json_schema", name="twstock_intelligence",
                                       schema=schema, strict=True)}
    try:
        response = client.responses.create(**args)
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        code = getattr(exc, "code", None)
        reason = ("MODEL_UNAVAILABLE" if code in {"model_not_found", "model_not_available"} else
                  "BUDGET_EXHAUSTED" if code == "insufficient_quota" else
                  "RATE_LIMITED" if status == 429 else "API_ERROR")
        request_id = safe_id(getattr(exc, "request_id", None))
        ledger.settle(ticket, reason, request_id=request_id)
        raise Blocked(reason) from None
    usage = response.usage
    request_id = safe_id(getattr(response, "_request_id", None))
    searches = 0
    for entry in response.output:
        if entry.type == "web_search_call":
            action = getattr(entry, "action", None)
            if getattr(action, "type", "") == "search":
                searches += max(1, len(getattr(action, "queries", None) or []))
    charged = None
    if usage:
        total_in, total_out = usage.input_tokens, usage.output_tokens
        hits = min(total_in, getattr(usage.input_tokens_details, "cached_tokens", 0) or 0)
        charged = ceil(surcharge * ((total_in - hits) * inp + hits * cached + total_out * out
                              + searches * SEARCH_COST))
    else:
        total_in = total_out = None
    complete = response.status == "completed" and bool(response.output_text)
    ledger.settle(ticket, "OK" if complete else "INCOMPLETE", charged=charged, request_id=request_id,
                  tokens_in=total_in, tokens_out=total_out, searches=searches)
    if not complete:
        raise Blocked("API_ERROR")
    return response, dict(request_id=request_id, model=response.model, input_tokens=total_in,
                          output_tokens=total_out, search_queries=searches,
                          estimated_usd=charged / 1e6 if charged is not None else None)


def safe_id(value):
    return value if isinstance(value, str) and re.fullmatch(r"req_[a-zA-Z0-9_]{1,100}", value) else None


def client_for(key, project):
    import httpx
    from openai import OpenAI

    return OpenAI(api_key=key, project=project or None, base_url="https://api.openai.com/v1",
                  timeout=55, max_retries=0, http_client=httpx.Client(trust_env=False, timeout=55))
