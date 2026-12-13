from datetime import date, timedelta
from decimal import Decimal

import pytest

from market.services.research_long_price_candidate import _feature, _ridge


def test_close_feature_hash_covers_every_session_and_uses_raw_close_ratio():
    start = date(2024, 1, 1)
    days = [start + timedelta(days=i) for i in range(61)]
    prices = {day: {"close": Decimal(100 + i), "receipt_sha256": str(i)}
              for i, day in enumerate(days)}
    first = _feature(days[-1], days, prices.__getitem__)
    assert first["close_momentum_60"] == "0.6"
    prices[days[10]]["receipt_sha256"] = "revised"
    second = _feature(days[-1], days, prices.__getitem__)
    assert second["close_momentum_60"] == first["close_momentum_60"]
    assert second["source_window_sha256"] != first["source_window_sha256"]
    with pytest.raises(ValueError, match="trading dates"):
        _feature(days[-2], days, prices.__getitem__)
    with pytest.raises(ValueError, match="trading dates"):
        _feature(days[-1], days[1:], prices.__getitem__)


def test_price_candidate_ridge_keeps_intercept_unpenalized():
    result = _ridge([-1.0, 0.0, 1.0], [1.0, 3.0, 5.0])
    assert result == {"intercept": 3.0, "coefficient": pytest.approx(4 / 3)}
