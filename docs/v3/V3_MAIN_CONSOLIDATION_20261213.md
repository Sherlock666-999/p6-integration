# 2330 CORE branch consolidation

This integration reconciles GitHub `main` at `31a85ba11baccf4d7d2ef258ab2a70f03ffdd644` with the uploaded CORE research branch `debe6a399d330425601b587c7803d2fbd2eae19c`. It is a source integration, not a Windows deployment, model promotion, trade recommendation, or authorization to redistribute licensed data.

## What must remain true after integration

- The market homepage offers the product views; detailed V3 evidence and its status interface are on `/research/`. Preserve validated stock and market identity across navigation, invalidate cached script URLs when assets change, and retain #45 rate-limit handling on the research page.
- Continue to reject an intraday immediate-entry training row if the first eligible minute is absent. Use the second minute only after an explicit zero-volume first row, as in forward settlement (#46). A provider that omits no-trade bars does **not** establish zero volume. No old model, outcome, or training registry is overwritten.
- Separate a fresh archived opening prediction, an already-known historical reconstruction, and a maturity/settlement result. An unavailable data source or unreviewed trading costs must stay unavailable; do not replace them with a zero, a guessed fill, or a newly generated historical record.
- Keep main's expired-news-correction experiment opt-in and retain the branch's structured-output research mode. Combined options carry their own feature version. The existing default feature version is unchanged.
- Keep entry settlement, governance review, and optional cash/adaptive candidate fitting independent. No action here promotes a model or changes an active task pin.

## Validation boundary

A clean checkout may serve the web shell and evidence-aware status routes without a private model registry or archives. The locally provisioned CORE runner additionally needs reviewed research adapters, authenticated/approved inputs, an existing versioned artifact, calendar/corporate-action/cost coverage, and task configuration. Do **not** commit database files, environment credentials, licensed raw inputs, or an unreviewed substitute. A green synthetic or CI run is not proof a specific Windows setup can publish or settle in trading time. End-to-end runtime validation requires an authorized isolated environment with those inputs.

The initial uploaded snapshot was checked independently from the integration, so its cache-tag/contract failures and missing CLI modules must not be described as failures of the preceding GitHub main. Review the actual check runs of the final integration commit for its code status.
