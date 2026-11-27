"""Bounded local read-only M1 evidence audit; no scheduling, fitting or fetching."""
from pathlib import Path
from datetime import datetime,date
import json,sqlite3,hashlib
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from market.services.research_intraday_settlement import assemble_intraday_cash_inputs
from market.services.research_target_contracts import decode_profile
from market.services.research_intraday_labels import IntradayMinuteReceipt
from market.services.research_intraday_lineage import reviewed_historical_session_receipt
from market.providers.intraday import IntradayProviderError
from market.services.research_intraday_observations import ResearchIntradayObservationStore
from market.services.research_calendar import ResearchCalendarStore
from market.services.research_observed_labels import holding_schedule
from market.services.research_total_return import TAIPEI


class Command(BaseCommand):
    help='Read-only2330 M1 original-receipt/feature/constraint/action maturity audit for horizons3/5.'
    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True);p.add_argument('--signal-at',type=datetime.fromisoformat,required=True)
        p.add_argument('--cost-profile',type=Path)
        p.add_argument('--receipt-manifest',type=Path)
        p.add_argument('--reviewed-exit-from-archive',action='store_true',
            help='Verify a retained official-day historical minute exit receipt without fetching.')
        p.add_argument('--execute',action='store_true',help='Append scoped M1 readiness/outcome evidence in the isolated research archive; no training.')
    def handle(self,*args,**o):
        try:
            root=o['root'].resolve();now=timezone.now()
            if not root.is_dir() or o['signal_at']>now:raise ValueError('Observed signal and existing research root required')
            profile=None
            if o['cost_profile']:
                if o['cost_profile'].stat().st_size>10000:raise ValueError('Cost profile exceeds budget')
                profile=decode_profile(json.loads(o['cost_profile'].read_text(encoding='utf-8-sig')))
            receipts={}
            if o['receipt_manifest']:
                path=o['receipt_manifest']
                if path.stat().st_size>16384:raise ValueError('Receipt manifest exceeds budget')
                doc=json.loads(path.read_text(encoding='utf-8-sig'))
                if (set(doc)!={'schema','receipts'} or doc['schema']!='intraday-original-minute-receipts-v1'
                    or not isinstance(doc['receipts'],list) or not 1<=len(doc['receipts'])<=3):
                    raise ValueError('Bounded original receipt manifest required')
                for item in doc['receipts']:
                    if set(item)!={'trade_date','body_file','body_sha256','source_url','received_at'}:raise ValueError('Unknown receipt fields')
                    day=date.fromisoformat(item['trade_date']);body_path=(path.parent/item['body_file']).resolve()
                    if not body_path.is_relative_to(root) or not 0<body_path.stat().st_size<=5000000 or day in receipts:
                        raise ValueError('Receipt path/scope exceeds reviewed root')
                    body=body_path.read_bytes()
                    if hashlib.sha256(body).hexdigest()!=item['body_sha256']:raise ValueError('Original body SHA mismatch')
                    receipt=IntradayMinuteReceipt(body,item['source_url'],datetime.fromisoformat(item['received_at']))
                    if receipt.received_at>now:raise ValueError('Future acquisition is not observed')
                    receipt.candles(day,now)
                    receipts[day]=receipt
            if o['execute'] and profile is None:
                raise ValueError('An explicit fixed target is required to save M1 observations')
            store=ResearchIntradayObservationStore(root/'v3-intraday-cash-observations.sqlite3')
            calendar=ResearchCalendarStore(root/'v3-calendar-observations.sqlite3')
            day=o['signal_at'].astimezone(TAIPEI).date()
            results={}
            for h in (3,5):
                closing=None
                if calendar.path.is_file() and (receipts or o['reviewed_exit_from_archive']):
                    schedule=holding_schedule(calendar,exchange='TWSE',signal_date=day,horizon=h-1,as_of=now)
                    if schedule['status']=='available':
                        exit_day=schedule['sessions'][-1]
                        closing=receipts.get(exit_day)
                        if closing is None and o['reviewed_exit_from_archive'] and exit_day<now.astimezone(TAIPEI).date():
                            closing=reviewed_historical_session_receipt(root,exit_day,now)
                if o['execute']:
                    saved=store.observe(signal_at=o['signal_at'],horizon=h,profile=profile,
                        entry_receipt=receipts.get(day),exit_receipt=closing,execute=True)
                    record=saved['record']
                    results[str(h)]={k:v for k,v in saved.items() if k!='record'}
                    if record is not None:results[str(h)].update(sample_key=record['sample_key'],observation_key=record['observation_key'],
                        history_kind=record['history_kind'],as_of=record['as_of'],computed_at=record['computed_at'],
                        label_available_at=record['label_available_at'],maturity_status=record['maturity_status'],
                        execution_state=record['execution_state'],actually_observed_fill=record['actually_observed_fill'],
                        change_kind=record['change_kind'],previous_observation_key=record['previous_observation_key'],
                        missing=record['evaluation']['missing'],label_status=(record['evaluation']['label'] or {}).get('status'))
                else:
                    results[str(h)]=assemble_intraday_cash_inputs(root,signal_at=o['signal_at'],horizon=h,as_of=now,
                        profile=profile,entry_receipt=receipts.get(day),exit_receipt=closing)
            self.stdout.write(json.dumps(dict(scope='TWSE2330',mode='append_observations' if o['execute'] else 'read_only',
                results=results,requests=0,mysql_writes=0,fit_calls=0,servable=False),ensure_ascii=False))
        except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,IntradayProviderError):
            raise CommandError('Intraday cash source evidence invalid/unavailable; no predictions or labels saved') from None
