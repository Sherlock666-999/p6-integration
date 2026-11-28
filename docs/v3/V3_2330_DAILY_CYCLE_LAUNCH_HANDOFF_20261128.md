# 11/30 launch follow-up: daily collection, price evaluation and training

Scope: TWSE 2330, research only, no automatic orders, no formal model publication.

This change extends the existing bounded follow-up without expanding any private data authorization by itself.

- The existing three-date task remains unchanged in registration and retains its own grant. Its frozen 11/30 plan and reference prices are not changed.
- A separate optional daily mode is available: `ops/v3-preview-followup.ps1 -Daily -Action plan`. Its local registration requires independently reviewed ongoing daily-capture evidence in `work/v3-2330-daily-followup-permission.reviewed.json`, the existing account ledger and the original permission guard. A copied/renamed time-limited grant is not proof of broader authority. No grant or task is created by this commit.
- Daily capture only uses the current completed trading session; the same exclusive daily attempt marker is shared with the original task. The two jobs must be coordinated locally; do not register the new task blindly if an existing master job already owns that work. A rejected local reservation does not consume the attempt, but a real HTTP attempt or ambiguous interruption does.
- `-Action recover` evaluates retained original evidence with zero HTTP. It does not turn historical backfill into original same-day receipts. Missing prior original receipts remain blocked under the existing settlement contract.
- The saved adaptive exploratory price is evaluated as a separate research scenario, without changing the gated wait/selection or treating a price-only proxy as a broker fill. Existing records stay append-only.
- The approved TWSE 2330 evaluation worker also checks qualified exact-cash candidate training through the existing maintenance entry point. It uses the existing training/calibration thresholds, dataset fingerprint, lease and registry. It does not refit the adaptive price model or change the pinned runtime model automatically.
- Current authorization expiry, real market source availability, Windows schedule registration, actual 11/30 observation, and 12/02/12/04 maturity are LOCAL/ FUTURE acceptance requirements, not completed results.

Local handoff: inspect latest registered task definitions and private grants, verify the fixed dates and daily data capture window, run the targeted/full regression on the deployed SHA, and verify no new requests are made outside reviewed scope. Do not remove existing tasks until their replacements are verified. Do not claim success from process exit code alone.
