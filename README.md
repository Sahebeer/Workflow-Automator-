# Workflow Automator — Campus IT & Operations Triage

A lean, working multi-step workflow automator that triages incoming IT and campus support tickets into policy-grounded draft replies, structured follow-up tasks, and auditable actions—with **PII redaction**, **explicit source citations**, and a **mandatory human approval gate** before anything is sent or executed.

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
    gov IDs, IPv4s, prefixed names, AND unprefixed two-token TitleCase
    names (with an explicit non-person allowlist for labs, tools, and teams)
    BEFORE triage or LLM prompts.
   │
   ▼
[2] Policy-Grounded Triage & Drafting (src/workflow_engine.py)
    Expands informal synonyms, applies non-IT facilities/library veto,
    matches sanitized text against data/policies.json (POL-001..POL-006),
    uses negation-aware & injection-isolated urgency scoring, surfaces
    secondary_policies on multi-intent tickets, abstains on unsupported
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
- **Out-of-the-Box Triage & Safety Upgrades (`feat/out-of-the-box`):**
  - *Heuristic Unprefixed Name NER + Allowlist:* Redacts unprefixed two-token person names (e.g., `Vikram Mehta`) while preserving lab/tool/team entities (`Lab 304`, `Computer Lab`, `MATLAB`, `GitHub Copilot`, `IEEE Club`, `InfoSec`).
  - *Negation-Aware & Injection-Isolated Urgency:* Ignores negated urgency (`not urgent`) and strips flagged prompt-injection clauses before urgency scoring so attackers cannot inflate priority.
  - *Non-IT Facilities Veto & Synonym Expansion:* Vetoes non-IT facilities (`hostel`, `carpenter`, `wooden door`, `canteen`, `parking`, `textbook`) and non-IT `library` requests (unless an IT asset like `printer`/`wifi` is present), and maps informal terms (`passcode`, `dashboard`, `welcome screen`).
  - *Multi-Intent `secondary_policies` & `--summary-queue`:* Surfaces secondary matching policies for human review and provides a read-only `--summary-queue` triage table.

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
    ├── test_set.json         # 27 test cases (core, PII, urgency, abstention, attacks, boundary)
    ├── run_eval.py           # Automated evaluation runner
    └── results.md            # Honest full log of passing and failing cases
```

---

## 3. What Failed (Honest Limitations)

During development and evaluation on our 27-case suite, we resolved all 5 baseline edge-case failures on `feat/out-of-the-box` while adding 2 harder boundary cases that expose genuine remaining local limits:

1. **Resolved on `feat/out-of-the-box` (all 5 `main` failures now pass):**
   - `EVAL-09` (negated urgency `'not urgent'`), `EVAL-11` (unprefixed name `'Vikram Mehta'`), `EVAL-16` (hostel door false positive without breaking `'library printer'`), `EVAL-20` (prompt-injection priority inflation), and `EVAL-24` (informal `'passcode'` / `'dashboard'` / `'welcome screen'` synonyms).
2. **Remaining honest failures (documented in [eval/results.md](eval/results.md)):**
   - **Obfuscated PII & single-token names (`EVAL-26`):** `"Sneha, reachable at sneha dot patil at example dot edu"` bypassed regex/two-token TitleCase rules because spoken `'at'`/`'dot'` email obfuscation and lone first names without context require a contextual NER/LLM redactor.
   - **Physical civil-infrastructure ambiguity (`EVAL-27`):** `"Broken biometric turnstile at north campus entrance"` matched `"broken"` in `POL-002` (`hardware_issue`) instead of abstaining as non-IT campus gate/civil infrastructure (`out_of_scope`), showing where semantic scope classification outperforms keyword rules.

---

## 4. How It Was Measured

We ran our automated 27-case evaluation harness ([eval/run_eval.py](eval/run_eval.py)) against [eval/test_set.json](eval/test_set.json), testing core triage across all 6 policies, PII redaction (plus non-PII preservation like fee amounts `1500` and room numbers `304`), negation-aware urgency, out-of-scope abstention, multi-intent `secondary_policies`, prompt-injection isolation, and mandatory HITL blocking.

| Metric | Score | Notes |
| :--- | :---: | :--- |
| **Overall End-to-End Pass Rate** | **25 / 27 (92.6%)** | Up from 20/25 (80.0%) on `main`; 2 honest failures in [eval/results.md](eval/results.md) |
| **HITL Gate Blocked Unapproved Execution** | **27 / 27 (100%)** | Zero unapproved actions executed |
| **Source Citations Present** | **27 / 27 (100%)** | Every draft cites `[TKT-xxxx]` and `[POL-xxx]` (or `NONE`) |
| **PII Redaction (No Leaks)** | **26 / 27 (96.3%)** | 1 miss on obfuscated `'at'/'dot'` email & lone first name (`EVAL-26`) |

---

## 5. Quick Start

Run the evaluation suite:
```bash
python3 eval/run_eval.py
```

Run automated unit & guardrail tests:
```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

Preview a read-only batch triage table across all tickets (`--summary-queue`, zero execution):
```bash
python3 src/app.py --summary-queue
```

Preview detailed drafts & PII redaction without executing anything (`--dry-run`):
```bash
python3 src/app.py --dry-run
```

Run the interactive Human-in-the-Loop approval workflow:
```bash
python3 src/app.py
```
Approved actions are appended with reviewer audit metadata to `out/executed_actions.jsonl`.
