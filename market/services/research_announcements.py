"""Structure locally cached official announcements with the existing rules."""

import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from market.services import news_evidence
from market.services.research_news import NewsObservation


def analysis_version():
    digest = hashlib.sha256()
    for path in (
        Path(news_evidence.__file__),
        Path(news_evidence.__file__).parents[1] / "data" / "news_lexicon_v1.json",
    ):
        digest.update(path.read_bytes())
    return "announcement-baseline-v1." + digest.hexdigest()


def announcement_observation(announcement, *, observed_at, version):
    url = urlsplit(announcement.source_url)
    if (url.scheme != "https" or url.hostname != "mopsfin.twse.com.tw"
            or url.query or url.fragment or url.username or url.password):
        raise ValueError("Announcement source must be the official HTTPS feed")
    claim = news_evidence.classify_claim(announcement.description)
    claim = "corrected" if claim == "correction" else claim
    evidence = news_evidence.evidence_assessment(
        title=announcement.title, body=announcement.description, source_role="official",
        claim_status=claim, relation_status="direct",
    )
    level = {"強": "strong", "中": "medium", "弱": "weak", "不足": "insufficient"}[evidence["level"]]
    positive, negative = news_evidence.directional_signals(announcement.title, announcement.description)
    score = None
    if (claim not in {"denied", "rumour", "negotiating"}
            and level != "insufficient"
            and news_evidence.has_substantive_body(announcement.title, announcement.description)
            and bool(positive) != bool(negative)):
        score = max(positive or negative, key=lambda rule: abs(rule[1]))[1]
    evidence_hash = hashlib.sha256(announcement.description.encode()).hexdigest()
    fingerprint = hashlib.sha256(json.dumps({
        "evidence_sha256": evidence_hash, "claim": claim, "level": level,
        "score": score, "version": version, "published_at": announcement.published_at.isoformat(),
    }, sort_keys=True).encode()).hexdigest()
    observation = NewsObservation(
        announcement.exchange, announcement.symbol, announcement.event_key,
        announcement.event_key, "official-company-announcement", fingerprint,
        hashlib.sha256(announcement.source_url.encode()).hexdigest(), evidence_hash,
        announcement.published_at, observed_at, observed_at, "direct", claim, level, score, version,
    )
    observation.metadata()
    return observation
