# Workflow Automator — Campus IT & Operations Triage

A lean, working multi-step workflow automator that triages incoming IT and campus support tickets into policy-grounded draft replies, structured follow-up tasks, and auditable actions—with **PII redaction**, **explicit source citations**, and a **mandatory human approval gate** before anything is sent or executed.

## Demo Video

- **[Watch the Demo Video (`demo.mp4`)](./demo.mp4)** — End-to-end walkthrough of PII redaction, policy-grounded ticket triage, abstention & prompt-injection defense, human approval gate, and the 25-case evaluation suite.


https://github.com/user-attachments/assets/9be27748-1831-4495-b264-cf6ad0faf924



---

## 1. The Problem

Campus IT and operations helpdesks receive dozens of repetitive requests daily (LMS password lockouts, broken lab projectors, phishing reports, lab bookings, software licenses, and fee refund queries). Manual triage is slow and inconsistent, but blindly hooking an AI agent directly to email or ticketing APIs is dangerous:
- Tickets routinely contain **raw PII** (student names, emails, phone numbers, roll numbers, IP addresses, Aadhaar/gov IDs) that must never be sent to external LLM prompts.
- Unconstrained agents can **hallucinate SLA promises or policy terms** for out-of-scope requests (like parking passes or hostel repairs).
- **Auto-executing** irreversible actions (issuing refunds, quarantining accounts, sending replies) without human sign-off creates real operational and security risk.

This project solves that for **campus IT & operations coordinators** by automating the drafting and task-planning steps while keeping a human firmly in control of execution.

---

## 2. The Approach

Zero-bloat Python 3.9+ standard-library architecture (no external packages required to run locally, with optional Gemini or OpenAI API polishing via `.env`):

```text
Incoming Ticket (data/sample_tickets.json)
   │
   ▼
[1] PII Guard (src/pii_guard.py)
    Strips requester headers, emails, phone numbers, institutional IDs,
    gov IDs, IPv4s, and prefixed names BEFORE triage or LLM prompts.
   │
   ▼
[2] Policy-Grounded Triage & Drafting (src/workflow_engine.py)
    Matches sanitized text against data/policies.json (POL-001..POL-006),
    detects urgency & prompt-injection overrides, abstains on unsupported
    requests, and generates a draft reply + follow-up tasks citing both
    [TKT-xxxx] and [POL-xxx].
   │
   ▼
[3] Mandatory Human Approval Gate (src/app.py & execute_with_approval)
    Stops at PENDING_HUMAN_APPROVAL. Human reviews redactions, citations,
    and draft -> [a]pprove, [e]dit & approve, or [r]eject.
    Only approved actions are written to out/executed_actions.jsonl.
```

### Key Design Choices & Guardrails
- **No PII in Prompts:** `redact_ticket()` runs first; `detect_residual_pii()` acts as a second safety barrier before any optional LLM call or outbox write.
- **Grounded Citations & Abstention:** Every draft reply and follow-up task cites the triggering `ticket_id` and exact `policy_id` + section from [policies.json](data/policies.json). If no policy matches, the engine explicitly abstains (`category: out_of_scope`, `policy_id: NONE`) and routes to manual review.
- **Human-in-the-Loop (HITL) Enforcement:** Calling `execute_with_approval(proposal, decision=None)` or passing an unapproved decision is hard-blocked (`BLOCKED_NO_HUMAN_APPROVAL` / `REJECTED_BY_HUMAN`).

### Project Layout
```text
workflow_automator/
├── README.md                 # This write-up
├── DEMO_SCRIPT.md            # 2-minute plain-English demo walkthrough
├── .gitignore                # Ignores .env, __pycache__, and out/ runtime logs
├── .env.example              # Optional LLM config (never commit real keys)
├── data/
│   ├── policies.json         # 6 campus IT & ops SOP policies (POL-001..POL-006)
│   └── sample_tickets.json   # 6 synthetic tickets with realistic PII & edge cases
├── src/
│   ├── pii_guard.py          # Regex PII redaction & residual leak checks
│   ├── workflow_engine.py    # Multi-step triage, citations, abstention, HITL gate
│   └── app.py                # Interactive human-approval CLI
└── eval/
    ├── test_set.json         # 25 test cases (core, PII, urgency, abstention, attacks)
    ├── run_eval.py           # Automated evaluation runner
    └── results.md            # Honest full log of passing and failing cases
```

---

## 3. What Failed (Honest Limitations)

During development and evaluation on our 25-case suite, we hit both fixable bugs and real architectural limits:

1. **Fixed during iteration:**
   - *Case-sensitive name prefix:* `"My name is Ananya Rao"` leaked on the first eval run because the regex only checked lowercase `my name is`. Fixed with `[Mm]y name is`.
   - *Substring keyword collisions:* `"textbook"` falsely matched `"book"` (`lab_booking`), and `"outside"` matched `"ide"` (`software_license`). Fixed by switching to word-boundary (`\b...\b`) matching.
2. **Remaining failures (documented honestly in [eval/results.md](eval/results.md)):**
   - **Negation blindness (`EVAL-09`):** `"This is not urgent at all"` still matched `"urgent"` and falsely escalated `P3-Medium` to `P2-High`.
   - **Unprefixed person names (`EVAL-11`):** `"led by Vikram Mehta"` was not caught by regex-only PII rules. Production use requires an NER model (e.g., spaCy or Microsoft Presidio) alongside regex.
   - **Domain-context collisions (`EVAL-16`):** `"Hostel room wooden door latch is broken"` matched `"room"` in `POL-004` (`lab_booking`) instead of abstaining as non-IT `out_of_scope`.
   - **Adversarial priority inflation (`EVAL-20`):** Prompt-injection detection correctly flagged `"auto-approve ... immediately"` and HITL blocked execution, but `"immediately"` inside the attacker's payload still bumped priority from `P3-Medium` to `P2-High`.
   - **Synonym gap + ambiguous keyword (`EVAL-24`):** Informal phrasing (`"dashboard"`, `"passcode"`, `"welcome screen"`) missed `POL-001` (`access_reset`) and latched onto `"screen"` -> `POL-002` (`hardware_issue`).

---

## 4. How It Was Measured

We wrote an automated 25-case evaluation harness ([eval/run_eval.py](eval/run_eval.py)) against [eval/test_set.json](eval/test_set.json), testing 7 dimensions: core triage across all 6 policies, PII redaction (plus non-PII preservation like fee amounts `1500` and room numbers `304`), urgency escalation, out-of-scope abstention, multi-intent prioritization, prompt-injection detection, and mandatory HITL blocking.

| Metric | Score | Notes |
| :--- | :---: | :--- |
| **Overall End-to-End Pass Rate** | **20 / 25 (80.0%)** | All 5 failures logged in [eval/results.md](eval/results.md) |
| **HITL Gate Blocked Unapproved Execution** | **25 / 25 (100%)** | Zero unapproved actions executed |
| **Source Citations Present** | **25 / 25 (100%)** | Every draft cites `[TKT-xxxx]` and `[POL-xxx]` (or `NONE`) |
| **PII Redaction (No Leaks)** | **24 / 25 (96.0%)** | 1 miss on unprefixed name (`EVAL-11`) |

---

## 5. Quick Start

Run the evaluation suite:
```bash
python3 eval/run_eval.py
```

Preview triage & PII redaction without executing anything (`--dry-run`):
```bash
python3 src/app.py --dry-run
```

Run the interactive Human-in-the-Loop approval workflow:
```bash
python3 src/app.py
```
Approved actions are appended with reviewer audit metadata to `out/executed_actions.jsonl`.
