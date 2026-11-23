"""Archive cached publisher identifiers and permitted derived facts; no fetches."""

from collections import Counter
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from market.models import CompanyAnnouncement, CompanyProfile, GlobalNewsArticle, Instrument, YahooStockNewsArticle
from market.services.news_analysis import PROFILES
from market.services.research_announcements import announcement_observation
from market.services.research_news import ResearchNewsStore
from market.services.research_news_import import (
    CachedArticle, CompanyIdentity, analysis_permission, cached_observation, canonical_resource,
    evidence_identity, revision_against_prior, version,
)
from market.services.yahoo_stock_news import EXTRA_ALIASES


class Command(BaseCommand):
    help = "Plan/archive cached official, global and Yahoo news to isolated SQLite; no source or MySQL writes."

    def add_arguments(self, parser):
        parser.add_argument("--archive", type=Path, required=True)
        parser.add_argument("--exchange", choices=["TWSE", "TPEX"], required=True)
        parser.add_argument("--symbols", nargs="+", required=True)
        parser.add_argument("--days", type=int, choices=range(1, 31), default=7)
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--execute", action="store_true")
        mode.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        symbols = set(options["symbols"])
        if not 1 <= len(symbols) <= 50:
            raise CommandError("Cached news batches support 1..50 explicit stocks")
        current = timezone.now()
        earliest = current - timedelta(days=options["days"])
        instruments = list(Instrument.objects.filter(exchange=options["exchange"], symbol__in=symbols,
            active=True, asset_type="ordinary_stock"))
        if {row.symbol for row in instruments} != symbols:
            raise CommandError("Unknown or unsupported stock in cached research news batch")
        profiles = {(row.exchange, row.symbol): row for row in CompanyProfile.objects.filter(
            exchange=options["exchange"], symbol__in=symbols)}
        universe = set()
        directory_evidence = list(CompanyProfile.objects.all().values_list("short_name", "full_name", "english_alias"))
        for row in directory_evidence:
            universe.update(value for value in row if value)
        for aliases in EXTRA_ALIASES.values():
            universe.update(aliases)
        for profile in PROFILES.values():
            universe.update(profile.aliases)
        companies = {}
        for instrument in instruments:
            profile = profiles.get((instrument.exchange, instrument.symbol))
            aliases = {instrument.name, *EXTRA_ALIASES.get(instrument.symbol, ())}
            if profile:
                aliases.update((profile.full_name, profile.short_name, profile.english_alias))
            if instrument.symbol in PROFILES:
                aliases.update(PROFILES[instrument.symbol].aliases)
            aliases = tuple(sorted(value for value in aliases if value))
            companies[instrument.symbol] = CompanyIdentity(instrument.exchange, instrument.symbol,
                instrument.name, aliases, profile.industry_code if profile else "")
        observations, identities = [], []
        policies, errors, source_counts = Counter(), Counter(), Counter()
        analysis_version = version()
        analysis_version += ".directory-" + sha256(json.dumps(
            {"companies": sorted(directory_evidence), "all_aliases": sorted(universe)}, sort_keys=True).encode()).hexdigest()
        company_versions = {symbol: analysis_version + ".company-" + sha256(json.dumps(
            [company.exchange, company.symbol, company.name, company.aliases, company.industry_code]).encode()).hexdigest()
            for symbol, company in companies.items()}
        for announcement in CompanyAnnouncement.objects.filter(exchange=options["exchange"], symbol__in=symbols,
            published_at__gte=earliest, published_at__lte=current).order_by("published_at", "pk"):
            if announcement.first_seen_at > current:
                errors["announcement_future_cache_timestamp"] += 1
                continue
            observation = announcement_observation(announcement, observed_at=current, version=company_versions[announcement.symbol])
            observations.append(observation)
            identity = evidence_identity(observation, announcement.title, announcement.description, observed_at=current)
            if identity:
                identities.append(identity)
            source_counts["official-company-announcement"] += 1
            policies["government-open-data-existing-announcement-analysis"] += 1
        # Metadata-only Yahoo import intentionally does not load summary, title or saved score.
        for row in YahooStockNewsArticle.objects.filter(instrument__in=instruments,
            published_at__gte=earliest, published_at__lte=current).select_related("instrument").only(
                "instrument__symbol", "instrument__exchange", "item_key", "original_url", "published_at", "first_seen_at", "fetched_at"):
            if max(row.first_seen_at, row.fetched_at) > current:
                errors["yahoo_future_cache_timestamp"] += 1
                continue
            article = CachedArticle("yahoo-stock-rss", row.item_key, row.original_url, "", "", row.published_at)
            try:
                observation, linked, policy = cached_observation(article, companies[row.instrument.symbol],
                    observed_at=current, analysis_version=company_versions[row.instrument.symbol], all_company_aliases=tuple(universe))
            except ValueError:
                errors["yahoo_invalid_cached_metadata"] += 1
                continue
            observations.append(observation)
            identities.extend(linked)
            policies[policy] += 1
            source_counts[article.source_key] += 1
        global_rows = GlobalNewsArticle.objects.filter(
            Q(published_at__gte=earliest, published_at__lte=current) |
            Q(published_at__isnull=True, event__published_at__gte=earliest, event__published_at__lte=current)
        ).select_related("event").defer("source_text").order_by("pk")
        for row in global_rows:
            if row.fetched_at > current:
                errors["global_future_cache_timestamp"] += 1
                continue
            try:
                url = canonical_resource(row.original_url)
                permitted, _policy = analysis_permission(row.source_key, url)
            except ValueError:
                errors["global_invalid_cached_metadata"] += 1
                continue
            article = CachedArticle(row.source_key, row.url_sha256, url, row.title,
                                    row.source_text if permitted else "", row.published_at or row.event.published_at)
            for company in companies.values():
                observation, linked, policy = cached_observation(article, company, observed_at=current,
                    analysis_version=company_versions[company.symbol], all_company_aliases=tuple(universe))
                observations.append(observation)
                identities.extend(linked)
                policies[policy] += 1
                source_counts[article.source_key] += 1
        if len(observations) > 10_000:
            raise CommandError("Cached research batch exceeds 10,000 observations; narrow stock/date scope")
        inserted = 0
        if options["execute"]:
            store = ResearchNewsStore(options["archive"])
            store.initialize()
            prior = {}
            for symbol in symbols:
                for row in store.news_as_of(exchange=options["exchange"], symbol=symbol, prediction_at=current, resolve_stories=False):
                    prior[(symbol, row["event_id"], row["source"])] = row
            observations = [revision_against_prior(item, prior.get((item.symbol, item.event_id, item.source))) for item in observations]
            inserted = store.append_news(observations, identities=identities)
        self.stdout.write(json.dumps({"mode": "archived" if options["execute"] else "dry_run",
            "observed_at": current.isoformat(), "symbols": sorted(symbols), "events": len(observations),
            "inserted": inserted, "identities": len(identities), "source_counts": dict(source_counts),
            "analysis_policies": dict(policies), "skipped": dict(errors),
            "directional_observations": sum(item.baseline_score is not None for item in observations),
            "analysis_version": analysis_version, "article_text_persisted": False,
            "historical_availability": "research_acquisition_now_not_backdated_cache_publication"}))
