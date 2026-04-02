from __future__ import annotations

from copy import deepcopy
from typing import Any

from category_mapper import normalize_category_list


CANONICAL_RECEIPT_TEMPLATE: dict[str, Any] = {
    "invoice_number": "",
    "date": "",
    "seller": "",
    "client": "",
    "total_amount": None,
    "tax_amount": None,
    "currency": "",
    "line_items": [],
}

CANONICAL_POLICY_TEMPLATE: dict[str, Any] = {
    "policy_name": "",
    "policy_version": "",
    "company_name": "",
    "currency": "",
    "hard_rules": {
        "receipt_required": False,
        "statement_required_categories": [],
        "submission_deadline_days": None,
        "cross_year_deadline": "",
        "approval_required_categories": [],
        "max_auto_approval_amount": None,
        "meal_limit_domestic_per_day": None,
        "meal_limit_international_per_day": None,
        "hotel_limit_domestic_per_day": {},
        "hotel_limit_international_per_day": None,
        "flight_economy_only": False,
        "advance_booking_days": None,
        "train_required_under_hours": None,
        "train_seat_class": "",
        "taxi_requires_trip_record": False,
        "taxi_luxury_forbidden": False,
        "non_reimbursable_items": [],
    },
    "soft_rules": [],
    "raw_policy_text": "",
}


def _to_snake_lookup(data: dict[str, Any]) -> dict[str, Any]:
    return {str(key).strip().lower(): value for key, value in data.items()}


def _first_value(source: dict[str, Any], aliases: list[str], default: Any = None) -> Any:
    lookup = _to_snake_lookup(source)
    for alias in aliases:
        if alias in lookup:
            return lookup[alias]
    return default


def _as_float(value: Any) -> float | None:
    if value in (None, "", []):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "yes", "y", "1"}:
            return True
        if lowered in {"false", "no", "n", "0"}:
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def normalize_line_items(items: Any) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(_as_list(items), start=1):
        if not isinstance(item, dict):
            continue
        name = _first_value(item, ["description", "name", "item_name"], "")
        quantity = _as_float(_first_value(item, ["quantity", "qty"], None))
        unit_price = _as_float(_first_value(item, ["unit_price", "price", "amount"], None))
        total = _as_float(_first_value(item, ["total", "line_total", "amount"], None))
        if total is None and unit_price is not None and quantity is not None:
            total = unit_price * quantity
        normalized.append(
            {
                "item_id": _first_value(item, ["item_id"], f"ITEM-{index}"),
                "description": str(name).strip(),
                "category": str(_first_value(item, ["category"], "")).strip(),
                "quantity": quantity,
                "unit_price": unit_price,
                "total": total,
            }
        )
    return normalized


def normalize_receipt_json(data: dict[str, Any] | None) -> dict[str, Any]:
    source = data or {}
    normalized = deepcopy(CANONICAL_RECEIPT_TEMPLATE)

    normalized["invoice_number"] = str(
        _first_value(source, ["invoice_number", "invoice_no", "number", "invoice"], "")
    )
    normalized["date"] = str(_first_value(source, ["date"], ""))
    normalized["seller"] = str(_first_value(source, ["seller", "merchant", "vendor"], ""))
    normalized["client"] = str(_first_value(source, ["client", "customer", "bill_to"], ""))
    normalized["total_amount"] = _as_float(
        _first_value(source, ["total_amount", "amount", "grand_total", "total"], None)
    )
    normalized["tax_amount"] = _as_float(
        _first_value(source, ["tax_amount", "vat", "tax"], None)
    )
    normalized["currency"] = str(_first_value(source, ["currency"], ""))
    normalized["line_items"] = normalize_line_items(
        _first_value(source, ["line_items", "items"], [])
    )
    return normalized


def normalize_policy_json(data: dict[str, Any] | None) -> dict[str, Any]:
    source = data or {}
    normalized = deepcopy(CANONICAL_POLICY_TEMPLATE)

    normalized["policy_name"] = str(_first_value(source, ["policy_name", "policyname"], ""))
    normalized["policy_version"] = str(_first_value(source, ["policy_version", "version"], ""))
    normalized["company_name"] = str(_first_value(source, ["company_name", "company"], ""))
    normalized["currency"] = str(_first_value(source, ["currency"], ""))

    hard_rules_source = _first_value(source, ["hard_rules"], {})
    if not isinstance(hard_rules_source, dict):
        hard_rules_source = {}

    hard_rules = deepcopy(CANONICAL_POLICY_TEMPLATE["hard_rules"])
    hard_rules["receipt_required"] = _as_bool(
        _first_value(hard_rules_source, ["receipt_required"], hard_rules["receipt_required"]),
        default=hard_rules["receipt_required"],
    )
    hard_rules["statement_required_categories"] = normalize_category_list(
        [str(item) for item in _as_list(_first_value(hard_rules_source, ["statement_required_categories"], []))]
    )
    hard_rules["submission_deadline_days"] = _as_float(
        _first_value(hard_rules_source, ["submission_deadline_days", "deadline_days"], None)
    )
    hard_rules["cross_year_deadline"] = str(
        _first_value(hard_rules_source, ["cross_year_deadline"], "")
    )
    hard_rules["approval_required_categories"] = normalize_category_list(
        [str(item) for item in _as_list(_first_value(hard_rules_source, ["approval_required_categories"], []))]
    )
    hard_rules["max_auto_approval_amount"] = _as_float(
        _first_value(hard_rules_source, ["max_auto_approval_amount"], None)
    )
    hard_rules["meal_limit_domestic_per_day"] = _as_float(
        _first_value(hard_rules_source, ["meal_limit_domestic_per_day"], None)
    )
    hard_rules["meal_limit_international_per_day"] = _as_float(
        _first_value(hard_rules_source, ["meal_limit_international_per_day"], None)
    )
    hotel_limit_domestic = _first_value(hard_rules_source, ["hotel_limit_domestic_per_day"], {})
    hard_rules["hotel_limit_domestic_per_day"] = hotel_limit_domestic if isinstance(hotel_limit_domestic, dict) else {}
    hotel_limit_international = _first_value(hard_rules_source, ["hotel_limit_international_per_day"], None)
    hard_rules["hotel_limit_international_per_day"] = hotel_limit_international
    hard_rules["flight_economy_only"] = _as_bool(
        _first_value(hard_rules_source, ["flight_economy_only"], False)
    )
    hard_rules["advance_booking_days"] = _as_float(
        _first_value(hard_rules_source, ["advance_booking_days"], None)
    )
    hard_rules["train_required_under_hours"] = _as_float(
        _first_value(hard_rules_source, ["train_required_under_hours"], None)
    )
    hard_rules["train_seat_class"] = str(
        _first_value(hard_rules_source, ["train_seat_class"], "")
    )
    hard_rules["taxi_requires_trip_record"] = _as_bool(
        _first_value(hard_rules_source, ["taxi_requires_trip_record"], False)
    )
    hard_rules["taxi_luxury_forbidden"] = _as_bool(
        _first_value(hard_rules_source, ["taxi_luxury_forbidden"], False)
    )
    hard_rules["non_reimbursable_items"] = [
        str(item)
        for item in _as_list(
            _first_value(hard_rules_source, ["non_reimbursable_items", "non_reimbursable"], [])
        )
    ]
    normalized["hard_rules"] = hard_rules

    soft_rules_source = _first_value(source, ["soft_rules"], [])
    soft_rules: list[dict[str, str]] = []
    for rule in _as_list(soft_rules_source):
        if not isinstance(rule, dict):
            continue
        soft_rules.append(
            {
                "rule_type": str(_first_value(rule, ["rule_type", "type"], "")),
                "description": str(_first_value(rule, ["description"], "")),
                "original_text": str(_first_value(rule, ["original_text", "source_text"], "")),
            }
        )
    normalized["soft_rules"] = soft_rules
    normalized["raw_policy_text"] = str(_first_value(source, ["raw_policy_text"], ""))
    return normalized
