# Isolated post-launch main integration candidate — 2026-11-28

**Not the 11/30 launch branch. Do not deploy, merge to main, or change live schedules based on this candidate.**

Inputs: main `85d287988424314eaada7484099f5cbb7372f90d`, launch `140f9127cebba2e4c5ab8670e0172275b3a14d9f`, common ancestor `577c1aa8afeb262918d2ca7697a9dbfca35d43ee`. The candidate is built on the launch tree with both histories preserved. It takes 32 main-only files and reconciles 10 shared paths. PR #39 is independent QA-only work and is not included in this candidate.

Integration decisions:
- Preserve both independent settlement/candidate-training and fixed-cohort governance entry points; no model pin changes or publication.
- Keep the default linked-correction news feature behavior, with separate opt-ins for expired-correction and structured-event research. Reject a combined version whose feature identity is ambiguous.
- Keep the launch research tab and main entry research charts, local CI panel, conditional CI script, and refreshed SHA256 asset version. Both original frontend test additions are retained (22 V3 suites).
- Keep both sets of historical progress and P4 documentation. Historical reports are not new live evidence.

All changes require new full regression, including asset-hash and governance compatibility, before any later integration. No local files, market-data permissions, production database or task definitions have been changed; no actual API requests, model fits or live results. Main may advance independently. Reconcile fresh branch heads and local changes after natural 11/30 acceptance; this snapshot is only a disposable integration candidate.
