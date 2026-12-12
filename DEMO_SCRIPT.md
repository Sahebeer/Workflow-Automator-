# 2-Minute Plain-English Demo Script — Workflow Automator

**Target length:** ~2 minutes (screen recording of terminal + `eval/results.md`)  
**Audience:** Hiring managers, faculty, or operations leads (no jargon required)

---

## 0:00–0:25 — The Problem (25 seconds)
> "Campus IT desks get flooded with repetitive tickets—locked accounts, broken lab projectors, phishing reports, fee refund queries. You want AI to speed up triage, but you can't just wire an AI directly to email: tickets contain student phone numbers and IDs, AI can make up policy promises, and you never want a bot auto-sending replies or issuing refunds without a human checking first.  
> So I built a lean **Workflow Automator** that redacts personal data first, drafts policy-cited replies and tasks, and stops at a mandatory human approval gate."

---

## 0:25–1:25 — Live Walkthrough of the Working App (60 seconds)
*(Terminal open in `workflow_automator/`)*

1. **Preview the read-only queue summary first (`--summary-queue`):**
   ```bash
   python3 src/app.py --summary-queue
   ```
   - "This gives an operations lead an instant triage table—category, policy, priority, PII counts, and secondary multi-intent policy hints—with zero actions executed."
2. **Run the interactive CLI on a ticket with PII:**
   ```bash
   python3 src/app.py --ticket-id TKT-1001
   ```
2. **Point out the 3 guardrails on screen:**
   - **PII Redaction:** "Notice the original ticket had a student's name, roll number, phone number, and email. Before any triage or prompt runs, our PII guard strips all 5 items into `[REDACTED_NAME]`, `[REDACTED_ID]`, `[REDACTED_PHONE]`, and `[REDACTED_EMAIL]`."
   - **Source Citations:** "It matched `POL-001` (Account & Password Access) and drafted a reply plus 3 follow-up tasks—every single one citing both the triggering ticket `TKT-1001` and policy `POL-001`."
   - **Human Approval Gate:** "Nothing has been sent yet—the status is `PENDING_HUMAN_APPROVAL`. I can type `e` to edit the draft, `r` to reject it, or `a` to approve and execute."
3. **Approve (`a`) and show the audit log:**
   - Show the confirmation line logging reviewer identity, timestamp, and approved actions to `out/executed_actions.jsonl`.
4. **Briefly show abstention on an out-of-scope ticket (`TKT-1006`, parking pass):**
   ```bash
   python3 src/app.py --ticket-id TKT-1006 --dry-run
   ```
   - "Because our policy file has no parking pass rule, the system abstains (`policy_id: NONE`) and routes it to a human coordinator instead of making up an answer."

---

## 1:25–2:00 — Honest 27-Case Evaluation & Failure Case (35 seconds)
*(Run `python3 eval/run_eval.py` and open `eval/results.md`)*

> "To measure quality honestly, I expanded our automated suite to **27 cases** covering all 6 policies, PII leaks, negation-aware urgency, out-of-scope abstention, multi-intent secondary policies, and prompt-injection isolation.  
> On `feat/out-of-the-box`, it passes **25 out of 27 cases (92.6%)**, up from 20/25 (80%) on `main`, with **100% pass rate on the human approval gate and source citations** and all 5 baseline edge-case failures fixed (`EVAL-09`, `EVAL-11`, `EVAL-16`, `EVAL-20`, `EVAL-24`).  
> Just as importantly, I kept **2 harder boundary failures** logged honestly: in `EVAL-26`, an obfuscated email (`'sneha dot patil at example dot edu'`) and lone first name slip past local rules; and in `EVAL-27`, a broken physical campus entrance turnstile matches `'broken'` in IT hardware (`POL-002`)—showing clearly where production NER and semantic scope classification add value."
