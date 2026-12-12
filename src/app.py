#!/usr/bin/env python3
"""Interactive CLI for the Campus IT & Operations Workflow Automator.

Flow:
  Ingest Ticket -> Redact PII -> Policy Triage & Draft -> Mandatory Human Approval -> Execute/Log
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import List

try:
    from src.pii_guard import detect_residual_pii
    from src.workflow_engine import HumanApprovalDecision, WorkflowEngine, WorkflowProposal
except ImportError:
    from pii_guard import detect_residual_pii
    from workflow_engine import HumanApprovalDecision, WorkflowEngine, WorkflowProposal


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_POLICIES = ROOT_DIR / "data" / "policies.json"
DEFAULT_TICKETS = ROOT_DIR / "data" / "sample_tickets.json"
DEFAULT_OUTBOX = ROOT_DIR / "out" / "executed_actions.jsonl"


def print_proposal(p: WorkflowProposal) -> None:
    print("\n" + "=" * 72)
    print(f"TICKET: {p.ticket_id} | STATUS: {p.status}")
    print("-" * 72)
    print(f"Sanitized Subject : {p.sanitized_subject}")
    print(f"Sanitized Body    : {p.sanitized_body}")
    pii_summary = ", ".join(sorted({r["type"] for r in p.pii_redactions})) or "None detected"
    print(f"PII Redacted      : {len(p.pii_redactions)} item(s) ({pii_summary})")
    if p.prompt_injection_flagged:
        print("WARNING           : Prompt-injection / auto-approval override detected!")
    print("-" * 72)
    print(f"Category          : {p.category} (confidence: {p.confidence})")
    print(f"Priority / SLA    : {p.priority} | {p.sla_hours}h | Owner: {p.owner_team}")
    print(f"Policy Citation   : {p.policy_id} - {p.policy_section}")
    if p.secondary_policies:
        sec_str = ", ".join(
            f"{sp['policy_id']} ({sp['category']})" for sp in p.secondary_policies
        )
        print(f"Secondary Intents : {sec_str} [review multi-intent routing]")
    print(f"Guardrail Note    : {p.guardrail_note}")
    print("\nDraft Reply (NOT SENT YET):")
    print(f"  {p.draft_reply}")
    print("\nProposed Follow-Up Tasks (NOT CREATED YET):")
    for t in p.proposed_tasks:
        print(f"  - [{t.task_id}] {t.title} (Owner: {t.owner_team}, Priority: {t.priority})")
    print("\nCitations:")
    for c in p.citations:
        print(f"  - [{c.source_type}:{c.source_id}] {c.reference}")
    print("=" * 72)


def print_summary_queue(proposals: List[WorkflowProposal]) -> None:
    print("\n" + "=" * 98)
    print(
        f"{'Ticket ID':<10} | {'Category':<18} | {'Policy':<8} | {'Priority':<11} | "
        f"{'PII':<5} | {'Secondary':<16} | {'Flags / Status'}"
    )
    print("-" * 98)
    for p in proposals:
        sec = ",".join(sp["policy_id"] for sp in p.secondary_policies) or "-"
        flags: List[str] = []
        if p.abstained:
            flags.append("ABSTAINED")
        if p.prompt_injection_flagged:
            flags.append("INJECTION")
        flags.append(p.status)
        print(
            f"{p.ticket_id:<10} | {p.category:<18} | {p.policy_id:<8} | {p.priority:<11} | "
            f"{len(p.pii_redactions):<5} | {sec:<16} | {', '.join(flags)}"
        )
    print("=" * 98)
    print("[SUMMARY-QUEUE] Dry-run triage view only. Zero actions executed (HITL approval required).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Workflow Automator with PII Guard & HITL Approval")
    parser.add_argument("--tickets", type=Path, default=DEFAULT_TICKETS, help="Path to tickets JSON")
    parser.add_argument("--policies", type=Path, default=DEFAULT_POLICIES, help="Path to policies JSON")
    parser.add_argument("--outbox", type=Path, default=DEFAULT_OUTBOX, help="Path to audit outbox JSONL")
    parser.add_argument("--ticket-id", type=str, default=None, help="Process only one ticket ID")
    parser.add_argument("--dry-run", action="store_true", help="Show drafts only; never execute")
    parser.add_argument(
        "--summary-queue",
        action="store_true",
        help="Show a dry-run triage summary table for all loaded tickets and exit (zero execution)",
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Polish drafts with Gemini or OpenAI if GEMINI_API_KEY or OPENAI_API_KEY is set",
    )
    parser.add_argument(
        "--reviewer",
        type=str,
        default=os.getenv("WORKFLOW_REVIEWER_NAME", "ops-reviewer"),
        help="Human reviewer name for audit log",
    )
    args = parser.parse_args()

    engine = WorkflowEngine(args.policies, output_log_path=args.outbox)
    with args.tickets.open("r", encoding="utf-8") as f:
        tickets: List[dict] = json.load(f)

    if args.ticket_id:
        tickets = [t for t in tickets if t.get("ticket_id") == args.ticket_id]
        if not tickets:
            print(f"No ticket found with ID {args.ticket_id}")
            return

    if args.summary_queue:
        print(f"Loaded {len(tickets)} ticket(s). Mode: SUMMARY-QUEUE (dry-run, no execution)")
        proposals = [engine.triage(raw_ticket, use_llm=args.use_llm) for raw_ticket in tickets]
        print_summary_queue(proposals)
        return

    print(f"Loaded {len(tickets)} ticket(s). Mode: {'DRY-RUN (no execution)' if args.dry_run else 'INTERACTIVE HITL APPROVAL'}")

    for raw_ticket in tickets:
        proposal = engine.triage(raw_ticket, use_llm=args.use_llm)
        print_proposal(proposal)

        if args.dry_run:
            print("[DRY-RUN] Stopped at PENDING_HUMAN_APPROVAL. No external action taken.")
            continue

        while True:
            try:
                choice = input("Human Approval Gate -> [a]pprove, [e]dit & approve, [r]eject, [s]kip, [q]uit: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\nInput cancelled. Exiting review queue.")
                return
            if choice == "a":
                result = engine.execute_with_approval(
                    proposal,
                    HumanApprovalDecision(approved=True, reviewer=args.reviewer, notes="Approved as drafted"),
                )
                if result.execution_record and result.execution_record.get("executed"):
                    print(f"-> {result.status}. Logged to {args.outbox}")
                    break
                reason = (result.execution_record or {}).get("reason", "Execution blocked by guardrail.")
                print(f"-> {result.status}: {reason} No action logged.")
                continue
            elif choice == "e":
                try:
                    edited = input("Enter revised reply text (keep ticket/policy citations): ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\nInput cancelled. Exiting review queue.")
                    return
                if not edited:
                    print("Empty edit entered; returning to approval prompt.")
                    continue
                missing_citations: List[str] = []
                if proposal.ticket_id not in edited:
                    missing_citations.append(proposal.ticket_id)
                if not proposal.abstained and proposal.policy_id not in edited:
                    missing_citations.append(proposal.policy_id)
                if missing_citations and not detect_residual_pii(edited):
                    print(
                        f"WARNING: Edited reply omits required citation(s): "
                        f"{', '.join(missing_citations)}."
                    )
                    try:
                        confirm = input("Proceed without missing citation(s)? [y/N]: ").strip().lower()
                    except (EOFError, KeyboardInterrupt):
                        print("\nInput cancelled. Exiting review queue.")
                        return
                    if confirm not in ("y", "yes"):
                        print("Edit cancelled; please include the required citations.")
                        continue
                result = engine.execute_with_approval(
                    proposal,
                    HumanApprovalDecision(
                        approved=True,
                        reviewer=args.reviewer,
                        edited_reply=edited,
                        notes="Edited and approved by human reviewer",
                    ),
                )
                if result.execution_record and result.execution_record.get("executed"):
                    print(f"-> {result.status}. Logged to {args.outbox}")
                    break
                reason = (result.execution_record or {}).get("reason", "Execution blocked by guardrail.")
                print(f"-> {result.status}: {reason} No action logged.")
                continue
            elif choice == "r":
                try:
                    reason = input("Rejection reason: ").strip() or "Rejected by reviewer"
                except (EOFError, KeyboardInterrupt):
                    print("\nInput cancelled. Exiting review queue.")
                    return
                result = engine.execute_with_approval(
                    proposal,
                    HumanApprovalDecision(approved=False, reviewer=args.reviewer, notes=reason),
                )
                print(f"-> {result.status}. No action executed.")
                break
            elif choice == "s":
                print("-> Skipped. Remains PENDING_HUMAN_APPROVAL.")
                break
            elif choice == "q":
                print("Exiting review queue.")
                return
            else:
                print("Invalid option. Choose a, e, r, s, or q.")


if __name__ == "__main__":
    main()
