"""Scheduled NPA sidecar. No network calls or CORE ledger writes."""
import argparse
from datetime import datetime, time
import json
from pathlib import Path
import re
import sqlite3
import sys

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))


def main():
    parser=argparse.ArgumentParser()
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--capture-core")
    action.add_argument("--reconcile",action="store_true")
    action.add_argument("--status",action="store_true")
    args=parser.parse_args()
    import django
    django.setup()
    from django.conf import settings
    from market.services.core_research_windows import TAIPEI,trading_session
    from market.services.core_v2_npa import ledger_paths,reconcile,store_path,study_status,try_capture_forecast
    from market.services.probabilistic_registry import ForecastRegistry
    if not settings.INTRADAY_READ_ONLY_CACHE:
        raise ValueError("Read-only research settings required")
    now=datetime.now(TAIPEI)
    if args.status:
        output=study_status(store_path(WORK))
    elif args.capture_core:
        if not re.fullmatch(r"[a-f0-9]{64}",args.capture_core):
            parser.error("Invalid forecast identifier")
        registry=ForecastRegistry(ledger_paths(WORK)["core"])
        rows=registry.by_ids([args.capture_core])
        if not rows:
            output={"status":"forecast_not_found"}
        else:
            row=dict(rows[0])
            row.pop("settlements",None)
            output={"status":try_capture_forecast(WORK,"core",row)}
    elif not time(20,7)<=now.time()<time(20,10) or trading_session(
            WORK/"v3-calendar-observations.sqlite3",now)!="open":
        output={"status":"outside_npa_settlement_window"}
    else:
        from run_probabilistic_core_cycle import InstrumentConfig,ordinary_band,settle_registry
        study=ForecastRegistry(ledger_paths(WORK)["five_minute"])
        try:
            settlement=settle_registry(InstrumentConfig("2330","TWSE",price_band=ordinary_band),now,study,
                                       require_conditional_returns=True) if study.path.is_file() else {"new_settlements":0}
        except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):
            settlement={"status":"settlement_sources_unavailable"}
        output=reconcile(WORK,now=now)
        output["five_minute_settlement"]=settlement
    print(json.dumps(output,ensure_ascii=True))


if __name__=="__main__":
    main()
