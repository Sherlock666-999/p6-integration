# Windows scheduler cloud acceptance

This verification-only change is stacked on the already Linux-tested PR #38. It does not change the production Python/PowerShell code, register a task, contact a market-data API, use a real credential, access private work archives or deploy anything.

The additional hosted Windows PowerShell 5.1 job runs the existing 22 scheduler cases and six new follow-up cases under Python 3.12. It uses only pytest, no Django conftest, and sets the timezone on the disposable runner (never the user's computer). Existing registration tests use WhatIf; follow-up tests invoke only plan and run/recover against an isolated temporary Python stub. At least 28 tests must execute and none may be skipped. Native stderr and nonzero exit status must be retained, and the two invocation modes must have distinct logs.

PR #38 can proceed through its existing review independently; this stacked QA change can be integrated after it. Hosted Windows checks are not proof of the user's actual task registration, grant expiry, private database integrity, real API availability or 11/30 natural data collection. Those require the local Codex acceptance described in V3_2330_DAILY_CYCLE_LAUNCH_HANDOFF_20261128.md.


## First hosted Windows result and bounded harness correction

Run 46132800295 on 3be83f0 executed all 28 cases: 25 passed, three failed with subprocess.TimeoutExpired at the 30-second test harness limit (two source plan/WhatIf calls and one prediction plan call). No assertion failure was reported in that run, and all six new follow-up tests passed. This does not establish that the failing commands are correct or that their startup latency is acceptable locally.

The next hosted run splits the same cases into three independent jobs (10 source, 12 prediction, six follow-up). It measures read-only ScheduledTasks initialization, prints individual pytest durations, and fails on any timeout, failed case, skip, or missing minimum count. There is no automatic retry or xfail. Hosted preview/WhatIf subprocesses have at most 120 seconds and temporary isolated child processes at most 90 seconds; local test defaults remain 30/45 seconds. The CI job limit is 25 minutes per group. These are test harness bounds only, not changes to production task registration, the 20:00 cutoff/20:05 deadline, request budgets, or Windows task execution limits. A slow or failed local preflight remains a launch acceptance issue.
