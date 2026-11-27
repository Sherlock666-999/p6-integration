"""Structure cached news without fetching or retaining publisher article text."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from market.services import news_evidence, news_analysis
from market.services.research_news import NewsObservation
from market.services.research_news_links import NewsIdentity
from market.services.stock_industries import INDUSTRIES


TAIPEI = timezone(timedelta(hours=8))
POLICY_VERSION = "cached-news-rights-20261120-v2-stable-directory"


def canonical_resource(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.hostname in {"localhost", "127.0.0.1", "::1"} or parts.port not in {None, 443}):
        raise ValueError("cached news requires a public HTTPS source URL")
    ignored = {"guccounter", "guce_referrer", "guce_referrer_sig", "fbclid", "gclid"}
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
             if not key.casefold().startswith("utm_") and key.casefold() not in ignored]
    if any(key.casefold() in {"token", "api_key", "apikey", "password", "authorization"} for key, _ in query):
        raise ValueError("credential-bearing source URL is not research metadata")
    return urlunsplit(("https", parts.hostname.lower(), parts.path or "/", urlencode(query), ""))


def _hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def version():
    digest = hashlib.sha256(POLICY_VERSION.encode())
    for path in (Path(__file__), Path(news_evidence.__file__), Path(news_analysis.__file__),
                 Path(__file__).with_name("stock_industries.py"),
                 Path(__file__).parents[1] / "data" / "news_lexicon_v1.json"):
        digest.update(path.read_bytes())
    return "cached-news-baseline-v1." + digest.hexdigest()


@dataclass(frozen=True)
class CompanyIdentity:
    exchange: str
    symbol: str
    name: str
    aliases: tuple[str, ...]
    industry_code: str


@dataclass(frozen=True)
class CachedArticle:
    source_key: str
    source_event_id: str
    original_url: str
    title: str
    body: str
    published_at: datetime | None


def analysis_permission(source_key, url):
    parts = urlsplit(url)
    host, path = parts.hostname, parts.path
    if source_key == "federal-reserve" and host in {"www.federalreserve.gov", "federalreserve.gov"} and path.startswith("/newsevents/pressreleases/"):
        return True, "fed-original-release-public-domain-subject-to-notices"
    if source_key == "ecb" and host in {"www.ecb.europa.eu", "ecb.europa.eu"} and path.startswith("/press/pr/date/"):
        return True, "ecb-original-release-attribution-derived-analysis-labelled"
    return False, "metadata-only-analysis-rights-not-established"


def resource_identity(observation, url, *, observed_at):
    parts = urlsplit(url)
    # A shared feed, homepage or section is not an individual event identifier.
    basename = parts.path.rsplit("/", 1)[-1].casefold()
    if (parts.path in {"", "/"} or basename in {"news", "press", "index.html", "index.htm", "default.aspx", "whatsnew.html"}
        or any(part in parts.path.casefold() for part in
        (".csv", ".json", "/rss", "/feeds/"))):
        return None
    return NewsIdentity(observation.exchange, observation.symbol, observation.event_id, observation.source,
                        "original_resource", _hash(url), observed_at)


def evidence_identity(observation, title, body, *, observed_at):
    if observation.published_at is None or not news_evidence.has_substantive_body(title, body):
        return None
    normalized = news_evidence.body_without_headline(title, body)
    if len(normalized) < 40:
        return None
    signature = json.dumps({"publication_day_taipei": observation.published_at.astimezone(TAIPEI).date().isoformat(),
                            "evidence": normalized}, sort_keys=True)
    return NewsIdentity(observation.exchange, observation.symbol, observation.event_id, observation.source,
                        "substantive_evidence", _hash(signature), observed_at)


def cached_observation(article, company, *, observed_at, analysis_version, all_company_aliases):
    if not isinstance(article.source_event_id, str) or not article.source_event_id.strip():
        raise ValueError("cached news requires its original source event identity")
    url = canonical_resource(article.original_url)
    allowed, policy = analysis_permission(article.source_key, url)
    relation, claim, level, score = "background", "unknown", "insufficient", None
    if article.source_key == "yahoo-stock-rss":
        relation = "insufficient"  # A symbol-specific feed is not proof of article-body company attribution.
    if allowed:
        body = article.body
        claim = news_evidence.classify_claim(body)
        claim = "corrected" if claim == "correction" else claim
        matched = news_analysis._matched_company_alias(body, company.aliases, all_company_aliases)
        industry = INDUSTRIES.get(company.industry_code)
        if matched:
            relation = "direct"
        elif industry and any(term.casefold() in body.casefold() for term in industry[1]):
            relation = "industry"
        if news_evidence.has_substantive_body(article.title, body):
            grade = news_evidence.evidence_assessment(title=article.title, body=body, source_role="official",
                claim_status="correction" if claim == "corrected" else claim, relation_status=relation)
            level = {"強": "strong", "中": "medium", "弱": "weak", "不足": "insufficient"}[grade["level"]]
            positive, negative = news_evidence.directional_signals(article.title, body)
            if (relation == "direct" and level in {"strong", "medium"} and claim not in
                {"rumour", "denied", "negotiating", "unknown", "retracted"} and bool(positive) != bool(negative)):
                score = max(positive or negative, key=lambda rule: abs(rule[1]))[1]
        evidence_hash = _hash(body)
    else:
        evidence_hash = _hash("metadata-only:" + url)
    event_id = _hash(article.source_event_id)
    source = "cached:" + article.source_key
    fingerprint = _hash(json.dumps({"evidence": evidence_hash, "publication": article.published_at.isoformat() if article.published_at else None,
        "relation": relation, "claim": claim, "level": level, "score": score,
        "version": analysis_version, "policy": policy, "url": url}, sort_keys=True))
    observation = NewsObservation(company.exchange, company.symbol, event_id, source + ":" + event_id,
        source, fingerprint, _hash(url), evidence_hash, article.published_at, observed_at, observed_at,
        relation, claim, level, score, analysis_version + ":" + policy)
    observation.metadata()
    identities = []
    resource = resource_identity(observation, url, observed_at=observed_at)
    if resource:
        identities.append(resource)
    if allowed:
        evidence = evidence_identity(observation, article.title, article.body, observed_at=observed_at)
        if evidence:
            identities.append(evidence)
    return observation, identities, policy


def revision_against_prior(observation, prior):
    if prior is None:
        return observation
    metadata = observation.metadata()
    keys = ("evidence_sha256", "analysis_version", "claim_status", "evidence_level", "baseline_score",
            "published_at", "source_url_sha256", "relation", "event_topics")
    unchanged = all(prior.get(key) == metadata.get(key) for key in keys)
    return replace(observation, revision=prior["revision"] if unchanged else
                   observation.revision + "." + _hash(prior["revision"]))
