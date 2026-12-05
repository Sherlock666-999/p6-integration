"""Compact real historical chart points from already-trained empirical scenarios."""
import json
import sys
from decimal import Decimal
from pathlib import Path

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.services.probabilistic_core import opening_forecast
from market.services.probabilistic_registry import digest


def main():
    folder=WORK/"probabilistic-core-v1"
    model=json.loads((folder/"2330-empirical-v1.json").read_text(encoding="utf-8"))
    validation=json.loads((folder/"2330-validation-v1.json").read_text(encoding="utf-8"))
    previous=json.loads((WORK/"predictability-audit-v1-7cd1f4678c02"/"result.json").read_text(encoding="utf-8"))
    rows=model["opening"]; records=[]
    for block in previous["blocks"]:
        cutoff=next(d["pos"] for d in rows if d["date"]>=block["start"])
        train=[r for r in rows if r["pos"]<cutoff-10]
        for row in rows:
            if not block["start"]<=row["date"]<=block["end"]:
                continue
            reference=Decimal(row["reference"])
            forecast=opening_forecast(reference,train)
            records.append(dict(target_session=row["date"],reference=float(reference),
                predicted=forecast["predicted_open"],actual=float(reference)*(1+row["gap"]),
                interval=forecast["opening_price_quantiles"]))
    assert len(records)==sum(f["validation_dates"] for f in validation["folds"] if f["task"]=="opening")
    doc=dict(symbol=model["symbol"],market=model["market"],track=model["track"],
             model_sha256=validation["model_sha256"],opening_points=records[-30:])
    with (folder/"2330-quality-v1.json").open("x",encoding="utf-8") as f:
        json.dump(dict(**doc,document_sha256=digest(doc)),f,indent=2,allow_nan=False)


if __name__=="__main__":
    main()
