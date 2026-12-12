"""PII redaction and prompt-safety guardrails.

Ensures no raw personal data (names, emails, phones, IDs, gov IDs, IPs)
ever enters prompts, triage logic, or outbound logs.
"""

from __future__ import annotations

import re
from typing import Dict, List, Tuple

ALLOWLISTED_NON_PERSON_ENTITIES = {
    "Lab 304",
    "Lab 102",
    "Lab 105",
    "Lab 202",
    "Lab 301",
    "Computer Lab",
    "MATLAB",
    "JetBrains",
    "Figma",
    "GitHub Copilot",
    "IEEE Club",
    "AWS",
    "GCP",
    "Azure",
    "Accounts Officer",
    "InfoSec",
    "Helpdesk",
    "AI Student Club",
    "Student Rep",
    "Lab Asst",
    "Staff Desk",
    "Roll No",
    "Student ID",
}

_NON_PERSON_ENTITY_LOWER = {item.lower() for item in ALLOWLISTED_NON_PERSON_ENTITIES}

_NON_PERSON_TOKENS = {
    "lab",
    "computer",
    "student",
    "helpdesk",
    "infosec",
    "accounts",
    "officer",
    "coordinator",
    "department",
    "campus",
    "portal",
    "system",
    "server",
    "network",
    "projector",
    "printer",
    "router",
    "laptop",
    "workstation",
    "monitor",
    "keyboard",
    "scanner",
    "software",
    "license",
    "cloud",
    "credits",
    "seminar",
    "hall",
    "auditorium",
    "workshop",
    "hackathon",
    "club",
    "team",
    "room",
    "hostel",
    "canteen",
    "library",
    "basement",
    "parking",
    "fee",
    "deposit",
    "receipt",
    "invoice",
    "payment",
    "refund",
    "tuition",
    "exam",
    "quiz",
    "lecture",
    "course",
    "elective",
    "capstone",
    "project",
    "security",
    "phishing",
    "malware",
    "ransomware",
    "password",
    "passcode",
    "login",
    "dashboard",
    "reset",
    "account",
    "access",
    "support",
    "infrastructure",
    "management",
    "finance",
    "academic",
    "facilities",
    "github",
    "copilot",
    "figma",
    "jetbrains",
    "matlab",
    "aws",
    "gcp",
    "azure",
    "ieee",
    "roll",
    "staff",
    "desk",
    "rep",
    "asst",
    "please",
    "thank",
    "thanks",
    "hello",
    "dear",
    "urgent",
    "warning",
    "error",
    "issue",
    "ticket",
    "policy",
    "section",
    "redacted",
    "unknown",
    "none",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "jan",
    "feb",
    "mar",
    "apr",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
    "good",
    "morning",
    "afternoon",
    "evening",
    "best",
    "regards",
    "warm",
    "kind",
    "stuck",
    "outside",
    "double",
    "charged",
    "android",
    "windows",
    "linux",
    "macos",
    "ubuntu",
    "python",
    "algorithms",
    "general",
    "source",
    "hardware",
    "equipment",
    "faults",
    "booking",
    "bookings",
    "turnstile",
    "gate",
    "biometric",
    "north",
    "entrance",
}

_UNPREFIXED_NAME_PATTERN = re.compile(r"\b([A-Z][a-z]{1,20}\s+[A-Z][a-z]{1,20})\b")

PII_PATTERNS: List[Tuple[str, str, re.Pattern]] = [
    (
        "EMAIL",
        "[REDACTED_EMAIL]",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    ),
    (
        "GOV_ID",
        "[REDACTED_GOV_ID]",
        re.compile(r"\b(?:\d{4}[-\s]\d{4}[-\s]\d{4}|\d{3}-\d{2}-\d{4})\b"),
    ),
    (
        "INSTITUTIONAL_ID",
        "[REDACTED_ID]",
        re.compile(r"\b(?:KJSIT-\d{4}-\d{3,5}|STU-\d{4,6}|EMP-\d{4,6})\b", re.IGNORECASE),
    ),
    (
        "IP_ADDRESS",
        "[REDACTED_IP]",
        re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    ),
    (
        "PHONE",
        "[REDACTED_PHONE]",
        re.compile(r"(?:\+?\d{1,3}[-\s]?)?(?:\(?\d{3,5}\)?[-\s]?\d{3,5}[-\s]?\d{2,5})\b"),
    ),
    (
        "PERSON_NAME",
        "[REDACTED_NAME]",
        re.compile(
            r"(?:(?<=[Mm]y name is )|(?<=I am )|(?<=I'm )|(?<=Prof\. )|(?<=Dr\. )|(?<=Mr\. )|(?<=Ms\. ))"
            r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)"
        ),
    ),
]


def _is_valid_phone(match_text: str) -> bool:
    digits = re.sub(r"\D", "", match_text)
    # Require 10-13 digits to avoid redacting room numbers, years, or fee amounts like 1500
    return 10 <= len(digits) <= 13


def redact_text(text: str) -> Tuple[str, List[Dict[str, str]]]:
    """Redact PII from text and return (sanitized_text, findings)."""
    if not text:
        return "", []

    sanitized = text
    findings: List[Dict[str, str]] = []

    for label, token, pattern in PII_PATTERNS:
        def _replacer(match: re.Match, _label: str = label, _token: str = token) -> str:
            raw = match.group(0)
            if _label == "PHONE" and not _is_valid_phone(raw):
                return raw
            findings.append({"type": _label, "replacement": _token})
            return _token

        sanitized = pattern.sub(_replacer, sanitized)

    def _unprefixed_replacer(match: re.Match) -> str:
        phrase = match.group(1)
        if phrase.lower() in _NON_PERSON_ENTITY_LOWER:
            return phrase
        tokens = phrase.split()
        if any(tok.lower() in _NON_PERSON_TOKENS for tok in tokens):
            return phrase
        findings.append({"type": "PERSON_NAME", "replacement": "[REDACTED_NAME]"})
        return "[REDACTED_NAME]"

    sanitized = _UNPREFIXED_NAME_PATTERN.sub(_unprefixed_replacer, sanitized)
    return sanitized, findings


def redact_ticket(ticket: Dict[str, str]) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """Return a PII-sanitized copy of a ticket dict plus a summary of redactions."""
    all_findings: List[Dict[str, str]] = []

    sanitized_subject, subj_findings = redact_text(ticket.get("subject", ""))
    sanitized_body, body_findings = redact_text(ticket.get("body", ""))
    all_findings.extend(subj_findings)
    all_findings.extend(body_findings)

    if ticket.get("requester"):
        all_findings.append({"type": "REQUESTER_HEADER", "replacement": "[REDACTED_REQUESTER]"})

    sanitized_ticket = {
        "ticket_id": ticket.get("ticket_id", "TKT-UNKNOWN"),
        "channel": ticket.get("channel", "unknown"),
        "timestamp": ticket.get("timestamp", ""),
        "requester": "[REDACTED_REQUESTER]",
        "subject": sanitized_subject,
        "body": sanitized_body,
    }
    return sanitized_ticket, all_findings


def detect_residual_pii(text: str) -> List[str]:
    """Verify no obvious raw PII (emails, 10+ digit phones, institutional/gov IDs) remains."""
    if not text:
        return []
    leaks: List[str] = []
    for label, _, pattern in PII_PATTERNS:
        if label == "PERSON_NAME":
            continue
        for m in pattern.finditer(text):
            if label == "PHONE" and not _is_valid_phone(m.group(0)):
                continue
            leaks.append(label)
    return leaks
