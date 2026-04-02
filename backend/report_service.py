from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

#Reimbursement suammry
def build_ai_decision_summary(
    receipt: dict[str, Any],
    policy_used: dict[str, Any],
    compliance: dict[str, Any],
    warning_items: list[dict[str, Any]],
    review_count: int,
    user_unselected_amount: float,
) -> str:
    policy_name = policy_used.get("policy_name") or "the active reimbursement policy"
    approved_count = compliance["counts"]["approved_items"]
    rejected_count = compliance["counts"]["rejected_items"]

    parts = [
        f"This receipt was analyzed against {policy_name}.",
        f"{approved_count} item(s) were approved and {rejected_count} item(s) were rejected.",
    ]
    if review_count:
        parts.append(f"{review_count} item(s) still suggest manual review.")
    if warning_items:
        parts.append("Some approved expenses require additional context or follow-up review notes.")
    if user_unselected_amount > 0:
        parts.append(f"Part of the receipt was left out of this claim by user selection ({user_unselected_amount:.2f}).")
    if receipt.get("seller"):
        parts.append(f"The receipt was issued by {receipt['seller']}.")
    return " ".join(parts)


def build_report(
    ocr_result: dict[str, Any],
    compliance_result: dict[str, Any],
    selected_item_ids: list[str],
) -> dict[str, Any]:
    line_items = ocr_result["line_items"]
    selected_items = [item for item in line_items if item["item_id"] in selected_item_ids]
    selected_claim_amount = sum(float(item.get("total", 0) or 0) for item in selected_items)
    item_evaluations = compliance_result["item_evaluations"]
    evaluation_lookup = {
        str(item.get("original_item_name", "")).strip(): item
        for item in item_evaluations
        if isinstance(item, dict)
    }

    approved_items: list[dict[str, Any]] = []
    warning_items: list[dict[str, Any]] = []
    rejected_items: list[dict[str, Any]] = []
    unselected_items: list[dict[str, Any]] = []
    review_count = 0

    for item in line_items:
        evaluation = evaluation_lookup.get(item.get("description", "").strip())
        if evaluation is None:
            raise ValueError(f"Missing compliance evaluation for line item: {item.get('description')}")
        final_decision = evaluation["final_decision"]
        final_reason = evaluation.get("final_reason", "")
        has_warning = bool(evaluation.get("has_warning", False))
        warning = evaluation.get("warning_message") if has_warning else ""

        item_report = {
            "item_id": item.get("item_id"),
            "description": item.get("description"),
            "category": evaluation.get("detected_category") or item.get("category"),
            "amount": item.get("total", 0),
            "final_decision": final_decision,
            "final_reason": final_reason,
            "has_warning": has_warning,
            "warning_type": evaluation.get("warning_type"),
            "warning": warning,
        }

        if item["item_id"] in selected_item_ids:
            approved_items.append(item_report)
            if has_warning:
                warning_items.append(item_report)
        elif final_decision == "rejected":
            rejected_items.append(item_report)
        else:
            unselected_items.append(item_report)

        if final_decision == "manual_review":
            review_count += 1

    policy_blocked_amount = sum(float(item.get("amount", 0) or 0) for item in rejected_items)
    user_unselected_amount = sum(float(item.get("amount", 0) or 0) for item in unselected_items)
    original_receipt_total = float(ocr_result.get("total_amount") or 0)

    policy_used = {
        "policy_name": compliance_result.get("active_policy_name"),
        "policy_version": compliance_result.get("active_policy_version"),
        "company_name": compliance_result.get("active_policy_company"),
        "policy_source": compliance_result.get("active_policy_source"),
    }

    compliance_section = {
        "valid_receipt": compliance_result.get("valid_receipt", False),
        "policy_warnings": compliance_result.get("policy_warnings", []),
        "counts": {
            "approved_items": len(approved_items),
            "rejected_items": len(rejected_items),
            "requires_review_items": review_count,
        },
        "non_reimbursable_items": compliance_result.get("non_reimbursable_items", []),
    }

    financial_summary = {
        "original_receipt_total": original_receipt_total,
        "selected_claim_amount": selected_claim_amount,
        "policy_blocked_amount": policy_blocked_amount,
        "user_unselected_amount": user_unselected_amount,
        "final_claim_total": selected_claim_amount,
        "approved_reimbursement_amount": selected_claim_amount,
        "blocked_amount": policy_blocked_amount,
        "currency": ocr_result.get("currency"),
    }

    return {
        "report_id": f"RPT-{datetime.now(UTC).strftime('%Y%m%d%H%M%S%f')}",
        "generated_at": datetime.now(UTC).isoformat(),
        "receipt": {
            "invoice_number": ocr_result.get("invoice_number"),
            "seller": ocr_result.get("seller"),
            "client": ocr_result.get("client"),
            "date": ocr_result.get("date"),
            "original_amount": ocr_result.get("total_amount"),
            "tax_amount": ocr_result.get("tax_amount"),
            "currency": ocr_result.get("currency"),
            "raw_text": ocr_result.get("raw_text"),
        },
        "policy_used": policy_used,
        "compliance": compliance_section,
        "approved_items": approved_items,
        "warning_items": warning_items,
        "rejected_items": rejected_items,
        "unselected_items": unselected_items,
        "validation_warnings": [],
        "reimbursement_decision": {
            "selected_item_ids": selected_item_ids,
            "selected_items": selected_items,
            "reimbursement_total": selected_claim_amount,
        },
        "financial_summary": financial_summary,
        "ai_decision_summary": build_ai_decision_summary(
            receipt=ocr_result,
            policy_used=policy_used,
            compliance=compliance_section,
            warning_items=warning_items,
            review_count=review_count,
            user_unselected_amount=user_unselected_amount,
        ),
    }
