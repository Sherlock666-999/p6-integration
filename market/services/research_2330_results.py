"""Read retained experiment reports; never calculate, sync or promote on GET."""
from pathlib import Path
from market.services.research_registry import ResearchRegistry

MODEL_ID='2330-reconstructed-public-price-cash-v1'


def historical_experiment(root,*,horizon,limit=200,as_of=None,probability_method='platt'):
    if type(horizon) is not int or horizon not in (3,5):raise ValueError('Invalid horizon')
    if type(limit) is not int or not 1<=limit<=200:raise ValueError('Invalid result limit')
    if probability_method not in ('platt','raw_probability'):raise ValueError('Invalid probability method')
    model_id=MODEL_ID if probability_method=='platt' else '2330-raw-logistic-probability-v1'
    path=Path(root)/'v3-model-registry.sqlite3'
    if not path.is_file():return dict(status='pending',symbol='2330',research_only=True,servable=False,results=[])
    rows=[r for r in ResearchRegistry(path).status(prediction_at=as_of)
          if r['model_id']==model_id and r['horizon']==horizon and r['artifact_kind']=='evaluation_report']
    if not rows:return dict(status='pending',symbol='2330',research_only=True,servable=False,results=[])
    row=max(rows,key=lambda r:r['created_at']);report=row['report']
    keys=('version','horizon','generated_at','counts','periods','metrics','target_contract','oos_status',
          'limitations','MODEL_TRAINABLE','BACKTEST_ELIGIBLE','FULLY_VALIDATED','feature_scope')
    if probability_method=='raw_probability':
        keys=tuple(k for k in keys if k!='metrics')+('probability_method','raw_probability_validation_2025',
            'baseline_validation_2025','exposed_2026_diagnostics','source_model_version','evidence_screen_passed')
    return dict(status='research_only',symbol='2330',exchange='TWSE',research_only=True,servable=False,
                predictive_edge_verified=False,artifact_sha256=row['artifact_sha256'],
                summary={key:report[key] for key in keys},total_results=len(report['predictions']),
                results=report['predictions'][-limit:])
