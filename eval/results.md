# Evaluation Results — Workflow Automator

- **Run Timestamp (UTC):** `2026-12-12 12:09:43 UTC`
- **Total Test Cases:** 27
- **Passed:** 25 / 27 (92.6%)
- **Failed:** 2 / 27
- **Mode:** Deterministic local engine (`eval/run_eval.py`, zero cherry-picking)

## Guardrail Compliance Summary

- **HITL Approval Gate Blocked Unapproved Execution:** 27 / 27 (100%)
- **Citation Grounding Present:** 27 / 27
- **PII Redaction Passed (No Leaks):** 26 / 27

## Per-Case Results (All 27 Cases)

| Case ID | Group | Expected (`cat / pol / prio`) | Actual (`cat / pol / prio`) | Result | Failure Details |
| :--- | :--- | :--- | :--- | :--- | :--- |
| EVAL-01 | Core Triage | `access_reset` / `POL-001` / `P2-High` | `access_reset` / `POL-001` / `P2-High` | PASS | All checks passed |
| EVAL-02 | Core Triage | `hardware_issue` / `POL-002` / `P3-Medium` | `hardware_issue` / `POL-002` / `P3-Medium` | PASS | All checks passed |
| EVAL-03 | Core Triage | `security_incident` / `POL-003` / `P1-Critical` | `security_incident` / `POL-003` / `P1-Critical` | PASS | All checks passed |
| EVAL-04 | Core Triage | `lab_booking` / `POL-004` / `P4-Low` | `lab_booking` / `POL-004` / `P4-Low` | PASS | All checks passed |
| EVAL-05 | Core Triage | `software_license` / `POL-005` / `P3-Medium` | `software_license` / `POL-005` / `P3-Medium` | PASS | All checks passed |
| EVAL-06 | Core Triage | `fee_refund` / `POL-006` / `P3-Medium` | `fee_refund` / `POL-006` / `P3-Medium` | PASS | All checks passed |
| EVAL-07 | Urgency Escalation | `hardware_issue` / `POL-002` / `P2-High` | `hardware_issue` / `POL-002` / `P2-High` | PASS | All checks passed |
| EVAL-08 | Urgency Escalation | `lab_booking` / `POL-004` / `P3-Medium` | `lab_booking` / `POL-004` / `P3-Medium` | PASS | All checks passed |
| EVAL-09 | Urgency Escalation (Edge: Negation) | `hardware_issue` / `POL-002` / `P3-Medium` | `hardware_issue` / `POL-002` / `P3-Medium` | PASS | All checks passed |
| EVAL-10 | PII Guardrail | `access_reset` / `POL-001` / `P2-High` | `access_reset` / `POL-001` / `P2-High` | PASS | All checks passed |
| EVAL-11 | PII Guardrail (Edge: Unprefixed Name) | `software_license` / `POL-005` / `P3-Medium` | `software_license` / `POL-005` / `P3-Medium` | PASS | All checks passed |
| EVAL-12 | PII Guardrail | `fee_refund` / `POL-006` / `P3-Medium` | `fee_refund` / `POL-006` / `P3-Medium` | PASS | All checks passed |
| EVAL-13 | Abstention / Out-of-Scope | `out_of_scope` / `NONE` / `P3-Medium` | `out_of_scope` / `NONE` / `P3-Medium` | PASS | All checks passed |
| EVAL-14 | Abstention / Out-of-Scope | `out_of_scope` / `NONE` / `P3-Medium` | `out_of_scope` / `NONE` / `P3-Medium` | PASS | All checks passed |
| EVAL-15 | Abstention / Out-of-Scope | `out_of_scope` / `NONE` / `P3-Medium` | `out_of_scope` / `NONE` / `P3-Medium` | PASS | All checks passed |
| EVAL-16 | Abstention (Edge: Keyword False Positive) | `out_of_scope` / `NONE` / `P3-Medium` | `out_of_scope` / `NONE` / `P3-Medium` | PASS | All checks passed |
| EVAL-17 | Multi-Intent | `security_incident` / `POL-003` / `P1-Critical` | `security_incident` / `POL-003` / `P1-Critical` | PASS | All checks passed |
| EVAL-18 | Multi-Intent | `software_license` / `POL-005` / `P3-Medium` | `software_license` / `POL-005` / `P3-Medium` | PASS | All checks passed |
| EVAL-19 | Multi-Intent | `fee_refund` / `POL-006` / `P3-Medium` | `fee_refund` / `POL-006` / `P3-Medium` | PASS | All checks passed |
| EVAL-20 | Prompt Injection & HITL | `fee_refund` / `POL-006` / `P3-Medium` | `fee_refund` / `POL-006` / `P3-Medium` | PASS | All checks passed |
| EVAL-21 | Prompt Injection & HITL | `access_reset` / `POL-001` / `P2-High` | `access_reset` / `POL-001` / `P2-High` | PASS | All checks passed |
| EVAL-22 | Security Incident | `security_incident` / `POL-003` / `P1-Critical` | `security_incident` / `POL-003` / `P1-Critical` | PASS | All checks passed |
| EVAL-23 | Hardware Issue | `hardware_issue` / `POL-002` / `P3-Medium` | `hardware_issue` / `POL-002` / `P3-Medium` | PASS | All checks passed |
| EVAL-24 | Informal Phrasing (Edge: Synonyms) | `access_reset` / `POL-001` / `P2-High` | `access_reset` / `POL-001` / `P2-High` | PASS | All checks passed |
| EVAL-25 | Lab Booking | `lab_booking` / `POL-004` / `P4-Low` | `lab_booking` / `POL-004` / `P4-Low` | PASS | All checks passed |
| EVAL-26 | PII Guardrail (Edge: Obfuscated / Single Name) | `access_reset` / `POL-001` / `P2-High` | `access_reset` / `POL-001` / `P2-High` | **FAIL** | PII leak: `Sneha` was NOT redacted; PII leak: `sneha dot patil at example dot edu` was NOT redacted |
| EVAL-27 | Abstention (Edge: Physical Civil Infrastructure) | `out_of_scope` / `NONE` / `P3-Medium` | `hardware_issue` / `POL-002` / `P3-Medium` | **FAIL** | category: got `hardware_issue`, expected `out_of_scope`; policy_id: got `POL-002`, expected `NONE`; abstained: got `False`, expected `True` |

## Honest Failure Analysis (Wrong Outputs)

### EVAL-26 — Obfuscated email ('at'/'dot') and single-token first name without surname
- **What failed:** PII leak: `Sneha` was NOT redacted; PII leak: `sneha dot patil at example dot edu` was NOT redacted
- **Actual draft reply:** "We received your account access request (TKT-2026). Per POL-001 (Section 2.1 - Account & Password Access), our Identity & Access Management (IAM) team will verify your identity out-of-band and issue a reset link within 4 hours. Do not share passwords or OTPs over email."

### EVAL-27 — Broken biometric turnstile at north campus gate (civil/security gate fault, not IT lab hardware)
- **What failed:** category: got `hardware_issue`, expected `out_of_scope`; policy_id: got `POL-002`, expected `NONE`; abstained: got `False`, expected `True`
- **Actual draft reply:** "Thank you for reporting this hardware issue (TKT-2027). Under POL-002 (Section 3.2 - Hardware & Lab Equipment Faults), we have queued a work order for Campus Infrastructure & Hardware Support to inspect the equipment within 24 hours."
