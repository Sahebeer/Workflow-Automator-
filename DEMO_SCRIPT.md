# 2-Minute Plain-English Demo Script — Workflow Automator

**Target length:** ~2 minutes (screen recording of terminal + `eval/results.md`)  
**Audience:** Hiring managers, faculty, or operations leads (no jargon required)

---

## 0:00–0:25 — The Problem (25 seconds)
```bash
cd /Users/sahebjotsb/Documents/intern_exercises/workflow_automator && clear
grep -A 8 "TKT-1001" data/sample_tickets.json
```
> "Campus IT desks get flooded with repetitive tickets—locked accounts, broken lab projectors, phishing reports, fee refund queries. You want AI to speed up triage, but you can't just wire an AI directly to email: tickets contain student phone numbers and IDs, AI can make up policy promises, and you never want a bot auto-sending replies or issuing refunds without a human checking first.  
> So I built a lean **Workflow Automator** that redacts personal data first, drafts policy-cited replies and tasks, and stops at a mandatory human approval gate."

---

## 0:25–1:25 — Live Walkthrough of the Working App (60 seconds)
*(Terminal open in `workflow_automator/`)*

1. **Run the interactive CLI on a ticket with PII:**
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

## 1:25–2:00 — Honest 25-Case Evaluation & Failure Case (35 seconds)
```bash
python3 eval/run_eval.py
head -n 50 eval/results.md
```

> "To measure quality honestly, I built a 25-case automated test suite covering all 6 policies, PII leaks, urgency rules, out-of-scope requests, and prompt-injection attacks.  
> It passes **20 out of 25 cases (80%)**, with **100% pass rate on the human approval gate and source citations**.  
> Just as importantly, I logged the **5 real failures**: for example, in `EVAL-09`, a ticket saying *'this is not urgent at all'* still triggered an urgency bump because keyword matching misses negation; and in `EVAL-11`, an unprefixed name (*'led by Vikram Mehta'*) slipped past regex rules—showing exactly where a production version would add an NER model and semantic classifier."
