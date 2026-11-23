"""Preserve the current public company directory in a separate research journal."""

from collections import Counter
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone

from market.models import CompanyProfile,Instrument
from market.management.commands.sync_company_profiles import SOURCES
from market.services.research_companies import CompanyObservation,ResearchCompanyStore
from market.services.research_total_return import TAIPEI


class Command(BaseCommand):
    help="Archive cached ordinary-stock directory from now; no fetches or MySQL updates."

    def add_arguments(self,parser):
        parser.add_argument("--archive",type=Path,required=True)
        parser.add_argument("--symbols",nargs="+")
        mode=parser.add_mutually_exclusive_group()
        mode.add_argument("--execute",action="store_true")
        mode.add_argument("--dry-run",action="store_true")

    def handle(self,*args,**options):
        now=timezone.now()
        query=Instrument.objects.filter(asset_type="ordinary_stock")
        if options["symbols"]:
            query=query.filter(symbol__in=options["symbols"])
        instruments=list(query)
        if len(instruments)>10000:
            raise CommandError("Company journal batch exceeds 10,000 records")
        profiles={(row.exchange,row.symbol):row for row in CompanyProfile.objects.all()}
        observations=[]
        skipped=Counter()
        for instrument in instruments:
            profile=profiles.get((instrument.exchange,instrument.symbol))
            if profile and (profile.updated_at>now or (profile.data_date and profile.data_date>now.astimezone(TAIPEI).date())):
                skipped["directory_date_or_observation_in_future"]+=1
                continue
            aliases={instrument.name}
            if profile:
                aliases.update((profile.short_name,profile.full_name,profile.english_alias))
            identity=dict(exchange=instrument.exchange,symbol=instrument.symbol,name=instrument.name,
                aliases=tuple(sorted(value for value in aliases if value)),industry_code=profile.industry_code if profile else "",
                active=instrument.active,currency=instrument.currency,lot_size=instrument.lot_size,
                source=SOURCES[instrument.exchange] if profile else "cached-instrument-without-official-profile",
                source_date=profile.data_date if profile else None)
            digest=sha256(json.dumps(identity,sort_keys=True,default=str).encode()).hexdigest()
            observations.append(CompanyObservation(**identity,first_seen_at=now,available_at=now,revision=digest))
        inserted=0
        if options["execute"]:
            store=ResearchCompanyStore(options["archive"])
            store.initialize()
            revised=[]
            for item in observations:
                prior=store.company_as_of(exchange=item.exchange,symbol=item.symbol,prediction_at=now)
                if prior:
                    metadata=item.metadata()
                    changed=any(prior[key]!=metadata[key] for key in metadata if key not in {"first_seen_at","available_at","revision"})
                    item=replace(item,revision=item.revision+"."+sha256(prior["revision"].encode()).hexdigest() if changed else prior["revision"])
                revised.append(item)
            inserted=store.append_companies(revised)
        self.stdout.write(json.dumps({"mode":"archived" if options["execute"] else "dry_run","observed_at":now.isoformat(),
            "records":len(observations),"inserted":inserted,"skipped":dict(skipped),
            "by_exchange":dict(Counter(item.exchange for item in observations)),
            "inactive_records":sum(not item.active for item in observations),"source_calls":0,"mysql_writes":0,
            "availability":"actual_research_observation_not_source_calendar_date"}))
