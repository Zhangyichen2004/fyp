from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from policy_engine import apply_receipt_hard_rules


def test_receipt_required_without_invoice_number_adds_warning() -> None:
    receipt = {
        "invoice_number": "",
        "total_amount": 45.0,
    }
    policy_json = {
        "currency": "GBP",
        "hard_rules": {
            "receipt_required": True,
            "max_auto_approval_amount": None,
        },
    }

    warnings = apply_receipt_hard_rules(receipt, policy_json)

    assert (
        "Active policy requires a receipt reference, but no invoice number was extracted."
        in warnings
    )


def test_total_amount_exceeds_auto_approval_adds_warning() -> None:
    receipt = {
        "invoice_number": "INV-100",
        "total_amount": 150.0,
    }
    policy_json = {
        "currency": "GBP",
        "hard_rules": {
            "receipt_required": True,
            "max_auto_approval_amount": 100.0,
        },
    }

    warnings = apply_receipt_hard_rules(receipt, policy_json)

    assert (
        "Receipt total exceeds the current auto-approval threshold of GBP 100.00."
        in warnings
    )


def test_no_receipt_level_hard_rule_trigger_returns_empty_list() -> None:
    receipt = {
        "invoice_number": "INV-200",
        "total_amount": 80.0,
    }
    policy_json = {
        "currency": "GBP",
        "hard_rules": {
            "receipt_required": True,
            "max_auto_approval_amount": 100.0,
        },
    }

    warnings = apply_receipt_hard_rules(receipt, policy_json)

    assert warnings == []
