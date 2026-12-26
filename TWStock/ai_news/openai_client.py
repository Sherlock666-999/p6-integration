from decimal import Decimal
from math import ceil
import re

from .config import MODELS

PRICES = {MODELS[0]: (2.50, 0.25, 15.00), MODELS[1]: (0.75, 0.075, 4.50)}
SEARCH_COST = 10_000  # USD microdollars per search; absent usage stays reserved.
SEARCH_CALLS = 8
SEARCH_INPUT_ESTIMATE = 24_000 * SEARCH_CALLS


class Blocked(RuntimeError):
    pass


def call(ledger, client, kind, model, prompt, instructions, cap, *, search=False, schema=None,
         search_calls=SEARCH_CALLS, search_context="high", estimated_queries=None):
    inp, cached, out = (Decimal(str(rate)) for rate in PRICES[model])
    surcharge = Decimal("1.1")
    # Reserve for hosted search content, including the long-context tier when estimated.
    payload = len((prompt + instructions + str(schema or {})).encode("utf-8"))
    estimated_input = payload + 2048 + (SEARCH_INPUT_ESTIMATE * search_calls // SEARCH_CALLS if search else 0)
    input_factor = 2 if model == MODELS[0] and estimated_input > 272_000 else 1
    output_factor = Decimal('1.5') if input_factor == 2 else 1
    query_allowance = search_calls * 2 if estimated_queries is None else estimated_queries
    reserve = ceil(surcharge * (inp * input_factor * estimated_input
                                + cap * out * output_factor + (SEARCH_COST * query_allowance if search else 0)))
    ticket, failure = ledger.reserve(kind, model, reserve)
    if failure:
        raise Blocked(failure)
    args = dict(model=model, input=prompt, instructions=instructions, store=False,
                max_output_tokens=cap, truncation="disabled", reasoning={"effort": "low"})
    if search:
        args.update(tools=[dict(type="web_search", external_web_access=True,
                                search_context_size=search_context)],
                    tool_choice="required", max_tool_calls=search_calls)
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
    actions = {}
    for entry in response.output:
        if entry.type == "web_search_call":
            action = getattr(entry, "action", None)
            action_type = getattr(action, "type", None) or "unknown"
            actions[action_type] = actions.get(action_type, 0) + 1
            if action_type == "search":
                searches += max(1, len(getattr(action, "queries", None) or []))
    charged = None
    if usage:
        total_in, total_out = usage.input_tokens, usage.output_tokens
        hits = min(total_in, getattr(usage.input_tokens_details, "cached_tokens", 0) or 0)
        long_context = model == MODELS[0] and total_in > 272_000
        token_cost = ((total_in - hits) * inp + hits * cached) * (2 if long_context else 1)
        token_cost += total_out * out * (Decimal("1.5") if long_context else 1)
        charged = ceil(surcharge * (token_cost + searches * SEARCH_COST))
    else:
        total_in = total_out = None
    complete = response.status == "completed" and bool(response.output_text)
    ledger.settle(ticket, "OK" if complete else "INCOMPLETE", charged=charged, request_id=request_id,
                  tokens_in=total_in, tokens_out=total_out, searches=searches)
    if not complete:
        raise Blocked("API_ERROR")
    return response, dict(request_id=request_id, model=response.model, input_tokens=total_in,
                          output_tokens=total_out, search_queries=searches, search_actions=actions,
                          estimated_usd=charged / 1e6 if charged is not None else None)


def safe_id(value):
    return value if isinstance(value, str) and re.fullmatch(r"req_[a-zA-Z0-9_]{1,100}", value) else None


def client_for(key, project):
    import httpx
    from openai import OpenAI

    return OpenAI(api_key=key, project=project or None, base_url="https://api.openai.com/v1",
                  timeout=95, max_retries=0, http_client=httpx.Client(trust_env=False, timeout=95))
