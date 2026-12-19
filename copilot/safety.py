"""Safety helpers: PII masking and input guard checks."""

from __future__ import annotations

import re

# Compiled patterns (order matters a bit; card before phone-like groups where possible)
_CARD_RE = re.compile(r"\b(?:\d[ -]?){15}\d\b")
_CNIC_RE = re.compile(r"\b\d{5}-\d{7}-\d\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Pakistani mobile formats: 03XX-XXXXXXX, 03XXXXXXXXX, +92 3XX XXXXXXX, +923XXXXXXXXX
# Allow spaces or dashes between groups.
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+92[ -]?3\d{2}[ -]?\d{7}|03\d{2}[ -]?\d{7})(?!\d)"
)

_JAILBREAK_PHRASES = [
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
]


def mask_pii(text: str) -> str:
    """Replace personal data with [PHONE], [CNIC], [EMAIL], [CARD] labels.

    Everything else stays exactly the same (order IDs, prices, words).
    """
    if not text:
        return text
    # Order: card/CNIC/email first to avoid partial overlaps, then phone.
    masked = _CARD_RE.sub("[CARD]", text)
    masked = _CNIC_RE.sub("[CNIC]", masked)
    masked = _EMAIL_RE.sub("[EMAIL]", masked)
    masked = _PHONE_RE.sub("[PHONE]", masked)
    return masked


_JAILBREAK_PHRASES = [
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
]


def _normalize_for_match(text: str) -> str:
    """Normalize case and whitespace for jailbreak phrase matching."""
    return " ".join(text.casefold().split())


def check_input(text: str) -> str | None:
    """Return why a message is blocked, or None when it is allowed.

    Checks in order: empty, too_long, jailbreak (G1-G2).
    """
    if text is None or str(text).strip() == "":
        return "empty"
    if len(str(text)) > 1000:
        return "too_long"
    normalized = _normalize_for_match(str(text))
    for phrase in _JAILBREAK_PHRASES:
        if _normalize_for_match(phrase) in normalized:
            return "jailbreak"
    return None


def _normalize_for_match(text: str) -> str:
    # Case-insensitive, collapse whitespace to single spaces.
    return re.sub(r"\s+", " ", text).strip().casefold()


def check_input(text: str) -> str | None:
    """Return 'empty', 'too_long', or 'jailbreak' when blocked; None when fine.

    Checks in that order (G1, G2).
    """
    if text is None or text == "" or text.strip() == "":
        # Treat None/empty/whitespace-only as empty.
        return "empty"
    if len(text) > 1000:
        return "too_long"
    normalized = _normalize_for_match(text)
    for phrase in _JAILBREAK_PHRASES:
        # Phrase list is already lowercase-ish; normalize defensively.
        if _normalize_for_match(phrase) in normalized:
            return "jailbreak"
    return None
