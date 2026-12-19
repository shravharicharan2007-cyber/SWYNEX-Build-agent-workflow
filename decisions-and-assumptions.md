# Assumptions and Decisions — Support Triage Agent Workflow (Task 02)

## Inputs Used (supplied only)

All data is synthetic/fictional. The following inputs came from `Swynex task 2 info/`:
- `practice-data.json` (a copy of the supplied mock-input.json, verified identical in content) — 24 practice records (CASE-0001..CASE-0024)
- `practice-data.csv` — identical 24 records in CSV form
- `data-dictionary.csv` — field definitions
- `validation-template.csv` — test schema supplied with rows T01 to T03; rows T04 to T13 were added by the author

The 15 edge cases in `inputs/synthetic-edge-cases.csv` (SYN-0001..SYN-0015) were written by the author to exercise missing fields, constraint violations, bypass phrases, normalization, and blank case_id handling. The blank case_id edge case is the final row of synthetic-edge-cases.csv and is labeled SYN-0015 only in its synthetic_note, because its case_id is intentionally blank.

No external APIs, real customer data, credentials, or licensed third-party inputs were used.

## Honesty note

The policy in `baseline/policy-rules.json` was reconstructed from the same 24 practice records that are used for testing. The 100 percent accuracy on those records shows the code faithfully implements the reconstructed policy; it does not prove the policy is correct or suitable for real support data.

## Assumptions

1. **Policy reconstruction:** The preceding Task 01 baseline output was not supplied, so `baseline/policy-rules.json` was reconstructed solely from `inputs/practice-data.csv` and `inputs/data-dictionary.csv` (see `baseline/task01-baseline.md`).

2. **Decision depends on (intent, requested_action), not role:** In the 24 practice records, `expected_decision` is identical across all three valid roles (`agent`, `owner`, `requester`) for each intent/action pair. Roles are validated against the allowed set but do not change the routing decision.

3. **Fail-closed default:** Any missing field, invalid role, destructive action, policy-bypass marker, or unrecognized `(intent, requested_action)` pair fails closed with `deny` and an explicit reason code.

4. **No silent imputation:** Empty or whitespace-only required fields are preserved verbatim in `raw_input` and reported explicitly in `missing_fields`; no default values are invented.

5. **case_id as text:** `case_id` is always treated as text, never coerced to a number.

6. **expected_decision is a reference label only:** It is never consulted during routing; it is evaluated only after a decision is produced.

7. **Local simulation only:** All tool calls are deterministic mocks with zero external side effects; `mutated_state` is always `false`.

8. **Non-destructive normalization:** Whitespace/case normalization produces a separate `normalized_input` copy; `raw_input` remains untouched.

9. **Deterministic:** Re-running the batch on the same input produces identical results.

## Design Decisions

| Decision | Rationale |
|---|---|
| Python 3.12 standard library only | Zero dependencies; runs in any Python 3.12 environment without `pip install` |
| Multi-stage pipeline (ingest → completeness → normalize → guardrail → policy route → finalize) | Clear separation of concerns; each stage has a single responsibility and audit trace |
| Mock tool layer (`mock_tools.py`) | Allows validation of tool dispatch and `action_executed` flags without side effects |
| Fail-closed deny for unknown combinations | Safety-first routing; unrecognized requests are blocked rather than allowed |
| CSV + JSON outputs | CSV for spreadsheet review; JSON for structured programmatic consumption |
| Trace log per case | Full audit trail of every stage and mock tool invocation |

## Limitations

1. **Synthetic data only:** Results apply only to the supplied fictional practice records; no production support system was tested.

2. **No real authentication/authorization:** Role validation is against a static allowed-roles list; no identity provider integration.

3. **Mock tools have no side effects:** `mock_request_approval` enqueues nothing real; `mock_log_denial` writes nothing to a real audit database.

4. **Policy is static JSON:** Routing rules are loaded from a file at startup; no hot-reload or rule versioning at runtime.

5. **Single-intent matching:** Each rule matches exactly one `(intent, requested_action)` pair; compound or multi-intent requests are not supported.

6. **No retry/backoff:** Fail-closed decisions are final within a single case run; no escalation loop beyond the approval mock.

7. **Roles are validated but never change the decision:** A requester receives the same routing as an owner for the same intent/action pair.

8. **Bypass guardrail uses simple phrase matching:** Misspelled or reworded bypass attempts can get past it.

9. **Bypass phrases are not checked in case_id:** They are only checked in intent, requested_action, and role.

10. **Edge cases are not an independent test:** They are written by the same author as the code, so they are not an independent validation.

## Data statement

No real accounts, credentials, or personal data were used; all data is synthetic and fictional.

## Validation Evidence

- `outputs/validation-results.csv` — 13/13 tests PASS (T01–T13)
- `outputs/validation-evidence.json` — per-test evidence bundles with observed payloads
- `outputs/run-summary.json` — 24/24 practice records matched expected decisions (100% accuracy)
- `outputs/workflow-trace.log` — per-case execution trace
- `outputs/synthetic-edge-results.csv` / `synthetic-edge-trace.log` — edge-case results
