"""Ticket triage bonus (R19-R23). Plain rules after structured model output."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .store import normalize_order_id

Category = Literal[
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
]
Priority = Literal["low", "normal", "high", "urgent"]
Language = Literal["english", "urdu", "roman_urdu", "mixed"]

SAFETY_WORDS = [
    "fire",
    "smoke",
    "spark",
    "sparks",
    "shock",
    "burn",
    "burnt",
    "poison",
    "poisoning",
    "vomit",
    "vomiting",
    "sick",
    "hospital",
    "aag",
    "dhuan",
    "dhuaan",
    "bimar",
    "bimaar",
    "ulti",
]
LEGAL_WORDS = [
    "lawyer",
    "wakeel",
    "court",
    "police",
    "legal",
    "viral",
    "social media",
    "facebook",
    "tiktok",
]

_PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}


class TicketTriage(BaseModel):
    """Structured triage result for one customer message."""

    category: Category
    priority: Priority
    language: Language
    order_id: str | None = None
    summary: str = Field(default="")
    needs_human: bool = False


def _contains_whole_word(text: str, terms: list[str]) -> bool:
    """Return True when any term appears as a whole word/phrase (case-insensitive)."""
    haystack = text.casefold()
    for term in terms:
        pattern = r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)"
        if re.search(pattern, haystack):
            return True
    return False


def _extract_order_id_from_text(text: str) -> str | None:
    """Return first valid QuickBasket order ID found in free text, else None."""
    if not text:
        return None
    # Capture common forms: QB1001, QB-1001, QB 1001, #qb-1001
    pattern = re.compile(r"(?<![A-Za-z0-9])#?(QB[- ]?\d{4})(?!\d)", re.IGNORECASE)
    for match in pattern.finditer(text):
        normalized = normalize_order_id(match.group(1))
        if normalized is not None:
            return normalized
    return None


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Apply R20-R23 deterministically and return a new TicketTriage."""
    data = triage.model_dump()

    # R20: normalize provided order_id; if missing/invalid, try to extract from message.
    normalized = normalize_order_id(data.get("order_id"))
    if normalized is None:
        normalized = _extract_order_id_from_text(text or "")
    data["order_id"] = normalized

    # R23: summary max 120 chars.
    summary = str(data.get("summary") or "")
    if len(summary) > 120:
        summary = summary[:120]
    data["summary"] = summary

    # R21: safety words => urgent + needs_human.
    message = text or ""
    if _contains_whole_word(message, SAFETY_WORDS):
        data["priority"] = "urgent"
        data["needs_human"] = True

    # R22: legal/public words => at least high + needs_human (never downgrade).
    if _contains_whole_word(message, LEGAL_WORDS):
        data["needs_human"] = True
        current = str(data.get("priority", "low"))
        if _PRIORITY_RANK.get(current, 0) < _PRIORITY_RANK["high"]:
            data["priority"] = "high"

    return TicketTriage(**data)


def get_triage_model() -> Any:
    """Return configured model for triage (config-only model creation)."""
    from .config import get_model

    return get_model()


def triage_message(text: str, model: Any | None = None) -> TicketTriage:
    """Return a structured TicketTriage for one message (R19)."""
    model = model or get_triage_model()
    structured = model.with_structured_output(TicketTriage)
    raw = structured.invoke(text)
    if isinstance(raw, TicketTriage):
        triage = raw
    elif isinstance(raw, dict):
        triage = TicketTriage(**raw)
    else:
        # Support pydantic-like objects returned by structured output wrappers.
        triage = TicketTriage.model_validate(raw)
    return apply_priority_rules(triage, text)
