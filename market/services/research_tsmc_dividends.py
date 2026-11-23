"""TSMC common-share cash dividends, appended to the existing action ledger.

No HTTP/ORM here. Final distributions are outcome evidence, never automatically
backdated to the earlier board's rounded, prospective announcement.
"""
from datetime import date,datetime,timezone
from decimal import Decimal
from html.parser import HTMLParser
import hashlib,json,re
from urllib.parse import urljoin,urlsplit

from market.services.research_corporate_actions import CorporateAction

SOURCE='TSMC_OFFICIAL_COMMON_DIVIDENDS'
VERSION='tsmc-common-cash-exdate-v1'
URL='https://investor.tsmc.com/chinese/dividends'


class SourceHTML(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True)
        self.tables=[];self.table=None;self.row=None;self.cell=None;self.caption=False
        self.links=[];self.anchor=None
        self.feed(text)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=='table':self.table={'caption':'','rows':[]}
        elif tag=='caption':self.caption=True
        elif tag=='tr' and self.table is not None:self.row=[]
        elif tag in ('td','th') and self.row is not None:self.cell=''
        elif tag=='a':self.anchor=[attrs.get('href',''),'']
    def handle_data(self,data):
        if self.caption and self.table is not None:self.table['caption']+=data
        if self.cell is not None:self.cell+=data
        if self.anchor is not None:self.anchor[1]+=data
    def handle_endtag(self,tag):
        if tag=='caption':self.caption=False
        elif tag in ('td','th') and self.cell is not None:
            self.row.append(' '.join(self.cell.split()));self.cell=None
        elif tag=='tr' and self.row is not None:
            self.table['rows'].append(self.row);self.row=None
        elif tag=='table' and self.table is not None:self.tables.append(self.table);self.table=None
        elif tag=='a' and self.anchor is not None:self.links.append(tuple(self.anchor));self.anchor=None


def parse_common_dividends(text,*,since=date(2022,1,1),until=date(2026,11,20)):
    parsed=SourceHTML(text)
    tables=[t for t in parsed.tables if 'PER COMMON SHARE' in t['caption'].upper()]
    if len(tables)!=1:raise ValueError('One explicitly common-share table required; ADS never fallback')
    table=tables[0];header=table['rows'][0]
    if len(header)!=7 or not all(value in ' '.join(header) for value in ('期間','現金股利','除權息交易日','配息基準日','現金股利交付日')):
        raise ValueError('Official dividend schema changed')
    records=[];excluded=[];seen=set()
    for row in table['rows'][1:]:
        if len(row)!=7:raise ValueError('Malformed common-share row')
        period,shares,cash,ex,record,payment,_=row
        if not re.fullmatch('[1-4]Q[0-9]{2}',period):continue
        ex_date=date.fromisoformat(ex.replace('/','-'))
        if not since<=ex_date<=until:
            excluded.append(dict(period=period,ex_date=ex_date.isoformat()));continue
        if shares!='-' or re.fullmatch(r'NT\$[0-9]+(?:\.[0-9]+)?',cash) is None:
            raise ValueError('Only common TWD cash dividend supported in this import')
        if period in seen:raise ValueError('Duplicate official period')
        seen.add(period)
        amount=cash.removeprefix('NT$')
        record_date=date.fromisoformat(record.replace('/','-'))
        payment_date=date.fromisoformat(payment.replace('/','-'))
        if not ex_date<record_date<=payment_date or not Decimal(amount)>0:
            raise ValueError('Dividend chronology or amount invalid')
        records.append(dict(exchange='TWSE',symbol='2330',security_type='ordinary_stock',currency='TWD',
            period=period,ex_date=ex_date.isoformat(),cash_dividend_twd_per_share=amount,
            record_date=record_date.isoformat(),payment_date=payment_date.isoformat(),
            source_event_id='tsmc-common:'+period.lower(),source_url=URL,
            event_url=urljoin(URL+'/',period.lower())))
    return sorted(records,key=lambda row:row['ex_date']),excluded


def import_verified_dividends(store,records,receipt,*,announcements=None,execute=False,now=None):
    now=now or datetime.now(timezone.utc);announcements=announcements or {}
    received=datetime.fromisoformat(receipt['received_at'])
    if (receipt.get('source_url')!=URL or receipt.get('http_status')!=200
            or not re.fullmatch('[0-9a-f]{64}',receipt['body_sha256'])
            or received.utcoffset() is None or now.utcoffset() is None or received>now):
        raise ValueError('Verified actual official acquisition required')
    actions=[];details=[];seen=set()
    for row in records:
        if (row['exchange'],row['symbol'],row['security_type'],row['currency'])!=('TWSE','2330','ordinary_stock','TWD'):
            raise ValueError('Only TWSE 2330 ordinary TWD dividends in this scope')
        ex=date.fromisoformat(row['ex_date']);record=date.fromisoformat(row['record_date']);pay=date.fromisoformat(row['payment_date'])
        if not date(2022,1,1)<=ex<=date(2026,11,20) or not ex<record<=pay:
            raise ValueError('Out-of-scope or invalid realized dividend dates')
        identity=(row['symbol'],'cash_dividend',row['ex_date'],row['source_event_id'])
        if (type(row['cash_dividend_twd_per_share']) is not str
                or re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',row['cash_dividend_twd_per_share']) is None
                or row['source_event_id']!='tsmc-common:'+row['period'].lower()
                or row['source_url']!=URL):
            raise ValueError('Exact decimal text and stable issuer event identity required')
        if identity in seen:raise ValueError('Duplicate economic dividend')
        seen.add(identity)
        ann=announcements.get(row['period'])
        if ann:
            parsed=urlsplit(ann['source_url'])
            if (parsed.scheme!='https' or parsed.netloc!='pr.tsmc.com'
                    or date.fromisoformat(ann['published_on'])>ex
                    or ann.get('precision')!='date_only'
                    or re.fullmatch('[a-f0-9]{64}',ann.get('body_sha256','')) is None
                    or datetime.fromisoformat(ann['retrieved_at']).utcoffset() is None
                    or datetime.fromisoformat(ann['retrieved_at'])>now):
                raise ValueError('Unverified board evidence')
        # A historical date-only board release never establishes the final
        # fractional distribution's historical timestamp or original receipt.
        payload=dict(row,version=VERSION,source_body_sha256=receipt['body_sha256'],
            retrieved_at=receipt['received_at'],board_evidence=ann,
            final_amount_pit_verified=False,announcement_time_precision='date_only' if ann else 'unknown',
            settlement_contract='short-total-return-raw-cash-v2',
            distribution_policy='gross_cash_entitlement_on_ex_date_not_reinvested_personal_tax_unmodeled')
        # Receipt clock is provenance, not a change in economic content.
        semantic={k:v for k,v in payload.items() if k not in ('retrieved_at','source_body_sha256')}
        if ann:semantic['board_evidence']={k:v for k,v in ann.items() if k!='retrieved_at'}
        revision=hashlib.sha256(json.dumps(semantic,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        actions.append(CorporateAction('TWSE','2330',SOURCE,row['source_event_id'],ex,'cash_dividend',
            Decimal(1),Decimal(row['cash_dividend_twd_per_share']),None,now,now,revision))
        details.append((revision,payload))
    if not execute:return dict(status='dry_run',would_import=len(actions),actions=0)
    store.initialize()
    # Additional provenance stays in the existing job journal. No second action
    # ledger or production migration is introduced.
    key='tsmc-common-dividends:'+hashlib.sha256(json.dumps([a.revision for a in actions]).encode()).hexdigest()
    if store.checkpoint(key):return dict(status='already_complete',actions=0,events=len(actions))
    token=store.claim_job(key,now=now,seconds=120)
    if not token:return dict(status='busy',actions=0)
    try:
        run=store.start_run(key,dict(version=VERSION,details=[dict(revision=r,payload=p) for r,p in details]),now=now,lease_token=token)
        inserted=store.append_actions(actions)
        # Finalize receipt journal/cursor after immutable action appends. A crash
        # here is safe to resume: append_actions is revision-idempotent.
        store.append([],job_key=key,expected_checkpoint=None,checkpoint='1',lease_token=token,
            now=now,run_id=run,run_result=dict(inserted,events=len(actions)))
        return dict(status='committed',**inserted,events=len(actions),run_id=run)
    finally:store.release_job(key,token)
