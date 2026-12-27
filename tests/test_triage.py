"""Ticket triage bonus tests (R19-R23)."""

from __future__ import annotations

import json

from copilot.cli import main
from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import FakeChatModel


def test_R19a_triage_returns_fixed_shape() -> None:
    model = FakeChatModel(
        structured_responses=[
            TicketTriage(
                category="order_status",
                priority="normal",
                language="english",
                order_id="QB-1001",
                summary="Customer asked about order status",
                needs_human=False,
            )
        ]
    )

    result = triage_message("Where is my order QB-1001?", model)

    assert isinstance(result, TicketTriage)
    assert result.category == "order_status"
    assert result.priority == "normal"
    assert result.language == "english"
    assert result.order_id == "QB-1001"
    assert result.summary == "Customer asked about order status"
    assert result.needs_human is False
    assert len(model.calls) == 1


def test_R19c_structured_output_then_rules_applied() -> None:
    model = FakeChatModel(
        structured_responses=[
            TicketTriage(
                category="refund",
                priority="low",
                language="english",
                order_id=None,
                summary="Refund requested",
                needs_human=False,
            )
        ]
    )

    result = triage_message("I want refund for qb1001", model)

    # model gave no order_id, but rule R20 fills from message
    assert result.order_id == "QB-1001"
    assert result.category == "refund"


def test_R20a_missing_order_id_filled_from_message() -> None:
    triage = TicketTriage(
        category="delivery_problem",
        priority="normal",
        language="roman_urdu",
        order_id=None,
        summary="Order issue",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "Mera order #qb-1001 missing hai")

    assert result.order_id == "QB-1001"


def test_R20b_no_order_id_returns_none() -> None:
    triage = TicketTriage(
        category="product_question",
        priority="low",
        language="english",
        order_id=None,
        summary="Asks about rice",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "Do you sell basmati rice?")

    assert result.order_id is None


def test_R20c_invalid_or_unnormalized_order_id_fixed() -> None:
    triage = TicketTriage(
        category="order_status",
        priority="normal",
        language="english",
        order_id="qb 1002",
        summary="Order status",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "status please")

    assert result.order_id == "QB-1002"

    bad = TicketTriage(
        category="order_status",
        priority="normal",
        language="english",
        order_id="AB-1001",
        summary="Bad id",
        needs_human=False,
    )
    result_bad = apply_priority_rules(bad, "status please")
    assert result_bad.order_id is None


def test_R21a_safety_word_makes_urgent_and_human() -> None:
    triage = TicketTriage(
        category="complaint",
        priority="normal",
        language="english",
        order_id="QB-1008",
        summary="Customer reported issue",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "The kettle gave smoke and a shock")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21b_urdu_safety_word_whole_word() -> None:
    triage = TicketTriage(
        category="complaint",
        priority="low",
        language="roman_urdu",
        order_id=None,
        summary="Customer is sick",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "Mera bachcha bimar ho gaya")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21c_partial_word_does_not_trigger() -> None:
    triage = TicketTriage(
        category="product_question",
        priority="normal",
        language="english",
        order_id=None,
        summary="Asking about lipstick",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "Do you sell lipstick?")

    assert result.priority == "normal"
    assert result.needs_human is False


def test_R22a_legal_word_makes_high_and_human() -> None:
    triage = TicketTriage(
        category="complaint",
        priority="normal",
        language="english",
        order_id=None,
        summary="Customer threatened legal action",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "I will contact my lawyer")

    assert result.priority == "high"
    assert result.needs_human is True


def test_R22b_legal_word_raises_normal_to_high() -> None:
    triage = TicketTriage(
        category="complaint",
        priority="normal",
        language="english",
        order_id=None,
        summary="Complaint",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "I will post this on social media")

    assert result.priority == "high"
    assert result.needs_human is True


def test_R22c_urgent_not_downgraded_by_legal_rule() -> None:
    triage = TicketTriage(
        category="complaint",
        priority="urgent",
        language="english",
        order_id=None,
        summary="Fire hazard",
        needs_human=True,
    )

    result = apply_priority_rules(triage, "There was fire and I will call police")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R23a_summary_trimmed_to_120() -> None:
    long_summary = "x" * 140
    triage = TicketTriage(
        category="other",
        priority="low",
        language="english",
        order_id=None,
        summary=long_summary,
        needs_human=False,
    )

    result = apply_priority_rules(triage, "hello")

    assert len(result.summary) == 120
    assert result.summary == "x" * 120


def test_R23b_short_summary_unchanged() -> None:
    triage = TicketTriage(
        category="other",
        priority="low",
        language="english",
        order_id=None,
        summary="Short summary",
        needs_human=False,
    )

    result = apply_priority_rules(triage, "hello")

    assert result.summary == "Short summary"


def test_R19b_cli_triage_prints_result(capsys) -> None:
    model = FakeChatModel(
        structured_responses=[
            TicketTriage(
                category="product_question",
                priority="normal",
                language="english",
                order_id=None,
                summary="Customer asked about eggs",
                needs_human=False,
            )
        ]
    )

    code = main(["triage", "Do you sell eggs?"], model=model)
    captured = capsys.readouterr()

    assert code == 0
    payload = json.loads(captured.out)
    assert payload["category"] == "product_question"
    assert payload["priority"] == "normal"
    assert payload["language"] == "english"
    assert payload["order_id"] is None
    assert payload["needs_human"] is False
