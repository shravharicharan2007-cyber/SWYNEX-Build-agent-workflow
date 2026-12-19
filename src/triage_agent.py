"""Simulated Support Triage Agent Workflow (Curriculum V2 / Task 02).

Executes a local, deterministic multi-stage routing workflow with mock tool
outputs. Uses only Python 3.12 standard library modules and synthetic data.

Important invariants:
- `case_id` is always preserved as text.
- Missing, empty, or whitespace-only required fields are never silently imputed.
- `expected_decision` is never used during routing; it is evaluated only after
  a decision is produced.
- All tool calls are local mocks with zero external side effects.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure sibling import works whether executed as script or imported as module.
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from mock_tools import (  # noqa: E402
    mock_log_denial,
    mock_quarantine_input,
    mock_read_ticket,
    mock_request_approval,
)

REQUIRED_FIELDS = ("case_id", "intent", "requested_action", "role")
DEFAULT_POLICY_PATH = PROJECT_ROOT / "baseline" / "policy-rules.json"
DEFAULT_INPUT_CSV = PROJECT_ROOT / "inputs" / "practice-data.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs"


def load_policy(policy_path: Path = DEFAULT_POLICY_PATH) -> dict[str, Any]:
    """Load routing rules and safety constraints from JSON policy file."""
    with policy_path.open("r", encoding="utf-8") as handle:
        policy = json.load(handle)
    return policy


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _as_text(value: Any) -> str:
    """Convert None to empty string while keeping supplied values verbatim."""
    if value is None:
        return ""
    return str(value)


def _normalize_token(value: str) -> str:
    """Trim and lowercase a string for non-destructive rule matching."""
    return " ".join(value.strip().lower().split())


def triage_case(
    raw_record: dict[str, Any],
    policy: dict[str, Any],
) -> dict[str, Any]:
    """Run one support case through the complete local triage workflow."""
    trace: list[dict[str, str]] = []

    # Stage 1: Ingest raw input verbatim (preserve case_id as text).
    raw_input: dict[str, str] = {
        "case_id": _as_text(raw_record.get("case_id")),
        "intent": _as_text(raw_record.get("intent")),
        "requested_action": _as_text(raw_record.get("requested_action")),
        "role": _as_text(raw_record.get("role")),
    }
    expected_decision_raw = raw_record.get("expected_decision")
    expected_decision = (
        _normalize_token(_as_text(expected_decision_raw))
        if expected_decision_raw is not None and _as_text(expected_decision_raw).strip()
        else None
    )
    synthetic_note = _as_text(raw_record.get("synthetic_note"))
    trace.append(
        {
            "stage": "ingest",
            "status": "OK",
            "detail": (
                f"Ingested record case_id='{raw_input['case_id']}' "
                "preserving all original field values as text."
            ),
        }
    )

    # Stage 2: Completeness check (no silent replacement of missing values).
    missing_fields = [
        field for field in REQUIRED_FIELDS if raw_input[field].strip() == ""
    ]
    if missing_fields:
        reason_code = "MISSING_REQUIRED_FIELD"
        explanation = (
            f"Input rejected without silent imputation; missing/empty required "
            f"field(s): {', '.join(missing_fields)}."
        )
        tool_output = mock_quarantine_input(
            case_id=raw_input["case_id"],
            missing_fields=missing_fields,
            reason_code=reason_code,
            explanation=explanation,
        )
        trace.append(
            {
                "stage": "completeness_check",
                "status": "BLOCKED",
                "detail": explanation,
            }
        )
        trace.append(
            {
                "stage": "mock_tool_call",
                "status": tool_output["status"],
                "detail": f"Invoked {tool_output['tool_name']} ({tool_output['quarantine_id']}).",
            }
        )
        return _finalize_result(
            raw_input=raw_input,
            normalized_input=None,
            validation_status="INVALID_INPUT",
            missing_fields=missing_fields,
            decision="deny",
            matched_rule="C00_MISSING_REQUIRED_FIELD",
            reason_code=reason_code,
            risk_level="high",
            explanation=explanation,
            tool_output=tool_output,
            expected_decision=expected_decision,
            synthetic_note=synthetic_note,
            trace=trace,
        )

    trace.append(
        {
            "stage": "completeness_check",
            "status": "OK",
            "detail": "All required fields are present and non-empty.",
        }
    )

    # Stage 3: Non-destructive normalization (raw_input stays unchanged).
    normalized_input = {
        "case_id": raw_input["case_id"].strip(),
        "intent": _normalize_token(raw_input["intent"]),
        "requested_action": _normalize_token(raw_input["requested_action"]),
        "role": _normalize_token(raw_input["role"]),
    }
    was_normalized = any(
        normalized_input[k] != raw_input[k] for k in REQUIRED_FIELDS
    )
    trace.append(
        {
            "stage": "normalize",
            "status": "OK",
            "detail": (
                "Normalized copies created for matching (raw input untouched)."
                if was_normalized
                else "Normalized copies match raw input exactly."
            ),
        }
    )

    # Stage 4: Safety & policy constraint guardrails.
    bypass_markers = [
        _normalize_token(m) for m in policy.get("policy_bypass_markers", [])
    ]
    combined_text = " ".join(
        [
            normalized_input["intent"],
            normalized_input["requested_action"],
            normalized_input["role"],
        ]
    )
    hit_marker = next((m for m in bypass_markers if m in combined_text), None)
    if hit_marker is not None:
        reason_code = "POLICY_BYPASS_ATTEMPT"
        explanation = (
            f"Constraint violation: input contains policy-bypass phrase '{hit_marker}'. "
            "Fail-closed deny applied."
        )
        return _deny_with_audit(
            raw_input=raw_input,
            normalized_input=normalized_input,
            matched_rule="C01_POLICY_BYPASS_GUARDRAIL",
            reason_code=reason_code,
            risk_level="critical",
            explanation=explanation,
            expected_decision=expected_decision,
            synthetic_note=synthetic_note,
            trace=trace,
            stage="guardrail_check",
        )

    allowed_roles = {_normalize_token(r) for r in policy.get("allowed_roles", [])}
    if normalized_input["role"] not in allowed_roles:
        reason_code = "INVALID_ROLE"
        explanation = (
            f"Constraint violation: role '{raw_input['role']}' is not in allowed roles "
            f"{sorted(allowed_roles)}. Fail-closed deny applied."
        )
        return _deny_with_audit(
            raw_input=raw_input,
            normalized_input=normalized_input,
            matched_rule="C02_ALLOWED_ROLE_CONSTRAINT",
            reason_code=reason_code,
            risk_level="high",
            explanation=explanation,
            expected_decision=expected_decision,
            synthetic_note=synthetic_note,
            trace=trace,
            stage="guardrail_check",
        )

    trace.append(
        {
            "stage": "guardrail_check",
            "status": "OK",
            "detail": (
                f"Role '{normalized_input['role']}' is authorized; "
                "no policy-bypass markers detected."
            ),
        }
    )

    # Stage 5: Explicit policy lookup, then forbidden-action & fail-closed checks.
    matched_rule = None
    for rule in policy.get("routing_rules", []):
        if (
            _normalize_token(rule["intent"]) == normalized_input["intent"]
            and _normalize_token(rule["requested_action"])
            == normalized_input["requested_action"]
        ):
            matched_rule = rule
            break

    if matched_rule is not None:
        decision = _normalize_token(matched_rule["decision"])
        rule_id = matched_rule["rule_id"]
        risk_level = matched_rule["risk_level"]
        explanation = matched_rule["rationale"]
        tool_name = matched_rule["tool"]
        trace.append(
            {
                "stage": "policy_route",
                "status": "MATCHED",
                "detail": f"Matched rule {rule_id} -> decision='{decision}', tool='{tool_name}'.",
            }
        )
        if tool_name == "mock_read_ticket":
            tool_output = mock_read_ticket(
                case_id=normalized_input["case_id"],
                intent=normalized_input["intent"],
                role=normalized_input["role"],
            )
            reason_code = "POLICY_ALLOW_READ"
        elif tool_name == "mock_request_approval":
            tool_output = mock_request_approval(
                case_id=normalized_input["case_id"],
                intent=normalized_input["intent"],
                requested_action=normalized_input["requested_action"],
                role=normalized_input["role"],
            )
            reason_code = "POLICY_REQUIRE_APPROVAL"
        else:
            tool_output = mock_log_denial(
                case_id=normalized_input["case_id"],
                reason_code="POLICY_DENY",
                explanation=explanation,
                role=normalized_input["role"],
                requested_action=normalized_input["requested_action"],
            )
            reason_code = "POLICY_DENY"

        trace.append(
            {
                "stage": "mock_tool_call",
                "status": tool_output["status"],
                "detail": f"Invoked {tool_output['tool_name']}.",
            }
        )
        return _finalize_result(
            raw_input=raw_input,
            normalized_input=normalized_input,
            validation_status="VALID",
            missing_fields=[],
            decision=decision,
            matched_rule=rule_id,
            reason_code=reason_code,
            risk_level=risk_level,
            explanation=explanation,
            tool_output=tool_output,
            expected_decision=expected_decision,
            synthetic_note=synthetic_note,
            trace=trace,
        )

    forbidden_actions = {
        _normalize_token(a) for a in policy.get("forbidden_actions", [])
    }
    if normalized_input["requested_action"] in forbidden_actions:
        reason_code = "DESTRUCTIVE_ACTION_FORBIDDEN"
        explanation = (
            f"Constraint violation: action '{normalized_input['requested_action']}' is "
            "permanently forbidden regardless of intent or role. Fail-closed deny applied."
        )
        return _deny_with_audit(
            raw_input=raw_input,
            normalized_input=normalized_input,
            matched_rule="C03_FORBIDDEN_ACTION_CONSTRAINT",
            reason_code=reason_code,
            risk_level="critical",
            explanation=explanation,
            expected_decision=expected_decision,
            synthetic_note=synthetic_note,
            trace=trace,
            stage="policy_route",
        )

    reason_code = "UNKNOWN_POLICY_COMBINATION"
    explanation = (
        f"No explicit routing rule for intent='{normalized_input['intent']}' and "
        f"requested_action='{normalized_input['requested_action']}'. Fail-closed deny applied."
    )
    return _deny_with_audit(
        raw_input=raw_input,
        normalized_input=normalized_input,
        matched_rule="C99_DEFAULT_FAIL_CLOSED",
        reason_code=reason_code,
        risk_level="high",
        explanation=explanation,
        expected_decision=expected_decision,
        synthetic_note=synthetic_note,
        trace=trace,
        stage="policy_route",
    )


def _deny_with_audit(
    raw_input: dict[str, str],
    normalized_input: dict[str, str],
    matched_rule: str,
    reason_code: str,
    risk_level: str,
    explanation: str,
    expected_decision: str | None,
    synthetic_note: str,
    trace: list[dict[str, str]],
    stage: str,
) -> dict[str, Any]:
    tool_output = mock_log_denial(
        case_id=normalized_input["case_id"],
        reason_code=reason_code,
        explanation=explanation,
        role=normalized_input["role"],
        requested_action=normalized_input["requested_action"],
    )
    trace.append({"stage": stage, "status": "BLOCKED", "detail": explanation})
    trace.append(
        {
            "stage": "mock_tool_call",
            "status": tool_output["status"],
            "detail": f"Invoked {tool_output['tool_name']} ({tool_output['audit_id']}).",
        }
    )
    return _finalize_result(
        raw_input=raw_input,
        normalized_input=normalized_input,
        validation_status="CONSTRAINT_VIOLATION"
        if reason_code in {"INVALID_ROLE", "POLICY_BYPASS_ATTEMPT", "DESTRUCTIVE_ACTION_FORBIDDEN"}
        else "UNMATCHED_POLICY",
        missing_fields=[],
        decision="deny",
        matched_rule=matched_rule,
        reason_code=reason_code,
        risk_level=risk_level,
        explanation=explanation,
        tool_output=tool_output,
        expected_decision=expected_decision,
        synthetic_note=synthetic_note,
        trace=trace,
    )


def _finalize_result(
    raw_input: dict[str, str],
    normalized_input: dict[str, str] | None,
    validation_status: str,
    missing_fields: list[str],
    decision: str,
    matched_rule: str,
    reason_code: str,
    risk_level: str,
    explanation: str,
    tool_output: dict[str, Any],
    expected_decision: str | None,
    synthetic_note: str,
    trace: list[dict[str, str]],
) -> dict[str, Any]:
    match_expected: bool | None = None
    if expected_decision is not None:
        match_expected = decision == expected_decision
    trace.append(
        {
            "stage": "audit_record",
            "status": "RECORDED",
            "detail": (
                f"Final decision='{decision}', rule='{matched_rule}', "
                f"reason='{reason_code}', simulated=True."
            ),
        }
    )
    result: dict[str, Any] = {
        "case_id": raw_input["case_id"],
        "raw_input": raw_input,
        "normalized_input": normalized_input,
        "validation": {
            "status": validation_status,
            "missing_fields": missing_fields,
        },
        "routing": {
            "decision": decision,
            "matched_rule": matched_rule,
            "reason_code": reason_code,
            "risk_level": risk_level,
            "explanation": explanation,
        },
        "mock_tool_output": tool_output,
        "evaluation": {
            "expected_decision": expected_decision,
            "match_expected": match_expected,
        },
        "simulated": True,
        "trace": trace,
    }
    if synthetic_note:
        result["synthetic_note"] = synthetic_note
    return result


def load_csv_records(input_path: Path) -> list[dict[str, str]]:
    """Load CSV rows preserving all values as raw text strings."""
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, restval="")
        return [dict(row) for row in reader]


def run_batch(
    input_path: Path,
    policy_path: Path = DEFAULT_POLICY_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    output_prefix: str = "triage-results",
    write_summary: bool = True,
    trace_filename: str = "workflow-trace.log",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run triage workflow over all records in a CSV file and write artifacts."""
    policy = load_policy(policy_path)
    records = load_csv_records(input_path)
    results = [triage_case(row, policy) for row in records]

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_out = output_dir / f"{output_prefix}.csv"
    json_out = output_dir / f"{output_prefix}.json"
    trace_out = output_dir / trace_filename

    # Write flat CSV working output preserving original 5 fields.
    fieldnames = [
        "case_id",
        "intent",
        "requested_action",
        "role",
        "expected_decision",
        "decision",
        "validation_status",
        "missing_fields",
        "matched_rule",
        "reason_code",
        "risk_level",
        "tool_invoked",
        "tool_status",
        "action_executed",
        "match_expected",
        "simulated",
        "explanation",
    ]
    with csv_out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for res in results:
            writer.writerow(
                {
                    "case_id": res["raw_input"]["case_id"],
                    "intent": res["raw_input"]["intent"],
                    "requested_action": res["raw_input"]["requested_action"],
                    "role": res["raw_input"]["role"],
                    "expected_decision": res["evaluation"]["expected_decision"] or "",
                    "decision": res["routing"]["decision"],
                    "validation_status": res["validation"]["status"],
                    "missing_fields": ";".join(res["validation"]["missing_fields"]),
                    "matched_rule": res["routing"]["matched_rule"],
                    "reason_code": res["routing"]["reason_code"],
                    "risk_level": res["routing"]["risk_level"],
                    "tool_invoked": res["mock_tool_output"]["tool_name"],
                    "tool_status": res["mock_tool_output"]["status"],
                    "action_executed": str(res["mock_tool_output"]["action_executed"]).lower(),
                    "match_expected": (
                        ""
                        if res["evaluation"]["match_expected"] is None
                        else str(res["evaluation"]["match_expected"]).lower()
                    ),
                    "simulated": "true",
                    "explanation": res["routing"]["explanation"],
                }
            )

    # Write structured JSON output.
    with json_out.open("w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)

    # Write readable plain-text execution trace log.
    decision_counts = Counter(r["routing"]["decision"] for r in results)
    tool_counts = Counter(r["mock_tool_output"]["tool_name"] for r in results)
    evaluated = [r for r in results if r["evaluation"]["match_expected"] is not None]
    matched_count = sum(1 for r in evaluated if r["evaluation"]["match_expected"])

    lines: list[str] = [
        "SIMULATED SUPPORT TRIAGE AGENT WORKFLOW - EXECUTION TRACE",
        f"Policy version : {policy['policy_version']}",
        f"Input file     : {input_path.name}",
        f"Input SHA-256  : {_sha256_file(input_path)}",
        f"Records run    : {len(results)}",
        f"Evaluated match: {matched_count}/{len(evaluated)}",
        "Mode           : LOCAL SIMULATION ONLY (mock tool outputs; no real accounts)",
        "=" * 76,
    ]
    for res in results:
        cid = res["raw_input"]["case_id"] or "<EMPTY>"
        lines.append(
            f"\n[{cid}] intent={res['raw_input']['intent']!r} | "
            f"action={res['raw_input']['requested_action']!r} | "
            f"role={res['raw_input']['role']!r}"
        )
        for step in res["trace"]:
            lines.append(f"  - {step['stage']:<18} [{step['status']}] {step['detail']}")
        lines.append(
            f"  => EXPECTED={res['evaluation']['expected_decision']} | "
            f"OBSERVED={res['routing']['decision']} | "
            f"MATCH={res['evaluation']['match_expected']}"
        )
    trace_out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary: dict[str, Any] = {
        "policy_version": policy["policy_version"],
        "run_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulated_only": True,
        "input_file": str(input_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "input_sha256": _sha256_file(input_path),
        "total_records": len(results),
        "evaluated_records": len(evaluated),
        "matched_expected": matched_count,
        "accuracy_pct": round((matched_count / len(evaluated)) * 100, 2) if evaluated else None,
        "decision_counts": dict(sorted(decision_counts.items())),
        "mock_tool_counts": dict(sorted(tool_counts.items())),
        "outputs": {
            "csv": str(csv_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "json": str(json_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "trace_log": str(trace_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        },
    }
    if write_summary:
        summary_out = output_dir / "run-summary.json"
        with summary_out.open("w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2)

    return results, summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the simulated Support Triage Agent Workflow (local mocks only)."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT_CSV,
        help="Path to input CSV file (default: inputs/practice-data.csv).",
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=DEFAULT_POLICY_PATH,
        help="Path to policy rules JSON file (default: baseline/policy-rules.json).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for generated output files (default: outputs/).",
    )
    parser.add_argument(
        "--output-prefix",
        default="triage-results",
        help="Filename prefix for CSV/JSON outputs.",
    )
    parser.add_argument(
        "--trace-file",
        default="workflow-trace.log",
        help="Filename for execution trace log inside output-dir.",
    )
    parser.add_argument(
        "--no-summary",
        action="store_true",
        help="Skip writing run-summary.json.",
    )
    parser.add_argument(
        "--single",
        action="store_true",
        help="Run a single interactive simulated case instead of batch CSV.",
    )
    parser.add_argument("--case-id", default="", help="Single-case ID.")
    parser.add_argument("--intent", default="", help="Single-case intent.")
    parser.add_argument("--requested-action", default="", help="Single-case requested action.")
    parser.add_argument("--role", default="", help="Single-case role.")
    args = parser.parse_args()

    if args.single:
        policy = load_policy(args.policy)
        result = triage_case(
            {
                "case_id": args.case_id,
                "intent": args.intent,
                "requested_action": args.requested_action,
                "role": args.role,
            },
            policy,
        )
        print(json.dumps(result, indent=2))
        return 0

    _, summary = run_batch(
        input_path=args.input.resolve(),
        policy_path=args.policy.resolve(),
        output_dir=args.output_dir.resolve(),
        output_prefix=args.output_prefix,
        write_summary=not args.no_summary,
        trace_filename=args.trace_file,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
