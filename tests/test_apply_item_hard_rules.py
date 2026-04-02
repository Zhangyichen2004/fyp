from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from policy_engine import apply_item_hard_rules

#regression test to ensure that category-based hard rules do not incorrectly trigger manual review when the category is in the approval_required_categories list
def test_category_approval_lists_do_not_force_manual_review() -> None:
    item = {
        "description": "Ordinary office glue",
        "total": 3.5,
    }
    llm_result = {
        "detected_category": "office_supply",
    }
    policy_json = {
        "hard_rules": {
            "approval_required_categories": ["office_supply", "meal"],
            "statement_required_categories": ["meal"],
            "meal_limit_domestic_per_day": None,
            "hotel_limit_domestic_per_day": {},
            "flight_economy_only": False,
            "taxi_requires_trip_record": False,
            "taxi_luxury_forbidden": False,
        }
    }

    result = apply_item_hard_rules(
        item=item,
        llm_result=llm_result,
        policy_json=policy_json,
    )

    assert result == (None, None, None, None, None)


def test_meal_limit_exceeded_triggers_rejected() -> None:
    item = {
        "description": "Client dinner at restaurant",
        "total": 85.0,
    }
    llm_result = {
        "detected_category": "restaurant",
    }
    policy_json = {
        "hard_rules": {
            "approval_required_categories": [],
            "statement_required_categories": [],
            "meal_limit_domestic_per_day": 50.0,
            "hotel_limit_domestic_per_day": {},
            "flight_economy_only": False,
            "taxi_requires_trip_record": False,
            "taxi_luxury_forbidden": False,
        }
    }

    hard_rule_match, hard_rule_reason, forced_decision, forced_reason, policy_rule_name = apply_item_hard_rules(
        item=item,
        llm_result=llm_result,
        policy_json=policy_json,
    )

    assert hard_rule_match is False
    assert forced_decision == "rejected"
    assert policy_rule_name == "meal_limit_domestic_per_day"
    assert hard_rule_reason == "Meal amount exceeds the domestic daily meal limit of 50.00."
    assert forced_reason == "Rejected because the claimed meal amount exceeds the configured meal limit."


def test_no_matching_hard_rule_returns_all_none() -> None:
    item = {
        "description": "Standard office notebook",
        "total": 12.0,
    }
    llm_result = {
        "detected_category": "office_supply",
    }
    policy_json = {
        "hard_rules": {
            "approval_required_categories": [],
            "statement_required_categories": [],
            "meal_limit_domestic_per_day": None,
            "hotel_limit_domestic_per_day": {},
            "flight_economy_only": False,
            "taxi_requires_trip_record": False,
            "taxi_luxury_forbidden": False,
        }
    }

    result = apply_item_hard_rules(
        item=item,
        llm_result=llm_result,
        policy_json=policy_json,
    )

    assert result == (None, None, None, None, None)


def test_taxi_requires_trip_record_still_triggers_manual_review() -> None:
    item = {
        "description": "Taxi ride downtown",
        "total": 25.0,
    }
    llm_result = {
        "detected_category": "taxi",
    }
    policy_json = {
        "hard_rules": {
            "approval_required_categories": [],
            "statement_required_categories": [],
            "meal_limit_domestic_per_day": None,
            "hotel_limit_domestic_per_day": {},
            "flight_economy_only": False,
            "taxi_requires_trip_record": True,
            "taxi_luxury_forbidden": False,
        }
    }

    hard_rule_match, _, forced_decision, _, policy_rule_name = apply_item_hard_rules(
        item=item,
        llm_result=llm_result,
        policy_json=policy_json,
    )

    assert hard_rule_match is False
    assert forced_decision == "manual_review"
    assert policy_rule_name == "taxi_requires_trip_record"
