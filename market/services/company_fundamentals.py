"""Batch-refresh free official fundamentals once per exchange, not per page view."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.db import transaction
from django.utils import timezone

from market.models import CompanyFundamentalSnapshot, Instrument, MarketFundamentalSyncState


REFRESH_INTERVAL = timedelta(hours=12)
RETRY_INTERVAL = timedelta(minutes=30)
TIMEOUT_SECONDS = 8
TWSE_BASE = "https://openapi.twse.com.tw/v1"
TPEX_BASE = "https://www.tpex.org.tw/openapi/v1"
INCOME_TYPES = ("ci", "basi", "fh", "ins", "bd", "mim")


def _urls(exchange):
    if exchange == Instrument.Exchange.TWSE:
        return {
            "monthly_revenue": f"{TWSE_BASE}/opendata/t187ap05_L",
            "valuation": f"{TWSE_BASE}/exchangeReport/BWIBBU_ALL",
            "dividend": f"{TWSE_BASE}/opendata/t187ap45_L",
            "income": {kind: f"{TWSE_BASE}/opendata/t187ap06_L_{kind}" for kind in INCOME_TYPES},
        }
    return {
        "monthly_revenue": f"{TPEX_BASE}/mopsfin_t187ap05_O",
        "valuation": f"{TPEX_BASE}/tpex_mainboard_peratio_analysis",
        "dividend": None,
        "income": {kind: f"{TPEX_BASE}/mopsfin_t187ap06_O_{kind}" for kind in INCOME_TYPES},
    }


def _fetch_json(url):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "StockObservatory/1.1"})
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            if response.status < 200 or response.status >= 300:
                raise ValueError("UPSTREAM_HTTP_ERROR")
            raw = response.read(20_000_001)
    except HTTPError as exc:
        raise ValueError("UPSTREAM_HTTP_ERROR") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ValueError("UPSTREAM_CONNECTION_FAILED") from exc
    if len(raw) > 20_000_000:
        raise ValueError("UPSTREAM_RESPONSE_TOO_LARGE")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = raw.decode("cp950")
        except UnicodeDecodeError as exc:
            raise ValueError("UPSTREAM_ENCODING_CHANGED") from exc
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError("UPSTREAM_FORMAT_CHANGED") from exc
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError("UPSTREAM_FORMAT_CHANGED")
    return value


def _field(row, *names):
    for name in names:
        value = row.get(name)
        if value not in (None, "", "-"):
            return str(value).strip()
    return ""


def _number(value):
    raw = str(value or "").strip().replace(",", "")
    if not raw or raw in {"-", "--", "N/A", "nan"}:
        return None
    try:
        result = Decimal(raw)
    except InvalidOperation:
        return None
    if not result.is_finite():
        return None
    return format(result, "f")


def _rounded_number(value, places=2):
    number = _number(value)
    if number is None:
        return None
    rounded = Decimal(number).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return format(rounded, f".{places}f")


def _roc_date(value):
    raw = re.sub(r"\D", "", str(value or ""))
    if len(raw) == 7:
        try:
            return date(int(raw[:3]) + 1911, int(raw[3:5]), int(raw[5:7])).isoformat()
        except ValueError:
            return None
    if len(raw) == 8:
        try:
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:8])).isoformat()
        except ValueError:
            return None
    return None


def _symbol(row):
    return _field(row, "公司代號", "證券代號", "SecuritiesCompanyCode", "Code", "股票代號")


def _month_sort(row):
    raw = _field(row, "資料年月", "年月", "Date", "出表日期")
    digits = re.sub(r"\D", "", raw)
    return int(digits or 0)


def _quarter_sort(row):
    year = _field(row, "年度", "Year")
    season = _field(row, "季別", "Season")
    try:
        return int(year or 0) * 10 + int(season or 0)
    except ValueError:
        return _month_sort(row)


def _by_symbol(rows, chooser):
    selected = {}
    for row in rows:
        code = _symbol(row)
        if not code:
            continue
        key = chooser(row)
        if code not in selected or key >= selected[code][0]:
            selected[code] = (key, row)
    return {code: row for code, (_key, row) in selected.items()}


def _metric_rows(exchange, url_map):
    fetched = {}
    errors = {}
    for key, url in ((k, v) for k, v in url_map.items() if k != "income" and v):
        try:
            fetched[key] = _fetch_json(url)
        except ValueError as exc:
            errors[key] = str(exc)
    income_rows = {}
    for kind, url in url_map["income"].items():
        try:
            income_rows[kind] = _fetch_json(url)
        except ValueError as exc:
            errors[f"income_{kind}"] = str(exc)
    return fetched, income_rows, errors


def _monthly_metric(row):
    return {
        "period": _field(row, "資料年月", "年月"),
        "revenue_thousand_twd": _number(_field(row, "營業收入-當月營收", "當月營收")),
        "year_over_year_pct": _number(_field(row, "營業收入-去年同月增減(%)", "去年同月增減(%)")),
        "month_over_month_pct": _number(_field(row, "營業收入-上月比較增減(%)", "上月比較增減(%)")),
        "source_date": _roc_date(_field(row, "出表日期", "Date")),
    }


def _profit_metric(kind, rows):
    if not rows:
        return {}
    # Keep four latest reported periods so a display can compare periods without
    # reconstructing or fabricating an earnings trend.
    ordered = sorted(rows, key=_quarter_sort, reverse=True)[:4]
    periods = []
    for row in ordered:
        periods.append({
            "period": f"{_field(row, '年度', 'Year') or '—'}Q{_field(row, '季別', 'Season') or '—'}",
            # Exchange income-statement values are cumulative from the start of
            # the fiscal year through the reported quarter, not a standalone
            # three-month result. Keep that basis explicit in API/UI output.
            "period_basis": "year_to_date",
            "revenue_thousand_twd": _number(_field(row, "營業收入", "營業收入總額")),
            "net_income_thousand_twd": _number(_field(
                row, "本期淨利（淨損）", "本期淨利(淨損)", "繼續營業單位本期稅後淨利（淨損）",
                "繼續營業單位本期淨利（淨損）", "本期稅後淨利（淨損）", "本期淨利",
            )),
            "eps_twd": _number(_field(row, "基本每股盈餘（元）", "基本每股盈餘(元)", "基本每股盈餘")),
            "source_date": _roc_date(_field(row, "出表日期", "Date")),
        })
    return {"accounting_type": kind, "period_basis": "year_to_date", "periods": periods}


def _dividend_metric(row):
    cash_keys = (
        "股東配發-盈餘分配之現金股利(元/股)",
        "股東配發-法定盈餘公積發放之現金(元/股)",
        "股東配發-資本公積發放之現金(元/股)",
    )
    cash = sum((Decimal(value) for value in (_number(_field(row, key)) for key in cash_keys) if value is not None), Decimal(0))
    cash = cash.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {
        "fiscal_year_roc": _field(row, "股利年度"),
        "cash_dividend_twd_per_share": format(cash, "f"),
        "proposal_status": _field(row, "決議（擬議）進度"),
        "source_date": _roc_date(_field(row, "出表日期")),
    }


def _valuation_metric(row, exchange):
    return {
        "date": _roc_date(_field(row, "Date", "日期")),
        "pe": _rounded_number(_field(row, "PEratio", "PriceEarningRatio", "本益比")),
        "pb": _rounded_number(_field(row, "PBratio", "PriceBookRatio", "股價淨值比")),
        "dividend_yield_pct": _rounded_number(_field(row, "DividendYield", "YieldRatio", "殖利率")),
        "dividend_per_share_twd": _rounded_number(_field(row, "DividendPerShare")),
        "source": "TWSE OpenAPI" if exchange == Instrument.Exchange.TWSE else "TPEx OpenAPI",
    }


def _build_company_metrics(exchange, sources, incomes, failed):
    metrics = {}
    source_urls = {}
    source_dates = {}
    monthly = _by_symbol(sources.get("monthly_revenue", []), _month_sort)
    for symbol, row in monthly.items():
        metrics.setdefault(symbol, {})["monthly_revenue"] = _monthly_metric(row)
        source_urls.setdefault(symbol, {})["monthly_revenue"] = _urls(exchange)["monthly_revenue"]
        source_dates.setdefault(symbol, {})["monthly_revenue"] = _monthly_metric(row)["source_date"]

    candidates = {}
    for kind, rows in incomes.items():
        for symbol, row in _by_symbol(rows, _quarter_sort).items():
            candidates.setdefault(symbol, []).append((kind, row))
    for symbol, versions in candidates.items():
        kind, row = max(versions, key=lambda item: _quarter_sort(item[1]))
        metrics.setdefault(symbol, {})["profit"] = _profit_metric(kind, [item[1] for item in versions])
        source_urls.setdefault(symbol, {})["profit"] = _urls(exchange)["income"][kind]
        source_dates.setdefault(symbol, {})["profit"] = _roc_date(_field(row, "出表日期", "Date"))

    valuations = _by_symbol(sources.get("valuation", []), _month_sort)
    for symbol, row in valuations.items():
        metric = _valuation_metric(row, exchange)
        metrics.setdefault(symbol, {})["valuation"] = metric
        source_urls.setdefault(symbol, {})["valuation"] = _urls(exchange)["valuation"]
        source_dates.setdefault(symbol, {})["valuation"] = metric["date"]
        if metric["dividend_per_share_twd"] is not None:
            metrics.setdefault(symbol, {})["dividend"] = {
                "cash_dividend_twd_per_share": metric["dividend_per_share_twd"],
                "fiscal_year_roc": None,
                "source_date": metric["date"],
            }
            source_urls.setdefault(symbol, {})["dividend"] = _urls(exchange)["valuation"]
            source_dates.setdefault(symbol, {})["dividend"] = metric["date"]

    dividends = _by_symbol(sources.get("dividend", []), lambda row: int(_field(row, "股利年度") or 0))
    for symbol, row in dividends.items():
        metrics.setdefault(symbol, {})["dividend"] = _dividend_metric(row)
        source_urls.setdefault(symbol, {})["dividend"] = _urls(exchange)["dividend"]
        source_dates.setdefault(symbol, {})["dividend"] = _dividend_metric(row)["source_date"]
    return metrics, source_urls, source_dates


def _rows_by_key(rows, exchange):
    return {symbol: instrument_id for instrument_id, symbol in rows}


def sync_fundamentals(*, exchange=None, force=False, now=None):
    """Refresh exchange-wide public datasets and persist only the latest per-stock view."""
    current = now or timezone.now()
    exchanges = [exchange] if exchange else [Instrument.Exchange.TWSE, Instrument.Exchange.TPEX]
    output = []
    for market in exchanges:
        state, _ = MarketFundamentalSyncState.objects.get_or_create(exchange=market)
        with transaction.atomic():
            state = MarketFundamentalSyncState.objects.select_for_update().get(pk=state.pk)
            if not force and state.next_attempt_at and state.next_attempt_at > current:
                output.append(_state_payload(state, updated=False))
                continue
            state.last_attempt_at = current
            # Short lease prevents the web worker and a manual command from
            # downloading the same full-market datasets at the same time.
            state.next_attempt_at = current + timedelta(minutes=10)
            state.save(update_fields=["last_attempt_at", "next_attempt_at"])
        urls = _urls(market)
        fetched, incomes, errors = _metric_rows(market, urls)
        if not fetched and not incomes:
            state.status = "partial" if state.updated_instruments else "failed"
            state.last_error_code = "ALL_SOURCES_FAILED"
            state.source_status = errors
            state.next_attempt_at = current + RETRY_INTERVAL
            state.save()
            output.append(_state_payload(state, updated=False))
            continue

        merged, source_urls, source_dates = _build_company_metrics(market, fetched, incomes, errors)
        instruments = list(Instrument.objects.filter(
            exchange=market, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        ).values_list("id", "symbol"))
        by_symbol = _rows_by_key(instruments, market)
        updated = 0
        for symbol, instrument_id in by_symbol.items():
            incoming = merged.get(symbol, {})
            existing = CompanyFundamentalSnapshot.objects.filter(instrument_id=instrument_id).first()
            previous_metrics = existing.metrics if existing else {}
            previous_urls = existing.source_urls if existing else {}
            previous_dates = existing.source_dates if existing else {}
            # A failed feed preserves its last good values. A successful empty row
            # means the market has not published that metric for this instrument.
            merged_metrics = dict(previous_metrics)
            merged_urls = dict(previous_urls)
            merged_dates = dict(previous_dates)
            for key, value in incoming.items():
                merged_metrics[key] = value
            for key, value in source_urls.get(symbol, {}).items():
                merged_urls[key] = value
            for key, value in source_dates.get(symbol, {}).items():
                merged_dates[key] = value
            verified = bool(merged_metrics)
            snapshot, _ = CompanyFundamentalSnapshot.objects.update_or_create(
                instrument_id=instrument_id,
                defaults={
                    "metrics": merged_metrics,
                    "source_urls": merged_urls,
                    "source_dates": merged_dates,
                    "fetched_at": current,
                    "status": "partial" if errors else "ready" if verified else "unavailable",
                },
            )
            updated += bool(incoming)

        state.status = "partial" if errors else "ok"
        state.last_success_at = current
        state.next_attempt_at = current + (RETRY_INTERVAL if errors else REFRESH_INTERVAL)
        state.last_error_code = "SOURCE_PARTIAL" if errors else ""
        state.source_status = {"ok": sorted(set(fetched) | {f"income_{k}" for k in incomes}), "errors": errors}
        state.fetched_rows = sum(len(rows) for rows in fetched.values()) + sum(len(rows) for rows in incomes.values())
        state.updated_instruments = updated
        state.save()
        output.append(_state_payload(state, updated=True))
    return output


def _state_payload(state, *, updated):
    return {
        "exchange": state.exchange, "status": state.status, "updated": updated,
        "last_success_at": state.last_success_at.isoformat() if state.last_success_at else None,
        "next_attempt_at": state.next_attempt_at.isoformat() if state.next_attempt_at else None,
        "fetched_rows": state.fetched_rows, "updated_instruments": state.updated_instruments,
        "error_code": state.last_error_code or None, "source_status": state.source_status,
    }


def fundamentals_coverage():
    """Return DB-only coverage counts without calling upstream sources."""
    rows = []
    for exchange in (Instrument.Exchange.TWSE, Instrument.Exchange.TPEX):
        instruments = Instrument.objects.filter(
            exchange=exchange, active=True, asset_type=Instrument.AssetType.ORDINARY_STOCK,
        )
        snapshots = CompanyFundamentalSnapshot.objects.filter(instrument__in=instruments)
        rows.append({
            "exchange": exchange,
            "active_instruments": instruments.count(),
            "snapshots": snapshots.count(),
            "with_revenue": snapshots.exclude(metrics__monthly_revenue__isnull=True).count(),
            "with_profit": snapshots.exclude(metrics__profit__isnull=True).count(),
            "with_valuation": snapshots.exclude(metrics__valuation__isnull=True).count(),
            "with_dividend": snapshots.exclude(metrics__dividend__isnull=True).count(),
        })
    return rows
