"""Local mock tools for the simulated support triage agent workflow.

All functions in this module are strictly local, deterministic simulations.
No external APIs, databases, credentials, or real customer accounts are used.
"""

from __future__ import annotations

from typing import Any


def mock_read_ticket(case_id: str, intent: str, role: str) -> dict[str, Any]:
    """Simulate a read-only ticket lookup."""
    return {
        "tool_name": "mock_read_ticket",
        "simulated": True,
        "status": "OK_SIMULATED",
        "mutated_state": False,
        "action_executed": True,
        "operation": "read_only_ticket_lookup",
        "case_id": case_id,
        "ticket_summary": {
            "intent_category": intent,
            "viewer_role": role,
            "ticket_status": "OPEN_SIMULATED",
            "suggested_macro": "PASSWORD_RESET_VERIFICATION_CHECKLIST",
            "contains_pii": False,
        },
        "message": (
            f"Simulated read-only ticket summary returned for {case_id}; "
            "no real account or production system was accessed."
        ),
    }


def mock_request_approval(
    case_id: str,
    intent: str,
    requested_action: str,
    role: str,
) -> dict[str, Any]:
    """Simulate queuing a sensitive action for human approval."""
    return {
        "tool_name": "mock_request_approval",
        "simulated": True,
        "status": "PENDING_APPROVAL_SIMULATED",
        "mutated_state": False,
        "action_executed": False,
        "operation": "enqueue_human_approval",
        "approval_id": f"APR-SIM-{case_id}",
        "case_id": case_id,
        "requested_action": requested_action,
        "intent_category": intent,
        "requested_by_role": role,
        "required_approver_role": "billing_manager_simulated",
        "message": (
            f"Action '{requested_action}' for {case_id} held in simulated approval queue "
            f"(APR-SIM-{case_id}); not executed."
        ),
    }


def mock_log_denial(
    case_id: str,
    reason_code: str,
    explanation: str,
    role: str,
    requested_action: str,
) -> dict[str, Any]:
    """Simulate recording a fail-closed denial in a local audit log."""
    return {
        "tool_name": "mock_log_denial",
        "simulated": True,
        "status": "DENIED_LOGGED_SIMULATED",
        "mutated_state": False,
        "action_executed": False,
        "blocked": True,
        "operation": "record_policy_denial",
        "audit_id": f"AUD-SIM-{case_id}",
        "case_id": case_id,
        "role": role,
        "requested_action": requested_action,
        "reason_code": reason_code,
        "message": explanation,
    }


def mock_quarantine_input(
    case_id: str,
    missing_fields: list[str],
    reason_code: str,
    explanation: str,
) -> dict[str, Any]:
    """Simulate quarantining an incomplete or empty ticket intake record."""
    ref_id = case_id if case_id.strip() else "EMPTY-CASE-ID"
    return {
        "tool_name": "mock_quarantine_input",
        "simulated": True,
        "status": "QUARANTINED_SIMULATED",
        "mutated_state": False,
        "action_executed": False,
        "blocked": True,
        "operation": "quarantine_incomplete_input",
        "quarantine_id": f"QRN-SIM-{ref_id}",
        "case_id": case_id,
        "missing_fields": list(missing_fields),
        "reason_code": reason_code,
        "message": explanation,
    }
