from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from market.services.company_announcements import event_time, parse_announcements


def test_daily_official_csv_and_taipei_announcement_time():
    data = ("公司代號,公司名稱,主旨,發言日期,發言時間,說明\n"
            "2603,長榮,公告重大訊息,1151117,70004,說明\n").encode("utf-8-sig")
    row = parse_announcements(data)[0]
    assert row["公司代號"] == "2603"
    assert event_time(row) == datetime(2026, 11, 17, 7, 0, 4, tzinfo=ZoneInfo("Asia/Taipei"))


def test_invalid_csv_and_announcement_time_are_not_interpreted():
    with pytest.raises(ValueError):
        parse_announcements(b"error,reason\nno,data\n")
    assert event_time({"發言日期": "1151117", "發言時間": "250001"}) is None
