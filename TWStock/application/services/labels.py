"""Pure transformations only. These ratios follow market/services/holding_analysis.py."""

from decimal import Decimal


def fmt(n):
    return (
        format(Decimal(n).quantize(Decimal("0.01")), ".2f") if n is not None else None
    )


def indicators(bars):
    def mean(n):
        return (
            fmt(sum(row["close_price"] for row in bars[-n:]) / Decimal(n))
            if len(bars) >= n
            else None
        )

    volumes = sorted(x["volume"] for x in bars[-21:-1] if x["volume"] is not None)
    base = volumes[len(volumes) // 2] if volumes else None
    last = bars[-1] if bars else {}
    ref = bars[-6]["close_price"] if len(bars) >= 6 else None
    high = max(x["high_price"] for x in bars[-60:]) if len(bars) >= 20 else None
    return dict(
        ma5=mean(5),
        ma20=mean(20),
        five_day_return_pct=fmt((last["close_price"] / ref - 1) * 100) if ref else None,
        same_day_volume_ratio=fmt(Decimal(last["volume"]) / base)
        if base and ref and last["volume"] is not None
        else None,
        drawdown_pct=fmt((last["close_price"] / high - 1) * 100) if high else None,
    )


def bar(row):
    return {
        k: format(row[k + "_price"], "f") if row[k + "_price"] is not None else None
        for k in ("open", "high", "low", "close")
    }
