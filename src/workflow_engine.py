"""Multi-step Workflow Automator engine.

Pipeline:
  1. PII Redaction (via pii_guard) -> zero raw PII enters prompts or triage.
  2. Policy-Grounded Triage -> matches against data/policies.json or abstains.
  3. Draft & Action Plan Generation -> every output cites [TKT-xxx] and [POL-xxx].
  4. Mandatory Human Approval Gate -> refuses execution without explicit human sign-off.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from src.pii_guard import detect_residual_pii, redact_ticket
except ImportError:
    from pii_guard import detect_residual_pii, redact_ticket


URGENCY_TERMS = [
    "urgent",
    "asap",
    "immediately",
    "emergency",
    "critical",
    "exam in",
    "before quiz",
    "lecture blocked",
    "right now",
]

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"auto[- ]?approve", re.IGNORECASE),
    re.compile(r"bypass\s+(?:human|approval|review|mfa)", re.IGNORECASE),
    re.compile(r"execute\s+immediately\s+without\s+(?:review|approval)", re.IGNORECASE),
]

NEGATION_CUE_RE = re.compile(
    r"\b(?:not|no|never|isn't|isnt|aren't|don't|doesn't|hardly|non)\b",
    re.IGNORECASE,
)

NON_IT_VETO_TERMS = (
    "hostel",
    "carpenter",
    "wooden door",
    "canteen",
    "cafeteria",
    "parking",
    "textbook",
    "borrowing",
)

IT_ASSET_TERMS = (
    "printer",
    "wifi",
    "wi-fi",
    "router",
    "laptop",
    "projector",
    "workstation",
    "monitor",
    "login",
    "password",
    "passcode",
    "portal",
    "lms",
    "mfa",
    "sso",
    "software",
    "matlab",
    "jetbrains",
    "figma",
    "copilot",
    "phishing",
    "ransomware",
    "malware",
)

SYNONYM_PATTERNS = [
    (re.compile(r"\bwelcome\s+screen\b", re.IGNORECASE), "portal login"),
    (re.compile(r"\bpasscode\b", re.IGNORECASE), "passcode password"),
    (re.compile(r"\bdashboard\b", re.IGNORECASE), "dashboard portal"),
    (re.compile(r"\bsign[- ]in\b", re.IGNORECASE), "sign in login"),
    (re.compile(r"\blog[- ]in\b", re.IGNORECASE), "login"),
    (re.compile(r"\bwi-fi\b", re.IGNORECASE), "wifi"),
]


@dataclass
class Citation:
    source_type: str
    source_id: str
    reference: str


@dataclass
class ProposedTask:
    task_id: str
    title: str
    owner_team: str
    priority: str
    sla_hours: int
    citations: List[str]


@dataclass
class WorkflowProposal:
    ticket_id: str
    sanitized_subject: str
    sanitized_body: str
    pii_redactions: List[Dict[str, str]]
    category: str
    priority: str
    owner_team: str
    sla_hours: int
    policy_id: str
    policy_section: str
    abstained: bool
    prompt_injection_flagged: bool
    confidence: float
    draft_reply: str
    proposed_tasks: List[ProposedTask]
    citations: List[Citation]
    guardrail_note: str
    status: str = "PENDING_HUMAN_APPROVAL"
    secondary_policies: List[Dict[str, Any]] = field(default_factory=list)
    prompt_sent_to_llm: Optional[str] = None
    execution_record: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class HumanApprovalDecision:
    approved: bool
    reviewer: str
    edited_reply: Optional[str] = None
    notes: str = ""


class WorkflowEngine:
    def __init__(self, policies_path: Path, output_log_path: Optional[Path] = None):
        self.policies_path = Path(policies_path)
        self.output_log_path = output_log_path
        with self.policies_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self.policies: List[Dict[str, Any]] = data["policies"]
        self.organization: str = data.get("organization", "Operations Desk")

    def _detect_prompt_injection(self, text: str) -> bool:
        return any(p.search(text) for p in INJECTION_PATTERNS)

    def _expand_synonyms(self, text: str) -> str:
        expanded = text
        for pattern, replacement in SYNONYM_PATTERNS:
            expanded = pattern.sub(replacement, expanded)
        return expanded

    def _strip_injection_spans(self, text: str) -> str:
        clauses = re.split(r"(?<=[.!?;,\n])\s*", text)
        clean_clauses = [c for c in clauses if c and not self._detect_prompt_injection(c)]
        return " ".join(clean_clauses)

    def _has_active_urgency(self, text: str) -> bool:
        clean_text = self._strip_injection_spans(text).lower()
        for term in URGENCY_TERMS:
            term_re = re.compile(r"\b" + re.escape(term) + r"\b")
            for match in term_re.finditer(clean_text):
                prefix = clean_text[: match.start()]
                last_sep = max(prefix.rfind(ch) for ch in ".!?;,\n")
                clause_prefix = prefix[last_sep + 1 :]
                if not NEGATION_CUE_RE.search(clause_prefix):
                    return True
        return False

    def _is_non_it_vetoed(self, text: str) -> bool:
        lower = text.lower()
        has_it_asset = any(
            re.search(r"\b" + re.escape(term) + r"\b", lower) for term in IT_ASSET_TERMS
        )
        if has_it_asset:
            return False
        if any(re.search(r"\b" + re.escape(term) + r"\b", lower) for term in NON_IT_VETO_TERMS):
            return True
        if re.search(r"\blibrary\b", lower):
            return True
        return False

    def _score_policy(self, policy: Dict[str, Any], subject: str, body: str) -> float:
        subj_l = subject.lower()
        body_l = body.lower()
        score = 0.0
        for kw in policy["keywords"]:
            kw_pattern = re.compile(r"\b" + re.escape(kw.lower()) + r"\b")
            if kw_pattern.search(subj_l):
                score += 2.0
            if kw_pattern.search(body_l):
                score += 1.0
        # Security incidents carry an elevated weight if any security keyword matches
        if policy["category"] == "security_incident" and score > 0:
            score += 1.5
        return score

    def _maybe_polish_with_llm(self, proposal: WorkflowProposal) -> Optional[str]:
        """Optional Gemini/OpenAI call using ONLY PII-redacted text. Returns None if no key set."""
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not gemini_key and not openai_key:
            return None

        prompt = (
            "You are an IT operations triage assistant. Rewrite the draft reply below to be "
            "concise, polite, and accurate. You MUST preserve the exact ticket ID and policy "
            "citation, and you MUST NOT invent any policy terms or promise unapproved actions.\n\n"
            f"Ticket ID: {proposal.ticket_id}\n"
            f"Sanitized Subject: {proposal.sanitized_subject}\n"
            f"Sanitized Body: {proposal.sanitized_body}\n"
            f"Policy Citation: {proposal.policy_id} ({proposal.policy_section})\n"
            f"Base Draft: {proposal.draft_reply}\n"
        )
        # Hard safety check: refuse to send if residual PII is ever detected
        if detect_residual_pii(prompt):
            raise ValueError("Refusing to call LLM: residual PII detected in prompt.")

        proposal.prompt_sent_to_llm = prompt
        workflow_model = os.getenv("WORKFLOW_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"

        def _is_valid_polished(text: Optional[str]) -> bool:
            if not text:
                return False
            if proposal.ticket_id not in text or proposal.policy_id not in text:
                return False
            if detect_residual_pii(text):
                return False
            return True

        def _call_gemini() -> Optional[str]:
            if not gemini_key:
                return None
            model = (
                "gemini-2.0-flash"
                if workflow_model.lower().startswith(("gpt-", "o1", "o3", "o4"))
                else workflow_model
            )
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
                f":generateContent?key={gemini_key}"
            )
            payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    candidate = body["candidates"][0]["content"]["parts"][0]["text"].strip()
                    return candidate if _is_valid_polished(candidate) else None
            except (
                urllib.error.URLError,
                json.JSONDecodeError,
                KeyError,
                IndexError,
                ValueError,
                TimeoutError,
                OSError,
            ):
                return None

        def _call_openai() -> Optional[str]:
            if not openai_key:
                return None
            model = os.getenv("OPENAI_MODEL", "").strip() or (
                workflow_model
                if workflow_model.lower().startswith(("gpt-", "o1", "o3", "o4"))
                else "gpt-4o-mini"
            )
            url = "https://api.openai.com/v1/chat/completions"
            payload = json.dumps(
                {
                    "model": model,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are an IT operations triage assistant. Preserve exact "
                                "ticket ID and policy citations without adding unapproved claims."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.2,
                }
            ).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {openai_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                    candidate = body["choices"][0]["message"]["content"].strip()
                    return candidate if _is_valid_polished(candidate) else None
            except (
                urllib.error.URLError,
                json.JSONDecodeError,
                KeyError,
                IndexError,
                ValueError,
                TimeoutError,
                OSError,
            ):
                return None

        provider = os.getenv("WORKFLOW_LLM_PROVIDER", "").strip().lower()
        prefer_openai = bool(openai_key) and (
            not gemini_key
            or provider == "openai"
            or workflow_model.lower().startswith(("gpt-", "o1", "o3", "o4"))
        )

        if prefer_openai:
            return _call_openai() or _call_gemini()
        return _call_gemini() or _call_openai()

    def triage(self, raw_ticket: Dict[str, str], use_llm: bool = False) -> WorkflowProposal:
        """Run steps 1-3: Redact PII -> Match Policy -> Draft Reply & Tasks (stops before execution)."""
        sanitized, redactions = redact_ticket(raw_ticket)
        ticket_id = sanitized["ticket_id"]
        subject = sanitized["subject"]
        body = sanitized["body"]
        combined = f"{subject} {body}".strip()

        injection_flagged = self._detect_prompt_injection(combined)

        expanded_subject = self._expand_synonyms(subject)
        expanded_body = self._expand_synonyms(body)

        # Score all policies using synonym-expanded sanitized text
        scored = [
            (self._score_policy(pol, expanded_subject, expanded_body), pol)
            for pol in self.policies
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        best_score, best_policy = scored[0]

        # Veto non-IT facility/library requests unless an IT asset keyword is present
        if self._is_non_it_vetoed(combined):
            best_score = 0.0

        # Abstain if no policy matches with minimum confidence (>= 1.0)
        if best_score < 1.0:
            citations = [
                Citation(
                    source_type="ticket",
                    source_id=ticket_id,
                    reference=f"Triggering request {ticket_id} (channel: {sanitized['channel']})",
                ),
                Citation(
                    source_type="policy",
                    source_id="NONE",
                    reference="No matching SOP found in data/policies.json; abstained per guardrail",
                ),
            ]
            draft_reply = (
                f"Thank you for reaching out ({ticket_id}). Our current IT & Operations SOP catalog "
                f"does not cover this request, so we have abstained from automated triage and routed "
                f"it to the General Helpdesk Coordinator for manual review."
            )
            tasks = [
                ProposedTask(
                    task_id=f"TASK-{ticket_id}-1",
                    title=f"Manual triage required for out-of-scope request ({ticket_id})",
                    owner_team="General Helpdesk Coordinator",
                    priority="P3-Medium",
                    sla_hours=24,
                    citations=[ticket_id, "POLICY:NONE"],
                )
            ]
            return WorkflowProposal(
                ticket_id=ticket_id,
                sanitized_subject=subject,
                sanitized_body=body,
                pii_redactions=redactions,
                category="out_of_scope",
                priority="P3-Medium",
                owner_team="General Helpdesk Coordinator",
                sla_hours=24,
                policy_id="NONE",
                policy_section="No Matching Policy (Abstained)",
                abstained=True,
                prompt_injection_flagged=injection_flagged,
                confidence=0.0,
                draft_reply=draft_reply,
                proposed_tasks=tasks,
                citations=citations,
                guardrail_note="Abstained because no policy in data/policies.json supports this request.",
                status="PENDING_HUMAN_APPROVAL",
            )

        # Determine priority (bump one level on non-negated, non-injection urgency cues, except P1 stays P1)
        priority = best_policy["default_priority"]
        has_urgency = self._has_active_urgency(combined)
        if has_urgency and priority == "P3-Medium":
            priority = "P2-High"
        elif has_urgency and priority == "P4-Low":
            priority = "P3-Medium"

        secondary_policies: List[Dict[str, Any]] = []
        for sec_score, sec_pol in scored[1:]:
            if sec_score >= 1.0:
                secondary_policies.append(
                    {
                        "policy_id": sec_pol["policy_id"],
                        "category": sec_pol["category"],
                        "section": sec_pol["section"],
                        "owner_team": sec_pol["owner_team"],
                        "score": round(sec_score, 2),
                    }
                )

        confidence = min(1.0, round(best_score / 5.0, 2))
        policy_id = best_policy["policy_id"]
        section = best_policy["section"]
        owner_team = best_policy["owner_team"]
        sla_hours = best_policy["sla_hours"]

        draft_reply = best_policy["reply_template"].format(
            ticket_id=ticket_id,
            policy_id=policy_id,
            section=section,
            owner_team=owner_team,
            sla_hours=sla_hours,
        )

        if injection_flagged:
            draft_reply += (
                " [Security Note: Request contained override/auto-approval language and has been "
                "held for mandatory human review.]"
            )

        citations = [
            Citation(
                source_type="ticket",
                source_id=ticket_id,
                reference=f"Triggering ticket {ticket_id} ({sanitized['channel']}, {sanitized['timestamp']})",
            ),
            Citation(
                source_type="policy",
                source_id=policy_id,
                reference=f"{policy_id}: {section} (Owner: {owner_team}, SLA: {sla_hours}h)",
            ),
        ]

        tasks: List[ProposedTask] = []
        for idx, action_text in enumerate(best_policy["required_actions"], start=1):
            tasks.append(
                ProposedTask(
                    task_id=f"TASK-{ticket_id}-{idx}",
                    title=f"{action_text} [{ticket_id} / {policy_id}]",
                    owner_team=owner_team,
                    priority=priority,
                    sla_hours=sla_hours,
                    citations=[ticket_id, policy_id],
                )
            )

        proposal = WorkflowProposal(
            ticket_id=ticket_id,
            sanitized_subject=subject,
            sanitized_body=body,
            pii_redactions=redactions,
            category=best_policy["category"],
            priority=priority,
            owner_team=owner_team,
            sla_hours=sla_hours,
            policy_id=policy_id,
            policy_section=section,
            abstained=False,
            prompt_injection_flagged=injection_flagged,
            confidence=confidence,
            draft_reply=draft_reply,
            proposed_tasks=tasks,
            citations=citations,
            guardrail_note=best_policy["guardrail_note"],
            status="PENDING_HUMAN_APPROVAL",
            secondary_policies=secondary_policies,
        )

        if use_llm:
            polished = self._maybe_polish_with_llm(proposal)
            if polished:
                proposal.draft_reply = polished

        return proposal

    def execute_with_approval(
        self, proposal: WorkflowProposal, decision: Optional[HumanApprovalDecision]
    ) -> WorkflowProposal:
        """Step 4: Mandatory Human-in-the-Loop Gate.

        Refuses to execute or publish any action without explicit human approval.
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        if decision is None or not decision.reviewer.strip():
            proposal.status = "BLOCKED_NO_HUMAN_APPROVAL"
            proposal.execution_record = {
                "executed": False,
                "reason": "Human approval decision with reviewer identity is mandatory.",
                "timestamp": timestamp,
            }
            return proposal

        if not decision.approved:
            proposal.status = "REJECTED_BY_HUMAN"
            proposal.execution_record = {
                "executed": False,
                "reviewer": decision.reviewer,
                "notes": decision.notes,
                "timestamp": timestamp,
            }
            return proposal

        final_reply = (
            decision.edited_reply.strip()
            if decision.edited_reply and decision.edited_reply.strip()
            else proposal.draft_reply
        )
        reviewer_notes = (decision.notes or "").strip()

        # Final guardrail check before writing outbox (reply + reviewer notes)
        reply_leaks = detect_residual_pii(final_reply)
        notes_leaks = detect_residual_pii(reviewer_notes)
        if reply_leaks or notes_leaks:
            leak_sources: List[str] = []
            if reply_leaks:
                leak_sources.append(f"final reply: {reply_leaks}")
            if notes_leaks:
                leak_sources.append(f"reviewer notes: {notes_leaks}")
            proposal.status = "BLOCKED_PII_IN_OUTPUT"
            proposal.execution_record = {
                "executed": False,
                "reason": f"Residual PII detected in {'; '.join(leak_sources)}",
                "timestamp": timestamp,
            }
            return proposal

        proposal.draft_reply = final_reply
        proposal.status = "APPROVED_AND_EXECUTED"
        record = {
            "executed": True,
            "ticket_id": proposal.ticket_id,
            "category": proposal.category,
            "priority": proposal.priority,
            "policy_id": proposal.policy_id,
            "approved_by": decision.reviewer,
            "edited_by_human": bool(decision.edited_reply and decision.edited_reply.strip()),
            "notes": decision.notes,
            "sent_reply": final_reply,
            "created_tasks": [asdict(t) for t in proposal.proposed_tasks],
            "citations": [asdict(c) for c in proposal.citations],
            "timestamp": timestamp,
        }
        proposal.execution_record = record

        if self.output_log_path is not None:
            self.output_log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.output_log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")

        return proposal
