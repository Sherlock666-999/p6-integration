"""Read-only, separate research decisions from immutable production forecasts."""
import json
from functools import lru_cache
import numpy as np
from engine import Panel, digest
from sources import STOCKS, DATA, now
from opportunity import evaluate, reasons
from ..db import query


@lru_cache(maxsize=16)
def snapshot(symbol, day, stage, fingerprint):
    p = Panel(symbol, preopen=stage == "preopen")
    if p.dates[-1] != day or digest([symbol, day, p.x[p.n], p.band]) != fingerprint:
        raise ValueError("snapshot mismatch")
    _, estimates = next(evaluate(p,p.n,p.n+1,p.band))
    relative = np.prod((p.close[-20:]+p.div[-20:])/p.close[-21:-1])-p.mkt[day]/p.mkt[p.dates[-21]]
    return p.target,float(relative),estimates


def decide(q,expired,approved=False):
    failed=reasons(q)
    ready=not failed and not expired
    if expired:
        failed.insert(0,"已過開盤時點，等待新預測")
    if not approved:
        failed.append("策略尚未通過七項及前瞻驗收")
    return dict(q,action="TRADE" if ready and approved else "NO_TRADE",
                status="歷史紀錄" if expired else "條件未齊" if not ready else
                "符合進場" if approved else "僅研究條件成立",reasons=failed)


def qualified(symbol,stage,h):
    # Require explicit strategy-specific release plus non-overlapping forward evidence.
    try:
        path=DATA/"releases"/(symbol+"-"+stage+"-"+h+".json")
        r=json.loads(path.read_bytes())
        gates={"sharpe":1,"sortino":1.5,"calmar":1,"pf":1.3}
        return (r["strategy"]=="limit-ev-v1" and r["stock"]==symbol
                and r["stage"]==stage and str(r["hold"])==h and r["approved"] is True
                and r["track"]=="prospective" and r["non_overlapping"] is True
                and r["mature_fills"]>=50 and r["win"]>.5 and r["lower95_20d"]>.5
                and r["risk_passed"] is True and r["penetration_passed"] is True
                and all(r[k]>=v for k,v in gates.items()) and 0<=r["mdd"]<=.2
                and r["alpha"]>0 and r["ev"]>0)
    except (OSError,KeyError,ValueError,TypeError):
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
        d=decide(q,expired,qualified(symbol,stage,h))
        ranks=sorted(group,key=lambda s:(-group[s][0],s))
        d["peers"]=[dict(symbol=s,strength=group[s][0],rank=ranks.index(s)+1,
                         ev=group[s][1][h]["ev"],price=group[s][1][h]["price"])
                    for s in sorted(group,key=lambda s:(-group[s][1][h]["ev"],s))]
        key="preopen" if stage=="preopen" else "evening"
        try:
            d["audit"]=json.loads((DATA/"opportunity"/(symbol+"-"+key+".json")).read_bytes())[h]
        except (OSError,ValueError,KeyError):
            pass
        result[h]=d
    return result
