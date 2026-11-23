"""Import official daily listed and OTC company profile snapshots."""

import csv
import io
from datetime import date
from urllib.request import Request, urlopen

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from market.models import CompanyProfile, Instrument

SOURCES = {
    "TWSE": "https://mopsfin.twse.com.tw/opendata/t187ap03_L.csv",
    "TPEX": "https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv",
}
MIN_SOURCE_ROWS = {"TWSE": 500, "TPEX": 500}


def parse_rows(data):
    for encoding in ("utf-8-sig", "cp950"):
        try:
            decoded = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("unrecognized CSV encoding")
    rows = list(csv.DictReader(io.StringIO(decoded)))
    if not rows or not {"公司代號", "公司名稱", "公司簡稱", "產業別", "出表日期"}.issubset(rows[0]):
        raise ValueError("unexpected company CSV columns")
    return rows


def roc_date(value):
    value = value.strip()
    if len(value) != 7 or not value.isdecimal():
        return None
    try:
        return date(int(value[:3]) + 1911, int(value[3:5]), int(value[5:]))
    except ValueError:
        return None


class Command(BaseCommand):
    help = "更新官方上市櫃公司資料，並讓官方上櫃普通股可搜尋與接入新聞。"

    def handle(self, *args, **kwargs):
        snapshots = {}
        for exchange, url in SOURCES.items():
            try:
                with urlopen(Request(url, headers={"User-Agent": "TaiwanStockObserver/1.1"}), timeout=25) as response:
                    data = response.read(4_000_001)
                    if len(data) > 4_000_000:
                        raise ValueError("CSV too large")
                    rows = parse_rows(data)
                    if len(rows) < MIN_SOURCE_ROWS[exchange]:
                        raise ValueError("company source appears incomplete")
                    snapshots[exchange] = rows
            except Exception as exc:
                raise CommandError(f"{exchange} company source unavailable: {type(exc).__name__}") from exc
        with transaction.atomic():
            for exchange, rows in snapshots.items():
                valid = 0
                supported = 0
                active_symbols = set()
                for row in rows:
                    symbol = row["公司代號"].strip()
                    if not symbol or len(symbol) > 12:
                        continue
                    active_symbols.add(symbol)
                    full_name = row["公司名稱"].strip()[:200]
                    short_name = row["公司簡稱"].strip()[:100]
                    CompanyProfile.objects.update_or_create(
                        exchange=exchange, symbol=symbol,
                        defaults={"full_name": full_name,
                                  "short_name": short_name,
                                  "english_alias": row.get("英文簡稱", "").strip()[:200],
                                  "industry_code": row["產業別"].strip()[:16],
                                  "data_date": roc_date(row["出表日期"])},
                    )
                    if exchange == "TPEX":
                        Instrument.objects.update_or_create(
                            exchange=exchange,
                            symbol=symbol,
                            defaults={
                                "name": short_name or full_name,
                                "asset_type": Instrument.AssetType.ORDINARY_STOCK,
                                "active": True,
                            },
                        )
                        supported += 1
                    valid += 1
                if exchange == "TPEX":
                    Instrument.objects.filter(
                        exchange=exchange,
                        active=True,
                        asset_type=Instrument.AssetType.ORDINARY_STOCK,
                    ).exclude(symbol__in=active_symbols).update(active=False)
                active = Instrument.objects.filter(exchange=exchange, active=True, asset_type="ordinary_stock")
                matched = active.filter(symbol__in=CompanyProfile.objects.filter(exchange=exchange).values("symbol")).count()
                self.stdout.write(f"{exchange}: official_rows={len(rows)} imported={valid} activated_from_profiles={supported} active_instruments={active.count()} matched={matched}")
