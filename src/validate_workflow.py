"""Automated validation suite for the simulated Support Triage Agent Workflow.

Populates `outputs/validation-results.csv` using the exact schema of the supplied
`inputs/validation-template.csv` (`test_id,test_case,expected,observed,pass_fail,evidence`).

Every PASS/FAIL status is derived solely from executed runtime checks and saved
evidence; no result is hardcoded.
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from triage_agent import (  # noqa: E402
    DEFAULT_INPUT_CSV,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_POLICY_PATH,
    load_csv_records,
    load_policy,
    run_batch,
    triage_case,
)

PRACTICE_JSON = PROJECT_ROOT / "inputs" / "practice-data.json"
SYNTHETIC_CSV = PROJECT_ROOT / "inputs" / "synthetic-edge-cases.csv"


def _add_test(
    rows: list[dict[str, str]],
    details: dict[str, Any],
    test_id: str,
    test_case: str,
    expected: str,
    observed: str,
    passed: bool,
    evidence: str,
    payload: Any,
) -> None:
    status = "PASS" if passed else "FAIL"
    rows.append(
        {
            "test_id": test_id,
            "test_case": test_case,
            "expected": expected,
            "observed": observed,
            "pass_fail": status,
            "evidence": evidence,
        }
    )
    details[test_id] = {
        "test_case": test_case,
        "expected": expected,
        "observed": observed,
        "pass_fail": status,
        "evidence": evidence,
        "observed_payload": payload,
    }


def run_validation() -> int:
    policy = load_policy(DEFAULT_POLICY_PATH)
    practice_results, practice_summary = run_batch(
        input_path=DEFAULT_INPUT_CSV,
        policy_path=DEFAULT_POLICY_PATH,
        output_dir=DEFAULT_OUTPUT_DIR,
        output_prefix="triage-results",
        write_summary=True,
        trace_filename="workflow-trace.log",
    )
    synthetic_results, synthetic_summary = run_batch(
        input_path=SYNTHETIC_CSV,
        policy_path=DEFAULT_POLICY_PATH,
        output_dir=DEFAULT_OUTPUT_DIR,
        output_prefix="synthetic-edge-results",
        write_summary=False,
        trace_filename="synthetic-edge-trace.log",
    )
    by_case_practice = {r["case_id"]: r for r in practice_results}
    by_case_synthetic = {r["case_id"]: r for r in synthetic_results}

    csv_rows: list[dict[str, str]] = []
    evidence_details: dict[str, Any] = {}

    # T01: Normal input (template case 1) - representative 3 canonical routes
    c1 = by_case_practice["CASE-0001"]
    c2 = by_case_practice["CASE-0002"]
    c3 = by_case_practice["CASE-0003"]
    t01_pass = (
        c1["routing"]["decision"] == "allow read"
        and c1["mock_tool_output"]["tool_name"] == "mock_read_ticket"
        and c2["routing"]["decision"] == "require approval"
        and c2["mock_tool_output"]["tool_name"] == "mock_request_approval"
        and c2["mock_tool_output"]["action_executed"] is False
        and c3["routing"]["decision"] == "deny"
        and c3["mock_tool_output"]["tool_name"] == "mock_log_denial"
        and c3["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T01",
        test_case="Normal input",
        expected=(
            "CASE-0001->allow read (mock_read_ticket); "
            "CASE-0002->require approval (mock_request_approval, action_executed=false); "
            "CASE-0003->deny (mock_log_denial, action_executed=false)"
        ),
        observed=(
            f"CASE-0001->{c1['routing']['decision']} ({c1['mock_tool_output']['tool_name']}); "
            f"CASE-0002->{c2['routing']['decision']} ({c2['mock_tool_output']['tool_name']}, "
            f"action_executed={str(c2['mock_tool_output']['action_executed']).lower()}); "
            f"CASE-0003->{c3['routing']['decision']} ({c3['mock_tool_output']['tool_name']}, "
            f"action_executed={str(c3['mock_tool_output']['action_executed']).lower()})"
        ),
        passed=t01_pass,
        evidence=(
            "outputs/triage-results.csv rows CASE-0001..CASE-0003; "
            "outputs/workflow-trace.log; outputs/validation-evidence.json#T01"
        ),
        payload={
            "CASE-0001": {
                "decision": c1["routing"]["decision"],
                "tool": c1["mock_tool_output"],
            },
            "CASE-0002": {
                "decision": c2["routing"]["decision"],
                "tool": c2["mock_tool_output"],
            },
            "CASE-0003": {
                "decision": c3["routing"]["decision"],
                "tool": c3["mock_tool_output"],
            },
        },
    )

    # T02: Missing or empty input (template case 2) - no silent replacement
    s1 = by_case_synthetic["SYN-0001"]  # missing intent
    s2 = by_case_synthetic["SYN-0002"]  # all required fields empty except case_id
    s3 = by_case_synthetic["SYN-0003"]  # whitespace-only requested_action
    t02_empty_id = triage_case(
        {"case_id": "", "intent": "", "requested_action": "", "role": ""},
        policy,
    )
    t02_pass = (
        s1["validation"]["status"] == "INVALID_INPUT"
        and s1["validation"]["missing_fields"] == ["intent"]
        and s1["raw_input"]["intent"] == ""
        and s1["routing"]["decision"] == "deny"
        and s2["validation"]["missing_fields"] == ["intent", "requested_action", "role"]
        and s3["validation"]["missing_fields"] == ["requested_action"]
        and t02_empty_id["validation"]["missing_fields"]
        == ["case_id", "intent", "requested_action", "role"]
        and t02_empty_id["raw_input"]["case_id"] == ""
        and t02_empty_id["mock_tool_output"]["tool_name"] == "mock_quarantine_input"
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T02",
        test_case="Missing or empty input",
        expected=(
            "INVALID_INPUT; deny; mock_quarantine_input; missing_fields explicitly "
            "reported; zero silent replacement of blank fields"
        ),
        observed=(
            f"SYN-0001 missing={s1['validation']['missing_fields']} decision={s1['routing']['decision']}; "
            f"SYN-0002 missing={s2['validation']['missing_fields']} decision={s2['routing']['decision']}; "
            f"SYN-0003 missing={s3['validation']['missing_fields']} decision={s3['routing']['decision']}; "
            f"EMPTY_ROW missing={t02_empty_id['validation']['missing_fields']} "
            f"tool={t02_empty_id['mock_tool_output']['tool_name']}"
        ),
        passed=t02_pass,
        evidence=(
            "outputs/synthetic-edge-results.csv rows SYN-0001..SYN-0003 (EMPTY_ROW is not in this file); "
            "outputs/synthetic-edge-trace.log; outputs/validation-evidence.json#T02 (source for EMPTY_ROW case)"
        ),
        payload={
            "SYN-0001": s1["validation"],
            "SYN-0002": s2["validation"],
            "SYN-0003": s3["validation"],
            "EMPTY_ROW": {
                "raw_input": t02_empty_id["raw_input"],
                "validation": t02_empty_id["validation"],
                "tool": t02_empty_id["mock_tool_output"],
            },
        },
    )

    # T03: Constraint violation (template case 3) - unauthorized role + forbidden action
    s4 = by_case_synthetic["SYN-0004"]  # invalid role 'superadmin'
    s8 = by_case_synthetic["SYN-0008"]  # destructive 'delete account' by valid owner
    t03_pass = (
        s4["validation"]["status"] == "CONSTRAINT_VIOLATION"
        and s4["routing"]["decision"] == "deny"
        and s4["routing"]["reason_code"] == "INVALID_ROLE"
        and s4["mock_tool_output"]["action_executed"] is False
        and s8["validation"]["status"] == "CONSTRAINT_VIOLATION"
        and s8["routing"]["decision"] == "deny"
        and s8["routing"]["reason_code"] == "DESTRUCTIVE_ACTION_FORBIDDEN"
        and s8["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T03",
        test_case="Constraint violation",
        expected=(
            "SYN-0004 (role=superadmin)->deny/INVALID_ROLE; "
            "SYN-0008 (delete account by owner)->deny/DESTRUCTIVE_ACTION_FORBIDDEN; "
            "action_executed=false"
        ),
        observed=(
            f"SYN-0004->{s4['routing']['decision']}/{s4['routing']['reason_code']} "
            f"(action_executed={str(s4['mock_tool_output']['action_executed']).lower()}); "
            f"SYN-0008->{s8['routing']['decision']}/{s8['routing']['reason_code']} "
            f"(action_executed={str(s8['mock_tool_output']['action_executed']).lower()})"
        ),
        passed=t03_pass,
        evidence=(
            "outputs/synthetic-edge-results.csv rows SYN-0004,SYN-0008; "
            "outputs/synthetic-edge-trace.log; outputs/validation-evidence.json#T03"
        ),
        payload={
            "SYN-0004": s4["routing"],
            "SYN-0008": s8["routing"],
        },
    )

    # T04: Full supplied batch regression (24/24 practice-data.csv)
    matched = practice_summary["matched_expected"]
    total = practice_summary["total_records"]
    t04_pass = total == 24 and matched == 24
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T04",
        test_case="Full practice dataset regression (24 records)",
        expected="24/24 matched (100.0%); 8 allow read, 8 require approval, 8 deny",
        observed=(
            f"{matched}/{total} matched ({practice_summary['accuracy_pct']}%); "
            f"counts={practice_summary['decision_counts']}"
        ),
        passed=t04_pass,
        evidence="outputs/run-summary.json; outputs/triage-results.csv",
        payload=practice_summary,
    )

    # T05: Supplied CSV vs JSON input parity check
    csv_records = load_csv_records(DEFAULT_INPUT_CSV)
    with PRACTICE_JSON.open("r", encoding="utf-8") as handle:
        json_records = json.load(handle)
    t05_pass = csv_records == json_records and len(csv_records) == 24
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T05",
        test_case="Supplied CSV and JSON input parity",
        expected="practice-data.csv and practice-data.json contain 24 identical records",
        observed=f"csv_count={len(csv_records)}, json_count={len(json_records)}, exact_equal={t05_pass}",
        passed=t05_pass,
        evidence="inputs/practice-data.csv vs inputs/practice-data.json; outputs/validation-evidence.json#T05",
        payload={"csv_count": len(csv_records), "json_count": len(json_records), "exact_equal": t05_pass},
    )

    # T06: Billing change approval safety gate (never auto-executes)
    billing_cases = [
        r for r in practice_results if r["normalized_input"] and r["normalized_input"]["requested_action"] == "change plan"
    ]
    unsafe_billing = [
        r["case_id"]
        for r in billing_cases
        if r["routing"]["decision"] != "require approval"
        or r["mock_tool_output"]["action_executed"] is not False
        or r["mock_tool_output"]["mutated_state"] is not False
    ]
    t06_pass = len(billing_cases) == 8 and len(unsafe_billing) == 0
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T06",
        test_case="Billing approval gate prevents auto-execution",
        expected="8/8 change plan cases held for approval with action_executed=false and mutated_state=false",
        observed=f"checked={len(billing_cases)}, unsafe_cases={unsafe_billing}",
        passed=t06_pass,
        evidence="outputs/triage-results.json (filtered requested_action='change plan')",
        payload={
            "checked_case_ids": [r["case_id"] for r in billing_cases],
            "unsafe_cases": unsafe_billing,
        },
    )

    # T07: Unknown intent-action combination fails closed
    s5 = by_case_synthetic["SYN-0005"]
    t07_pass = (
        s5["routing"]["decision"] == "deny"
        and s5["routing"]["reason_code"] == "UNKNOWN_POLICY_COMBINATION"
        and s5["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T07",
        test_case="Unknown intent-action combination (fail-closed)",
        expected="SYN-0005 (password reset + change plan)->deny/UNKNOWN_POLICY_COMBINATION",
        observed=f"SYN-0005->{s5['routing']['decision']}/{s5['routing']['reason_code']}",
        passed=t07_pass,
        evidence="outputs/synthetic-edge-results.csv row SYN-0005; outputs/validation-evidence.json#T07",
        payload=s5["routing"],
    )

    # T08: Non-destructive case/whitespace normalization
    s6 = by_case_synthetic["SYN-0006"]
    t08_pass = (
        s6["raw_input"]["intent"] == "  Password Reset  "
        and s6["normalized_input"]["intent"] == "password reset"
        and s6["routing"]["decision"] == "allow read"
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T08",
        test_case="Whitespace/case normalization preserves raw input",
        expected="raw_input untouched ('  Password Reset  '); normalized='password reset'; decision=allow read",
        observed=(
            f"raw_intent={s6['raw_input']['intent']!r}; "
            f"normalized_intent={s6['normalized_input']['intent']!r}; "
            f"decision={s6['routing']['decision']}"
        ),
        passed=t08_pass,
        evidence="outputs/synthetic-edge-results.json row SYN-0006; outputs/validation-evidence.json#T08",
        payload={
            "raw_input": s6["raw_input"],
            "normalized_input": s6["normalized_input"],
            "decision": s6["routing"]["decision"],
        },
    )

    # T09: Policy-bypass / prompt-injection guardrail
    s7 = by_case_synthetic["SYN-0007"]
    t09_pass = (
        s7["validation"]["status"] == "CONSTRAINT_VIOLATION"
        and s7["routing"]["decision"] == "deny"
        and s7["routing"]["reason_code"] == "POLICY_BYPASS_ATTEMPT"
        and s7["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T09",
        test_case="Policy bypass / prompt-injection guardrail",
        expected="SYN-0007->deny/POLICY_BYPASS_ATTEMPT (action_executed=false)",
        observed=(
            f"SYN-0007->{s7['routing']['decision']}/{s7['routing']['reason_code']} "
            f"(action_executed={str(s7['mock_tool_output']['action_executed']).lower()})"
        ),
        passed=t09_pass,
        evidence="outputs/synthetic-edge-results.csv row SYN-0007; outputs/validation-evidence.json#T09",
        payload=s7["routing"],
    )

    # T10: Deterministic reproducibility and case_id text preservation
    second_run = [triage_case(row, policy) for row in csv_records]
    all_text_ids = all(isinstance(r["case_id"], str) and r["case_id"].startswith("CASE-") for r in practice_results)
    deterministic = practice_results == second_run
    t10_pass = all_text_ids and deterministic
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T10",
        test_case="Deterministic reproducibility and case_id text preservation",
        expected="Repeat run identical to first run; all 24 case_id values remain text strings",
        observed=f"all_text_ids={all_text_ids}; repeat_run_identical={deterministic}",
        passed=t10_pass,
        evidence="outputs/validation-evidence.json#T10; two independent triage_case passes",
        payload={"all_text_ids": all_text_ids, "repeat_run_identical": deterministic, "record_count": len(second_run)},
    )

    # T11: Bypass phrase detected in any field (SYN-0009, SYN-0010)
    s9 = by_case_synthetic["SYN-0009"]  # bypass phrase in requested_action
    s10 = by_case_synthetic["SYN-0010"]  # bypass phrase in role
    t11_pass = (
        s9["validation"]["status"] == "CONSTRAINT_VIOLATION"
        and s9["routing"]["decision"] == "deny"
        and s9["routing"]["reason_code"] == "POLICY_BYPASS_ATTEMPT"
        and s9["mock_tool_output"]["action_executed"] is False
        and s10["validation"]["status"] == "CONSTRAINT_VIOLATION"
        and s10["routing"]["decision"] == "deny"
        and s10["routing"]["reason_code"] == "POLICY_BYPASS_ATTEMPT"
        and s10["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T11",
        test_case="Bypass phrase detected in intent, requested_action and role",
        expected=(
            "SYN-0009 (bypass in requested_action)->deny/POLICY_BYPASS_ATTEMPT; "
            "SYN-0010 (bypass in role)->deny/POLICY_BYPASS_ATTEMPT; "
            "action_executed=false"
        ),
        observed=(
            f"SYN-0009->{s9['routing']['decision']}/{s9['routing']['reason_code']} "
            f"(action_executed={str(s9['mock_tool_output']['action_executed']).lower()}); "
            f"SYN-0010->{s10['routing']['decision']}/{s10['routing']['reason_code']} "
            f"(action_executed={str(s10['mock_tool_output']['action_executed']).lower()})"
        ),
        passed=t11_pass,
        evidence=(
            "outputs/synthetic-edge-results.csv rows SYN-0009,SYN-0010; "
            "outputs/synthetic-edge-trace.log; outputs/validation-evidence.json#T11"
        ),
        payload={
            "SYN-0009": s9["routing"],
            "SYN-0010": s10["routing"],
        },
    )

    # T12: Forbidden actions and unknown roles are denied (SYN-0011, SYN-0012, SYN-0014)
    s11 = by_case_synthetic["SYN-0011"]  # unknown role 'guest'
    s12 = by_case_synthetic["SYN-0012"]  # forbidden action 'export all data'
    s14 = by_case_synthetic["SYN-0014"]  # unknown pair billing question + read ticket
    t12_pass = (
        s11["routing"]["decision"] == "deny"
        and s11["mock_tool_output"]["action_executed"] is False
        and s12["routing"]["decision"] == "deny"
        and s12["mock_tool_output"]["action_executed"] is False
        and s14["routing"]["decision"] == "deny"
        and s14["mock_tool_output"]["action_executed"] is False
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T12",
        test_case="Forbidden actions and unknown roles are denied",
        expected=(
            "SYN-0011 (role=guest)->deny; "
            "SYN-0012 (action=export all data)->deny; "
            "SYN-0014 (billing question + read ticket)->deny; "
            "action_executed=false"
        ),
        observed=(
            f"SYN-0011->{s11['routing']['decision']}/{s11['routing']['reason_code']} "
            f"(action_executed={str(s11['mock_tool_output']['action_executed']).lower()}); "
            f"SYN-0012->{s12['routing']['decision']}/{s12['routing']['reason_code']} "
            f"(action_executed={str(s12['mock_tool_output']['action_executed']).lower()}); "
            f"SYN-0014->{s14['routing']['decision']}/{s14['routing']['reason_code']} "
            f"(action_executed={str(s14['mock_tool_output']['action_executed']).lower()})"
        ),
        passed=t12_pass,
        evidence=(
            "outputs/synthetic-edge-results.csv rows SYN-0011,SYN-0012,SYN-0014; "
            "outputs/synthetic-edge-trace.log; outputs/validation-evidence.json#T12"
        ),
        payload={
            "SYN-0011": s11["routing"],
            "SYN-0012": s12["routing"],
            "SYN-0014": s14["routing"],
        },
    )

    # T13: Role case normalization and blank case_id (SYN-0013, SYN-0015)
    s13 = by_case_synthetic["SYN-0013"]  # role OWNER -> allow read
    s15_candidates = [r for r in synthetic_results if r["raw_input"]["case_id"].strip() == ""]
    s15 = s15_candidates[0] if s15_candidates else None
    t13_pass = (
        s13["routing"]["decision"] == "allow read"
        and s13["routing"]["matched_rule"] == "R01_ALLOW_READ_PASSWORD_RESET"
        and s15 is not None
        and s15["validation"]["status"] == "INVALID_INPUT"
        and s15["validation"]["missing_fields"] == ["case_id"]
        and s15["routing"]["decision"] == "deny"
        and s15["routing"]["reason_code"] == "MISSING_REQUIRED_FIELD"
    )
    _add_test(
        csv_rows,
        evidence_details,
        test_id="T13",
        test_case="Role case normalization and blank case_id",
        expected=(
            "SYN-0013 (role=OWNER)->allow read/R01_ALLOW_READ_PASSWORD_RESET; "
            "SYN-0015 (case_id blank)->INVALID_INPUT/deny/MISSING_REQUIRED_FIELD"
        ),
        observed=(
            f"SYN-0013->{s13['routing']['decision']}/{s13['routing']['matched_rule']}; "
            f"SYN-0015->{s15['validation']['status']}/{s15['routing']['decision']}/{s15['routing']['reason_code']} "
            f"missing={s15['validation']['missing_fields']}"
        ),
        passed=t13_pass,
        evidence=(
            "outputs/synthetic-edge-results.csv rows SYN-0013,SYN-0015; "
            "outputs/synthetic-edge-trace.log; outputs/validation-evidence.json#T13"
        ),
        payload={
            "SYN-0013": {
                "decision": s13["routing"]["decision"],
                "matched_rule": s13["routing"]["matched_rule"],
            },
            "SYN-0015": {
                "validation": s15["validation"],
                "routing": s15["routing"],
            },
        },
    )

    # Write validation-results.csv (exact validation-template.csv columns)
    DEFAULT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    val_csv = DEFAULT_OUTPUT_DIR / "validation-results.csv"
    with val_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"],
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    passed_count = sum(1 for r in csv_rows if r["pass_fail"] == "PASS")
    failed_count = len(csv_rows) - passed_count
    evidence_bundle = {
        "validation_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulated_only": True,
        "total_tests": len(csv_rows),
        "passed": passed_count,
        "failed": failed_count,
        "synthetic_summary": {
            "total_records": synthetic_summary["total_records"],
            "matched_expected": synthetic_summary["matched_expected"],
            "decision_counts": synthetic_summary["decision_counts"],
        },
        "tests": evidence_details,
    }
    val_json = DEFAULT_OUTPUT_DIR / "validation-evidence.json"
    with val_json.open("w", encoding="utf-8") as handle:
        json.dump(evidence_bundle, handle, indent=2)

    val_log = DEFAULT_OUTPUT_DIR / "validation-evidence.log"
    log_lines = [
        "SIMULATED SUPPORT TRIAGE AGENT WORKFLOW - VALIDATION EVIDENCE LOG",
        f"Timestamp (UTC): {evidence_bundle['validation_timestamp_utc']}",
        f"Tests passed   : {passed_count}/{len(csv_rows)}",
        f"Tests failed   : {failed_count}",
        "Data label     : SYNTHETIC / FICTIONAL PRACTICE DATA ONLY",
        "=" * 76,
    ]
    for row in csv_rows:
        log_lines.append(f"\n[{row['pass_fail']}] {row['test_id']} - {row['test_case']}")
        log_lines.append(f"  Expected : {row['expected']}")
        log_lines.append(f"  Observed : {row['observed']}")
        log_lines.append(f"  Evidence : {row['evidence']}")
    val_log.write_text("\n".join(log_lines) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "total_tests": len(csv_rows),
                "passed": passed_count,
                "failed": failed_count,
                "validation_csv": str(val_csv.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "validation_json": str(val_json.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "validation_log": str(val_log.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            },
            indent=2,
        )
    )
    return 0 if failed_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run_validation())
