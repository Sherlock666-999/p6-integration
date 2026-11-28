# Windows scheduler cloud acceptance

This verification-only change is stacked on the already Linux-tested PR #38. It does not change the production Python/PowerShell code, register a task, contact a market-data API, use a real credential, access private work archives or deploy anything.

The additional hosted Windows PowerShell 5.1 job runs the existing 22 scheduler cases and six new follow-up cases under Python 3.12. It uses only pytest, no Django conftest, and sets the timezone on the disposable runner (never the user's computer). Existing registration tests use WhatIf; follow-up tests invoke only plan and run/recover against an isolated temporary Python stub. At least 28 tests must execute and none may be skipped. Native stderr and nonzero exit status must be retained, and the two invocation modes must have distinct logs.

PR #38 can proceed through its existing review independently; this stacked QA change can be integrated after it. Hosted Windows checks are not proof of the user's actual task registration, grant expiry, private database integrity, real API availability or 11/30 natural data collection. Those require the local Codex acceptance described in V3_2330_DAILY_CYCLE_LAUNCH_HANDOFF_20261128.md.
