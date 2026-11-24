"""Historical minute proxy forward scoring, isolated from strict M1 and daily models."""
from contextlib import closing
from datetime import datetime,timedelta,timezone
import json
import math
from pathlib import Path
import sqlite3

from market.services.daily_forecast_research import _sigmoid
from market.services.fugle_minute_permission import SOURCE as ORIGINAL_SOURCE
from market.services.research_features import ResearchFeatureStore
from market.services.research_historical_minute_bootstrap import (
    CLOCKS,KIND,MODEL_ID,REGISTRY,SCHEMA as BOOTSTRAP_SCHEMA,
)
from market.services.research_intraday_inputs import FEATURE_NAMES,FEATURE_VERSION,validate_intraday_input
from market.services.research_intraday_models import _design,_linear
from market.services.research_price_store import _utc
from market.services.research_registry import ResearchRegistry
from market.services.research_shadow_models import check_sha,sha
from market.services.research_total_return import TAIPEI

SCHEMA='historical-minute-forward-score-v1'
ARCHIVE='v3-historical-minute-forward-scores.sqlite3'
TARGET='cost_scenario_price_only_return_excluding_holder_actions'
# The model's earliest assumed entry is the next minute. A five-minute
# snapshot persistence window is not a valid five-minute prediction window.
WINDOW=timedelta(seconds=45)
SQL="""CREATE TABLE IF NOT EXISTS minute_forward_score(
    signal_at TEXT NOT NULL,horizon INTEGER NOT NULL,version TEXT NOT NULL,
    created_at TEXT NOT NULL,payload TEXT NOT NULL,digest TEXT NOT NULL UNIQUE,
    PRIMARY KEY(signal_at,horizon,version))"""
SELECT="""SELECT signal_at,horizon,version,created_at,SUBSTR(payload,1,20001),digest
    FROM minute_forward_score"""


def root_path(path):
    path=Path(path)
    if not path.is_dir() or path.is_symlink():
        raise ValueError('Existing private research root required')
    return path.resolve()


def checked_path(root,name):
    path=root/name
    for suffix in ('','-wal','-journal','-shm'):
        item=Path(str(path)+suffix)
        if item.is_symlink() or (item.exists() and not item.is_file()):
            raise ValueError('Research archive alias rejected')
    if path.exists() and path.stat().st_size>100_000_000:
        raise ValueError('Research archive exceeds read budget')
    return path


def number(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Finite numeric model value required')
    return float(value)


def validate_model(run):
    artifact=run['report']
    if (run['model_id']!=MODEL_ID or run['artifact_kind']!=KIND
            or artifact['schema']!=BOOTSTRAP_SCHEMA or artifact['model_id']!=MODEL_ID
            or artifact['version']!=run['version'] or artifact['horizon']!=run['horizon']
            or type(run['horizon']) is not int or run['horizon'] not in (3,5)
            or artifact['feature_names']!=list(FEATURE_NAMES)
            or sha(run['manifest'])!=run['version'] or artifact['target']!=TARGET
            or artifact['research_only'] is not True or artifact['historical_reconstruction'] is not True
            or any(artifact[k] is not False for k in ('servable','historical_pit_certified',
                'probability_calibrated','predictive_edge_verified','broker_fills_verified',
                'independent_blind_oos_verified'))):
        raise ValueError('Only immutable historical minute proxies are supported')
    for name,size in (('means',6),('scales',6),('logistic',7),('ridge_return',7)):
        if not isinstance(artifact[name],list) or len(artifact[name])!=size:
            raise ValueError('Model shape changed')
        for value in artifact[name]:
            number(value)
    if any(x<=0 for x in artifact['scales']):
        raise ValueError('Invalid model scaling')
    trained=datetime.fromisoformat(artifact['trained_at'])
    created=datetime.fromisoformat(run['created_at'])
    _utc(trained);_utc(created)
    if trained>created:
        raise ValueError('Invalid model registration time')
    return artifact


def registered(root,as_of):
    path=checked_path(root,REGISTRY)
    if not path.is_file():
        return {}
    runs={}
    for run in ResearchRegistry(path).status(prediction_at=as_of):
        artifact=validate_model(run)
        runs[(run['horizon'],run['version'])]=(run,artifact)
    return runs


def score_model(artifact,features):
    row=_design([{'features':features}],artifact['means'],artifact['scales'])[0]
    probability=number(_sigmoid(number(_linear(artifact['logistic'],row))))
    estimate=number(_linear(artifact['ridge_return'],row))
    if not 0<=probability<=1:
        raise ValueError('Invalid historical proxy score')
    return dict(raw_proxy_probability=probability,historical_cost_scenario_return_score=estimate)


def read_score(row,runs):
    signal,horizon,version,created,raw,digest=row
    if len(raw)>20000:
        raise ValueError('Score payload too large')
    record=json.loads(raw)
    if (sha(record)!=digest or record['schema']!=SCHEMA
            or (record['signal_at'],record['horizon'],record['version'],record['created_at'])!=(signal,horizon,version,created)
            or record['scope']!='TWSE2330' or record['target']!=TARGET
            or record['research_only'] is not True or record['servable'] is not False
            or record['probability_calibrated'] is not False
            or record['forward_cost_certified'] is not False):
        raise ValueError('Forward proxy record integrity mismatch')
    run,artifact=runs[(horizon,version)]
    if record['artifact_sha256']!=run['artifact_sha256'] or record['manifest_sha256']!=run['manifest_sha256']:
        raise ValueError('Forward proxy model binding mismatch')
    sig,actual,cutoff,observed=(datetime.fromisoformat(record[k]) for k in
        ('signal_at','created_at','source_cutoff','snapshot_created_at'))
    if (sig.astimezone(TAIPEI).time() not in CLOCKS
            or not cutoff<=sig<=observed<=actual<=sig+WINDOW
            or datetime.fromisoformat(run['created_at'])>sig
            or datetime.fromisoformat(artifact['trained_at'])>sig):
        raise ValueError('Forward score timestamp mismatch')
    check_sha(record['feature_sha256']);check_sha(record['input_sha256'])
    if record.get('input_mode')=='historical_warmup_current_original':
        evidence=record['input_provenance']
        if (sha(evidence)!=record['input_sha256'] or sha(record['features'])!=record['feature_sha256']
                or evidence['schema']!='historical-minute-proxy-input-v1'
                or evidence['signal_at']!=signal or evidence['source_cutoff']!=record['source_cutoff']
                or evidence['current_source_original'] is not True or evidence['historical_pit_certified'] is not False
                or len(evidence['sessions'])!=11 or evidence['sessions'][-1]['source']!=ORIGINAL_SOURCE
                or evidence['sessions'][-1]['date']!=sig.astimezone(TAIPEI).date().isoformat()
                or any(datetime.fromisoformat(day['last_available_at'])>sig for day in evidence['sessions'])):
            raise ValueError('Historical proxy input binding mismatch')
        for day in evidence['sessions']:
            check_sha(day['rows_sha256'])
    if record['output']!=score_model(artifact,record['features']):
        raise ValueError('Stored forward score does not reproduce')
    return dict(record,record_sha256=digest)


def read_scores(root,*,horizon,as_of,runs=None):
    path=checked_path(root,ARCHIVE)
    if not path.is_file():
        return []
    runs=registered(root,as_of) if runs is None else runs
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
        rows=con.execute(SELECT+' WHERE horizon=? AND created_at<=? ORDER BY signal_at DESC,created_at DESC,version LIMIT 100',
                         (horizon,_utc(as_of))).fetchall()
    return [read_score(row,runs) for row in rows]


def status(root,*,horizon,as_of):
    root=root_path(root);_utc(as_of)
    if type(horizon) is not int or horizon not in (3,5):
        raise ValueError('Explicit 3/5-day horizon required')
    runs=registered(root,as_of);models=[]
    for (h,version),(run,artifact) in runs.items():
        if h!=horizon:
            continue
        metrics=artifact['holdout']
        names=('brier','baseline_brier','logloss','baseline_logloss','rmse','baseline_rmse','classification_accuracy')
        if type(metrics['rows']) is not int or metrics['rows']<1:
            raise ValueError('Invalid historical holdout count')
        measures={k:number(metrics[k]) for k in names}
        models.append(dict(version=version,trained_at=artifact['trained_at'],
            since=run['manifest']['since'],until=run['manifest']['until'],
            training_rows=run['manifest'].get('roles',{}).get('training',{}).get('rows'),
            holdout=dict(rows=metrics['rows'],**measures),
            beats_baselines=all(measures[a]<measures['baseline_'+a] for a in ('brier','logloss','rmse'))))
    records=read_scores(root,horizon=horizon,as_of=as_of,runs=runs)
    if records:
        from market.services.research_historical_minute_settlement import latest_outcome
        with closing(sqlite3.connect(checked_path(root,ARCHIVE).as_uri()+'?mode=ro',uri=True)) as con:
            for record in records:
                outcome=latest_outcome(con,record['record_sha256'],as_of)
                record['outcome']=outcome['result'] if outcome else None
    return dict(schema=SCHEMA,status='research_only' if models else 'no_historical_models',
        scope='TWSE2330',horizon=horizon,models=models,
        forward_scores=[{k:v for k,v in record.items() if k!='features'} for record in records],
        research_only=True,servable=False,probability_calibrated=False,
        forward_cost_certified=False,settlement_connected=True)


def run_score(root,*,horizon,version,signal_at,execute=False,use_historical_warmup=False,clock=lambda:datetime.now(timezone.utc)):
    root=root_path(root);check_sha(version);_utc(signal_at)
    if type(horizon) is not int or horizon not in (3,5) or type(execute) is not bool or type(use_historical_warmup) is not bool:
        raise ValueError('Explicit horizon and execution mode required')
    if signal_at.astimezone(TAIPEI).time() not in CLOCKS:
        raise ValueError('Only fixed trained minute clocks are supported')
    now=clock();_utc(now)
    if now>datetime.now(timezone.utc):
        raise ValueError('Future clock refused')
    result=dict(schema=SCHEMA,scope='TWSE2330',horizon=horizon,version=version,
        signal_at=_utc(signal_at),status='blocked_data',mode='execute' if execute else 'dry_run',
        research_only=True,servable=False,requests=0,mysql_writes=0,fit_calls=0,inserted=0)
    if not signal_at<=now<=signal_at+WINDOW:
        return dict(result,status='outside_live_window',missing=['no_backdated_score'])
    runs=registered(root,signal_at);pair=runs.get((horizon,version))
    if pair is None:
        return dict(result,missing=['explicit_model_not_registered_before_signal'])
    run,artifact=pair
    if datetime.fromisoformat(artifact['trained_at'])>signal_at:
        return dict(result,missing=['model_trained_after_signal'])
    input_record={}
    if use_historical_warmup:
        from market.services.research_historical_minute_proxy_inputs import build_proxy_input
        payload=build_proxy_input(root,signal_at)
        if payload['status']!='ready_proxy_input':
            return dict(result,missing=payload['missing'],missing_dates=payload.get('missing_dates',[]))
        created=clock()
        if not signal_at<=created<=signal_at+WINDOW:
            return dict(result,status='outside_live_window',missing=['feature_deadline_passed'])
        snapshot=dict(created_at=_utc(created),input_sha256=payload['input_sha256'],
            feature_sha256=payload['feature_sha256'],source_cutoff=payload['source_cutoff'])
        input_record=dict(input_mode='historical_warmup_current_original',
                          input_provenance=payload['provenance'])
    else:
        feature_path=checked_path(root,'v3-intraday-feature-observations.sqlite3')
        if not feature_path.is_file():
            return dict(result,missing=['no_saved_original_minute_snapshot'])
        snapshot=ResearchFeatureStore(feature_path).load_feature(exchange='TWSE',symbol='2330',
            prediction_at=signal_at,feature_version=FEATURE_VERSION)
        if snapshot is None:
            return dict(result,missing=['no_saved_original_minute_snapshot'])
        payload=snapshot['features'];created=datetime.fromisoformat(snapshot['created_at'])
        if (not signal_at<=created<=now or payload['provenance']['source']!=ORIGINAL_SOURCE
                or snapshot['input_sha256']!=payload['input_sha256']
                or snapshot['source_cutoff']!=payload['source_cutoff'] or payload['prediction_at']!=_utc(signal_at)):
            return dict(result,missing=['snapshot_not_current_or_original'])
        validate_intraday_input(payload,receipt_root=root)
    check_sha(snapshot['input_sha256']);check_sha(snapshot['feature_sha256'])
    output=score_model(artifact,payload['features'])
    if not execute:
        return dict(result,status='ready_research_score',output=output,missing=[])
    path=checked_path(root,ARCHIVE)
    with closing(sqlite3.connect(path,timeout=2)) as con,con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if tables-{'minute_forward_score','minute_forward_outcome'}:
            raise ValueError('Forward score archive is not dedicated')
        con.execute(SQL)
        con.execute('BEGIN IMMEDIATE')
        previous=con.execute(SELECT+' WHERE signal_at=? AND horizon=? AND version=?',
                             (_utc(signal_at),horizon,version)).fetchone()
        if previous:
            saved=read_score(previous,runs)
            if saved['input_sha256']!=snapshot['input_sha256'] or saved['feature_sha256']!=snapshot['feature_sha256']:
                raise ValueError('Immutable forward score input conflict')
            return dict(result,status='existing_research_score',record=saved,missing=[])
        actual=clock()
        if not now<=actual<=signal_at+WINDOW or actual>datetime.now(timezone.utc):
            return dict(result,status='outside_live_window',missing=['computation_deadline_passed'])
        record=dict(schema=SCHEMA,scope='TWSE2330',horizon=horizon,version=version,target=TARGET,
            signal_at=_utc(signal_at),created_at=_utc(actual),snapshot_created_at=snapshot['created_at'],
            source_cutoff=snapshot['source_cutoff'],input_sha256=snapshot['input_sha256'],
            feature_sha256=snapshot['feature_sha256'],artifact_sha256=run['artifact_sha256'],
            manifest_sha256=run['manifest_sha256'],features=payload['features'],output=output,
            research_only=True,servable=False,probability_calibrated=False,forward_cost_certified=False)
        record.update(input_record)
        raw=json.dumps(record,sort_keys=True,separators=(',',':'),allow_nan=False);digest=sha(record)
        saved=read_score((_utc(signal_at),horizon,version,_utc(actual),raw,digest),runs)
        con.execute('INSERT INTO minute_forward_score VALUES(?,?,?,?,?,?)',
                    (_utc(signal_at),horizon,version,_utc(actual),raw,digest))
        if clock()>signal_at+WINDOW:
            raise ValueError('Score write exceeded pre-entry deadline')
    return dict(result,status='research_score_saved',record=saved,inserted=1,missing=[])
