# FINAL ALPHA V1

This directory contains the frozen one-pass four-stock predictability study.
The run reads existing local cache files and the local MySQL database through
the dedicated reader account in read-only mode. It does not refresh data or
write to the production database.

Run from the `TWStock` project directory:

```powershell
.\.venv\Scripts\python.exe research\alpha-v1\run.py
.\.venv\Scripts\python.exe research\alpha-v1\strategy.py
```

`run.py` writes aggregate prediction, calibration, feature, and coverage
evidence to `results.json`. `strategy.py` writes the P0–P3 and opening baseline
replay to `strategy-results.json`. Both outputs are sanitized aggregates and
are labeled `historical_reconstructed_development`; neither is a true blind
test or prospective performance record.

The 2026 minute sample is a separate complete-session subset. No minute-low
penetration is described as a true broker fill. The production CORE forecast
history and database are not modified by this study.
