"""One prospectively frozen NPA fit, followed by validation of captured forecasts."""
from datetime import date

from market.services.core_research_windows import TAIPEI
from market.services import news_probability_adjustment as npa

VERSION="npa-prospective-freeze-v1"
TRAIN_DAYS,TRAIN_NEWS_DAYS=60,20
VALID_DAYS,VALID_NEWS_DAYS=30,10


def sample_counts(pairs):
    active=[row for row in pairs if row.signal.active]
    return {"days":len({row.session for row in pairs}),
            "news_days":len({row.session for row in active}),
            "both_outcomes":{row.outcome for row in active}=={0,1}}


def fit_once(pairs, *, as_of, fitted_clock, calendar_proof):
    rows=sorted((row for row in pairs if row.settled_at<=as_of),key=lambda row:(row.session,row.cutoff,row.forecast_id))
    counts=sample_counts(rows)
    if (counts["days"]<TRAIN_DAYS or counts["news_days"]<TRAIN_NEWS_DAYS or not counts["both_outcomes"]):
        return None
    scope=rows[0].scope
    if any(row.scope!=scope for row in rows):
        raise ValueError("Mixed prospective training scope")
    scales=npa.STRUCTURED_RELEASE_SCALES if scope[-1]==npa.STRUCTURED_FEATURE_CONTRACT else npa.MACRO_SCALE
    active=[row for row in rows if row.signal.active]
    candidate=npa.estimate(active,news=True,include_macro=True)
    calibration=npa.estimate(active,news=False)
    fitted=fitted_clock()
    if fitted<as_of:
        raise ValueError("Fit clock reversed")
    return dict(version=npa.VERSION,status="research_only",protocol=VERSION,scope=scope,
                as_of=fitted.isoformat(),train_counts=counts,training_first=rows[0].session.isoformat(),
                training_last=rows[-1].session.isoformat(),last_train_exit=max(row.exit_session for row in rows).isoformat(),
                last_train_settled=max(row.settled_at for row in rows).isoformat(),
                features=dict(relation=npa.RELATION,materiality=npa.MATERIALITY,half_life=npa.HALF_LIFE_MINUTES,
                              maximum_age=npa.MAX_NEWS_AGE_MINUTES,l2=npa.L2_PENALTY,steps=npa.FIT_STEPS,
                              macro_scales=scales,macro_maximum_age=npa.MACRO_MAX_AGE_MINUTES,
                              macro_half_life_minutes=1440),
                train_sha256=npa.fingerprint([(row.forecast_id,row.base,row.signal.input_hash,row.outcome,
                    row.cutoff.isoformat(),row.session.isoformat(),row.exit_session.isoformat(),row.settled_at.isoformat())
                    for row in rows]),calendar_sha256=npa.fingerprint(calendar_proof),
                train_stories=sorted({story for row in rows for story in row.signal.stories}),
                coefficients=candidate,calibration=calibration)


def score_forward(freeze,pairs,previews):
    fitted=npa.clock(freeze["as_of"])
    floor=max(fitted.astimezone(TAIPEI).date(),date.fromisoformat(freeze["last_train_exit"]))
    excluded=set(freeze["train_stories"])
    fit_hash=npa.fingerprint(freeze)
    rows=[]
    for row in pairs:
        preview=previews.get(row.forecast_id,{})
        if (row.scope!=tuple(freeze["scope"]) or row.session<=floor or row.cutoff<=fitted
                or excluded.intersection(row.signal.stories) or preview.get("win_probability")!=row.base):
            continue
        if row.signal.active and (preview.get("candidate_hash")!=fit_hash or preview.get("candidate_win_probability")!=
                npa.candidate_probability(row.base,row.signal,freeze["coefficients"])):
            continue
        rows.append(row)
    counts=sample_counts(rows)
    result=dict(status="waiting_for_forward_validation",counts=counts,pairs=len(rows),freeze_sha256=fit_hash,
                validation_start=min((r.session.isoformat() for r in rows),default=None))
    if counts["days"]>=VALID_DAYS and counts["news_days"]>=VALID_NEWS_DAYS and counts["both_outcomes"]:
        def scores(selected):
            return dict(core=npa.metrics(selected),calibration=npa.metrics(selected,freeze["calibration"]),
                        news=npa.metrics(selected,freeze["coefficients"]))
        active=scores([row for row in rows if row.signal.active])
        all_scores=scores(rows)
        improves=all(
            values["news"][metric]<values[base][metric]
            for values in (active,all_scores) for base in ("core","calibration") for metric in ("brier","log_loss")
        )
        result.update(status="validated_research_only" if improves else "no_consistent_increment",
                      active_news_validation=active,all_validation=all_scores,
                      validation_last=max(row.session for row in rows).isoformat(),
                      validation_sha256=npa.fingerprint(sorted((r.forecast_id,r.signal.input_hash,r.outcome)
                                                              for r in rows)))
    return result
