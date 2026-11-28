from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path

import pytest

from market.services.research_long_cohort_audit import _benchmark_receipt, _label_day, _verified_receipt
from market.services.research_return_evidence import fugle_total_return_url


def test_historical_publication_does_not_replace_receipt_clock(tmp_path):
    body = b"retained source response"
    (tmp_path / "source.pdf").write_bytes(body)
    receipt = dict(file="source.pdf", url="https://www.twse.com.tw/notice.pdf",
                   retrieved_at="2026-11-28T12:00:00+08:00", sha256=sha256(body).hexdigest())
    result = _verified_receipt(tmp_path, receipt, host="www.twse.com.tw", published_on="2024-07-23")
    assert result["published_on"] == "2024-07-23"
    assert result["retrieved_at"] == receipt["retrieved_at"]
    (tmp_path / "source.pdf").write_bytes(b"modified response")
    with pytest.raises(ValueError, match="SHA mismatch"):
        _verified_receipt(tmp_path, receipt, host="www.twse.com.tw", published_on="2024-07-23")


@pytest.mark.parametrize("filename,url", [
    (Path("..").joinpath("source.pdf").as_posix(), "https://www.twse.com.tw/notice.pdf"),
    ("source.pdf", "https://www.twse.com.tw.example.org/notice.pdf"),
    ("source.pdf", "https://www.twse.com.tw:8443/notice.pdf"),
])
def test_receipt_must_be_local_to_evidence_and_from_official_origin(tmp_path, filename, url):
    receipt = dict(file=filename, url=url, retrieved_at="2026-11-28T12:00:00+08:00", sha256="a" * 64)
    with pytest.raises(ValueError):
        _verified_receipt(tmp_path, receipt, host="www.twse.com.tw", published_on="2024-07-23")


def test_label_scope_uses_taipei_session_date():
    label = {"signal_at": datetime.fromisoformat("2024-04-29T16:00:00+00:00").isoformat()}
    assert _label_day(label) == date(2024, 4, 30)


def test_benchmark_receipt_is_bound_to_actual_arrival_and_body(tmp_path):
    day = date(2023, 5, 23)
    folder = tmp_path / "training-anchors"
    folder.mkdir()
    body = json.dumps(dict(symbol="IR0001", exchange="TWSE", market="TSE", type="INDEX", timeframe="1", sort="asc",
        data=[dict(date=f"2023-05-23T{clock}:00+08:00", open=100, high=101, low=99, close=100)
              for clock in ("09:00", "13:30")])).encode()
    body_file = folder / "20230523-fugle-ir0001.body"
    body_file.write_bytes(body)
    receipt_file = folder / "20230523-fugle-ir0001-http.json"
    receipt = dict(day=day.isoformat(), source_url=fugle_total_return_url(day), http_status=200,
                   body_sha256=sha256(body).hexdigest(), received_at="2026-11-28T12:00:00+08:00")
    receipt_file.write_text(json.dumps(receipt), encoding="utf-8")
    assert _benchmark_receipt(tmp_path, day)["first_seen_at"].startswith("2026-11-28")
    body_file.write_bytes(body + b" ")
    with pytest.raises(ValueError, match="SHA mismatch"):
        _benchmark_receipt(tmp_path, day)
