from datetime import date

import pytest

from market.management.commands.sync_company_profiles import parse_rows, roc_date


def test_official_csv_is_decoded_and_validated():
    csv = "出表日期,公司代號,公司名稱,公司簡稱,產業別,英文簡稱\n1151117,2603,長榮海運股份有限公司,長榮,15,EMC\n"
    row = parse_rows(csv.encode("cp950"))[0]
    assert row["公司代號"] == "2603"
    assert row["公司簡稱"] == "長榮"
    assert roc_date(row["出表日期"]) == date(2026, 11, 17)


def test_invalid_feed_and_dates_are_rejected():
    with pytest.raises(ValueError):
        parse_rows(b"error,detail\nno,data\n")
    assert roc_date("1151332") is None
    assert roc_date("not-date") is None
