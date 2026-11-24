"""Single reviewed intraday request, private receipt and existing M1 input chain."""
from pathlib import Path
from datetime import datetime,timezone
import json,sqlite3
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.test.utils import override_settings
from market.providers.minute_candles import FugleMinuteCandleProvider
from market.providers.intraday import IntradayProviderError
from market.services.fugle_minute_permission import reviewed_minute_permission,SOURCE
from market.services.research_minute_source import ResearchMinuteSourceStore


class Command(BaseCommand):
    help='Default offline preflight; --execute permits one authorized TWSE2330 intraday GET, no fit or scheduler change.'

    def add_arguments(self,p):
        p.add_argument('--root',type=Path,required=True)
        p.add_argument('--permission-file',type=Path)
        p.add_argument('--signal-at',type=datetime.fromisoformat)
        p.add_argument('--execute',action='store_true')
        p.add_argument('--probe-only',action='store_true',help='One HTTP request and in-memory validation; never retain raw body or prices.')

    def handle(self,*args,**o):
        base=dict(status='BLOCKED_SOURCE_PERMISSION',requests=0,fit_calls=0,model_versions_added=0,
            mysql_writes=0,research_only=True,servable=False,pit_snapshots_inserted=0)
        try:
            root=o['root'].resolve()
            if not root.is_dir() or not getattr(settings,'INTRADAY_READ_ONLY_CACHE',False):
                raise CommandError('Existing private research root and read-only acceptance settings required')
            from market.services.research_price_store import _utc
            now=datetime.now(timezone.utc)
            if o['signal_at'] and (not _utc(o['signal_at']) or o['signal_at']>now):
                raise CommandError('Future or unzoned signal is not observed')
            try:
                permission=reviewed_minute_permission(settings.FUGLE_API_KEY,o['permission_file'],now=now,
                    require_retention=not o['probe_only'],allow_probe=o['probe_only'])
            except (ValueError,TypeError,KeyError,OSError):
                self.stdout.write(json.dumps(base));return
            from market.services.fugle_readonly_control import configured_control
            control=configured_control(settings.FUGLE_API_KEY)
            if control is None or not control.path.is_file():raise CommandError('Existing shared account ledger required; no bootstrap')
            # Only a reviewed grant can reach this point. Preflight remains offline.
            base['status']='permission_preflight_ready'
            if not o['execute']:
                self.stdout.write(json.dumps(base));return
            with override_settings(FUGLE_M1_MINUTE_PERMISSION_FILE=o['permission_file']):
                receipt=FugleMinuteCandleProvider(settings.FUGLE_API_KEY).fetch_intraday_receipt(probe_only=o['probe_only'])
            base['requests']=1
            if o['probe_only']:
                from market.services.research_minute_source import validate_packet
                import hashlib
                base.update(status='probe_response_not_qualified',http_status=receipt.http_status,
                    response_sha256=hashlib.sha256(receipt.body).hexdigest(),received_at=receipt.received_at.isoformat(),
                    raw_retained=False,
                    raw_retention_confirmed=permission['raw_retention_confirmed'])
                try:day,bars,complete=validate_packet(receipt,now=datetime.now(timezone.utc))
                except (ValueError,KeyError,TypeError,UnicodeError):
                    base['missing']=['BLOCKED_RECEIPT'];self.stdout.write(json.dumps(base));return
                base.update(status='probe_verified_no_raw_retention',exchange='TWSE',symbol='2330',timeframe='1',
                    market_date=day.isoformat(),complete_bars=len(complete),forming_bars=len(bars)-len(complete))
                self.stdout.write(json.dumps(base));return
            base['source']=ResearchMinuteSourceStore(root/'v3-cached-minute-observations.sqlite3').ingest(
                receipt,permission_sha256=permission['sha256'])
            base['status']='source_receipt_saved'
            if o['signal_at']:
                from market.services.research_price_store import ResearchPriceStore
                from market.services.research_calendar import ResearchCalendarStore
                from market.services.research_features import ResearchFeatureStore
                from market.services.research_intraday_inputs import build_intraday_input,FEATURE_VERSION,validate_intraday_input
                signal=o['signal_at']
                row=build_intraday_input(ResearchPriceStore(root/'v3-cached-minute-observations.sqlite3'),
                    ResearchCalendarStore(root/'v3-calendar-observations.sqlite3'),signal_at=signal,receipt_root=root,source=SOURCE)
                base['input']={k:row[k] for k in ('status','missing_reasons','source_receipt_status')}
                if row['status']=='ready_intraday_input':
                    validate_intraday_input(row,receipt_root=root)
                    features=ResearchFeatureStore(root/'v3-intraday-feature-observations.sqlite3');features.initialize()
                    base['pit_snapshots_inserted']=int(features.save_feature(exchange='TWSE',symbol='2330',prediction_at=signal,
                        feature_version=FEATURE_VERSION,input_sha256=row['input_sha256'],
                        source_cutoff=datetime.fromisoformat(row['source_cutoff']),features=row))
            self.stdout.write(json.dumps(base))
        except IntradayProviderError as error:
            # Do not leak upstream URLs, exception bodies, headers or credentials.
            base.update(status=error.code,retry_after_seconds=error.retry_after_seconds,
                requests=int(bool(getattr(error,'fugle_request_attempted',False))),
                http_status=getattr(error,'http_status',None),
                blocked_at='upstream_or_transport' if getattr(error,'fugle_request_attempted',False) else 'local_guard')
            self.stdout.write(json.dumps(base))
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
            raise CommandError('M1 source/receipt/PIT validation failed; original local evidence retained, no fit') from None
