# Plan: Store tools and privacy

- Spec: specs/01-store-tools/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Keep every rule in ordinary Python away from models, prompts and screens. Load the supplied order and product data into each store instance, keep ticket and refund state on that instance, and return small dictionaries that later tools can pass to the model as text. Write one test per acceptance criterion first, then implement the smallest contract surface that makes those tests pass. Use the store's fixed date for all refund windows; never use the machine's clock.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| copilot/safety.py | changed | `mask_pii` for R5 labels; keeps all other text unchanged |
| copilot/store.py | changed | `normalize_order_id` and `Store` with order, product, refund and ticket rules |
| tests/test_store.py | changed | one test for every acceptance criterion in the spec |
| specs/01-store-tools/spec.md | changed | WHAT and WHY, status Checked then Done |
| specs/01-store-tools/plan.md | changed | this HOW document |
| specs/01-store-tools/tasks.md | changed | small ordered tasks with checks |

## 3. Data
```text
order: {"order_id": "QB-1001", "customer_name": "Ayesha Siddiqui",
        "phone": "0300-1234567", "area": "Gulshan-e-Iqbal", "note": "",
        "status": "delivered", "placed_on": "2026-12-19",
        "delivered_on": "2026-12-20",
        "items": [{"sku": "F-102", "qty": 2, "price": 260}],
        "delivery_fee": 150, "total": 3020}
product: {"sku": "F-102", "name": "Fresh milk (1 litre)",
          "category": "fresh", "price": 260, "in_stock": true}
store state: tickets = [], refunds = [], refunded line keys = set()
```

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `mask_pii(text)` | text | text with `[PHONE]`, `[CNIC]`, `[EMAIL]`, `[CARD]` labels | R4, R5 |
| `normalize_order_id(text)` | text or None | `QB-1001` form or None | R1 |
| `Store(data_dir="data", today=None)` | data folder and optional date text | store instance with private per-instance state | R18, S4 |
| `store.get_order(order_id)` | order ID in any written form | display dict or None | R2, R3, R4 |
| `store.find_products(query)` | search text | at most 5 product dicts | R6 |
| `store.check_refund(order_id, sku, reason)` | order ID, item code, reason text | `{"eligible": bool, "amount": int, "message": str}` | R7 to R13 |
| `store.issue_refund(order_id, sku, reason)` | order ID, item code, reason text | `{"ok": True, "refund_id": ..., "amount": ...}` or `{"ok": False, "error": ...}` | R14 |
| `store.create_ticket(summary, category, priority, order_id=None)` | summary text, category, priority, optional order ID | `{"ok": True, "ticket_id": ...}` or `{"ok": False, "error": ...}` | R15, R16, R17 |
| `store.list_tickets()` | none | list of ticket dicts | R18 |
| `store.list_refunds()` | none | list of refund dicts | R18 |

## 5. Screens
None. This feature is plain Python and has no terminal or web interface. Feature 2 will wrap these functions in tools.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R1a_normalizes_common_forms` | R1-a | tests/test_store.py |
| `test_R1b_rejects_invalid` | R1-b | tests/test_store.py |
| `test_R2a_get_order_returns_expected_fields` | R2-a | tests/test_store.py |
| `test_R2b_unknown_order_returns_none` | R2-b | tests/test_store.py |
| `test_R3a_phone_is_masked_in_order` | R3-a | tests/test_store.py |
| `test_R4a_note_phone_is_hidden` | R4-a | tests/test_store.py |
| `test_R4b_note_email_is_hidden` | R4-b | tests/test_store.py |
| `test_R5a_masks_phone_formats` | R5-a | tests/test_store.py |
| `test_R5b_masks_cnic_email_card` | R5-b | tests/test_store.py |
| `test_R5c_leaves_other_text_unchanged` | R5-c | tests/test_store.py |
| `test_R6a_find_products_by_name_and_sku_case_insensitive` | R6-a | tests/test_store.py |
| `test_R6b_empty_search_and_max5` | R6-b | tests/test_store.py |
| `test_R7a_only_delivered_can_be_refunded` | R7-a | tests/test_store.py |
| `test_R8a_sku_must_be_in_order` | R8-a | tests/test_store.py |
| `test_R8b_sku_is_case_insensitive` | R8-b | tests/test_store.py |
| `test_R9a_reason_normalization_and_invalid` | R9-a | tests/test_store.py |
| `test_R9b_changed_mind_valid_but_not_for_fresh` | R9-b | tests/test_store.py |
| `test_R10a_allowed_category_reason_combinations` | R10-a | tests/test_store.py |
| `test_R10b_disallowed_category_reason_combinations` | R10-b | tests/test_store.py |
| `test_R11a_fresh_day_0_and_day_1_allowed` | R11-a | tests/test_store.py |
| `test_R11b_fresh_day_2_is_too_late` | R11-b | tests/test_store.py |
| `test_R11c_non_fresh_day_6_allowed` | R11-c | tests/test_store.py |
| `test_R11d_non_fresh_day_7_allowed` | R11-d | tests/test_store.py |
| `test_R11e_non_fresh_day_8_is_too_late` | R11-e | tests/test_store.py |
| `test_R12a_amount_is_qty_times_price_no_delivery_fee` | R12-a | tests/test_store.py |
| `test_R13a_duplicate_refund_blocked` | R13-a | tests/test_store.py |
| `test_R14a_issue_refund_rechecks_and_ids_increment` | R14-a | tests/test_store.py |
| `test_R14b_refused_attempt_does_not_consume_number` | R14-b | tests/test_store.py |
| `test_R15a_valid_summary_boundaries_and_optional_order` | R15-a | tests/test_store.py |
| `test_R15b_invalid_summary_or_unknown_order_refused` | R15-b | tests/test_store.py |
| `test_R16a_all_categories_and_priorities_accepted` | R16-a | tests/test_store.py |
| `test_R16b_invalid_category_or_priority_refused` | R16-b | tests/test_store.py |
| `test_R17a_ticket_ids_increment` | R17-a | tests/test_store.py |
| `test_R18a_store_state_is_isolated` | R18-a | tests/test_store.py |

## 7. Risks
- A phone, card or CNIC pattern could partially match another number; the mask tests cover all four labels and unchanged ordinary text.
- Refund day counts could be off by one; day 0, 1, 2, 6, 7 and 8 each have a test with the fixed store date.
- A refused issue could consume a refund number; two tests prove RF-0001 is still first.
- Refunded item lines or counters could leak between stores; the isolation test creates two stores.
- Product category could disagree with the reason matrix; each allowed and refused category/reason pair has a test.
