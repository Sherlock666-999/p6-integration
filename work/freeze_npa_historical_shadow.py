"""Freeze previously fitted D and B0 models in the ignored local research directory."""
from argparse import ArgumentParser
from datetime import datetime,timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

WORK=Path(__file__).resolve().parent
sys.path.insert(0,str(WORK.parent))
from market.services.news_probability_adjustment import STRUCTURED_FEATURE_CONTRACT,fingerprint
from market.services.npa_historical_shadow import SCHEMA,manifest_path
from market.services.probabilistic_core import MAPPED_CALIBRATION
from market.services.probabilistic_registry import digest

ROOT=WORK/"npa-historical-bootstrap"


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def versions():
    frozen=hash_file(WORK/"probabilistic-core-v1"/"2330-empirical-v1.json")
    validation=json.loads((WORK/"probabilistic-core-v1"/"2330-validation-v1.json").read_bytes())
    if validation["model_sha256"]!=frozen:
        raise ValueError("CORE model identity changed")
    price=WORK/"core-v2"/"intraday-5m-research-model-v1.json"
    returns=WORK/"core-v2"/"intraday-5m-conditional-returns-v1.json"
    contract=json.loads(price.read_bytes())["schema"]
    return_model=json.loads(returns.read_bytes())
    price_hash=hash_file(price)
    if return_model["price_sha256"]!=price_hash:
        raise ValueError("Five-minute price/return artifacts disagree")
    return {"core":[frozen,MAPPED_CALIBRATION],"preopen":[frozen,MAPPED_CALIBRATION],
            "five_minute":[digest({"price_sha256":price_hash,"conditional_returns_sha256":hash_file(returns)}),contract]}


def freeze(kind):
    source=ROOT/("evaluation-v2.json" if kind=="D" else "information-v3.json")
    data=json.loads(source.read_bytes())
    groups={}
    training={}
    for group,item in data["groups"].items():
        final=item["blocks"][-1]
        fit=final["models"]["D"] if kind=="D" else final["models"]["B0_slope"]
        if fit.get("coefficients") is None:
            continue
        groups[group]=fit["coefficients"]
        training[group]=fit["training"]
    model=dict(schema=SCHEMA,kind=kind,serving=False,feature_contract=STRUCTURED_FEATURE_CONTRACT,
               model_holdout=data["groups"]["evening/H3"]["blocks"][-1]["period"],
               evaluation_sha256=hash_file(source),protocol_sha256=data["protocol_sha256"],
               core_sha256=data["core_sha256"],source_receipts=data.get("source_receipts",{}),
               frozen_at=datetime.now(timezone.utc).isoformat(),core_versions=versions(),groups=groups,training=training)
    with manifest_path(WORK,kind).open("x",encoding="utf-8") as handle:
        json.dump({"model":model,"sha256":fingerprint(model)},handle,indent=2,allow_nan=False)
    print(kind,len(groups),model["frozen_at"],fingerprint(model))


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("kind",choices=["D","B0"])
    freeze(cli.parse_args().kind)
