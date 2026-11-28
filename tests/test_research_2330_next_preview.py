from datetime import datetime, timezone
import json

from market.services.research_2330_next_preview import SCHEMA, read_preview
from market.services.research_shadow_models import sha


def test_preview_visible_only_after_creation_and_before_open(tmp_path):
    record = dict(schema=SCHEMA, exchange="TWSE", symbol="2330", target_date="2026-11-30",
                  research_only=True, servable=False, source_cutoff="2026-11-27T15:50:00.000000+00:00",
                  created_at="2026-11-28T05:00:00.000000+00:00", expires_at="2026-11-30T01:00:00.000000+00:00")
    path = tmp_path / "v3-next-session-preview-2026-11-30.json"
    path.write_text(json.dumps(dict(record, document_sha256=sha(record))), encoding="utf-8")
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 4, tzinfo=timezone.utc)) is None
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 6, tzinfo=timezone.utc)) == record
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 1, tzinfo=timezone.utc)) is None
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 30, 1, tzinfo=timezone.utc), show_on_target_date=True) == record
    assert read_preview(tmp_path, as_of=datetime(2026, 12, 1, 1, tzinfo=timezone.utc), show_on_target_date=True) is None
    path.write_text(json.dumps(dict(record, servable=True, document_sha256=sha(record))), encoding="utf-8")
    assert read_preview(tmp_path, as_of=datetime(2026, 11, 28, 6, tzinfo=timezone.utc)) is None
