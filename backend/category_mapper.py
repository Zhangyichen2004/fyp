from __future__ import annotations

import re


CANONICAL_CATEGORIES = [
    "flight",
    "rail",
    "hotel",
    "meal",
    "taxi",
    "client_hospitality",
    "mobile_communication",
    "office_supply",
    "other",
]


def _normalize_text(value: str | None) -> str:
    if not value:
        return ""
    lowered = value.strip().lower().replace("&", " and ")
    lowered = lowered.replace("/", " ").replace("-", " ").replace("_", " ")
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered.strip()


def get_canonical_categories() -> list[str]:
    return list(CANONICAL_CATEGORIES)


def normalize_detected_category(raw_category: str | None) -> str:
    text = _normalize_text(raw_category)
    if not text:
        return "other"

    direct_aliases = {
        "flight": "flight",
        "airfare": "flight",
        "air ticket": "flight",
        "plane": "flight",
        "flight ticket": "flight",
        "rail": "rail",
        "train": "rail",
        "train ticket": "rail",
        "hotel": "hotel",
        "lodging": "hotel",
        "accommodation": "hotel",
        "stay": "hotel",
        "meal": "meal",
        "restaurant": "meal",
        "dining": "meal",
        "food": "meal",
        "breakfast": "meal",
        "lunch": "meal",
        "dinner": "meal",
        "taxi": "taxi",
        "cab": "taxi",
        "ride hailing": "taxi",
        "ride sharing": "taxi",
        "rideshare": "taxi",
        "uber": "taxi",
        "lyft": "taxi",
        "bolt": "taxi",
        "didi": "taxi",
        "client hospitality": "client_hospitality",
        "customer hospitality": "client_hospitality",
        "business hospitality": "client_hospitality",
        "team meal": "meal",
        "staff meal": "meal",
        "mobile communication": "mobile_communication",
        "mobile": "mobile_communication",
        "phone": "mobile_communication",
        "telecom": "mobile_communication",
        "roaming": "mobile_communication",
        "overtime meal": "meal",
        "office supply": "office_supply",
        "office supplies": "office_supply",
        "stationery": "office_supply",
        "supplies": "office_supply",
        "other": "other",
    }
    if text in direct_aliases:
        return direct_aliases[text]

    token_aliases = [
        ("taxi", ["taxi", "cab"]),
        ("taxi", ["uber", "lyft", "bolt", "didi", "ride hailing", "rideshare", "ride share"]),
        ("flight", ["flight", "airfare", "plane", "air ticket", "boarding"]),
        ("rail", ["rail", "train", "station"]),
        ("hotel", ["hotel", "lodging", "accommodation", "inn"]),
        ("client_hospitality", ["client hospitality", "customer hospitality", "client dinner", "customer dinner"]),
        ("mobile_communication", ["mobile", "phone", "sim", "roaming", "telecom", "data plan"]),
        ("office_supply", ["office supply", "stationery", "printer paper", "notebook", "pen", "stapler"]),
        ("meal", ["meal", "restaurant", "dining", "food", "breakfast", "lunch", "dinner", "team meal", "staff meal", "overtime meal", "late meal"]),
    ]
    for canonical, aliases in token_aliases:
        if any(alias in text for alias in aliases):
            return canonical

    return "other"


def infer_fallback_category(description: str | None) -> str:
    text = _normalize_text(description)
    if not text:
        return "other"
    return normalize_detected_category(text)


def resolve_canonical_category(raw_category: str | None, description: str | None = None) -> str:
    category = normalize_detected_category(raw_category)
    if category != "other":
        return category
    return infer_fallback_category(description)


def normalize_category_list(values: list[str] | tuple[str, ...] | None) -> list[str]:
    normalized: list[str] = []
    for value in values or []:
        category = normalize_detected_category(str(value))
        if category not in normalized:
            normalized.append(category)
    return normalized
