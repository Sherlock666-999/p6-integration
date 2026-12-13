"""Explicit counterparty links from licensed official announcement text."""
import re
import unicodedata

from market.services.news_intelligence_sources import COMPANY_ALIASES

TRANSMISSION = re.compile(r"供貨|供應|採購|訂單|代工|製程合作|產能合作|委託製造|supply agreement|purchase order|foundry agreement",re.I)
UNCERTAIN = re.compile(r"傳聞|尚未|未曾|否認|不實|澄清|rumou?r|denies|not signed",re.I)


def _explicit_link(text,alias):
    name=re.escape(alias)
    if alias.isascii():
        name=r"(?<![a-z0-9])"+name+r"(?![a-z0-9])"
    conduit=TRANSMISSION.pattern
    pattern=rf"(?:與|向|為|由|對|和)\s*{name}.{{0,18}}(?:{conduit})|(?:{conduit}).{{0,14}}(?:與|向|給|自|with\s+|from\s+|to\s+)\s*{name}"
    return re.search(pattern,text,re.I)


def disclosed_counterparties(market,symbol,body):
    """An alias and an explicit transmission mechanism must share a clause."""
    clauses=re.split(r"[。；;\n]",unicodedata.normalize("NFKC",body))
    for (target_market,target_symbol),aliases in COMPANY_ALIASES.items():
        if (market,symbol)==(target_market,target_symbol):
            continue
        for clause in clauses:
            mechanism=TRANSMISSION.search(clause)
            if mechanism and not UNCERTAIN.search(clause) and any(_explicit_link(clause,a) for a in aliases):
                yield target_market,target_symbol,mechanism[0]
                break
