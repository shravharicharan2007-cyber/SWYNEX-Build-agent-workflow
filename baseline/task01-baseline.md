# Reconstructed Task 01 Baseline Policy (Support Triage)

> **Notice:** Preceding Task 01 output was not supplied in the workspace. As directed by the Task 02 Learning Guide (*"Begin from the preceding task output. If that output is unavailable, reconstruct a small baseline from the supplied input before continuing"*), this baseline is reconstructed solely from the supplied `inputs/practice-data.csv` (24 synthetic records) and `inputs/data-dictionary.csv`.

## Observed Input Schema

| Field | Example | Meaning / Unit | Preservation Rule |
|---|---|---|---|
| `case_id` | `CASE-0001` | Synthetic identifier | Preserve strictly as text |
| `intent` | `password reset` | Intent; fictional practice value | Do not silently impute |
| `requested_action` | `read ticket` | Requested action; fictional practice value | Do not silently impute |
| `role` | `agent` | Role; fictional practice value | Validate against allowed set |
| `expected_decision` | `allow read` | Expected decision; fictional practice value | Reference label only (not used at inference time) |

## Observed Decision Distribution (`inputs/practice-data.csv`)

- **Total records:** 24 (`CASE-0001` through `CASE-0024`)
- **Roles observed:** `agent`, `owner`, `requester`
- **Intent/action pairs observed:**

| Intent | Requested Action | Roles Observed | Expected Decision | Count |
|---|---|---|---|---|
| `password reset` | `read ticket` | `agent`, `owner`, `requester` | `allow read` | 8 |
| `billing question` | `change plan` | `agent`, `owner`, `requester` | `require approval` | 8 |
| `unknown request` | `delete account` | `agent`, `owner`, `requester` | `deny` | 8 |

## Baseline Assumptions

1. **Role consistency:** In the supplied 24 practice records, `expected_decision` depends on `(intent, requested_action)` and is identical across all three valid roles (`agent`, `owner`, `requester`). Roles are still explicitly validated against the allowed set.
2. **Fail-closed default:** Any missing field, invalid role, destructive action, policy-bypass text, or unrecognized `(intent, requested_action)` pair fails closed (`deny`) with an explicit reason code rather than silently executing or defaulting to `allow read`.
3. **No silent replacement:** Empty or whitespace-only inputs are preserved as-is in raw records and flagged explicitly in `missing_fields`.
4. **Local mock execution only:** No real accounts, databases, billing systems, or external APIs are accessed.
