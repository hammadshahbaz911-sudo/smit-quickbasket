"""Store: orders, products, refunds, tickets. Plain Python, no AI."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .config import store_today
from .safety import mask_pii

_ORDER_RE = re.compile(r"^QB-(\d{4})$")
_REASON_MAP = {
    "damaged": "damaged",
    "wrong_item": "wrong_item",
    "missing": "missing",
    "expired": "expired",
    "not_working": "not_working",
    "changed_mind": "changed_mind",
}
_ALLOWED_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}
_ALLOWED_PRIORITIES = {"low", "normal", "high", "urgent"}
_REASON_BY_CATEGORY = {
    "fresh": {"damaged", "wrong_item", "missing", "expired"},
    "grocery": {"damaged", "wrong_item", "missing", "expired", "changed_mind"},
    "household": {"damaged", "wrong_item", "missing", "changed_mind"},
    "electronics": {"damaged", "wrong_item", "missing", "not_working"},
}
_WINDOW_DAYS = {"fresh": 1, "grocery": 7, "household": 7, "electronics": 7}


def normalize_order_id(text: str | None) -> str | None:
    """Normalize order IDs like qb1001 / QB 1001 / #qb-1001 to QB-1001."""
    if text is None:
        return None
    # Extract letters+digits pattern; be permissive about separators.
    cleaned = str(text).strip().upper()
    cleaned = cleaned.replace("#", "")
    cleaned = cleaned.replace(" ", "")
    cleaned = cleaned.replace("_", "")
    # Allow missing dash: QB1001
    m = re.fullmatch(r"QB-?(\d{4})", cleaned)
    if not m:
        # Also handle cases where non-alnum surrounds it? No - spec says "Anything else is not an order ID."
        # But allow e.g. '#qb-1001' already handled; be strict otherwise.
        return None
    return f"QB-{m.group(1)}"


def _mask_phone_display(phone: str) -> str:
    """Mask phone for order display: first 4 and last 2 digits, like 0300-*****67.

    We preserve the original formatting skeleton but hide middle digits.
    """
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 6:
        # Fallback: don't leak; mask middle.
        if len(digits) <= 2:
            return "*" * len(digits)
        return digits[:1] + "*" * (len(digits) - 2) + digits[-1:]
    first4 = digits[:4]
    last2 = digits[-2:]
    middle_len = len(digits) - 6
    masked_digits = first4 + ("*" * middle_len) + last2

    # Rebuild using original string's digit positions when lengths match.
    if len(digits) == len(masked_digits):
        out = []
        i = 0
        for ch in phone:
            if ch.isdigit():
                out.append(masked_digits[i])
                i += 1
            else:
                out.append(ch)
        # If original had no separators but we want the example style, keep original style.
        return "".join(out)
    # Generic fallback.
    return f"{first4}-{'*' * 5}{last2}"


def _normalize_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    r = str(reason).strip().casefold()
    r = r.replace("-", "_").replace(" ", "_")
    r = re.sub(r"_+", "_", r)
    return _REASON_MAP.get(r)


def _parse_date(value: str | None) -> date | None:
    if value is None:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


class Store:
    def __init__(self, data_dir: str | Path = "data", today: str | None = None, db_path: str | Path | None = None):
        self.data_dir = Path(data_dir)
        self.today = _parse_date(today) if today is not None else _parse_date(store_today())
        if self.today is None:
            raise ValueError("today could not be determined")
        self._orders = self._load_json("orders.json")
        self._products = self._load_json("products.json")
        self._orders_by_id: dict[str, dict[str, Any]] = {
            o["order_id"]: o for o in self._orders
        }
        self._products_by_sku: dict[str, dict[str, Any]] = {
            str(p["sku"]).upper(): p for p in self._products
        }
        self.db_path = str(db_path) if db_path is not None else None
        self._db_lock = threading.Lock()
        self._conn: sqlite3.Connection | None = None
        # Per-store state.
        self._tickets: list[dict[str, Any]] = []
        self._refunds: list[dict[str, Any]] = []
        self._refunded_keys: set[tuple[str, str]] = set()
        self._next_ticket = 1
        self._next_refund = 1
        if self.db_path is not None:
            self._init_db()
            self._load_persisted_state()

    def _init_db(self) -> None:
        assert self.db_path is not None
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._db_lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS store_refunds (
                    refund_id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    amount INTEGER NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS store_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    summary TEXT NOT NULL,
                    category TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    order_id TEXT
                )
                """
            )
            self._conn.commit()

    def _load_persisted_state(self) -> None:
        assert self._conn is not None
        with self._db_lock:
            refund_rows = self._conn.execute(
                "SELECT refund_id, order_id, sku, reason, amount FROM store_refunds ORDER BY refund_id"
            ).fetchall()
            ticket_rows = self._conn.execute(
                "SELECT ticket_id, summary, category, priority, order_id FROM store_tickets ORDER BY ticket_id"
            ).fetchall()
        self._refunds = [dict(row) for row in refund_rows]
        self._refunded_keys = {(str(r["order_id"]), str(r["sku"]).upper()) for r in self._refunds}
        self._tickets = [dict(row) for row in ticket_rows]
        if self._refunds:
            self._next_refund = max(int(str(r["refund_id"]).split("-")[1]) for r in self._refunds) + 1
        if self._tickets:
            self._next_ticket = max(int(str(t["ticket_id"]).split("-")[1]) for t in self._tickets) + 1

    def _persist_refund(self, record: dict[str, Any]) -> None:
        if self._conn is None:
            return
        with self._db_lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO store_refunds (refund_id, order_id, sku, reason, amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record["refund_id"],
                    record["order_id"],
                    record["sku"],
                    record["reason"],
                    int(record["amount"]),
                ),
            )
            self._conn.commit()

    def _persist_ticket(self, record: dict[str, Any]) -> None:
        if self._conn is None:
            return
        with self._db_lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO store_tickets (ticket_id, summary, category, priority, order_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    record["ticket_id"],
                    record["summary"],
                    record["category"],
                    record["priority"],
                    record.get("order_id"),
                ),
            )
            self._conn.commit()

    def _load_json(self, name: str) -> list[dict[str, Any]]:
        path = self.data_dir / name
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError(f"{name} must contain a JSON list")
        return data

    def _order_items_display(self, order: dict[str, Any]) -> list[dict[str, Any]]:
        items = []
        for item in order.get("items", []):
            sku = str(item["sku"]).upper()
            product = self._products_by_sku.get(sku, {})
            qty = int(item["qty"])
            price = int(item["price"])
            items.append(
                {
                    "sku": sku,
                    "name": product.get("name", ""),
                    "category": product.get("category", ""),
                    "qty": qty,
                    "price": price,
                    "line_total": qty * price,
                }
            )
        return items

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        norm = normalize_order_id(order_id)
        if norm is None:
            return None
        order = self._orders_by_id.get(norm)
        if order is None:
            return None
        return {
            "order_id": order["order_id"],
            "customer_name": order["customer_name"],
            "phone": _mask_phone_display(order.get("phone", "")),
            "area": order.get("area", ""),
            "note": mask_pii(order.get("note", "") or ""),
            "status": order.get("status", ""),
            "placed_on": order.get("placed_on"),
            "delivered_on": order.get("delivered_on"),
            "items": self._order_items_display(order),
            "delivery_fee": int(order.get("delivery_fee", 0)),
            "total": int(order.get("total", 0)),
        }

    def find_products(self, query: str) -> list[dict[str, Any]]:
        q = (query or "").strip().casefold()
        if not q:
            return []
        results: list[dict[str, Any]] = []
        for p in self._products:
            sku = str(p.get("sku", ""))
            name = str(p.get("name", ""))
            hay = f"{sku} {name}".casefold()
            if q in hay:
                results.append(
                    {
                        "sku": sku.upper(),
                        "name": name,
                        "category": p.get("category", ""),
                        "price": int(p.get("price", 0)),
                        "in_stock": bool(p.get("in_stock", False)),
                    }
                )
                if len(results) >= 5:
                    break
        return results

    def _find_order_item(self, order: dict[str, Any], sku: str) -> dict[str, Any] | None:
        sku_norm = str(sku or "").strip().upper()
        for item in order.get("items", []):
            if str(item.get("sku", "")).upper() == sku_norm:
                return item
        return None

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        norm_id = normalize_order_id(order_id)
        if norm_id is None:
            return {"eligible": False, "amount": 0, "message": "Order not found."}
        order = self._orders_by_id.get(norm_id)
        if order is None:
            return {"eligible": False, "amount": 0, "message": "Order not found."}

        norm_reason = _normalize_reason(reason)
        if norm_reason is None:
            return {"eligible": False, "amount": 0, "message": "Reason is not allowed."}

        if order.get("status") != "delivered":
            return {"eligible": False, "amount": 0, "message": "Only delivered orders can be refunded."}

        item = self._find_order_item(order, sku)
        if item is None:
            return {"eligible": False, "amount": 0, "message": "Item not found in this order."}

        sku_norm = str(item["sku"]).upper()
        product = self._products_by_sku.get(sku_norm, {})
        category = product.get("category", "")
        allowed = _REASON_BY_CATEGORY.get(category, set())
        if norm_reason not in allowed:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Reason '{norm_reason}' is not allowed for {category} items.",
            }

        delivered_on = _parse_date(order.get("delivered_on"))
        if delivered_on is None:
            return {"eligible": False, "amount": 0, "message": "Order delivery date is missing."}
        days_since = (self.today - delivered_on).days
        window = _WINDOW_DAYS.get(category)
        if window is None:
            return {"eligible": False, "amount": 0, "message": "Item category is not refundable."}
        if days_since < 0:
            return {"eligible": False, "amount": 0, "message": "Delivery date is in the future."}
        if days_since > window:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Refund window has passed ({days_since} days since delivery; limit {window} day(s)).",
            }

        key = (norm_id, sku_norm)
        if key in self._refunded_keys:
            return {"eligible": False, "amount": 0, "message": "This item line has already been refunded."}

        amount = int(item["qty"]) * int(item["price"])
        return {"eligible": True, "amount": amount, "message": "Eligible for refund."}

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        # Always re-check rules (R14/G10).
        check = self.check_refund(order_id, sku, reason)
        if not check.get("eligible"):
            return {"ok": False, "error": check.get("message", "Refund not eligible.")}

        norm_id = normalize_order_id(order_id)
        assert norm_id is not None
        order = self._orders_by_id[norm_id]
        item = self._find_order_item(order, sku)
        assert item is not None
        sku_norm = str(item["sku"]).upper()
        key = (norm_id, sku_norm)
        # Double-check duplicate (race-safe in single-threaded context).
        if key in self._refunded_keys:
            return {"ok": False, "error": "This item line has already been refunded."}

        refund_id = f"RF-{self._next_refund:04d}"
        self._next_refund += 1
        self._refunded_keys.add(key)
        amount = int(check["amount"])
        norm_reason = _normalize_reason(reason)
        assert norm_reason is not None
        record = {
            "refund_id": refund_id,
            "order_id": norm_id,
            "sku": sku_norm,
            "reason": norm_reason,
            "amount": amount,
        }
        self._refunds.append(record)
        self._persist_refund(record)
        return {"ok": True, "refund_id": refund_id, "amount": amount}

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        summary_text = "" if summary is None else str(summary)
        summary_stripped = summary_text.strip()
        if len(summary_stripped) < 1 or len(summary_stripped) > 200:
            return {"ok": False, "error": "Summary must be 1 to 200 characters."}

        category_norm = str(category or "").strip().lower()
        if category_norm not in _ALLOWED_CATEGORIES:
            return {"ok": False, "error": "Invalid category."}

        priority_norm = str(priority or "").strip().lower()
        if priority_norm not in _ALLOWED_PRIORITIES:
            return {"ok": False, "error": "Invalid priority."}

        norm_order_id: str | None = None
        if order_id is not None and str(order_id).strip() != "":
            norm_order_id = normalize_order_id(order_id)
            if norm_order_id is None or norm_order_id not in self._orders_by_id:
                return {"ok": False, "error": "Order not found."}

        ticket_id = f"T-{self._next_ticket:04d}"
        self._next_ticket += 1
        record = {
            "ticket_id": ticket_id,
            "summary": summary_stripped,
            "category": category_norm,
            "priority": priority_norm,
            "order_id": norm_order_id,
        }
        self._tickets.append(record)
        self._persist_ticket(record)
        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict[str, Any]]:
        return list(self._tickets)

    def list_refunds(self) -> list[dict[str, Any]]:
        return list(self._refunds)
