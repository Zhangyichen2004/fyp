from __future__ import annotations

from datetime import datetime
import hashlib
from io import BytesIO
import re
import time
from typing import Any

import pandas as pd
import requests
import streamlit as st


BACKEND_URL = "http://127.0.0.1:8000"


st.set_page_config(
    page_title="ExpenseFlow",
    page_icon=":receipt:",
    layout="wide",
)

#css
def apply_theme() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background:
                radial-gradient(circle at top right, rgba(50, 84, 117, 0.22), transparent 28%),
                linear-gradient(180deg, #101419 0%, #141a20 48%, #0d1116 100%);
            color: #e7edf3;
        }
        .block-container {
            max-width: 1240px;
            padding-top: 1.8rem;
            padding-bottom: 2.4rem;
        }
        h1, h2, h3 {
            color: #f4f7fa;
            letter-spacing: 0.02em;
        }
        .hero-card {
            border: 1px solid rgba(166, 181, 197, 0.18);
            background: linear-gradient(135deg, rgba(18, 25, 33, 0.96), rgba(15, 20, 26, 0.92));
            border-radius: 20px;
            padding: 1.35rem 1.5rem;
            margin-bottom: 1.4rem;
            box-shadow: 0 24px 52px rgba(0, 0, 0, 0.22);
        }
        .section-card {
            border: 1px solid rgba(166, 181, 197, 0.16);
            background: rgba(17, 24, 31, 0.9);
            border-radius: 18px;
            padding: 1.1rem 1.15rem;
            margin-bottom: 1rem;
            box-shadow: 0 12px 32px rgba(0, 0, 0, 0.12);
        }
        .section-label {
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.12em;
            color: #8ea3b8;
            margin-bottom: 0.4rem;
        }
        .receipt-field {
            border: 1px solid rgba(166, 181, 197, 0.12);
            border-radius: 14px;
            background: rgba(13, 18, 24, 0.9);
            padding: 0.85rem 0.9rem;
            min-height: 84px;
            margin-bottom: 0.8rem;
        }
        .receipt-field .label {
            font-size: 0.78rem;
            color: #93a6b8;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            margin-bottom: 0.3rem;
        }
        .receipt-field .value {
            font-size: 1.05rem;
            font-weight: 600;
            color: #f4f7fa;
            overflow-wrap: anywhere;
        }
        .status-pill {
            display: inline-block;
            padding: 0.3rem 0.65rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 700;
            letter-spacing: 0.04em;
            margin-bottom: 0.8rem;
        }
        .status-green {
            color: #b9f5cf;
            background: rgba(28, 82, 53, 0.58);
            border: 1px solid rgba(85, 182, 111, 0.45);
        }
        .status-yellow {
            color: #fde7a2;
            background: rgba(99, 73, 16, 0.5);
            border: 1px solid rgba(224, 181, 67, 0.44);
        }
        .status-red {
            color: #ffc9c9;
            background: rgba(105, 33, 33, 0.48);
            border: 1px solid rgba(232, 99, 99, 0.42);
        }
        .summary-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.75rem;
            margin: 0.6rem 0 1rem;
        }
        .summary-card {
            border: 1px solid rgba(166, 181, 197, 0.14);
            background: rgba(11, 16, 22, 0.86);
            border-radius: 14px;
            padding: 0.85rem 0.9rem;
        }
        .summary-card .kicker {
            color: #8ea3b8;
            font-size: 0.75rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }
        .summary-card .number {
            color: #f4f7fa;
            font-size: 1.25rem;
            font-weight: 700;
            margin-top: 0.15rem;
            overflow-wrap: anywhere;
        }
        .audit-select-card {
            border: 1px solid rgba(93, 157, 221, 0.2);
            background: linear-gradient(180deg, rgba(17, 24, 31, 0.95), rgba(12, 17, 23, 0.95));
            border-radius: 18px;
            padding: 1.05rem 1.1rem;
            min-height: 100%;
        }
        .total-card {
            border: 1px solid rgba(77, 176, 130, 0.24);
            background: linear-gradient(180deg, rgba(16, 36, 28, 0.92), rgba(12, 22, 18, 0.94));
            border-radius: 18px;
            padding: 1.05rem 1.1rem;
            min-height: 100%;
        }
        .total-value {
            font-size: 2.2rem;
            font-weight: 800;
            color: #dcfce7;
            margin: 0.2rem 0 0.45rem;
        }
        .helper-text {
            color: #93a6b8;
            font-size: 0.92rem;
        }
        .line-item-note {
            border-top: 1px solid rgba(166, 181, 197, 0.12);
            padding-top: 0.7rem;
            margin-top: 0.7rem;
        }
        .item-card {
            border: 1px solid rgba(166, 181, 197, 0.14);
            background: rgba(11, 16, 22, 0.86);
            border-radius: 14px;
            padding: 0.9rem 1rem;
            margin-bottom: 0.8rem;
        }
        .item-card.disabled {
            opacity: 0.55;
            border-color: rgba(166, 181, 197, 0.08);
        }
        .item-meta {
            color: #93a6b8;
            font-size: 0.9rem;
            margin-top: 0.15rem;
        }
        .item-help {
            color: #b7c4d1;
            font-size: 0.88rem;
            margin-top: 0.45rem;
        }
        .group-title {
            color: #f4f7fa;
            font-size: 1rem;
            font-weight: 700;
            margin: 0.25rem 0 0.75rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

## main channel for frontend and backend
def backend_available() -> bool:
    try:
        response = requests.get(f"{BACKEND_URL}/health", timeout=2)
        return response.ok
    except requests.RequestException:
        return False

# sent file to backend ocr and get the ocr result
def upload_and_extract(file_bytes: bytes, file_name: str, mime_type: str) -> dict[str, Any]:
    upload_files = {"file": (file_name, BytesIO(file_bytes), mime_type)}
    requests.post(f"{BACKEND_URL}/upload-receipt", files=upload_files, timeout=10).raise_for_status()

    ocr_files = {"file": (file_name, BytesIO(file_bytes), mime_type)}
    ocr_response = requests.post(f"{BACKEND_URL}/ocr", files=ocr_files, timeout=120)
    ocr_response.raise_for_status()
    return ocr_response.json()

# send ocr result to backend compliance endpoint and get the compliance result
def get_compliance(ocr_result: dict[str, Any]) -> dict[str, Any]:
    response = requests.post(
        f"{BACKEND_URL}/compliance-check",
        json={"ocr_result": ocr_result},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()

# upload the policy file to backend and get the parsed policy JSON
def upload_policy(file_bytes: bytes, file_name: str, mime_type: str) -> dict[str, Any]:
    files = {"file": (file_name, BytesIO(file_bytes), mime_type)}
    response = requests.post(f"{BACKEND_URL}/policies/upload", files=files, timeout=120)
    response.raise_for_status()
    return response.json()

# list all policies from backend
def list_policies() -> list[dict[str, Any]]:
    response = requests.get(f"{BACKEND_URL}/policies", timeout=10)
    response.raise_for_status()
    return response.json().get("policies", [])

# get the active policy from backend
def get_active_policy() -> dict[str, Any] | None:
    response = requests.get(f"{BACKEND_URL}/policies/active", timeout=10)
    response.raise_for_status()
    return response.json().get("active_policy")

# set the active policy in backend
def set_active_policy(policy_id: str) -> dict[str, Any]:
    response = requests.post(
        f"{BACKEND_URL}/policies/active",
        json={"policy_id": policy_id},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()

# list the report history from backend
def list_report_history_db() -> list[dict[str, Any]]:
    response = requests.get(f"{BACKEND_URL}/reports/history", timeout=10)
    response.raise_for_status()
    return response.json().get("reports", [])

# generate the reimbursement report based on the ocr result, compliance result and user selected items, then get the report result from backend
def get_report(
    ocr_result: dict[str, Any],
    compliance_result: dict[str, Any],
    selected_item_ids: list[str],
) -> dict[str, Any]:
    response = requests.post(
        f"{BACKEND_URL}/generate-report",
        json={
            "ocr_result": ocr_result,
            "compliance_result": compliance_result,
            "selected_item_ids": selected_item_ids,
        },
        timeout=10,
    )
    response.raise_for_status()
    return response.json()
##
# Render the receipt field
def render_receipt_field(label: str, value: str) -> None:
    st.markdown(
        f"""
        <div class="receipt-field">
            <div class="label">{label}</div>
            <div class="value">{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# Format the policy rule label and value for display
def _format_rule_label(key: str) -> str:
    return key.replace("_", " ").strip().title()

# Format the policy rule value for display, handling different data types and empty values
def _format_rule_value(value: Any) -> Any:
    if value in (None, "", [], {}):
        return "Not set"
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) if value else "Not set"
    if isinstance(value, dict):
        return value
    return str(value)

# visualize policy JSON to panel
def render_policy_rules(active_policy: dict) -> None:
    policy_json = (active_policy or {}).get("policy_json") or {}
    hard_rules = policy_json.get("hard_rules") or {}
    soft_rules = policy_json.get("soft_rules") or []

    hard_tab, soft_tab = st.tabs(["Hard Rules", "Soft Rules"])

    with hard_tab:
        if not hard_rules:
            st.info("No hard rules available.")
        else:
            rule_rows: list[dict[str, str]] = []
            for key, raw_value in hard_rules.items():
                formatted_value = _format_rule_value(raw_value)
                if isinstance(formatted_value, dict):
                    if not formatted_value:
                        display_text = "Not set"
                    else:
                        display_text = " | ".join(
                            f"{_format_rule_label(str(sub_key))}: {_format_rule_value(sub_value)}"
                            for sub_key, sub_value in formatted_value.items()
                        )
                else:
                    display_text = str(formatted_value)
                rule_rows.append(
                    {
                        "Rule": _format_rule_label(key),
                        "Value": display_text,
                    }
                )
            st.dataframe(
                rule_rows,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Rule": st.column_config.TextColumn(width="medium"),
                    "Value": st.column_config.TextColumn(width="large"),
                },
            )

    with soft_tab:
        if not soft_rules:
            st.info("No soft rules available.")
        else:
            for index, rule in enumerate(soft_rules, start=1):
                rule_type = rule.get("rule_type") or f"Rule {index}"
                description = rule.get("description") or "No description provided."
                with st.expander(f"{index}. {_format_rule_label(str(rule_type))}", expanded=False):
                    st.write(description)

# frontend small tools translate backend results
def status_markup(label: str, tone: str) -> str:
    return f'<div class="status-pill status-{tone}">{label}</div>'

#
def display_value(value: Any, money: bool = False) -> str:
    if value in (None, "", []):
        return "Missing"
    if money and isinstance(value, (int, float)):
        return f"${value:.2f}"
    return str(value)


def decision_badge_text(decision: str) -> str:
    normalized = (decision or "").lower()
    if normalized == "approved":
        return "🟢 Approved"
    if normalized in {"manual_review", "requires_review"}:
        return "🟡 Warning"
    if normalized == "rejected":
        return "🔴 Rejected"
    return "🟡 Warning"


def format_money(amount: Any, currency: str = "USD") -> str:
    if amount in (None, "", []):
        return "Missing"
    try:
        numeric = float(amount)
    except (TypeError, ValueError):
        return "Missing"
    normalized_currency = str(currency or "").upper()
    currency_symbol = {
        "USD": "$",
        "GBP": "GBP ",
        "EUR": "EUR ",
        "MYR": "RM ",
        "RM": "RM ",
    }.get(normalized_currency, f"{normalized_currency} " if normalized_currency else "")
    return f"{currency_symbol}{numeric:.2f}"


def display_category(category: Any) -> str:
    text = str(category or "").strip()
    if not text or text.lower() == "uncategorized":
        return "Missing"
    return text.replace("_", " ").title()


def build_evaluation_lookup(evaluations: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("original_item_name", "")).strip(): item
        for item in evaluations
        if isinstance(item, dict)
    }


def resolve_item_category(item: dict[str, Any], evaluation_lookup: dict[str, dict[str, Any]] | None = None) -> str:
    evaluation = (evaluation_lookup or {}).get(str(item.get("description", "")).strip(), {})
    return display_category(evaluation.get("detected_category") or item.get("category"))


def trigger_type_label(trigger_type: str) -> str:
    mapping = {
        "active_policy": "Active policy",
        "model_low_confidence": "Model low confidence",
        "policy_and_model": "Policy and model evaluation",
    }
    return mapping.get(str(trigger_type or "").strip().lower(), "System")


def policy_rule_label(rule_name: Any) -> str:
    text = str(rule_name or "").strip()
    if not text:
        return ""
    return text.replace("_", " ").title()


def render_item_explanation(evaluation: dict[str, Any]) -> None:
    explanation = evaluation.get("explanation") or {}
    decision_text = explanation.get("decision") or evaluation.get("decision") or "No decision"
    trigger_text = trigger_type_label(explanation.get("trigger_type") or evaluation.get("trigger_type"))
    rule_text = policy_rule_label(explanation.get("policy_rule_name") or evaluation.get("policy_rule_name"))
    reason_text = explanation.get("reason") or evaluation.get("reason") or evaluation.get("final_reason") or evaluation.get("llm_reason") or "No reason provided."
    confidence = explanation.get("confidence", evaluation.get("confidence"))

    st.caption(f"Decision: {decision_text}")
    st.caption(f"Triggered by: {trigger_text}")
    if rule_text:
        st.caption(f"Policy rule: {rule_text}")
    st.caption(f"Reason: {reason_text}")
    if isinstance(confidence, (int, float)):
        st.caption(f"Confidence: {round(float(confidence) * 100)}%")


def add_activity(event: str, status: str, detail: str = "") -> None:
    activity = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "event": event,
        "status": status,
        "detail": detail,
    }
    st.session_state.activity_log = [activity] + st.session_state.activity_log[:11]


def get_item_evaluations() -> list[dict[str, Any]]:
    compliance_result = st.session_state.compliance_result
    if not isinstance(compliance_result, dict):
        return []
    evaluations = compliance_result.get("item_evaluations", [])
    return [item for item in evaluations if isinstance(item, dict)]
#
# calculate the metrics for frontpage
def get_app_metrics() -> dict[str, Any]:
    backend_ok = backend_available()
    ocr_result = st.session_state.ocr_result or {}
    compliance_result = st.session_state.compliance_result or {}
    active_policy = st.session_state.active_policy or {}
    report_history = st.session_state.report_history
    item_evaluations = get_item_evaluations()

    approved_items = [
        item
        for item in item_evaluations
        if str(item.get("final_decision", "")).strip().lower() == "approved"
    ]
    rejected_items = [
        item
        for item in item_evaluations
        if str(item.get("final_decision", "")).strip().lower() == "rejected"
    ]
    review_items = [
        item
        for item in item_evaluations
        if str(item.get("final_decision", "")).strip().lower() in {"manual_review", "requires_review"}
    ]
    warning_items = [
        item
        for item in item_evaluations
        if bool(item.get("has_warning", False))
    ]
    total_evaluated = len(item_evaluations)
    compliance_rate = round((len(approved_items) / total_evaluated) * 100) if total_evaluated else None
    avg_processing_time = None
    if st.session_state.processing_durations:
        avg_processing_time = sum(st.session_state.processing_durations) / len(st.session_state.processing_durations)

    selected_total = 0.0
    if ocr_result:
        selected_total = sum(
            float(item.get("total") or 0)
            for item in ocr_result.get("line_items", [])
            if item.get("item_id") in st.session_state.selected_item_ids
        )

    return {
        "backend_ok": backend_ok,
        "ocr_ready": backend_ok,
        "compliance_ready": backend_ok and bool(active_policy),
        "report_ready": backend_ok and bool(ocr_result) and bool(compliance_result),
        "processed_receipts": len(st.session_state.processed_receipt_hashes),
        "report_count": len(report_history),
        "pending_review": len(review_items) + len(warning_items),
        "compliance_rate": compliance_rate,
        "avg_processing_time": avg_processing_time,
        "approved_items": approved_items,
        "rejected_items": rejected_items,
        "review_items": review_items,
        "warning_items": warning_items,
        "selected_total": selected_total,
    }

#
def metric_value_or_empty(value: Any, suffix: str = "") -> str:
    if value in (None, "", []):
        return "Missing"
    if isinstance(value, float):
        return f"{value:.1f}{suffix}"
    return f"{value}{suffix}"


def metric_or_na(value: Any, has_context: bool, suffix: str = "") -> str:
    if not has_context:
        return "Missing"
    if isinstance(value, float):
        return f"{value:.1f}{suffix}"
    return f"{value}{suffix}"


def report_status_label(report: dict[str, Any]) -> str:
    compliance = report.get("compliance", {})
    counts = compliance.get("counts", {})
    if counts.get("rejected_items", 0):
        return "🔴 Rejected"
    if counts.get("requires_review_items", 0) or report.get("warning_items"):
        return "🟡 Warning"
    if report:
        return "🟢 Approved"
    return "Missing"


def normalize_text(value: Any) -> str:
    return str(value or "").strip().lower()


def base_category(value: Any) -> str:
    text = normalize_text(value)
    for suffix in [" add-on", " addon", " add on"]:
        if text.endswith(suffix):
            return text[: -len(suffix)].strip()
    return text

# Check if the candidate category matches the required parent category
def category_matches_parent(candidate_category: str, required_parent_category: str) -> bool:
    candidate = base_category(candidate_category)
    required = base_category(required_parent_category)
    if not candidate or not required:
        return False
    if candidate == required:
        return True
    candidate_tokens = set(candidate.replace("-", " ").split())
    required_tokens = set(required.replace("-", " ").split())
    if required in candidate or candidate in required:
        return True
    return bool(candidate_tokens & required_tokens)

#check if the candidate item is likely to be a dependent item based on the dependency context and the item/evaluation information
def infer_dependency_context(
    item: dict[str, Any],
    evaluation: dict[str, Any] | None,
) -> dict[str, Any]:
    evaluation = evaluation or {}
    structured_is_dependent = evaluation.get("is_dependent_item")
    structured_parent_category = base_category(evaluation.get("required_parent_category"))
    structured_can_standalone = evaluation.get("can_be_claimed_standalone")
    structured_dependency_reason = str(evaluation.get("dependency_reason") or "")
    structured_dependency_type = str(evaluation.get("dependency_type") or "")
    final_reason_text = str(evaluation.get("final_reason") or "")

    if structured_is_dependent is True or structured_can_standalone is False:
        return {
            "is_dependent": True,
            "required_parent_category": structured_parent_category,
            "reason_text": structured_dependency_reason or final_reason_text,
            "dependency_type": structured_dependency_type,
            "source": "llm_structured",
        }
    if structured_is_dependent is False and structured_can_standalone is True:
        return {
            "is_dependent": False,
            "required_parent_category": structured_parent_category,
            "reason_text": structured_dependency_reason or final_reason_text,
            "dependency_type": structured_dependency_type,
            "source": "llm_structured",
        }
    return {
        "is_dependent": False,
        "required_parent_category": structured_parent_category,
        "reason_text": structured_dependency_reason or final_reason_text,
        "dependency_type": structured_dependency_type,
        "source": "no_dependency_metadata",
    }

# generate a key for matching parent items based on the item description and evaluation information, using heuristics to extract common patterns or identifiers that indicate a parent-child relationship between items
def parent_match_key(item: dict[str, Any], evaluation: dict[str, Any] | None = None) -> str:
    description = str(item.get("description") or "").strip()
    if not description:
        description = str((evaluation or {}).get("normalized_item_name") or "").strip()
    shared_prefix = re.search(r"([A-Za-z]{1,4}\s*\d{6,})", description)
    if shared_prefix:
        return shared_prefix.group(1).strip().lower()
    if "-" in description:
        return description.split("-", 1)[0].strip().lower()
    upper_tokens = [token for token in description.replace("_", " ").split() if any(char.isdigit() for char in token)]
    if upper_tokens:
        return upper_tokens[0].strip().lower()
    return description.lower()

# check is the selected items have their required parent item also selected, 
# if not, generate validation warnings for those items to inform users about potential issues with their selection and guide them to make informed decisions when selecting items for reimbursement claims
def build_selection_validation(
    line_items: list[dict[str, Any]],
    evaluations: list[dict[str, Any]],
    selected_item_ids: list[str],
) -> list[dict[str, Any]]:
    evaluation_lookup = {
        str(item.get("original_item_name", "")).strip(): item
        for item in evaluations
        if isinstance(item, dict)
    }
    validation_warnings: list[dict[str, Any]] = []
    for item in line_items:
        if item.get("item_id") not in selected_item_ids:
            continue
        evaluation = evaluation_lookup.get(str(item.get("description", "")).strip())
        if evaluation is None:
            raise ValueError(f"Missing compliance evaluation for line item: {item.get('description')}")
        dependency_context = infer_dependency_context(item, evaluation)
        if not dependency_context["is_dependent"]:
            continue
        item_category = normalize_text(evaluation.get("detected_category") or item.get("category"))
        item_base_category = base_category(evaluation.get("detected_category") or item.get("category"))
        required_parent_category = base_category(dependency_context["required_parent_category"])
        item_parent_key = parent_match_key(item, evaluation)
        has_selected_parent = False
        parent_description = ""
        for candidate in line_items:
            if candidate.get("item_id") == item.get("item_id"):
                continue
            if candidate.get("item_id") not in selected_item_ids:
                continue
            candidate_eval = evaluation_lookup.get(str(candidate.get("description", "")).strip(), {})
            candidate_dependency = infer_dependency_context(candidate, candidate_eval)
            if candidate_dependency["is_dependent"]:
                continue
            candidate_category = normalize_text(candidate_eval.get("detected_category") or candidate.get("category"))
            candidate_base_category = base_category(candidate_eval.get("detected_category") or candidate.get("category"))
            candidate_parent_key = parent_match_key(candidate, candidate_eval)
            same_parent_chain = bool(item_parent_key) and candidate_parent_key == item_parent_key
            same_category_fallback = candidate_base_category and candidate_base_category == item_base_category
            required_parent_match = bool(required_parent_category) and category_matches_parent(
                candidate_base_category or candidate_category,
                required_parent_category,
            )
            if same_parent_chain or same_category_fallback or candidate_category == item_category or required_parent_match:
                has_selected_parent = True
                parent_description = str(candidate.get("description") or "")
                break
        if not has_selected_parent:
            validation_warnings.append(
                {
                    "item_id": item.get("item_id"),
                    "description": item.get("description"),
                    "dependent": True,
                    "parent_item": parent_description or required_parent_category or item_parent_key or "No selected parent item",
                    "message": "This dependent item cannot be claimed independently because its required parent item is not selected.",
                }
            )
    return validation_warnings

# enrich the report with the selection context and validation warnings
def enrich_report_with_selection_context(
    report: dict[str, Any],
    ocr_result: dict[str, Any],
    compliance_result: dict[str, Any],
    selected_item_ids: list[str],
    validation_warnings: list[dict[str, Any]],
) -> dict[str, Any]:
    line_items = ocr_result["line_items"]
    evaluation_lookup = {
        str(item.get("original_item_name", "")).strip(): item
        for item in compliance_result["item_evaluations"]
        if isinstance(item, dict)
    }
    warning_lookup = {warning["item_id"]: warning["message"] for warning in validation_warnings}

    selected_reports: list[dict[str, Any]] = []
    unselected_reports: list[dict[str, Any]] = []
    rejected_ids = {item.get("item_id") for item in report.get("rejected_items", [])}

    for item in line_items:
        evaluation = evaluation_lookup.get(str(item.get("description", "")).strip(), {})
        item_report = {
            "item_id": item.get("item_id"),
            "description": item.get("description"),
            "category": evaluation.get("detected_category") or item.get("category"),
            "amount": float(item.get("total") or 0),
            "final_decision": evaluation.get("final_decision", "manual_review"),
            "final_reason": evaluation.get("final_reason", ""),
            "has_warning": bool(evaluation.get("has_warning", False)),
            "warning_type": evaluation.get("warning_type"),
            "warning": warning_lookup.get(item.get("item_id")) or evaluation.get("warning_message") or "",
            "validation_warning": warning_lookup.get(item.get("item_id"), ""),
        }
        if item.get("item_id") in selected_item_ids:
            selected_reports.append(item_report)
        elif item.get("item_id") not in rejected_ids:
            unselected_reports.append(item_report)

    report["selected_items"] = selected_reports
    report["unselected_items"] = unselected_reports
    report["validation_warnings"] = validation_warnings
    report["agent_messages"] = compliance_result["agent_messages"]
    report["agent_profile"] = compliance_result["agent_profile"]
    report["agent_trace"] = compliance_result["agent_trace"]
    return report

## Build PDF Report
def build_pdf_report(report: dict[str, Any]) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import mm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ModuleNotFoundError as exc:
        raise RuntimeError("PDF export requires the 'reportlab' package to be installed.") from exc

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    section_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        textColor=colors.HexColor("#1f3b57"),
        spaceAfter=6,
    )
    body_style = styles["BodyText"]

    story: list[Any] = []
    #section title in pdf
    def add_section_title(text: str) -> None:
        story.append(Paragraph(text, section_style))
        story.append(Spacer(1, 4))
    #table in pdf for key value pairs
    def add_key_value_rows(rows: list[tuple[str, str]]) -> None:
        table = Table(rows, colWidths=[55 * mm, 110 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#f7f9fc")]),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 8))
    #table in pdf for item level details
    def add_item_table(items: list[dict[str, Any]]) -> None:
        if not items:
            story.append(Paragraph("None", body_style))
            story.append(Spacer(1, 8))
            return
        rows = [["Description", "Category", "Amount", "Decision", "Reason / Warning"]]
        for item in items:
            rows.append(
                [
                    str(item.get("description") or ""),
                    str(item.get("category") or ""),
                    f"${float(item.get('amount') or 0):.2f}",
                    str(item.get("final_decision") or ""),
                    str(item.get("validation_warning") or item.get("warning") or item.get("final_reason") or ""),
                ]
            )
        table = Table(rows, colWidths=[45 * mm, 25 * mm, 20 * mm, 25 * mm, 60 * mm])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbe7f3")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 8))

    receipt = report.get("receipt", {})
    policy_used = report.get("policy_used", {})
    compliance = report.get("compliance", {})
    approved_items = report.get("approved_items", [])
    rejected_items = report.get("rejected_items", [])
    warning_items = report.get("warning_items", [])
    unselected_items = report.get("unselected_items", [])
    validation_warnings = report.get("validation_warnings", [])
    financial_summary = report.get("financial_summary", {})
    selected_items = report.get("selected_items", approved_items)
    item_level_items = selected_items + [item for item in rejected_items if item not in selected_items]
    review_count = compliance.get("counts", {}).get("requires_review_items", 0)

    story.append(Paragraph("Reimbursement Audit Report", title_style))
    story.append(Spacer(1, 10))

    add_section_title("Receipt Summary")
    add_key_value_rows(
        [
            ["Seller", str(receipt.get("seller") or "Missing")],
            ["Invoice Number", str(receipt.get("invoice_number") or "Missing")],
            ["Date", str(receipt.get("date") or "Missing")],
            ["Original Receipt Total", format_money(receipt.get("original_amount"), receipt.get("currency"))],
        ]
    )

    add_section_title("Policy Used")
    add_key_value_rows(
        [
            ["Policy Name", str(policy_used.get("policy_name") or "Missing")],
            ["Policy Version", str(policy_used.get("policy_version") or "Missing")],
            ["Company Name", str(policy_used.get("company_name") or "Missing")],
        ]
    )

    add_section_title("Compliance Findings")
    add_key_value_rows(
        [
            ["Approved Items Count", str(compliance.get("counts", {}).get("approved_items", 0))],
            ["Rejected Items Count", str(compliance.get("counts", {}).get("rejected_items", 0))],
            ["Warnings Count", str(len(compliance.get("policy_warnings", [])) + len(warning_items))],
            ["Requires Review Count", str(review_count)],
        ]
    )

    add_section_title("Item-Level Decisions")
    add_item_table(item_level_items + [item for item in warning_items if item not in item_level_items])

    add_section_title("Unselected Items")
    add_item_table(unselected_items)

    add_section_title("Validation Warnings")
    if validation_warnings:
        for warning in validation_warnings:
            story.append(Paragraph(f"{warning.get('description')}: {warning.get('message')}", body_style))
            story.append(Spacer(1, 4))
    else:
        story.append(Paragraph("None", body_style))
        story.append(Spacer(1, 8))

    add_section_title("Final Reimbursement Decision")
    add_key_value_rows(
        [
            ["Original Receipt Total", f"${float(financial_summary.get('original_receipt_total') or 0):.2f}"],
            ["Selected Claim Amount", f"${float(financial_summary.get('selected_claim_amount') or 0):.2f}"],
            ["Policy Blocked Amount", f"${float(financial_summary.get('policy_blocked_amount') or 0):.2f}"],
            ["User Unselected Amount", f"${float(financial_summary.get('user_unselected_amount') or 0):.2f}"],
            ["Final Claim Total", f"${float(financial_summary.get('final_claim_total') or 0):.2f}"],
        ]
    )

    add_section_title("Audit Summary")
    story.append(Paragraph(str(report.get("ai_decision_summary") or "Missing"), body_style))
    story.append(Spacer(1, 8))

    doc.build(story)
    return buffer.getvalue()

# the report in the main view after clicking open report window
def render_report_details(report: dict[str, Any]) -> None:
    receipt = report.get("receipt", {})
    policy_used = report.get("policy_used", {})
    compliance = report.get("compliance", {})
    approved_items = report.get("approved_items", [])
    warning_items = report.get("warning_items", [])
    rejected_items = report.get("rejected_items", [])
    unselected_items = report.get("unselected_items", [])
    validation_warnings = report.get("validation_warnings", [])
    selected_report_items = report.get("selected_items", approved_items)
    financial_summary = report.get("financial_summary", {})
    agent_messages = report.get("agent_messages", [])
    agent_profile = report.get("agent_profile", {})

    top_left, top_right = st.columns(2, gap="large")
    with top_left:
        with st.container(border=True):
            st.markdown("**Receipt Summary**")
            st.write(f"Invoice Number: {receipt.get('invoice_number') or 'Missing'}")
            st.write(f"Seller: {receipt.get('seller') or 'Missing'}")
            st.write(f"Date: {receipt.get('date') or 'Missing'}")
            st.write(f"Original Amount: {format_money(receipt.get('original_amount'), receipt.get('currency'))}")
            st.write(f"Currency: {receipt.get('currency') or 'Missing'}")
    with top_right:
        with st.container(border=True):
            st.markdown("**Policy Used**")
            st.write(f"Policy Name: {policy_used.get('policy_name') or 'Missing'}")
            st.write(f"Policy Version: {policy_used.get('policy_version') or 'Missing'}")
            st.write(f"Company Name: {policy_used.get('company_name') or 'Missing'}")

    with st.container(border=True):
        st.markdown("**Compliance Findings**")
        counts = compliance.get("counts", {})
        count_cols = st.columns(3)
        count_cols[0].metric("Approved Items", counts.get("approved_items", 0))
        count_cols[1].metric("Rejected Items", counts.get("rejected_items", 0))
        count_cols[2].metric("Requires Review", counts.get("requires_review_items", 0))

    with st.container(border=True):
        st.markdown("**Selected Items**")
        if selected_report_items:
            for item in selected_report_items:
                category_text = display_category(item.get("category"))
                line_text = f"{item['description']} | {format_money(item.get('amount'), receipt.get('currency'))}"
                if category_text:
                    line_text = f"{item['description']} | {category_text} | {format_money(item.get('amount'), receipt.get('currency'))}"
                st.write(line_text)
                detail = item.get("validation_warning") or item.get("warning") or item.get("final_reason") or "No reason provided."
                st.caption(f"{item.get('final_decision', '').title()} - {detail}")
        else:
            st.info("No items selected for reimbursement.")

    with st.container(border=True):
        st.markdown("**Warning Items**")
        if warning_items:
            for item in warning_items:
                st.write(f"{item['description']} | {format_money(item.get('amount'), receipt.get('currency'))}")
                st.warning(item.get("warning") or "Missing warning detail.")
        else:
            st.info("No approved warning items.")

    with st.container(border=True):
        st.markdown("**Rejected Items**")
        if rejected_items:
            for item in rejected_items:
                st.write(f"{item['description']} | {format_money(item.get('amount'), receipt.get('currency'))}")
                st.caption(item.get("final_reason") or "Missing rejection reason.")
        else:
            st.info("No rejected items.")

    with st.container(border=True):
        st.markdown("**Unselected Items**")
        if unselected_items:
            for item in unselected_items:
                st.write(f"{item['description']} | {format_money(item.get('amount'), receipt.get('currency'))}")
                st.caption(item.get("final_reason") or "Missing unselected-item reason.")
        else:
            st.info("No user-unselected items.")

    with st.container(border=True):
        st.markdown("**Validation Warnings**")
        if validation_warnings:
            for warning in validation_warnings:
                st.warning(f"{warning['description']}: {warning['message']}", icon="⚠")
        else:
            st.info("No validation warnings.")

    with st.container(border=True):
        st.markdown("**Final Reimbursement Decision**")
        report_currency = receipt.get("currency")
        st.write(f"Original Receipt Total: {format_money(financial_summary.get('original_receipt_total'), report_currency)}")
        st.write(f"Selected Claim Amount: {format_money(financial_summary.get('selected_claim_amount'), report_currency)}")
        st.write(f"Policy Blocked Amount: {format_money(financial_summary.get('policy_blocked_amount'), report_currency)}")
        st.write(f"User Unselected Amount: {format_money(financial_summary.get('user_unselected_amount'), report_currency)}")
        st.write(f"Final Claim Total: {format_money(financial_summary.get('final_claim_total'), report_currency)}")

    with st.container(border=True):
        st.markdown("**Audit Summary**")
        st.write(report.get("ai_decision_summary") or "Missing")

    with st.container(border=True):
        st.markdown("**Agent Messages**")
        if agent_profile:
            st.caption(
                f"Type: {agent_profile.get('agent_type', 'unknown')} | "
                f"Coordination: {agent_profile.get('coordination_model', 'missing')}"
            )
        if agent_messages:
            message_rows = [
                {
                    "Time": message.get("created_at"),
                    "From": message.get("sender"),
                    "To": message.get("receiver"),
                    "Type": message.get("message_type"),
                    "Priority": message.get("priority"),
                    "Ack": message.get("requires_ack"),
                    "Status": message.get("status"),
                }
                for message in agent_messages
            ]
            st.dataframe(message_rows, use_container_width=True, hide_index=True)
        else:
            st.info("No agent messages available for this report.")

    try:
        pdf_bytes = build_pdf_report(report)
        st.download_button(
            "Download PDF Report",
            data=pdf_bytes,
            file_name="reimbursement_audit_report.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
    except RuntimeError as exc:
        st.error(str(exc))

#turn backend evaluation to frontend display decision
def normalize_selection_decision(item: dict[str, Any], evaluation: dict[str, Any] | None) -> dict[str, Any]:
    evaluation = evaluation or {}
    final_decision = str(evaluation.get("final_decision", "")).strip().lower()
    final_reason = str(evaluation.get("final_reason", "")).strip()
    llm_reason = str(evaluation.get("llm_reason", "")).strip()
    detected_category = str(evaluation.get("detected_category", "")).strip() or item.get("category", "uncategorized")
    warning_text = str(evaluation.get("warning_message") or "").strip()
    has_warning = bool(evaluation.get("has_warning", False))

    if final_decision == "approved":
        return {
            "group": "approved",
            "badge": "Approved",
            "badge_tone": "green",
            "enabled": True,
            "default_checked": True,
            "warning": warning_text if has_warning else "",
            "final_reason": final_reason,
            "llm_reason": llm_reason,
            "detected_category": detected_category,
            "explanation": evaluation.get("explanation") or {
                "decision": evaluation.get("decision"),
                "trigger_type": evaluation.get("trigger_type"),
                "policy_rule_name": evaluation.get("policy_rule_name"),
                "reason": evaluation.get("reason"),
                "confidence": evaluation.get("confidence"),
            },
        }
    if final_decision == "manual_review":
        explanation = evaluation.get("explanation") or {}
        return {
            "group": "requires_review",
            "badge": "Manual Review Suggested",
            "badge_tone": "yellow",
            "enabled": True,
            "default_checked": False,
            "warning": warning_text,
            "final_reason": final_reason,
            "llm_reason": llm_reason,
            "detected_category": detected_category,
            "explanation": explanation or {
                "decision": evaluation.get("decision"),
                "trigger_type": evaluation.get("trigger_type"),
                "policy_rule_name": evaluation.get("policy_rule_name"),
                "reason": evaluation.get("reason"),
                "confidence": evaluation.get("confidence"),
            },
        }
    return {
        "group": "rejected",
        "badge": "Rejected",
        "badge_tone": "red",
        "enabled": False,
        "default_checked": False,
        "warning": warning_text,
        "final_reason": final_reason,
        "llm_reason": llm_reason,
        "detected_category": detected_category,
        "explanation": evaluation.get("explanation") or {
            "decision": evaluation.get("decision"),
            "trigger_type": evaluation.get("trigger_type"),
            "policy_rule_name": evaluation.get("policy_rule_name"),
            "reason": evaluation.get("reason"),
            "confidence": evaluation.get("confidence"),
        },
    }

#checkbox
def render_selection_group(
    title: str,
    items_in_group: list[tuple[dict[str, Any], dict[str, Any]]],
) -> None:
    if not items_in_group:
        return
    st.subheader(title)
    for item, decision_meta in items_in_group:
        checkbox_key = f"select_{item['item_id']}"
        if checkbox_key not in st.session_state:
            st.session_state[checkbox_key] = item["item_id"] in st.session_state.selected_item_ids
        category_label = display_category(decision_meta["detected_category"])
        checkbox_label = f"{item['description']} | ${item['total']:.2f}"
        if category_label:
            checkbox_label = f"{item['description']} | {category_label} | ${item['total']:.2f}"
        st.checkbox(
            checkbox_label,
            disabled=not decision_meta["enabled"],
            key=checkbox_key,
            help=(
                f"Final reason: {decision_meta['final_reason'] or 'No final reason provided.'}\n\n"
                f"LLM reason: {decision_meta['llm_reason'] or 'No LLM reason provided.'}"
            ),
        )
        st.markdown(status_markup(decision_meta["badge"], decision_meta["badge_tone"]), unsafe_allow_html=True)
        explanation = decision_meta.get("explanation") or {}
        if explanation:
            st.caption(f"Triggered by: {trigger_type_label(explanation.get('trigger_type'))}")
            rule_text = policy_rule_label(explanation.get("policy_rule_name"))
            if rule_text:
                st.caption(f"Policy rule: {rule_text}")
        if decision_meta["warning"]:
            st.warning(decision_meta["warning"], icon="⚠")
        reason_text = explanation.get("reason") or decision_meta["final_reason"]
        if reason_text:
            st.caption(reason_text)
        confidence = explanation.get("confidence")
        if isinstance(confidence, (int, float)):
            st.caption(f"Confidence: {round(float(confidence) * 100)}%")
        st.divider()

# which policy and receipt this checkbox belongs to
def build_selection_state_key(
    ocr_result: dict[str, Any] | None,
    compliance_result: dict[str, Any] | None,
) -> str | None:
    if not (ocr_result and compliance_result):
        return None
    receipt_hash = ocr_result.get("receipt_hash", "no_receipt")
    active_policy_version = compliance_result.get("active_policy_version", "no_policy_version")
    active_policy_name = compliance_result.get("active_policy_name", "no_policy_name")
    return f"{receipt_hash}:{active_policy_name}:{active_policy_version}"

# default select approves items
def initialize_selection_state(
    line_items: list[dict[str, Any]],
    grouped_items: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]],
    selection_state_key: str,
) -> None:
    default_selected_ids = [
        item["item_id"]
        for group_name in ["approved"]
        for item, _decision in grouped_items[group_name]
    ]
    st.session_state.selected_item_ids = default_selected_ids.copy()
    st.session_state.default_selected_ids = default_selected_ids.copy()
    st.session_state.selection_state_key = selection_state_key
    st.session_state.selection_reinitialized = True
    for item in line_items:
        st.session_state[f"select_{item['item_id']}"] = item["item_id"] in default_selected_ids


def get_submit_expense_context() -> dict[str, Any]:
    ocr_result = st.session_state.ocr_result
    compliance_result = st.session_state.compliance_result
    line_items = ocr_result.get("line_items", []) if ocr_result else []
    evaluations = get_item_evaluations()
    review_count = len(
        [
            item
            for item in evaluations
            if str(item.get("final_decision", "")).lower() in {"manual_review", "requires_review"}
        ]
    )
    approved_count = len(
        [item for item in evaluations if str(item.get("final_decision", "")).lower() == "approved"]
    )
    compliance_rate = int((approved_count / len(line_items)) * 100) if line_items else 0
    return {
        "ocr_result": ocr_result,
        "compliance_result": compliance_result,
        "line_items": line_items,
        "evaluations": evaluations,
        "review_count": review_count,
        "compliance_rate": compliance_rate,
        "evaluation_lookup": build_evaluation_lookup(
            compliance_result.get("item_evaluations", []) if compliance_result else []
        ),
    }

#run ocr,compliance,refresh after upload receipt
def process_uploaded_receipt(uploaded_file: Any) -> None:
    file_bytes = uploaded_file.getvalue()
    file_signature = hashlib.sha256(file_bytes).hexdigest()
    st.caption(f"Uploaded file: {uploaded_file.name}")
    if st.session_state.last_uploaded_file_signature == file_signature:
        return

    start_time = time.perf_counter()
    with st.spinner("Uploading receipt and running OCR..."):
        st.session_state.ocr_result = upload_and_extract(
            file_bytes=file_bytes,
            file_name=uploaded_file.name,
            mime_type=uploaded_file.type or "image/png",
        )
        with st.spinner("Evaluating compliance against the active policy..."):
            st.session_state.compliance_result = get_compliance(st.session_state.ocr_result)
        st.session_state.selection_state_key = None
        st.session_state.report_result = None
        st.session_state.last_uploaded_file_signature = file_signature
    duration = time.perf_counter() - start_time
    st.session_state.processing_durations.append(duration)
    receipt_hash = st.session_state.ocr_result.get("receipt_hash")
    if receipt_hash and receipt_hash not in st.session_state.processed_receipt_hashes:
        st.session_state.processed_receipt_hashes.append(receipt_hash)
    add_activity("Receipt processed", "Completed", uploaded_file.name)
    st.success("Receipt uploaded successfully.")
    # Force a fresh render so top KPI cards reflect the newly processed receipt immediately.
    st.rerun()

#policy side bar
def render_policy_system_sidebar() -> None:
    active_policy = st.session_state.active_policy or {}
    st.subheader("Policy & System")

    with st.container(border=True):
        st.markdown("**📚 Active Policy**")
        policy_file = st.file_uploader("Upload Policy Document", type=["pdf", "docx"], key="policy_uploader")
        if st.button("Upload Policy", use_container_width=True):
            if policy_file is None:
                st.error("Select a policy document first.")
            else:
                with st.spinner("Uploading and parsing policy document..."):
                    upload_policy(
                        file_bytes=policy_file.getvalue(),
                        file_name=policy_file.name,
                        mime_type=policy_file.type or "application/octet-stream",
                    )
                    refresh_policy_state()
                    if st.session_state.ocr_result:
                        st.session_state.compliance_result = get_compliance(st.session_state.ocr_result)
                        st.session_state.selection_state_key = None
                add_activity("Policy uploaded", "Completed", policy_file.name)
                st.success("Policy uploaded and activated.")

        st.write(f"Policy Name: {active_policy.get('policy_name') or 'No active policy'}")
        st.write(f"Company: {active_policy.get('company_name') or 'Not set'}")
        st.write(f"Currency: {(active_policy.get('summary') or {}).get('currency') or 'GBP'}")
        st.write(f"Version: {active_policy.get('policy_version') or 'Not set'}")
        policies = st.session_state.policy_list
        if policies:
            options = {
                f"{policy['policy_name']} ({policy['policy_version'] or 'no version'})": policy["policy_id"]
                for policy in policies
            }
            selected_label = st.selectbox("Available Policies", list(options.keys()))
            if st.button("Switch Active Policy", use_container_width=True):
                set_active_policy(options[selected_label])
                refresh_policy_state()
                if st.session_state.ocr_result:
                    st.session_state.compliance_result = get_compliance(st.session_state.ocr_result)
                    st.session_state.selection_state_key = None
                add_activity("Active policy switched", "Completed", selected_label)
                st.success("Active policy updated.")

    with st.container(border=True):
        st.markdown("**📋 Policy Summary**")
        summary = active_policy.get("summary", {})
        if summary:
            st.write(f"Non-reimbursable items: {', '.join(summary.get('non_reimbursable_items', [])) or 'None'}")
            st.write(f"Max auto approval amount: {summary.get('max_auto_approval_amount') or 'Not set'}")
            st.write(f"Hard rule count: {summary.get('hard_rule_count') or 0}")
            st.write(f"Soft rule count: {summary.get('soft_rule_count') or 0}")
        else:
            st.info("No active policy summary available.")

    with st.container(border=True):
        st.markdown("**🧾 All Policy Rules**")
        st.caption("Open the full rulebook in a compact pop-up view.")
        with st.popover("View Policy Rules", use_container_width=True):
            st.markdown("### Policy Rulebook")
            render_policy_rules(active_policy)

    with st.container(border=True):
        st.markdown("**⚙️ System Status**")
        metrics = get_app_metrics()
        st.markdown("🟢 OCR: Operational" if metrics["ocr_ready"] else "🔴 OCR: Unavailable")
        st.markdown("🟢 Compliance Engine: Operational" if metrics["compliance_ready"] else "🟡 Compliance Engine: Waiting for active policy")
        st.markdown("🟢 Report Engine: Ready" if metrics["report_ready"] else "🟡 Report Engine: Waiting for receipt and compliance results")


apply_theme()

if "ocr_result" not in st.session_state:
    st.session_state.ocr_result = None
if "compliance_result" not in st.session_state:
    st.session_state.compliance_result = None
if "report_result" not in st.session_state:
    st.session_state.report_result = None
if "selected_item_ids" not in st.session_state:
    st.session_state.selected_item_ids = []
if "selection_state_key" not in st.session_state:
    st.session_state.selection_state_key = None
if "default_selected_ids" not in st.session_state:
    st.session_state.default_selected_ids = []
if "selection_reinitialized" not in st.session_state:
    st.session_state.selection_reinitialized = False
if "policy_list" not in st.session_state:
    st.session_state.policy_list = []
if "active_policy" not in st.session_state:
    st.session_state.active_policy = None
if "current_page" not in st.session_state:
    st.session_state.current_page = "Submit Expense"
if "report_history" not in st.session_state:
    st.session_state.report_history = []
if "activity_log" not in st.session_state:
    st.session_state.activity_log = []
if "processing_durations" not in st.session_state:
    st.session_state.processing_durations = []
if "processed_receipt_hashes" not in st.session_state:
    st.session_state.processed_receipt_hashes = []
if "last_uploaded_file_signature" not in st.session_state:
    st.session_state.last_uploaded_file_signature = None


def refresh_policy_state() -> None:
    st.session_state.policy_list = list_policies()
    st.session_state.active_policy = get_active_policy()

# Render the navigation bar
def render_navbar() -> None:
    with st.container(border=True):
        nav_cols = st.columns([0.22, 0.14, 0.18, 0.12, 0.12, 0.14], gap="small")
        with nav_cols[0]:
            st.markdown("### ExpenseFlow")
        for col, page in zip(nav_cols[1:5], ["Dashboard", "Submit Expense", "Reports", "Analytics"]):
            with col:
                button_type = "primary" if st.session_state.current_page == page else "secondary"
                if st.button(page, key=f"nav_{page}", use_container_width=True, type=button_type):
                    st.session_state.current_page = page
                    st.rerun()
        with nav_cols[5]:
            st.markdown(status_markup("User", "yellow"), unsafe_allow_html=True)

#dashboard page
def render_dashboard_page() -> None:
    metrics = get_app_metrics()
    has_processed_data = metrics["processed_receipts"] > 0 or metrics["report_count"] > 0
    st.markdown(
        """
        <div class="hero-card">
            <div class="section-label">Dashboard</div>
            <h1>Expense Management System</h1>
            <p class="helper-text">Automate receipt processing and policy compliance.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    kpi_cols = st.columns(4)
    kpi_values = [
        ("Total Processed", metric_or_na(metrics["processed_receipts"], has_processed_data)),
        ("Pending Review", metric_or_na(metrics["pending_review"], has_processed_data)),
        ("Compliance Rate", metric_or_na(metrics["compliance_rate"], metrics["compliance_rate"] is not None, "%")),
        ("Avg Processing Time", metric_value_or_empty(metrics["avg_processing_time"], "s") if metrics["avg_processing_time"] is not None else "N/A"),
    ]
    for col, (label, value) in zip(kpi_cols, kpi_values):
        with col:
            with st.container(border=True):
                st.caption(label)
                st.subheader(value)
    st.markdown("---")
    left_col, right_col = st.columns([0.6, 0.4], gap="large")
    with left_col:
        with st.container(border=True):
            st.subheader("System Status")
            st.markdown("🟢 OCR: Operational" if metrics["ocr_ready"] else "🔴 OCR: Unavailable")
            st.markdown("🟢 Compliance Engine: Operational" if metrics["compliance_ready"] else "🟡 Compliance Engine: Waiting for active policy")
            st.markdown("🟢 Report Engine: Ready" if metrics["report_ready"] else "🟡 Report Engine: Waiting for receipt and compliance results")
    with right_col:
        with st.container(border=True):
            st.subheader("Recent Activity")
            if st.session_state.activity_log:
                activity_df = pd.DataFrame(st.session_state.activity_log).rename(
                    columns={"timestamp": "Time", "event": "Event", "status": "Status", "detail": "Detail"}
                )
                st.dataframe(activity_df, use_container_width=True, hide_index=True)
            else:
                st.info("No activity yet")

#report page
def render_reports_page() -> None:
    report_history = st.session_state.report_history
    latest_report = report_history[0] if report_history else st.session_state.report_result
    has_reports = bool(report_history or latest_report)
    st.markdown(
        """
        <div class="hero-card">
            <div class="section-label">Reports</div>
            <h1>Reports Management</h1>
            <p class="helper-text">View generated reimbursement audits and export the latest report.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    summary_cols = st.columns(4)
    approved_reports = sum(1 for report in report_history if report_status_label(report) == "🟢 Approved")
    warning_reports = sum(1 for report in report_history if report_status_label(report) == "🟡 Warning")
    rejected_reports = sum(1 for report in report_history if report_status_label(report) == "🔴 Rejected")
    report_metrics = [
        ("Total Reports", metric_or_na(len(report_history) if report_history else 1, has_reports)),
        ("Approved", metric_or_na(approved_reports, has_reports)),
        ("Pending", metric_or_na(warning_reports, has_reports)),
        ("Rejected", metric_or_na(rejected_reports, has_reports)),
    ]
    for col, (label, value) in zip(summary_cols, report_metrics):
        with col:
            with st.container(border=True):
                st.caption(label)
                st.subheader(value)
    st.markdown("---")
    with st.container(border=True):
        st.subheader("Latest Generated Report")
        if not latest_report:
            st.info("No reports generated yet")
            return
        financial_summary = latest_report.get("financial_summary", {})
        report_id = latest_report.get("report_id") or latest_report.get("generated_at") or "Missing"
        amount = float(financial_summary.get("final_claim_total") or 0)
        info_cols = st.columns(3)
        info_cols[0].metric("Report ID", report_id)
        info_cols[1].metric("Amount", f"${amount:.2f}")
        info_cols[2].metric("Status", report_status_label(latest_report))
        if latest_report.get("generated_at"):
            st.caption(f"Generated at: {latest_report['generated_at']}")
        try:
            pdf_bytes = build_pdf_report(latest_report)
            st.download_button(
                "Download PDF Report",
                data=pdf_bytes,
                file_name="reimbursement_audit_report.pdf",
                mime="application/pdf",
                use_container_width=False,
            )
        except RuntimeError as exc:
            st.error(str(exc))

#analytics page
def render_analytics_page() -> None:
    metrics = get_app_metrics()
    has_compliance_data = bool(get_item_evaluations())
    st.markdown(
        """
        <div class="hero-card">
            <div class="section-label">Analytics</div>
            <h1>Expense Analytics</h1>
            <p class="helper-text">Track expense volume, compliance performance, and rejected claims.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    kpi_cols = st.columns(3)
    analytics_metrics = [
        ("Total Expenses", format_money(metrics["selected_total"]) if st.session_state.ocr_result else "Missing"),
        ("Compliance Rate", metric_or_na(metrics["compliance_rate"], metrics["compliance_rate"] is not None, "%")),
        ("Rejected Claims", metric_or_na(len(metrics["rejected_items"]), has_compliance_data)),
    ]
    for col, (label, value) in zip(kpi_cols, analytics_metrics):
        with col:
            with st.container(border=True):
                st.caption(label)
                st.subheader(value)
    st.markdown("---")
    item_evaluations = get_item_evaluations()
    line_items = (st.session_state.ocr_result or {}).get("line_items", [])
    report_history = st.session_state.report_history
    try:
        db_history = list_report_history_db()
    except requests.RequestException:
        db_history = []
    analytics_reports = db_history or [
        {"created_at": report.get("generated_at"), "report": report}
        for report in report_history
    ]
    trend_points: list[dict[str, Any]] = []
    for idx, entry in enumerate(analytics_reports, start=1):
        report = entry.get("report") or {}
        amount = float(report.get("financial_summary", {}).get("final_claim_total") or 0)
        timestamp_text = str(entry.get("created_at") or report.get("generated_at") or "")
        label = f"#{idx}"
        if timestamp_text:
            normalized_timestamp = timestamp_text.replace("Z", "+00:00")
            try:
                parsed_dt = datetime.fromisoformat(normalized_timestamp)
                label = parsed_dt.strftime("%m-%d %H:%M")
            except ValueError:
                label = f"#{idx}"
        trend_points.append({"label": label, "amount": amount})

    chart_left, chart_right = st.columns(2, gap="large")
    with chart_left:
        with st.container(border=True):
            st.subheader("Reimbursement Trend")
            positive_trend_points = [row for row in trend_points if row["amount"] > 0]
            zero_count = len(trend_points) - len(positive_trend_points)
            if len(positive_trend_points) >= 2:
                report_totals = pd.DataFrame(
                    {"final_claim_total": [row["amount"] for row in positive_trend_points]},
                    index=[row["label"] for row in positive_trend_points],
                )
                st.line_chart(report_totals)
                if zero_count:
                    st.caption(f"{zero_count} report(s) with RM 0.00 were excluded from the trend.")
            elif trend_points:
                latest_report = analytics_reports[-1].get("report") or {}
                latest_total = float(latest_report.get("financial_summary", {}).get("final_claim_total") or 0)
                latest_currency = (latest_report.get("receipt", {}) or {}).get("currency")
                st.metric("Latest Claim", format_money(latest_total, latest_currency))
                st.caption("Need at least 2 non-zero reports to plot trend.")
            else:
                st.info("Not enough data for analytics yet")
    with chart_right:
        with st.container(border=True):
            st.subheader("Category Spend Breakdown")
            category_totals: dict[str, float] = {}
            for entry in analytics_reports:
                report = entry.get("report") or {}
                selected_items = report.get("selected_items") or report.get("approved_items") or []
                for item in selected_items:
                    category = base_category(item.get("category") or "uncategorized")
                    category_totals[category] = category_totals.get(category, 0.0) + float(item.get("amount") or 0)
            if len(category_totals) >= 2:
                category_df = pd.DataFrame(
                    {"amount": list(category_totals.values())},
                    index=[display_category(name) for name in category_totals.keys()],
                ).sort_values("amount", ascending=False)
                st.bar_chart(category_df)
            elif len(category_totals) == 1:
                only_category = next(iter(category_totals.keys()))
                only_amount = category_totals[only_category]
                st.metric("Top Category", display_category(only_category))
                st.metric("Total in Category", format_money(only_amount, (st.session_state.ocr_result or {}).get("currency")))
                st.caption("Only one category exists in current report history.")
            elif item_evaluations:
                decisions = pd.DataFrame(
                    {
                        "count": pd.Series(
                            [str(item.get("final_decision", "unknown")).lower() for item in item_evaluations]
                        ).value_counts()
                    }
                )
                st.bar_chart(decisions)
            elif line_items:
                fallback_totals: dict[str, float] = {}
                for item in line_items:
                    category = str(item.get("category") or "uncategorized")
                    fallback_totals[category] = fallback_totals.get(category, 0.0) + float(item.get("total") or 0)
                st.bar_chart(pd.DataFrame({"amount": fallback_totals}))
            else:
                st.info("Not enough data for analytics yet")

#sort items into approved,review,rejected group for checkbox display
def build_grouped_selection_items(
    line_items: list[dict[str, Any]],
    evaluations: list[dict[str, Any]],
) -> dict[str, list[tuple[dict[str, Any], dict[str, Any]]]]:
    evaluation_lookup = {
        str(item.get("original_item_name", "")).strip(): item
        for item in evaluations
        if isinstance(item, dict)
    }
    grouped_items = {
        "approved": [],
        "requires_review": [],
        "rejected": [],
    }
    for item in line_items:
        decision_meta = normalize_selection_decision(
            item=item,
            evaluation=evaluation_lookup.get(item.get("description", "").strip()),
        )
        grouped_items[decision_meta["group"]].append((item, decision_meta))
    return grouped_items

#the whole checkbox logic
def render_selection_workspace(
    *,
    ocr_result: dict[str, Any] | None,
    compliance_result: dict[str, Any] | None,
    line_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    with st.container(border=True):
        st.markdown("**✅ Select Reimbursable Items**")
        if not (ocr_result and compliance_result):
            st.info("Selection workspace will appear after compliance evaluation.")
            return []

        evaluations = compliance_result.get("item_evaluations", [])
        grouped_items = build_grouped_selection_items(line_items, evaluations)

        selection_state_key = build_selection_state_key(ocr_result, compliance_result)
        if st.session_state.selection_state_key != selection_state_key:
            initialize_selection_state(line_items, grouped_items, selection_state_key or "")
        else:
            st.session_state.selection_reinitialized = False

        render_selection_group("Approved Items", grouped_items["approved"])
        render_selection_group("Requires Review", grouped_items["requires_review"])
        render_selection_group("Rejected Items", grouped_items["rejected"])
        st.session_state.selected_item_ids = [
            item["item_id"]
            for item in line_items
            if st.session_state.get(f"select_{item['item_id']}", False)
        ]
        selection_validation_warnings = build_selection_validation(
            line_items=line_items,
            evaluations=evaluations,
            selected_item_ids=st.session_state.selected_item_ids,
        )
        evaluation_lookup_for_debug = {
            str(item.get("original_item_name", "")).strip(): item
            for item in evaluations
            if isinstance(item, dict)
        }
        if selection_validation_warnings:
            for warning in selection_validation_warnings:
                st.warning(f"{warning['description']}: {warning['message']}", icon="⚠")
        with st.expander("Selection Debug", expanded=False):
            st.json(
                {
                    "selected_item_ids": st.session_state.selected_item_ids,
                    "dependent_items": [
                        {
                            "item_id": warning["item_id"],
                            "description": warning["description"],
                            "parent_item": warning.get("parent_item"),
                            "required_parent_category": infer_dependency_context(
                                next(
                                    (entry for entry in line_items if entry.get("item_id") == warning["item_id"]),
                                    {},
                                ),
                                evaluation_lookup_for_debug.get(warning["description"], {}),
                            ).get("required_parent_category"),
                            "dependency_source": infer_dependency_context(
                                next(
                                    (entry for entry in line_items if entry.get("item_id") == warning["item_id"]),
                                    {},
                                ),
                                evaluation_lookup_for_debug.get(warning["description"], {}),
                            ).get("source"),
                        }
                        for warning in selection_validation_warnings
                    ],
                    "report_generation_blocked": bool(selection_validation_warnings),
                    "selection_state_key": st.session_state.selection_state_key,
                    "selection_reinitialized": st.session_state.selection_reinitialized,
                }
            )
    return selection_validation_warnings

## Render Claim Report Panel
def render_claim_report_panel(
    *,
    ocr_result: dict[str, Any] | None,
    compliance_result: dict[str, Any] | None,
    selection_validation_warnings: list[dict[str, Any]],
) -> None:
    reimbursement_total = 0.0
    if ocr_result:
        reimbursement_total = sum(
            item["total"]
            for item in ocr_result.get("line_items", [])
            if item["item_id"] in st.session_state.selected_item_ids
        )

    total_col, report_col = st.columns([0.35, 0.65], gap="large")
    with total_col:
        with st.container(border=True):
            st.markdown("**💳 Current Claim**")
            currency = (ocr_result or {}).get("currency") or (st.session_state.active_policy or {}).get("currency") or "USD"
            st.metric("Reimbursement Total", format_money(reimbursement_total, currency))
            st.caption(f"Selected reimbursable items: {len(st.session_state.selected_item_ids)}")
    with report_col:
        with st.container(border=True):
            st.markdown("**📑 Generate Report**")
            generate_clicked = st.button("Generate Report", type="primary", use_container_width=True)
            if generate_clicked:
                if not (ocr_result and compliance_result):
                    st.session_state.report_result = None
                    st.error("Upload a receipt first.")
                elif selection_validation_warnings:
                    st.session_state.report_result = None
                    st.error("Report generation is blocked until dependent-item selection issues are resolved.")
                else:
                    report = get_report(
                        ocr_result=ocr_result,
                        compliance_result=compliance_result,
                        selected_item_ids=st.session_state.selected_item_ids,
                    )
                    report = enrich_report_with_selection_context(
                        report=report,
                        ocr_result=ocr_result,
                        compliance_result=compliance_result,
                        selected_item_ids=st.session_state.selected_item_ids,
                        validation_warnings=selection_validation_warnings,
                    )
                    report["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    st.session_state.report_result = report
                    st.session_state.report_history = [
                        report,
                        *[
                            existing
                            for existing in st.session_state.report_history
                            if existing.get("generated_at") != report["generated_at"]
                        ],
                    ][:10]
                    add_activity("Report generated", "Completed", report.get("report_id") or report["generated_at"])
                    st.success("Reimbursement report generated.")

            if st.session_state.report_result:
                report = st.session_state.report_result
                financial_summary = report.get("financial_summary", {})
                report_currency = (report.get("receipt", {}) or {}).get("currency") or "USD"
                summary_left, summary_right = st.columns([0.55, 0.45], gap="large")
                with summary_left:
                    st.caption(f"Report ID: {report.get('report_id') or 'Not set'}")
                    st.caption(f"Generated At: {report.get('generated_at') or 'Not set'}")
                with summary_right:
                    st.metric(
                        "Final Claim Total",
                        format_money(financial_summary.get("final_claim_total"), report_currency),
                    )
                with st.popover("Open Report Window", use_container_width=True):
                    st.markdown("### Reimbursement Report")
                    render_report_details(report)

#page submit_expense
def render_submit_expense_page() -> None:
    hero_left, hero_right = st.columns([0.8, 0.2], gap="large")
    with hero_left:
        st.markdown(
            """
            <div class="hero-card">
                <div class="section-label">Submit Expense</div>
                <h1>Expense Management System</h1>
                <p class="helper-text">
                    Upload receipts, validate policy compliance, and generate reimbursement reports.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero_right:
        st.button("Upload Receipt", use_container_width=True, key="hero_upload_button")
        if st.button("View Reports", use_container_width=True, key="hero_reports_button"):
            st.session_state.current_page = "Reports"
            st.rerun()

    context = get_submit_expense_context()
    kpi_cols = st.columns(4)
    kpi_values = [
        (
            "Total Processed",
            metric_or_na(
                len(st.session_state.processed_receipt_hashes),
                bool(st.session_state.processed_receipt_hashes),
            ),
        ),
        ("Pending Review", metric_or_na(context["review_count"], bool(context["compliance_result"]))),
        (
            "Compliance Rate",
            f"{context['compliance_rate']}%" if context["line_items"] else "No data available yet",
        ),
        (
            "Avg Processing Time",
            f"{sum(st.session_state.processing_durations) / len(st.session_state.processing_durations):.1f}s"
            if st.session_state.processing_durations
            else "N/A"
        ),
    ]
    for col, (label, value) in zip(kpi_cols, kpi_values):
        with col:
            with st.container(border=True):
                st.caption(label)
                st.subheader(value)

    st.markdown("---")
    main_left, main_right = st.columns([0.7, 0.3], gap="large")

    with main_left:
        st.subheader("Expense Processing")

        with st.container(border=True):
            st.markdown("**📤 Upload Receipt**")
            uploaded_file = st.file_uploader(
                "Drag and drop a receipt",
                type=["png", "jpg", "jpeg"],
                label_visibility="visible",
            )
            if uploaded_file is not None:
                process_uploaded_receipt(uploaded_file)

        context = get_submit_expense_context()
        ocr_result = context["ocr_result"]
        compliance_result = context["compliance_result"]
        line_items = context["line_items"]
        evaluation_lookup = context["evaluation_lookup"]

        with st.container(border=True):
            st.markdown("**📄 OCR Extraction**")
            if ocr_result and ocr_result.get("structured_extraction_warning"):
                st.warning(ocr_result["structured_extraction_warning"])
            if ocr_result:
                field_cols = st.columns(3)
                with field_cols[0]:
                    st.markdown("Vendor")
                    st.write(display_value(ocr_result.get("seller")))
                with field_cols[1]:
                    st.markdown("Date")
                    st.write(display_value(ocr_result.get("date")))
                with field_cols[2]:
                    st.markdown("Total")
                    st.write(display_value(ocr_result.get("total_amount"), money=True))
                if line_items:
                    table_rows = [
                        {
                            "Description": item.get("description"),
                            "Category": resolve_item_category(item, evaluation_lookup),
                            "Qty": item.get("quantity"),
                            "Unit Price": item.get("unit_price"),
                            "Amount": item.get("total"),
                        }
                        for item in line_items
                    ]
                    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
                st.caption("Raw OCR Text")
                st.text_area(
                    "Raw OCR Text",
                    value=ocr_result.get("raw_text", ""),
                    height=160,
                    disabled=True,
                    label_visibility="collapsed",
                )
            else:
                st.info("Upload a receipt to view OCR extraction.")

        with st.container(border=True):
            st.markdown("**🛡️ Compliance Evaluation**")
            if compliance_result:
                warnings = compliance_result.get("policy_warnings", [])
                if warnings:
                    st.markdown("🟡 Warning")
                elif compliance_result.get("valid_receipt"):
                    st.markdown("🟢 Approved")
                else:
                    st.markdown("🔴 Rejected")

                metric_cols = st.columns(2)
                display_currency = (
                    (ocr_result or {}).get("currency")
                    or (st.session_state.active_policy or {}).get("currency")
                    or ((st.session_state.active_policy or {}).get("summary") or {}).get("currency")
                    or "USD"
                )
                metric_cols[0].metric(
                    "Eligible Amount",
                    format_money(compliance_result["summary"]["eligible_total"], display_currency),
                )
                metric_cols[1].metric(
                    "Blocked Amount",
                    format_money(compliance_result["summary"]["blocked_total"], display_currency),
                )

                for evaluation in compliance_result.get("item_evaluations", []):
                    st.write(f"{evaluation.get('original_item_name') or 'Item'}")
                    st.caption(f"Category: {display_category(evaluation.get('detected_category'))}")
                    st.markdown(decision_badge_text(evaluation.get("final_decision", "")))
                    render_item_explanation(evaluation)
                    st.divider()
            else:
                st.info("Compliance evaluation will appear after OCR processing.")

        selection_validation_warnings = render_selection_workspace(
            ocr_result=ocr_result,
            compliance_result=compliance_result,
            line_items=line_items,
        )
        render_claim_report_panel(
            ocr_result=ocr_result,
            compliance_result=compliance_result,
            selection_validation_warnings=selection_validation_warnings,
        )

    with main_right:
        render_policy_system_sidebar()
#
render_navbar()
st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)

if not backend_available():
    st.error("Backend is not reachable at http://127.0.0.1:8000. Start FastAPI before using the prototype.")
    st.stop()

if not st.session_state.policy_list:
    try:
        refresh_policy_state()
    except requests.RequestException:
        st.session_state.policy_list = []
        st.session_state.active_policy = None

if st.session_state.current_page == "Dashboard":
    render_dashboard_page()
elif st.session_state.current_page == "Submit Expense":
    render_submit_expense_page()
elif st.session_state.current_page == "Reports":
    render_reports_page()
elif st.session_state.current_page == "Analytics":
    render_analytics_page()
