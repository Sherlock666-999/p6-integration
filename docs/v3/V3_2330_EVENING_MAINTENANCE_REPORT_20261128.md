# 2330 launch: native maintenance and independent horizon evidence

Scope: 11/30 readiness; based on active 8a30f13. No scheduled-task changes, API calls, grant changes or database writes are performed by this PR.

- Preserve the native Python exit code under Windows PowerShell 5.1 even if a child writes stderr. A real nonzero exit still fails. Replay the maintenance log on both success and failure so the evening coordinator can inspect actual evidence.
- Inspect cash/adaptive per-horizon training statuses instead of allowing a successful 3-day candidate to mask a blocked 5-day candidate (or vice versa). Missing input and sample shortages remain distinct from proven model performance.
- Recognize the daily follow-up command's nested settlement business status: complete minute acquisition with no score yet due does not indicate capture failure, but blocked settlement remains blocked. No change to saved outcomes or training thresholds.
- New isolated regression cases and native Windows PowerShell maintenance suite. CI results must be checked at the actual candidate revision. Keep existing deployed configuration until reviewed, do not run an extra market task to test it.
