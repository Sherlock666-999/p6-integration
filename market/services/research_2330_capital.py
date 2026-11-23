"""Review original TEJ capital events against the complete reported share path.

No total-company-share ratio is applied to an existing shareholder. Completeness
is a documented source-scope conclusion, never inferred from a zero cell alone.
"""
from dataclasses import replace
from datetime import date,datetime,timedelta
from decimal import Decimal
import hashlib,json
from pathlib import Path

from market.services.research_corporate_actions import (CorporateAction,ActionCoverage,ResearchActionStore,
    _action_record,_action_from_record)
from market.services.research_tej_xlsx import read_workbook,source_date,digest

CAPITAL_SOURCE='TEJ2330ReviewedCapitalFormation-v1'
COMPOSITE_SOURCE='2330IssuerDividendAndReviewedCapital-v1'
CASH_SOURCE='TSMC_OFFICIAL_COMMON_DIVIDENDS'
NEUTRAL={'庫藏股註銷(仟股)','限制員工權利新股註銷(仟股)','限制員工權利新股(仟股)'}
EVENT_FIELDS=['現金增資(仟股)','盈餘增資(仟股)','公積增資(仟股)','員工分紅(仟股)','減資(仟股)',
 '變更股票面額股數(仟股)','証券轉換_可轉債(仟股)','証券轉換_特別股(仟股)','股份轉換(仟股',
 '庫藏股註銷(仟股)','限制員工權利新股註銷(仟股)','合併(仟股)','受讓(仟股)',
 '員工認股權證(仟股)','限制員工權利新股(仟股)','其它(仟股)']


def review_capital(capital_path,price_path,calendars,*,now):
    capital=read_workbook(capital_path);prices=read_workbook(price_path)
    rows=sorted(prices['records'],key=lambda r:r['年月日']);events=[];issues=[]
    if not all(marker in capital.get('query_title','') for marker in ('2330 ','20210000','20261122')):
        issues.append('capital_query_company_or_time_scope_not_verified')
    changes={source_date(b['年月日']):(Decimal(a['流通在外股數(千股)']),Decimal(b['流通在外股數(千股)']))
        for a,b in zip(rows,rows[1:]) if a['流通在外股數(千股)']!=b['流通在外股數(千股)']}
    matched=set();actions=[]
    for row in capital['records']:
        day=source_date(row['除權日']);missing=[f for f in EVENT_FIELDS if row.get(f,'')=='']
        active={f:Decimal(row[f]) for f in EVENT_FIELDS if row.get(f,'') and Decimal(row[f])!=0}
        kind='issuer_share_count_change' if active and set(active)<=NEUTRAL and not missing else 'unmodeled'
        if row.get('減資每股退還現金','') not in {'0','0.0','0.00'}:kind='unmodeled'
        description=row.get('其他-說明','').strip()
        recognized_descriptions={f.split('(')[0] for f in active if f in NEUTRAL}
        if description and description not in recognized_descriptions:kind='unmodeled'
        if kind=='unmodeled':issues.append('unmodeled_capital_event:'+day.isoformat())
        part=calendars.sessions_as_of(exchange='TWSE',since=day,until=day+timedelta(days=10),prediction_at=now)
        effective=part['sessions'][0] if part['status']=='available' and part['sessions'] else None
        expected_delta=active.get('限制員工權利新股(仟股)',Decimal(0))-active.get('庫藏股註銷(仟股)',Decimal(0))-active.get('限制員工權利新股註銷(仟股)',Decimal(0))
        observed=changes.get(effective)
        # Both totals and event quantities are reported in whole thousand shares.
        # A one-unit rounding discrepancy is flagged; never converted into a
        # shareholder split factor or represented as exact share reconciliation.
        error=abs((observed[1]-observed[0])-expected_delta) if observed else None
        reconciled=observed is not None and error<=Decimal(1)
        if reconciled:matched.add(effective)
        else:issues.append('outstanding_share_change_unreconciled:'+day.isoformat())
        event=dict(reported_event_date=day.isoformat(),first_reflected_session=effective.isoformat() if effective else None,
            active_fields={k:str(v) for k,v in active.items()},missing_event_fields=missing,kind=kind,
            observed_share_change=str(observed[1]-observed[0]) if observed else None,
            expected_issuer_change_thousand=str(expected_delta),rounding_discrepancy_thousand=str(error) if error is not None else None,
            source_precision='reported_whole_thousand_shares',reconciled_within_reported_precision=reconciled,
            holder_share_factor='1',holder_cash_per_share='0',not_a_claim_of_no_dilution=True,row_sha256=digest(row))
        events.append(event)
        actions.append(CorporateAction('TWSE','2330',CAPITAL_SOURCE,'tej-capital:'+day.isoformat(),day,kind,
            Decimal(1),Decimal(0),None,now,now,digest(dict(file=capital['sha256'],event=event))))
    extra=sorted(set(changes)-matched)
    if extra:issues.extend('unexplained_share_change:'+d.isoformat() for d in extra)
    review=dict(version='2330-capital-path-review-v1',source=CAPITAL_SOURCE,capital_sha256=capital['sha256'],
        price_sha256=prices['sha256'],capital_query_title=capital.get('query_title'),events=events,total_price_dates=len(rows),share_changes=len(changes),
        matched_changes=len(matched),unmatched_changes=[d.isoformat() for d in extra],issues=issues,
        shareholder_quantity_changes_inferred_from_total_shares=False,
        declared_review_window=['2022-01-01','2026-11-20'],
        coverage_scope='capital-formation-export-reconciled-to-daily-outstanding-shares; cash-dividends-reviewed-separately',
        source_scope_review_passed=not issues and len(events)==len(changes)==len(matched),
        universal_legal_event_completeness_claimed=False)
    return review,actions


def import_capital(capital_path,price_path,calendars,store,*,now,execute=False):
    review,actions=review_capital(capital_path,price_path,calendars,now=now)
    sha=digest(review)
    # This source is only capital formation: it must not independently certify
    # the complete cash-dividend/holder-entitlement universe.
    coverage=ActionCoverage('TWSE','2330',CAPITAL_SOURCE,date(2022,1,1),date(2026,11,20),False,sha,now,now,sha)
    result=dict(status='completed' if execute else 'dry_run',planned=len(actions),inserted=0,
                source_scope_review_passed=review['source_scope_review_passed'],review_sha256=sha)
    if execute:
        store.initialize();inserted=store.append_actions(actions,coverages=[coverage])
        result['inserted']=inserted['actions']
        key='2330-capital-intake-v1';token=store.claim_job(key,now=now,seconds=120)
        if token is None:raise ValueError('Capital review already active')
        try:
            run=store.start_run(key,dict(review=review,review_sha256=sha),now=now,lease_token=token)
            store.finish_run(run,now=now,result=result)
        finally:store.release_job(key,token)
    return result,review


class Composite2330Actions(ResearchActionStore):
    """Use the existing ledger; retain both original sources in audit metadata."""
    def actions_as_of(self,*,exchange,symbol,source,starts_on,ends_on,prediction_at):
        if source!=COMPOSITE_SOURCE:
            return super().actions_as_of(exchange=exchange,symbol=symbol,source=source,starts_on=starts_on,ends_on=ends_on,prediction_at=prediction_at)
        if (exchange,symbol)!=('TWSE','2330'):raise ValueError('Scoped 2330 composite only')
        states=[super(Composite2330Actions,self).actions_as_of(exchange=exchange,symbol=symbol,source=s,
            starts_on=starts_on,ends_on=ends_on,prediction_at=prediction_at) for s in (CASH_SOURCE,CAPITAL_SOURCE)]
        retained=[a for state in states for a in state['actions']]
        provenance=[dict(original_source=a.source,event_id=a.event_id,revision=a.revision) for a in retained]
        def composite_action(action):
            return replace(action,source=source,revision=digest(dict(source=action.source,row=list(action.row()))))
        def composite_record(record):
            action=_action_from_record(record)
            return dict(_action_record(composite_action(action)),original_source=action.source)
        revision_inputs=[dict(composite_record(item),
            previous_revisions=[composite_record(prior) for prior in item['previous_revisions']])
            for state in states for item in state.get('action_revision_inputs',[])]
        # No blanket completion: two individually incomplete universes do not
        # become complete just because they are joined. This is a material gate.
        combined=super(Composite2330Actions,self).actions_as_of(exchange=exchange,symbol=symbol,source=COMPOSITE_SOURCE,
            starts_on=starts_on,ends_on=ends_on,prediction_at=prediction_at)
        status=combined['coverage_status']
        available=combined['coverage_available_at']
        return dict(exchange=exchange,symbol=symbol,source=source,starts_on=starts_on,ends_on=ends_on,
            coverage_status=status,coverage_available_at=available,coverage_revision=digest(provenance),
            coverage_sha256=combined['coverage_sha256'],
            original_event_sources=provenance,
            actions=[composite_action(a) for a in retained],
            **({'action_revision_inputs':revision_inputs} if revision_inputs else {}))


def review_composite_coverage(store,review,issuer_html,*,issuer_receipt,now,execute=False):
    """Independent cash-list reconciliation plus capital query/path audit.

    Coverage is explicitly relative to these reviewed complete source scopes.
    It is not a claim that count=11 proves completeness or that a blank means 0.
    """
    from market.services.research_tsmc_dividends import parse_common_dividends
    body=Path(issuer_html).read_bytes()
    if (issuer_receipt.get('source_url')!='https://investor.tsmc.com/chinese/dividends'
            or issuer_receipt.get('http_status')!=200
            or hashlib.sha256(body).hexdigest()!=issuer_receipt.get('body_sha256')
            or datetime.fromisoformat(issuer_receipt['received_at'])>now):
        raise ValueError('Original issuer receipt integrity or acquisition time invalid')
    issuer_rows,excluded=parse_common_dividends(body.decode('utf-8'))
    state=ResearchActionStore(store.path).actions_as_of(exchange='TWSE',symbol='2330',source=CASH_SOURCE,
        starts_on=date(2022,1,1),ends_on=date(2026,11,20),prediction_at=now)
    expected={(r['source_event_id'],r['ex_date'],Decimal(r['cash_dividend_twd_per_share'])) for r in issuer_rows}
    actual={(a.event_id,a.effective_date.isoformat(),a.cash_per_old_share) for a in state['actions']}
    ledger=ResearchActionStore(store.path).actions_as_of(exchange='TWSE',symbol='2330',source=CAPITAL_SOURCE,
        starts_on=date(2022,1,1),ends_on=date(2026,11,20),prediction_at=now)
    expected_capital={'tej-capital:'+event['reported_event_date'] for event in review['events']}
    capital_ok=({a.event_id for a in ledger['actions']}==expected_capital
        and all(a.kind=='issuer_share_count_change' and a.share_factor==1 and a.cash_per_old_share==0 for a in ledger['actions']))
    passed=review['source_scope_review_passed'] and expected==actual and len(expected)==19 and capital_ok
    report=dict(version='2330-reviewed-source-universe-v1',capital_review_sha256=digest(review),
        issuer_original_body_sha256=hashlib.sha256(body).hexdigest(),issuer_source_url='https://investor.tsmc.com/chinese/dividends',
        cash_events_reconciled=len(expected & actual),cash_ledger_extra=len(actual-expected),
        cash_ledger_missing=len(expected-actual),capital_ledger_matches_review=capital_ok,
        price_dates_reconciled=review['total_price_dates'],source_query_title=review['capital_query_title'],
        unknown_types_or_unmatched_changes=review['issues'],passed=passed,
        scope='issuer common-dividend list plus full-period capital-formation export reconciled to outstanding-share path',
        limitations=['Not a broker-fill certification','Completeness is relative to reviewed vendor/issuer source scopes',
                     'Thousand-share rounding retained, never applied to holder quantity','Independent legal-event-universe audit not claimed'])
    if execute:
        sha=digest(report)
        store.append_actions(coverages=[ActionCoverage('TWSE','2330',COMPOSITE_SOURCE,date(2022,1,1),date(2026,11,20),
            passed,sha,now,now,sha)])
        key='2330-composite-coverage-review-v1';token=store.claim_job(key,now=now,seconds=120)
        if token is None:raise ValueError('Composite review active')
        try:
            run=store.start_run(key,dict(review=report),now=now,lease_token=token)
            store.finish_run(run,now=now,result=dict(status='completed',coverage_complete=passed))
        finally:store.release_job(key,token)
    return report
