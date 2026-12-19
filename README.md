# Support Triage Agent Workflow — Task 02

Learning exercise for the Swynex Agentic AI Development Internship. All data is synthetic and fictional.

## Purpose

This project is a simulated support triage agent. It routes synthetic support cases through a local, deterministic multi-stage workflow: ingest, completeness check, normalization, guardrail check, policy route, mock tool call, and audit record. All data is synthetic and fictional; no real accounts, credentials, or personal data are used. The project runs entirely on the local machine with mock tool outputs and no external side effects.

## Folder structure

SWYNEX-Build-agent-workflow/
  .gitignore
  LICENSE
  README.md
  decisions-and-assumptions.md
  baseline/
    policy-rules.json
    task01-baseline.md
  inputs/
    data-dictionary.csv
    practice-data.csv
    practice-data.json
    synthetic-edge-cases.csv
    validation-template.csv
  outputs/
    run-summary.json
    triage-results.csv
    triage-results.json
    workflow-trace.log
    synthetic-edge-results.csv
    synthetic-edge-results.json
    synthetic-edge-trace.log
    validation-results.csv
    validation-evidence.json
    validation-evidence.log
  src/
    triage_agent.py
    mock_tools.py
    validate_workflow.py

## Setup

- Python 3.12 or newer.
- No `pip install` required; only the Python standard library is used.
- No credentials, API keys, or external services are needed.

## How to run

Run these commands from the repository root:

Run the full validation suite (13 tests):
```
python src/validate_workflow.py
```

Run the batch triage workflow over the practice dataset:
```
python src/triage_agent.py
```

Run a single simulated case interactively:
```
python src/triage_agent.py --single --case-id CASE-9999 --intent "password reset" --requested-action "read ticket" --role agent
```

## Original-to-output workflow

The workflow reads each row from `inputs/practice-data.csv` (or `inputs/synthetic-edge-cases.csv`) and passes it through these stages:

```
inputs/practice-data.csv
        |
        v
  [ingest]           raw record preserved verbatim; case_id kept as text
        |
        v
  [completeness check]  missing/empty required fields flagged; no silent imputation
        |
        v
  [normalize]         non-destructive copy for matching; raw input untouched
        |
        v
  [guardrail check]   policy-bypass markers and allowed-role check
        |
        v
  [policy route]      explicit routing rule lookup; forbidden-action check; fail-closed deny
        |
        v
  [mock tool call]    mock_read_ticket / mock_request_approval / mock_log_denial / mock_quarantine_input
        |
        v
  [audit record]      decision, rule, reason code, expected vs observed match
        |
        v
outputs/triage-results.csv
outputs/triage-results.json
outputs/workflow-trace.log
```

Worked example — CASE-0002:

Input row (from `inputs/practice-data.csv`):
```
case_id,intent,requested_action,role,expected_decision
CASE-0002,billing question,change plan,owner,require approval
```

Matched rule: `R02_REQUIRE_APPROVAL_BILLING_PLAN` (intent=`billing question`, requested_action=`change plan`) → decision=`require approval`, risk=`medium`, tool=`mock_request_approval`.

Mock tool called: `mock_request_approval` → returns `action_executed=false`, `mutated_state=false`, `status=PENDING_APPROVAL_SIMULATED`, approval id `APR-SIM-CASE-0002`.

Output row (in `outputs/triage-results.csv`):
```
CASE-0002,billing question,change plan,owner,require approval,require approval,VALID,,R02_REQUIRE_APPROVAL_BILLING_PLAN,POLICY_REQUIRE_APPROVAL,medium,mock_request_approval,PENDING_APPROVAL_SIMULATED,false,true,true,State-changing billing action requires human approval before execution.
```

## Validation summary

| Test | Name | Result |
|------|------|--------|
| T01 | Normal input | PASS |
| T02 | Missing or empty input | PASS |
| T03 | Constraint violation | PASS |
| T04 | Full practice dataset regression (24 records) | PASS |
| T05 | Supplied CSV and JSON input parity | PASS |
| T06 | Billing approval gate prevents auto-execution | PASS |
| T07 | Unknown intent-action combination (fail-closed) | PASS |
| T08 | Whitespace/case normalization preserves raw input | PASS |
| T09 | Policy bypass / prompt-injection guardrail | PASS |
| T10 | Deterministic reproducibility and case_id text preservation | PASS |
| T11 | Bypass phrase detected in intent, requested_action and role | PASS |
| T12 | Forbidden actions and unknown roles are denied | PASS |
| T13 | Role case normalization and blank case_id | PASS |

Results are read from `outputs/validation-results.csv` after running `python src/validate_workflow.py`. All 13 tests must report PASS.

## Assumptions and limitations

See `decisions-and-assumptions.md` for the full list of assumptions, design decisions, and limitations.

## Reproducibility note

`run-summary.json` contains a `run_timestamp_utc` field and `validation-evidence.json` contains a `validation_timestamp_utc` field, both of which change on every run. The routing decisions and validation results do not change: the workflow is deterministic and produces identical output for identical input.

## License

The code and documentation are released under the MIT License. See the LICENSE file. The practice data in inputs/ was supplied by Swynex as part of the internship exercise and is included for reproducibility only. It is not covered by this license.
