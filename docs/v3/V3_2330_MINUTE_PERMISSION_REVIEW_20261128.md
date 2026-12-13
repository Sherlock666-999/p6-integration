# Local minute permission review and renewal — 2026-11-28

The project operator authorized ongoing private 2330 research in the conversation. This is operator consent, not a Fugle or exchange license. No actual account grant is generated in Git, no key or private evidence is uploaded, no provider request or task switch is made.

Review current account plan, actual scope and applicable original-data retention/research conditions locally, preserving real evidence in ignored `work/`. See https://developer.fugle.tw/docs/data/intro/ and https://developer.fugle.tw/docs/data/http-api/getting-started/. A public API capability or prior bounded permission does not by itself prove a perpetual private retention right. If unclear, obtain provider clarification; do not mark it confirmed solely because the operator agreed.

Use a separate reviewed local JSON for each scope: `m1`, `fixed`, `daily`. Its exact schema is `fugle-2330-scoped-minute-review-v1`; fields are schema, scope, account_sha256 (computed locally via account_id), reviewed_at, expires_at, operator_authorized, api_access_confirmed, raw_retention_confirmed, private_research_confirmed, evidence. The four booleans are true only after actual review; expiry is the actual supported review limit, not an arbitrary extension. evidence is 1–3 local basename/SHA256 pairs of actual account/retention documents. Do not include API keys in the record. No example with true flags is shipped.

With the existing isolated Python and read-only settings, first execute the offline review (no --execute):
```powershell
$env:DJANGO_SETTINGS_MODULE='config.readonly_acceptance_settings'
$env:DJANGO_DEBUG='1'
.\work\v3-qa312-env\Scripts\python.exe manage.py review_2330_minute_grant --scope daily --review-file <actual-reviewed-local-filename>
```
Only after the review is ready and the evidence is verified, repeat with --execute. Verify with `manage.py run_2330_preview_followup --root work --daily` without --execute. Do not register a duplicate daily task: the existing evening coordinator owns the intended capture stage after local cutover. Repeat with scope m1/fixed when independently reviewing renewal. Fixed dates, M1 clock, request budgets and existing guards remain unchanged. Grant replacement requires a newer real review and preserves prior bytes by digest. No new actual rights, provider access, or scheduling activation are implied by a passing offline check.

The daily filename additionally requires a digest-bound daily scope review; merely renaming/copying the fixed grant will fail. Existing legacy M1/fixed/historical grants remain accepted until their own expiry. This helper validates recorded bytes/structure and account/ledger identity; the substantive provider-scope conclusion remains the local reviewer's responsibility.
