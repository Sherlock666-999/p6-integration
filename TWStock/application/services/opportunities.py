"""Read-only, separate research decisions from immutable production forecasts."""
import json
from functools import lru_cache
import numpy as np
from pathlib import Path
from engine import Panel, digest
from sources import STOCKS, DATA, now
from opportunity import evaluate, reasons
from ..db import query
from shadow_ledger import contains as shadow_recorded


@lru_cache(maxsize=16)
def snapshot(symbol, day, stage, fingerprint):
    p = Panel(symbol, preopen=stage == "preopen")
    if p.dates[-1] != day or digest([symbol, day, p.x[p.n], p.band]) != fingerprint:
        raise ValueError("snapshot mismatch")
    _, estimates = next(evaluate(p,p.n,p.n+1,p.band))
    relative = np.prod((p.close[-20:]+p.div[-20:])/p.close[-21:-1])-p.mkt[day]/p.mkt[p.dates[-21]]
    return p.target,float(relative),estimates


def decide(q,expired,approved=False,recorded=False):
    if expired:
        failed=reasons(q) if q and all(q.get(k) is not None for k in ("price","ev","penetration")) else []
        return dict(q or {},action="NO_TRADE",status="HISTORICAL",
                    reasons=["已過開盤時點，保留為歷史紀錄",*failed])
    if not q or any(q.get(k) is None for k in ("price","ev","penetration")):
        return dict(q,action="NO_TRADE",status="INSUFFICIENT_DATA",
                    reasons=["候選資料不完整"])
    failed=reasons(q)
    if approved and not failed:
        return dict(q,action="QUALIFIED",status="QUALIFIED",
                    paper_recorded=recorded,
                    reasons=["歷史及前瞻資格已通過。系統不送出券商委託"])
    if not failed and recorded:
        return dict(q,action="PAPER_TRADE",status="PAPER_TRADE",
                    paper_recorded=True,
                    reasons=["已寫入本機前瞻影子帳本；不送出券商委託"])
    if not failed:
        return dict(q,action="NO_TRADE",status="WATCH",paper_recorded=False,
                    reasons=["符合研究候選條件，但本預測沒有前瞻帳本紀錄；不回填歷史"])
    status="RISK_BLOCKED" if q.get("ev",0)<=0 else "WATCH"
    return dict(q,action="NO_TRADE",status=status,paper_recorded=recorded,reasons=failed)


def release_passes(r, symbol, stage, h, policy):
    """Fail closed when any prospective or seven-gate evidence is absent."""
    try:
        return (
            r["strategy"] == "limit-ev-v1"
            and r["stock"] == symbol
            and r["stage"] == stage
            and str(r["hold"]) == str(h)
            and r["approved"] is True
            and r["track"] == "prospective"
            and r["non_overlapping"] is True
            and r["prospective_days"] >= policy["prospective_days"]
            and r["mature_fills"] >= policy["min_mature_fills"]
            and r["win"] > policy["min_win_probability"]
            and r["lower95_20d"] > policy["min_block_bootstrap_lower95"]
            and r["risk_passed"] is True
            and r["penetration_passed"] is True
            and all(r[k] >= policy[k] for k in ("sharpe", "sortino", "calmar"))
            and r["pf"] >= policy["profit_factor"]
            and 0 <= r["mdd"] <= policy["max_drawdown"]
            and (not policy["require_positive_alpha"] or r["alpha"] > 0)
            and (not policy["require_positive_ev"] or r["ev"] > 0)
        )
    except (KeyError, TypeError, ValueError):
        return False


def qualified(symbol, stage, h):
    # Require explicit strategy-specific release plus non-overlapping forward evidence.
    try:
        path = DATA / "releases" / (symbol + "-" + stage + "-" + h + ".json")
        r = json.loads(path.read_bytes())
        policy = json.loads(
            (Path(__file__).resolve().parents[2] / "decision-policy.json").read_bytes()
        )["formal_release"]
        return release_passes(r, symbol, stage, h, policy)
    except (OSError, KeyError, ValueError, TypeError):
        return False


def review(symbol,opening):
    f=opening["forecast"]
    day=f["feature_day"]
    stage=f["stage"]
    target=str(opening["target_session"])
    expired=now().strftime("%Y-%m-%d %H:%M")>=target+" 09:00"
    peers=query("""SELECT stock_id,payload FROM predictions
        WHERE session_type='overnight' AND target_date=%s
        AND JSON_UNQUOTE(JSON_EXTRACT(payload,'$.stage'))=%s""",(target,stage))
    group={}
    for row in peers:
        s=row["stock_id"]
        if s not in STOCKS:
            continue
        try:
            evidence=json.loads(row["payload"])
            if evidence["feature_day"]!=day or (s==symbol and evidence["input_hash"]!=f["input_hash"]):
                continue
            session,strength,qs=snapshot(s,day,stage,evidence["input_hash"])
            if session==target:
                group[s]=(strength,qs)
        except (ValueError,TypeError,KeyError,ArithmeticError,IndexError,OSError,StopIteration,np.linalg.LinAlgError):
            continue
    if symbol not in group:
        return {}
    result={}
    for h,q in group[symbol][1].items():
        d=decide(q,expired,qualified(symbol,stage,h),
                 shadow_recorded(symbol,f.get("forecast_hash"),int(h)))
        strength_rank=sorted(group,key=lambda s:(-group[s][0],s))
        expected_rank=sorted(group,key=lambda s:(-group[s][1][h]["ev"],s))
        d["peers"]=[dict(symbol=s,strength=group[s][0],rank=expected_rank.index(s)+1,
                         relative_strength_rank=strength_rank.index(s)+1,
                         ev=group[s][1][h]["ev"],price=group[s][1][h]["price"])
                    for s in expected_rank]
        key="preopen" if stage=="preopen" else "evening"
        try:
            d["audit"]=json.loads((DATA/"opportunity"/(symbol+"-"+key+".json")).read_bytes())[h]
        except (OSError,ValueError,KeyError):
            pass
        result[h]=d
    return result
