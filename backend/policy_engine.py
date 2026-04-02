from __future__ import annotations

from typing import Any

from category_mapper import get_canonical_categories, normalize_detected_category, resolve_canonical_category
from google.genai import types

from ocr_service import GEMINI_MODEL_NAME, get_gemini_client, parse_json_response
from schema_normalizer import normalize_policy_json, normalize_receipt_json

#check the entire receipt with invoice number and totoal amount
def apply_receipt_hard_rules(receipt: dict[str, Any], policy_json: dict[str, Any]) -> list[str]:
    warnings: list[str] = []
    hard_rules = policy_json["hard_rules"]
    total_amount = receipt.get("total_amount") or 0

    if hard_rules.get("receipt_required") and not receipt.get("invoice_number"):
        warnings.append("Active policy requires a receipt reference, but no invoice number was extracted.")

    max_auto_approval = hard_rules.get("max_auto_approval_amount")
    if max_auto_approval is not None and total_amount > max_auto_approval:
        warnings.append(
            f"Receipt total exceeds the current auto-approval threshold of {policy_json.get('currency', 'GBP')} {max_auto_approval:.2f}."
        )

    return warnings

# For each line item, evaluate compliance using Gemini with the provided prompt and return a list of evaluations.
def evaluate_items_with_gemini(receipt: dict[str, Any], policy_json: dict[str, Any]) -> list[dict[str, Any]]:
    line_items = receipt.get("line_items", [])
    if not line_items:
        return []

    print("COMPLIANCE GEMINI CALLED: True", flush=True)
    client = get_gemini_client()
    canonical_categories = get_canonical_categories()
    prompt = f"""
You are a reimbursement compliance analyst.
Use the normalized receipt JSON and normalized policy JSON below.
The schemas are structured context only. Do not rely only on field-name matching or keyword overlap.
Reason semantically about what each line item most likely is, whether it falls within policy scope, and whether soft rules suggest approval, rejection, or manual review.
Return JSON only.

For each line item, return this exact schema:
{{
  "original_item_name": "",
  "normalized_item_name": "",
  "detected_category": "",
  "is_dependent_item": false,
  "dependency_type": "",
  "required_parent_category": "",
  "can_be_claimed_standalone": true,
  "dependency_reason": "",
  "scope_match": true,
  "hard_rule_match": null,
  "hard_rule_reason": null,
  "llm_evaluation_used": true,
  "llm_reason": "",
  "final_decision": "",
  "final_reason": ""
}}

Rules:
- hard_rule_match should remain null if you cannot determine a deterministic hard-rule outcome from the item alone.
- final_decision must be one of: approved, rejected, manual_review.
- detected_category should be the best match from this canonical category set: {canonical_categories}
- Use policy hard_rules and soft_rules as decision context.
- Be cautious with ambiguous merchant or item descriptions and choose manual_review when needed.
- If an item is an add-on, side, bundled component, free component, beverage component, or child item that should not normally be claimed alone, set:
  - is_dependent_item = true
  - can_be_claimed_standalone = false
  - required_parent_category to the parent category such as "meal" when clear
  - dependency_type to a short value like "meal_add_on", "meal_component", "bundled_component", or "child_item"
  - dependency_reason to a concise explanation
- If an item can be claimed by itself, set:
  - is_dependent_item = false
  - can_be_claimed_standalone = true
- Main meal items are not dependent items just because they include multiple components.

Normalized receipt JSON:
{receipt}
#the real request to gemini and the output schema
Normalized policy JSON:
{policy_json}
""".strip()
    response = client.models.generate_content(
        model=GEMINI_MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0,
            response_json_schema={
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "original_item_name": {"type": "string"},
                        "normalized_item_name": {"type": "string"},
                        "detected_category": {"type": "string"},
                        "is_dependent_item": {"type": "boolean"},
                        "dependency_type": {"type": "string"},
                        "required_parent_category": {"type": "string"},
                        "can_be_claimed_standalone": {"type": "boolean"},
                        "dependency_reason": {"type": "string"},
                        "scope_match": {"type": "boolean"},
                        "hard_rule_match": {"type": ["boolean", "null"]},
                        "hard_rule_reason": {"type": ["string", "null"]},
                        "llm_evaluation_used": {"type": "boolean"},
                        "llm_reason": {"type": "string"},
                        "final_decision": {"type": "string"},
                        "final_reason": {"type": "string"},
                    },
                    "required": [
                        "original_item_name",
                        "normalized_item_name",
                        "detected_category",
                        "is_dependent_item",
                        "dependency_type",
                        "required_parent_category",
                        "can_be_claimed_standalone",
                        "dependency_reason",
                        "scope_match",
                        "hard_rule_match",
                        "hard_rule_reason",
                        "llm_evaluation_used",
                        "llm_reason",
                        "final_decision",
                        "final_reason",
                    ],
                },
            },
        ),
    )
    #get the return text and parse json
    response_text = getattr(response, "text", "") or ""
    print("COMPLIANCE GEMINI RAW RESPONSE:", response_text, flush=True)
    if not response_text.strip():
        raise RuntimeError("Gemini returned an empty semantic compliance response.")
    parsed = parse_json_response(response_text)
    if not isinstance(parsed, list):
        raise RuntimeError("Gemini semantic compliance response was not a JSON array.")
    return parsed


def _hotel_limit_value(limit_value: Any) -> float | None:
    if isinstance(limit_value, (int, float)):
        return float(limit_value)
    if isinstance(limit_value, dict):
        numeric_values = [float(value) for value in limit_value.values() if isinstance(value, (int, float))]
        if numeric_values:
            return max(numeric_values)
    return None

##check hard rules of each item
def apply_item_hard_rules(
    item: dict[str, Any],
    llm_result: dict[str, Any],
    policy_json: dict[str, Any],
) -> tuple[bool | None, str | None, str | None, str | None, str | None]:
    hard_rules = policy_json["hard_rules"]
    detected_category = resolve_canonical_category(
        llm_result.get("detected_category"),
        item.get("description"),
    )
    total = float(item.get("total") or 0)
    description = str(item.get("description", "")).lower()

    # Check meal limits
    meal_limit = hard_rules.get("meal_limit_domestic_per_day")
    if detected_category == "meal" and meal_limit is not None and total > meal_limit:
        return (
            False,
            f"Meal amount exceeds the domestic daily meal limit of {meal_limit:.2f}.",
            "rejected",
            "Rejected because the claimed meal amount exceeds the configured meal limit.",
            "meal_limit_domestic_per_day",
        )
    # Check hotel limits
    hotel_limit = _hotel_limit_value(hard_rules.get("hotel_limit_domestic_per_day"))
    if detected_category == "hotel" and hotel_limit is not None and total > hotel_limit:
        return (
            False,
            f"Hotel amount exceeds the domestic hotel limit of {hotel_limit:.2f}.",
            "rejected",
            "Rejected because the claimed hotel amount exceeds the configured hotel limit.",
            "hotel_limit_domestic_per_day",
        )
    # Check flight class restrictions
    if detected_category == "flight" and hard_rules.get("flight_economy_only"):
        if any(token in description for token in ["business", "first class", "premium"]):
            return (
                False,
                "Active policy restricts flights to economy only.",
                "rejected",
                "Rejected because the receipt appears to include a non-economy flight class.",
                "flight_economy_only",
            )
    # Check taxi rules
    if detected_category == "taxi" and hard_rules.get("taxi_requires_trip_record"):
        return (
            False,
            "Taxi expenses require trip record evidence.",
            "manual_review",
            "Approval required because taxi expenses need trip-record evidence under the active policy.",
            "taxi_requires_trip_record",
        )

    if detected_category == "taxi" and hard_rules.get("taxi_luxury_forbidden"):
        if any(token in description for token in ["luxury", "executive", "premium"]):
            return (
                False,
                "Luxury taxi options are forbidden by active policy.",
                "rejected",
                "Rejected because the receipt appears to include a premium or luxury taxi service.",
                "taxi_luxury_forbidden",
            )

    return None, None, None, None, None

#merge the Gemini evaluation results with hard rule checks to determine the final decision for each item, and categorize items into reimbursable and non-reimbursable lists with explanations.
def merge_item_decisions(
    receipt: dict[str, Any],
    policy_json: dict[str, Any],
    llm_evaluations: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    reimbursable_items: list[dict[str, Any]] = []
    non_reimbursable_items: list[dict[str, Any]] = []
    item_evaluations: list[dict[str, Any]] = []
    warnings: list[str] = []

    llm_lookup = {
        str(result.get("original_item_name", "")).strip(): result
        for result in llm_evaluations
        if isinstance(result, dict)
    }
    max_auto_approval = policy_json["hard_rules"].get("max_auto_approval_amount")

    for item in receipt.get("line_items", []):
        llm_result = llm_lookup.get(item.get("description", "").strip())
        if not llm_result:
            raise ValueError(f"Missing Gemini evaluation for line item: {item.get('description')}")

        canonical_category = resolve_canonical_category(
            llm_result.get("detected_category"),
            item.get("description", ""),
        )
        canonical_parent_category = normalize_detected_category(
            llm_result.get("required_parent_category")
        )
        if canonical_parent_category == "other":
            canonical_parent_category = ""

        hard_rule_match, hard_rule_reason, forced_decision, forced_reason, policy_rule_name = apply_item_hard_rules(
            item=item,
            llm_result={**llm_result, "detected_category": canonical_category},
            policy_json=policy_json,
        )
        # If a hard rule forces a decision, it takes precedence over the LLM's final_decision.
        final_decision = llm_result.get("final_decision", "manual_review")
        final_reason = llm_result.get("final_reason", "")
        if forced_decision:
            final_decision = forced_decision
            final_reason = forced_reason or final_reason

        line_total = float(item.get("total") or 0)
        amount_reasonable = max_auto_approval is None or line_total <= max_auto_approval
        scope_match = bool(llm_result.get("scope_match", False))
        # If the LLM suggests manual review but there are no hard rule flags and the item appears reasonable and within scope, we can override to approved to reduce friction.
        if (
            final_decision == "manual_review"
            and scope_match
            and amount_reasonable
            and hard_rule_match is None
        ):
            final_decision = "approved"
            final_reason = "Approved because the expense type and amount appear reasonable."

        has_warning = False
        warning_type = None
        warning_message = None
        # logic of explanation
        # LLM confidence score
        explanation_confidence = llm_result.get("confidence")
        if not isinstance(explanation_confidence, (int, float)):
            explanation_confidence = None
        # Determine the main trigger for the final decision to build the explanation
        #hard rules suggest manual review
        if forced_decision == "manual_review":
            explanation = {
                "decision": "Manual review suggested",
                "trigger_type": "active_policy",
                "policy_rule_name": policy_rule_name,
                "reason": hard_rule_reason or forced_reason or final_reason or "Manual review is required by the active policy.",
                "confidence": explanation_confidence,
            }
            #hard rules suggest rejection
        elif forced_decision == "rejected":
            explanation = {
                "decision": "Rejected",
                "trigger_type": "active_policy",
                "policy_rule_name": policy_rule_name,
                "reason": hard_rule_reason or forced_reason or final_reason or "Rejected by an active policy rule.",
                "confidence": explanation_confidence,
            }
            #low confidence from LLM
        elif final_decision == "manual_review":
            explanation = {
                "decision": "Manual review suggested",
                "trigger_type": "model_low_confidence",
                "policy_rule_name": None,
                "reason": llm_result.get("llm_reason") or final_reason or "Model confidence is not sufficient for automatic approval.",
                "confidence": explanation_confidence,
            }
        else:
            # If no hard rules apply, use the LLM's final decision
            explanation = {
                "decision": "Approved",
                "trigger_type": "policy_and_model",
                "policy_rule_name": None,
                "reason": final_reason or llm_result.get("llm_reason") or "Approved after policy and model evaluation.",
                "confidence": explanation_confidence,
            }
        #pack all the values needed in the frontend
        evaluation = {
            "original_item_name": llm_result.get("original_item_name") or item.get("description", ""),
            "normalized_item_name": llm_result.get("normalized_item_name") or item.get("description", ""),
            "detected_category": canonical_category,
            "is_dependent_item": bool(llm_result.get("is_dependent_item", False)),
            "dependency_type": str(llm_result.get("dependency_type", "") or ""),
            "required_parent_category": canonical_parent_category,
            "can_be_claimed_standalone": bool(llm_result.get("can_be_claimed_standalone", True)),
            "dependency_reason": str(llm_result.get("dependency_reason", "") or ""),
            "scope_match": bool(llm_result.get("scope_match", False)),
            "hard_rule_match": hard_rule_match,
            "hard_rule_reason": hard_rule_reason,
            "llm_evaluation_used": bool(llm_result.get("llm_evaluation_used", True)),
            "llm_reason": llm_result.get("llm_reason", ""),
            "final_decision": final_decision,
            "final_reason": final_reason,
            "has_warning": has_warning,
            "warning_type": warning_type,
            "warning_message": warning_message,
            "decision": explanation["decision"],
            "trigger_type": explanation["trigger_type"],
            "policy_rule_name": explanation["policy_rule_name"],
            "reason": explanation["reason"],
            "confidence": explanation["confidence"],
            "explanation": explanation,
        }
        item_evaluations.append(evaluation)
        print("COMPLIANCE ITEM DECISION:", evaluation, flush=True)

        if final_decision == "approved":
            reimbursable_items.append(
                {
                    "item_id": item["item_id"],
                    "description": item["description"],
                    "amount": line_total,
                    "reason": final_reason or "Approved by hybrid compliance evaluation.",
                }
            )
        else:
            non_reimbursable_items.append(
                {
                    "item_id": item["item_id"],
                    "description": item["description"],
                    "amount": line_total,
                    "reason": final_reason or "Rejected or sent for manual review by hybrid compliance evaluation.",
                }
            )
            if final_decision == "manual_review":
                warnings.append(f"Manual review suggested for item: {item['description']}.")

    return reimbursable_items, non_reimbursable_items, item_evaluations, warnings

    # main function to evaluate the receipt against the active policy
def evaluate_receipt(ocr_result: dict[str, Any], active_policy: dict[str, Any] | None = None) -> dict[str, Any]:
    print("COMPLIANCE CHECK START", flush=True)
    receipt = normalize_receipt_json(ocr_result)
    policy_json = normalize_policy_json(active_policy.get("policy_json") if active_policy else None)
    receipt_summary = {
        "invoice_number": receipt.get("invoice_number"),
        "seller": receipt.get("seller"),
        "total_amount": receipt.get("total_amount"),
        "line_item_count": len(receipt.get("line_items", [])),
    }
    print("COMPLIANCE ACTIVE POLICY:", (active_policy or {}).get("policy_name"), (active_policy or {}).get("policy_version"), flush=True)
    print("COMPLIANCE RECEIPT SUMMARY:", receipt_summary, flush=True)

    if not active_policy:
        print("COMPLIANCE GEMINI CALLED: False", flush=True)
        raise RuntimeError("No active policy selected.")

    policy_warnings = apply_receipt_hard_rules(receipt, policy_json)
    try:
        llm_evaluations = evaluate_items_with_gemini(receipt, policy_json)
    except Exception as exc:
        print(f"COMPLIANCE GEMINI ERROR: {exc}", flush=True)
        print("COMPLIANCE GEMINI CALLED: True", flush=True)
        raise RuntimeError("Gemini semantic compliance evaluation failed.") from exc
    reimbursable_items, non_reimbursable_items, item_evaluations, item_warnings = merge_item_decisions(
        receipt=receipt,
        policy_json=policy_json,
        llm_evaluations=llm_evaluations,
    )
    policy_warnings.extend(item_warnings)
    #build the final response with all the details needed for the frontend to display the compliance check results the overall receipt evaluation
    return {
        "status": "ok",
        "valid_receipt": True,
        "policy_version": active_policy.get("policy_version") or policy_json.get("policy_version"),
        "active_policy_name": active_policy.get("policy_name") or policy_json.get("policy_name"),
        "active_policy_version": active_policy.get("policy_version") or policy_json.get("policy_version"),
        "active_policy_company": active_policy.get("company_name") or policy_json.get("company_name"),
        "active_policy_source": "uploaded_policy",
        "active_policy_summary": (active_policy or {}).get("summary"),
        "policy_warnings": policy_warnings,
        "reimbursable_items": reimbursable_items,
        "non_reimbursable_items": non_reimbursable_items,
        "item_evaluations": item_evaluations,
        "summary": {
            "receipt_total": receipt.get("total_amount") or 0,
            "eligible_total": sum(item["amount"] for item in reimbursable_items),
            "blocked_total": sum(item["amount"] for item in non_reimbursable_items),
        },
    }
