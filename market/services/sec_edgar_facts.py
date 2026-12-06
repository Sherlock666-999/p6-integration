"""Allowlisted EDGAR submission facts. No exhibit text or sentiment is retained."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
from time import monotonic, sleep
from urllib.error import HTTPError

from market.providers.open_data import _retry_after_seconds


@dataclass(frozen=True)
class Issuer:
    name: str
    cik: str
    relationship: str
    evidence: str
    forms: tuple[str, ...] = ("8-K", "10-Q", "10-K")


ISSUERS = {
    "tsm": Issuer("TSMC", "0001046179", "adr_same_issuer",
                  "https://www.sec.gov/edgar/browse/?CIK=1046179", ("6-K", "20-F")),
    "nvda": Issuer("NVIDIA", "0001045810", "wafer_foundry_and_advanced_packaging",
                   "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm"),
    "amd": Issuer("AMD", "0000002488", "hpc_and_adaptive_soc_foundry",
                  "https://www.sec.gov/Archives/edgar/data/2488/000000248825000012/amd-20241228.htm"),
    "aapl": Issuer("Apple", "0000320193", "apple_silicon_foundry",
                   "https://www.apple.com/newsroom/2025/08/apple-increases-us-commitment-to-600-billion-usd-announces-ambitious-program/"),
    "avgo": Issuer("Broadcom", "0001730168", "front_end_wafer_foundry",
                   "https://www.sec.gov/Archives/edgar/data/1730168/000119312525044131/d886393dars.pdf"),
    "asml": Issuer("ASML", "0000937966", "lithography_equipment",
                   "https://www.investor.asml.com/news-releases/news-release-details/asml-and-tsmc-announce-initiative-pioneer-industry-transition-large-format-photomasks-high-na-euv",
                   ("6-K", "20-F")),
    "qcom": Issuer("Qualcomm", "0000804328", "digital_and_rf_foundry",
                   "https://www.sec.gov/Archives/edgar/data/804328/000080432825000085/qcom-20250928.htm"),
}

ITEMS = {"1.01": "material_agreement", "1.02": "agreement_termination",
         "2.01": "material_acquisition_or_disposition", "2.02": "results_of_operations",
         "2.05": "exit_or_disposal_costs", "2.06": "material_impairments",
         "4.02": "nonreliance_on_financial_statements", "1.05": "material_cybersecurity_incident"}


class EdgarAccess:
    """One worker slot for all issuers, with host-wide backoff on denial."""

    def __init__(self):
        self._next = 0.0
        self._blocked = 0.0

    def ready(self):
        return monotonic() >= self._blocked

    def request(self, request, source, state):
        if not self.ready():
            raise ValueError("edgar_host_backoff")
        sleep(max(0.0,self._next-monotonic()))
        self._next=monotonic()+0.30
        try:
            return request(source,state)
        except HTTPError as error:
            if error.code in {401,403,429}:
                raw=error.headers.get("Retry-After") if error.headers else None
                retry=_retry_after_seconds(raw,now=datetime.now(timezone.utc))
                self._blocked=monotonic()+max(600,retry or 0)
            raise


def approved_agent(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        with path.open(encoding="utf-8-sig") as handle:
            data = json.loads(handle.read(4097))
        name, contact = data["client_name"], data["contact_email"]
        if (data.get("authorized_for_sec") is True and re.fullmatch(r"[ -~]{2,100}", name)
                and name == name.strip() and "@" not in name
                and re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", contact)):
            return f"{name} {contact}"
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return None


def parse_submissions(key, body, received):
    issuer = ISSUERS[key.removeprefix("edgar-")]
    data = json.loads(body)
    if str(int(data["cik"])).zfill(10) != issuer.cik:
        raise ValueError("unexpected_edgar_issuer")
    recent = data["filings"]["recent"]
    columns = [recent[k] for k in ("accessionNumber", "form", "acceptanceDateTime", "reportDate",
                                  "items", "primaryDocument", "primaryDocDescription")]
    if not all(isinstance(column, list) and len(column) == len(columns[0]) for column in columns):
        raise ValueError("invalid_edgar_columns")
    for accession, form, acceptance, period, items, document, description in zip(*columns):
        if not isinstance(form,str):
            raise ValueError("invalid_edgar_form")
        root_form = form.removesuffix("/A")
        if root_form not in issuer.forms:
            continue
        if not all(isinstance(value,str) for value in (accession,acceptance,period,items,document,description)):
            raise ValueError("invalid_edgar_metadata")
        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession):
            raise ValueError("invalid_edgar_accession")
        accepted = datetime.fromisoformat(acceptance.replace("Z", "+00:00"))
        if accepted.utcoffset() is None:
            raise ValueError("invalid_edgar_acceptance_clock")
        # The SEC field is acceptance, not publication. Future or old records
        # cannot create a new observation during the initial enrollment.
        if not received - timedelta(days=7) <= accepted <= received:
            continue
        categories = sorted({ITEMS[item.strip()] for item in items.split(",") if item.strip() in ITEMS})
        if root_form in {"10-Q", "10-K", "20-F"}:
            categories.append("periodic_financial_report")
        elif root_form == "6-K":
            # Official metadata gives useful release classifications when it
            # names the subject. An unlabelled cover form remains metadata.
            label = f"{description} {document}".casefold()
            if re.search(r"revenue|營收", label) and key == "edgar-tsm":
                categories.append("issuer_revenue_release")
            elif re.search(r"financial statement|quarterlyfilings|tsm-fsx", label):
                categories.append("issuer_financial_report")
        if root_form == "8-K" and not categories and form == root_form:
            continue
        if period:
            period = date.fromisoformat(period).isoformat()
        ican = str(int(issuer.cik))
        url = f"https://www.sec.gov/Archives/edgar/data/{ican}/{accession.replace('-', '')}/{accession}-index.html"
        yield dict(cik=issuer.cik, issuer=issuer.name, accession=accession, form=form,
                   categories=categories, report_period=period or None, sec_accepted_at=accepted.isoformat(),
                   publication_clock="not_provided_by_submissions_api", url=url,
                   relationship=issuer.relationship, relationship_evidence=issuer.evidence,
                   amendment=form!=root_form)
