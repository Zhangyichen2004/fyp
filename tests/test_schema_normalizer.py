from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from schema_normalizer import normalize_policy_json, normalize_receipt_json


def test_normalize_receipt_json_handles_missing_fields_safely() -> None:
    normalized = normalize_receipt_json({})

    assert normalized["invoice_number"] == ""
    assert normalized["date"] == ""
    assert normalized["seller"] == ""
    assert normalized["client"] == ""
    assert normalized["total_amount"] is None
    assert normalized["tax_amount"] is None
    assert normalized["currency"] == ""
    assert normalized["line_items"] == []


def test_normalize_receipt_json_normalizes_line_items_correctly() -> None:
    payload = {
        "invoice_no": "INV-001",
        "merchant": "Cafe Demo",
        "items": [
            {"name": "Coffee", "qty": "2", "price": "3.50"},
            {"description": "Bagel", "amount": "4.20", "category": "meal"},
        ],
    }

    normalized = normalize_receipt_json(payload)

    assert normalized["invoice_number"] == "INV-001"
    assert normalized["seller"] == "Cafe Demo"
    assert len(normalized["line_items"]) == 2
    assert normalized["line_items"][0] == {
        "item_id": "ITEM-1",
        "description": "Coffee",
        "category": "",
        "quantity": 2.0,
        "unit_price": 3.5,
        "total": 7.0,
    }
    assert normalized["line_items"][1]["description"] == "Bagel"
    assert normalized["line_items"][1]["category"] == "meal"
    assert normalized["line_items"][1]["total"] == 4.2


def test_normalize_policy_json_fills_defaults_correctly() -> None:
    normalized = normalize_policy_json(
        {
            "policyName": "Travel Policy",
            "company": "Demo Corp",
            "hard_rules": {"deadline_days": "30", "non_reimbursable": ["alcohol"]},
        }
    )

    assert normalized["policy_name"] == "Travel Policy"
    assert normalized["company_name"] == "Demo Corp"
    assert normalized["currency"] == ""
    assert normalized["hard_rules"]["submission_deadline_days"] == 30.0
    assert normalized["hard_rules"]["non_reimbursable_items"] == ["alcohol"]
    assert normalized["hard_rules"]["receipt_required"] is False
    assert normalized["soft_rules"] == []


def test_normalize_policy_json_handles_missing_hard_rules_and_soft_rules_safely() -> None:
    normalized = normalize_policy_json({"policy_name": "Minimal Policy"})

    assert normalized["policy_name"] == "Minimal Policy"
    assert normalized["hard_rules"]["receipt_required"] is False
    assert normalized["hard_rules"]["statement_required_categories"] == []
    assert normalized["hard_rules"]["hotel_limit_domestic_per_day"] == {}
    assert normalized["soft_rules"] == []
    assert normalized["raw_policy_text"] == ""
