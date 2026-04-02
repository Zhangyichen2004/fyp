from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4
from typing import Any, Callable

from autogen_core import AgentId, MessageContext, RoutedAgent, SingleThreadedAgentRuntime, message_handler
from db import insert_case_memory, list_case_memory
from schema_normalizer import normalize_policy_json, normalize_receipt_json


@dataclass
## result of how to go through the workflow of the case
class WorkflowDecision:
    """Minimal routing decision returned by the audit orchestrator.

    This is intentionally lightweight: the orchestrator does not replace the
    existing pipeline. It only decides whether the case can proceed directly,
    should be marked for manual review, or cannot proceed because policy data
    is missing.
    """

    decision: str
    reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    receipt_summary: dict[str, Any] = field(default_factory=dict)
    case_context: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "reasons": self.reasons,
            "flags": self.flags,
            "receipt_summary": self.receipt_summary,
            "case_context": self.case_context,
        }


@dataclass
## result of the compliance review after the compliance engine has run
class ReviewerResult:
    """Post-compliance review outcome.

    The reviewer does not re-run the whole compliance engine. It inspects the
    existing result for contradictions, strong warning signals, and cases that
    should still be treated as manual review.
    """

    final_status: str
    reviewer_notes: list[str] = field(default_factory=list)
    reviewer_flags: list[str] = field(default_factory=list)
    conflict_type: str | None = None
    escalation_reason: str | None = None
    recommended_action: str = "auto_approve"

    def to_dict(self) -> dict[str, Any]:
        return {
            "final_status": self.final_status,
            "reviewer_notes": self.reviewer_notes,
            "reviewer_flags": self.reviewer_flags,
            "conflict_type": self.conflict_type,
            "escalation_reason": self.escalation_reason,
            "recommended_action": self.recommended_action,
        }


@dataclass
class AgentStep:
    action: str
    outcome: str
    summary: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "outcome": self.outcome,
            "summary": self.summary,
            "metadata": self.metadata,
        }


@dataclass
class AgentMessage:
    sender: str
    receiver: str
    message_type: str
    content: dict[str, Any] = field(default_factory=dict)
    conversation_id: str = ""
    correlation_id: str = ""
    priority: int = 1
    requires_ack: bool = False
    status: str = "sent"
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "sender": self.sender,
            "receiver": self.receiver,
            "message_type": self.message_type,
            "content": self.content,
            "conversation_id": self.conversation_id,
            "correlation_id": self.correlation_id,
            "priority": self.priority,
            "requires_ack": self.requires_ack,
            "status": self.status,
            "created_at": self.created_at,
        }


@dataclass
class RouteCaseRequest:
    ocr_result: dict[str, Any]
    active_policy: dict[str, Any] | None
    initial_workflow_decision: WorkflowDecision | None = None


@dataclass
class RouteCaseResponse:
    workflow_decision: WorkflowDecision


@dataclass
class PolicyAssessmentRequest:
    active_policy: dict[str, Any] | None


@dataclass
class PolicyAssessmentResponse:
    assessment: dict[str, Any]


@dataclass
class ComplianceRunRequest:
    ocr_result: dict[str, Any]
    active_policy: dict[str, Any] | None


@dataclass
class ComplianceRunResponse:
    compliance_result: dict[str, Any]


@dataclass
class MemoryQueryRequest:
    receipt: dict[str, Any]
    active_policy: dict[str, Any] | None
    compliance_result: dict[str, Any] | None = None
    reviewer_result: ReviewerResult | None = None


@dataclass
class MemoryQueryResponse:
    case_context: dict[str, Any]


@dataclass
class CoordinationRequest:
    workflow_decision: WorkflowDecision
    policy_assessment: dict[str, Any]
    memory_context: dict[str, Any]


@dataclass
class CoordinationResponse:
    workflow_decision: WorkflowDecision
    resolution: dict[str, Any]


@dataclass
class ReviewRequest:
    compliance_result: dict[str, Any]
    workflow_decision: WorkflowDecision
    active_policy: dict[str, Any] | None


@dataclass
class ReviewResponse:
    reviewer_result: ReviewerResult


@dataclass
class SaveCaseSummaryRequest:
    receipt: dict[str, Any]
    active_policy: dict[str, Any] | None
    compliance_result: dict[str, Any]
    workflow_decision: WorkflowDecision
    reviewer_result: ReviewerResult


@dataclass
class SaveCaseSummaryResponse:
    saved_case_summary: dict[str, Any]

## save summary in SQlite and find similar cases
class CaseMemory:
    """Lightweight historical case memory backed by SQLite.

    The implementation is intentionally deterministic and compact. It stores
    small case summaries, retrieves recent similar cases with simple rule-based
    scoring, and returns a compact context object for workflow components.
    """
    #compress case into a query object that is convenient for db matching
    def _build_query_summary(
        self,
        receipt: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_result: dict[str, Any] | None = None,
        reviewer_result: ReviewerResult | None = None,
    ) -> dict[str, Any]:
        categories = sorted(
            {
                str(item.get("detected_category") or item.get("category") or "").strip()
                for item in (compliance_result or {}).get("item_evaluations", []) or receipt.get("line_items", [])
                if str(item.get("detected_category") or item.get("category") or "").strip()
            }
        )
        warning_types = sorted(
            {
                str(item.get("warning_type") or "").strip()
                for item in (compliance_result or {}).get("item_evaluations", [])
                if str(item.get("warning_type") or "").strip()
            }
        )
        triggered_policy_rules = sorted(
            {
                str(item.get("policy_rule_name") or "").strip()
                for item in (compliance_result or {}).get("item_evaluations", [])
                if str(item.get("policy_rule_name") or "").strip()
            }
        )
        return {
            "policy_id": (active_policy or {}).get("policy_id"),
            "receipt_id": receipt.get("receipt_id"),
            "categories_involved": categories,
            "warning_types": warning_types,
            "triggered_policy_rules": triggered_policy_rules,
            "reviewer_final_status": (reviewer_result.final_status if reviewer_result else None),
        }
    #score the similarity
    def _score_case_match(self, query: dict[str, Any], candidate: dict[str, Any]) -> tuple[int, list[str]]:
        score = 0
        reasons: list[str] = []

        if query.get("policy_id") and query.get("policy_id") == candidate.get("policy_id"):
            score += 2
            reasons.append("same policy")

        query_categories = set(query.get("categories_involved", []))
        candidate_categories = set(candidate.get("categories_involved", []))
        if query_categories & candidate_categories:
            score += 2
            reasons.append("overlapping categories")

        query_warning_types = set(query.get("warning_types", []))
        candidate_warning_types = set(candidate.get("warning_types", []))
        if query_warning_types & candidate_warning_types:
            score += 1
            reasons.append("overlapping warning types")

        query_rules = set(query.get("triggered_policy_rules", []))
        candidate_rules = set(candidate.get("triggered_policy_rules", []))
        if query_rules & candidate_rules:
            score += 1
            reasons.append("overlapping policy rules")

        if (
            query.get("reviewer_final_status")
            and query.get("reviewer_final_status") == candidate.get("reviewer_final_status")
        ):
            score += 1
            reasons.append("same reviewer status")

        return score, reasons
    #make memory the context that can be used for the current case
    def summarize_case_context(
        self,
        receipt: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_result: dict[str, Any] | None = None,
        reviewer_result: ReviewerResult | None = None,
    ) -> dict[str, Any]:
        query = self._build_query_summary(receipt, active_policy, compliance_result, reviewer_result)
        candidates = list_case_memory(limit=50)
        matches: list[dict[str, Any]] = []
        for candidate in candidates:
            if query.get("receipt_id") and candidate.get("receipt_id") == query.get("receipt_id"):
                continue
            score, match_reasons = self._score_case_match(query, candidate)
            if score <= 0:
                continue
            matches.append(
                {
                    "case_id": candidate.get("case_id"),
                    "created_at": candidate.get("created_at"),
                    "policy_id": candidate.get("policy_id"),
                    "reviewer_final_status": candidate.get("reviewer_final_status"),
                    "final_workflow_status": candidate.get("final_workflow_status"),
                    "categories_involved": candidate.get("categories_involved", []),
                    "warning_types": candidate.get("warning_types", []),
                    "triggered_policy_rules": candidate.get("triggered_policy_rules", []),
                    "short_summary": candidate.get("short_summary", ""),
                    "match_score": score,
                    "match_reasons": match_reasons,
                }
            )

        matches.sort(key=lambda item: (item["match_score"], item.get("created_at", "")), reverse=True)
        top_matches = matches[:3]

        common_patterns: list[str] = []
        if top_matches:
            shared_categories = sorted(
                {
                    category
                    for match in top_matches
                    for category in match.get("categories_involved", [])
                    if category in set(query.get("categories_involved", []))
                }
            )
            if shared_categories:
                common_patterns.append(f"Repeated categories: {', '.join(shared_categories)}")
            shared_rules = sorted(
                {
                    rule
                    for match in top_matches
                    for rule in match.get("triggered_policy_rules", [])
                    if rule in set(query.get("triggered_policy_rules", []))
                }
            )
            if shared_rules:
                common_patterns.append(f"Repeated policy rules: {', '.join(shared_rules)}")

        memory_notes = []
        if top_matches:
            memory_notes.append(f"Found {len(top_matches)} similar prior case(s).")
        else:
            memory_notes.append("No similar prior cases found.")

        return {
            "receipt_hash": receipt.get("receipt_hash"),
            "policy_id": (active_policy or {}).get("policy_id"),
            "has_prior_context": bool(top_matches),
            "matched_cases": top_matches,
            "common_patterns": common_patterns,
            "memory_notes": memory_notes,
        }
    #compress the case and prepare to save into audit_case_history
    def build_case_summary(
        self,
        receipt: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_result: dict[str, Any],
        workflow_decision: WorkflowDecision,
        reviewer_result: ReviewerResult,
    ) -> dict[str, Any]:
        item_evaluations = compliance_result.get("item_evaluations", [])
        categories_involved = sorted(
            {
                str(item.get("detected_category") or "").strip()
                for item in item_evaluations
                if str(item.get("detected_category") or "").strip()
            }
        )
        item_decisions_summary: dict[str, int] = {}
        for item in item_evaluations:
            decision = str(item.get("final_decision") or "unknown").strip().lower()
            item_decisions_summary[decision] = item_decisions_summary.get(decision, 0) + 1

        warning_types = sorted(
            {
                str(item.get("warning_type") or "").strip()
                for item in item_evaluations
                if str(item.get("warning_type") or "").strip()
            }
        )
        triggered_policy_rules = sorted(
            {
                str(item.get("policy_rule_name") or "").strip()
                for item in item_evaluations
                if str(item.get("policy_rule_name") or "").strip()
            }
        )
        timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
        case_id = f"case_{receipt.get('receipt_id') or receipt.get('receipt_hash') or 'adhoc'}_{timestamp}"
        summary_text = (
            f"Policy {((active_policy or {}).get('policy_name') or 'unknown')} | "
            f"workflow={workflow_decision.decision} | reviewer={reviewer_result.final_status} | "
            f"categories={', '.join(categories_involved) or 'none'}"
        )

        return {
            "case_id": case_id,
            "created_at": datetime.now(UTC).isoformat(),
            "policy_id": (active_policy or {}).get("policy_id"),
            "receipt_id": receipt.get("receipt_id"),
            "categories_involved": categories_involved,
            "item_decisions_summary": item_decisions_summary,
            "final_workflow_status": workflow_decision.decision,
            "reviewer_final_status": reviewer_result.final_status,
            "warning_types": warning_types,
            "triggered_policy_rules": triggered_policy_rules,
            "short_summary": summary_text,
        }
    #save the case into db
    def save_case_summary(
        self,
        receipt: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_result: dict[str, Any],
        workflow_decision: WorkflowDecision,
        reviewer_result: ReviewerResult,
    ) -> dict[str, Any]:
        summary = self.build_case_summary(
            receipt=receipt,
            active_policy=active_policy,
            compliance_result=compliance_result,
            workflow_decision=workflow_decision,
            reviewer_result=reviewer_result,
        )
        insert_case_memory(summary)
        return summary

## determine how to route the case before compliance
class AuditOrchestrator:
    """Routes a case before compliance evaluation.

    The orchestrator applies deterministic guardrails around the existing
    pipeline. It does not replace OCR or compliance logic; it decides how the
    pipeline should proceed.
    """
    
    def __init__(self, case_memory: CaseMemory | None = None) -> None:
        self.case_memory = case_memory or CaseMemory()

    def decide(self, ocr_result: dict[str, Any], active_policy: dict[str, Any] | None) -> WorkflowDecision:
        receipt = normalize_receipt_json(ocr_result)
        policy_json = normalize_policy_json((active_policy or {}).get("policy_json") if active_policy else None)

        receipt_summary = {
            "invoice_number": receipt.get("invoice_number"),
            "seller": receipt.get("seller"),
            "total_amount": receipt.get("total_amount"),
            "line_item_count": len(receipt.get("line_items", [])),
        }
        case_context = self.case_memory.summarize_case_context(ocr_result, active_policy)

        if not active_policy:
            raise RuntimeError("No active policy is available for this audit.")

        document_reasons: list[str] = []
        document_flags: list[str] = []
        review_reasons: list[str] = []
        review_flags: list[str] = []
        #if these information missing, go to document reason
        if not receipt.get("invoice_number"):
            document_reasons.append("Invoice number is missing from OCR output.")
            document_flags.append("missing_invoice_number")
        if not receipt.get("seller"):
            document_reasons.append("Seller or merchant name is missing from OCR output.")
            document_flags.append("missing_seller")
        if receipt.get("total_amount") is None:
            document_reasons.append("Receipt total amount is missing from OCR output.")
            document_flags.append("missing_total_amount")
        #if the amount exceeds the threshold, go to review reason
        max_auto_approval = policy_json["hard_rules"].get("max_auto_approval_amount")
        total_amount = receipt.get("total_amount") or 0
        if max_auto_approval is not None and total_amount > max_auto_approval:
            review_reasons.append("Receipt amount exceeds the active auto-approval threshold.")
            review_flags.append("amount_exceeds_auto_approval")
        #if the confidence is low, go to document reason
        raw_lines = ocr_result.get("raw_lines", [])
        confidences = [
            float(line.get("confidence"))
            for line in raw_lines
            if isinstance(line, dict) and isinstance(line.get("confidence"), (int, float))
        ]
        if confidences and (sum(confidences) / len(confidences)) < 0.75:
            document_reasons.append("Average OCR confidence is low.")
            document_flags.append("low_ocr_confidence")
        #if line items are incomplete, go to document reason
        incomplete_line_items = [
            item
            for item in receipt.get("line_items", [])
            if not item.get("description") or float(item.get("total") or 0) == 0
        ]
        if incomplete_line_items:
            document_reasons.append("Some line items are incomplete or zero-valued.")
            document_flags.append("incomplete_line_items")
        #if review reasons exist, route to manual review. if only document reasons exist, route to request additional documents. if no reasons, proceed direct
        if review_reasons:
            decision = "manual_review"
            reasons = review_reasons + document_reasons
            flags = review_flags + document_flags
        elif document_reasons:
            decision = "request_additional_documents"
            reasons = document_reasons
            flags = document_flags
        else:
            decision = "proceed_direct"
            reasons = []
            flags = []
        return WorkflowDecision(
            decision=decision,
            reasons=reasons,
            flags=flags,
            receipt_summary=receipt_summary,
            case_context=case_context,
        )

## review the compliance result and determine the final outcome of the case
class ComplianceReviewer:
    """Reviews the compliance result for contradictions and escalation cues."""

    def __init__(self, case_memory: CaseMemory | None = None) -> None:
        self.case_memory = case_memory or CaseMemory()

    def review(
        self,
        compliance_result: dict[str, Any],
        workflow_decision: WorkflowDecision,
        active_policy: dict[str, Any] | None,
    ) -> ReviewerResult:
        notes: list[str] = []
        flags: list[str] = []
        final_status = "ok"
        conflict_type: str | None = None
        escalation_reason: str | None = None
        recommended_action = "auto_approve"

        item_evaluations = [
            item
            for item in compliance_result.get("item_evaluations", [])
            if isinstance(item, dict)
        ]
        hard_rule_conflicts: list[str] = []
        manual_review_items: list[str] = []
        warning_items: list[str] = []
        evidence_items: list[str] = []
        # Collect item-specific issues
        for item in item_evaluations:
            item_name = str(item.get("original_item_name", "unknown"))
            hard_rule_match = item.get("hard_rule_match")
            final_decision = str(item.get("final_decision", "")).strip().lower()
            if hard_rule_match is False and final_decision == "approved":
                hard_rule_conflicts.append(item_name)
            if final_decision == "manual_review":
                manual_review_items.append(item_name)
            if bool(item.get("has_warning", False)):
                warning_items.append(item_name)
            if str(item.get("policy_rule_name") or "") in {
                "statement_required_categories",
                "taxi_requires_trip_record",
            }:
                evidence_items.append(item_name)
        # if it is manual review or additional needed use it
        if workflow_decision.decision == "manual_review":
            final_status = "manual_review"
            notes.extend(workflow_decision.reasons)
            flags.extend(workflow_decision.flags)
            conflict_type = "routing_escalation"
            escalation_reason = "The orchestrator routed this case to manual review before final review."
            recommended_action = "manual_review"
        elif workflow_decision.decision == "request_additional_documents":
            final_status = "request_additional_documents"
            notes.extend(workflow_decision.reasons)
            flags.extend(workflow_decision.flags)
            conflict_type = "missing_supporting_evidence"
            escalation_reason = "The orchestrator determined that additional supporting information is needed."
            recommended_action = "request_additional_documents"
        #when finding similar case
        case_context = workflow_decision.case_context or {}
        if case_context.get("has_prior_context"):
            flags.append("prior_case_context_found")
            notes.extend(case_context.get("memory_notes", []))
        # if there are hard rule conflicts, escalate to manual review regardless of the LLM's final decision
        if hard_rule_conflicts:
            final_status = "manual_review"
            conflict_type = "hard_rule_conflict"
            escalation_reason = "At least one item was approved despite a hard-rule conflict."
            recommended_action = "manual_review"
            flags.append("hard_rule_conflict")
            notes.append(
                f"Hard-rule conflict detected for: {', '.join(hard_rule_conflicts)}."
            )
        # if there are policy warnings, escalate to manual review 
        policy_warnings = compliance_result.get("policy_warnings", [])
        if policy_warnings:
            notes.extend(str(warning) for warning in policy_warnings)
            flags.append("policy_warnings_present")
            if final_status == "ok":
                final_status = "manual_review"
                conflict_type = conflict_type or "policy_warning_pattern"
                escalation_reason = escalation_reason or "Policy warnings indicate the case should be reviewed."
                recommended_action = "manual_review"
        #if there are supporting evidence needed, but not yet provided, escalate to request additional documents if not already manual review
        if evidence_items and final_status != "manual_review":
            final_status = "request_additional_documents"
            conflict_type = "missing_supporting_evidence"
            escalation_reason = "The case appears potentially valid but supporting evidence is still needed."
            recommended_action = "request_additional_documents"
            flags.append("missing_supporting_evidence")
            notes.append(
                f"Supporting evidence appears to be required for: {', '.join(evidence_items)}."
            )
        # if there are manual review items, escalate to manual review
        if manual_review_items and final_status == "ok":
            final_status = "manual_review"
            conflict_type = "manual_review_items_present"
            escalation_reason = "One or more items remain in manual review after compliance evaluation."
            recommended_action = "manual_review"
            flags.append("manual_review_items_present")
            notes.append(
                f"Manual review suggested for: {', '.join(manual_review_items)}."
            )
        #if there are warning items, escalate to request additional documents if not already manual review, since it may still be valid but needs more information to confirm
        if warning_items and final_status == "ok":
            final_status = "request_additional_documents"
            conflict_type = "warning_pattern"
            escalation_reason = "Approved items still include structured warning signals."
            recommended_action = "request_additional_documents"
            flags.append("warning_items_present")
            notes.append(
                f"Warning pattern detected for: {', '.join(warning_items)}."
            )
        return ReviewerResult(
            final_status=final_status,
            reviewer_notes=notes,
            reviewer_flags=flags,
            conflict_type=conflict_type,
            escalation_reason=escalation_reason,
            recommended_action=recommended_action,
        )


class CoordinatorAgent:
    """Resolves route conflicts among specialist agents."""

    @staticmethod
    def _decision_rank(decision: str) -> int:
        normalized = str(decision or "").strip().lower()
        if normalized == "manual_review":
            return 3
        if normalized == "request_additional_documents":
            return 2
        if normalized == "proceed_direct":
            return 1
        return 0

    def resolve_route(
        self,
        *,
        workflow_decision: WorkflowDecision,
        policy_assessment: dict[str, Any],
        memory_context: dict[str, Any],
    ) -> tuple[WorkflowDecision, dict[str, Any]]:
        proposals: list[dict[str, Any]] = [
            {
                "agent": "intake_agent",
                "decision": workflow_decision.decision,
                "reason": "Initial routing based on receipt quality and deterministic guardrails.",
            }
        ]
        memory_decision = "manual_review" if memory_context.get("has_prior_context") else "proceed_direct"
        proposals.append(
            {
                "agent": "memory_agent",
                "decision": memory_decision,
                "reason": "Prior-case context suggests conservative routing." if memory_decision == "manual_review" else "No strong prior context.",
            }
        )
        policy_decision = "manual_review" if not policy_assessment.get("is_available") else (
            "request_additional_documents" if "sparse_policy_rules" in policy_assessment.get("risk_flags", []) else "proceed_direct"
        )
        proposals.append(
            {
                "agent": "policy_agent",
                "decision": policy_decision,
                "reason": "Policy quality and readiness assessment.",
            }
        )

        final_proposal = max(proposals, key=lambda proposal: self._decision_rank(proposal["decision"]))
        final_decision = final_proposal["decision"]
        resolution = {
            "proposals": proposals,
            "resolution_rule": "max_risk_priority",
            "winning_agent": final_proposal["agent"],
            "final_decision": final_decision,
        }

        if self._decision_rank(final_decision) > self._decision_rank(workflow_decision.decision):
            workflow_decision.decision = final_decision
            workflow_decision.flags.append("coordinator_override")
            workflow_decision.reasons.append(
                f"Coordinator selected {final_decision} based on multi-agent proposals."
            )
        return workflow_decision, resolution


class IntakeRoutingAgent(RoutedAgent):
    def __init__(self, orchestrator: AuditOrchestrator) -> None:
        super().__init__("Intake routing agent")
        self.orchestrator = orchestrator

    @message_handler
    async def handle_route(self, message: RouteCaseRequest, ctx: MessageContext) -> RouteCaseResponse:
        workflow_decision = message.initial_workflow_decision or self.orchestrator.decide(
            message.ocr_result,
            message.active_policy,
        )
        return RouteCaseResponse(workflow_decision=workflow_decision)


class PolicyAssessmentAgent(RoutedAgent):
    def __init__(self, policy_assessor: Callable[[dict[str, Any] | None], dict[str, Any]]) -> None:
        super().__init__("Policy assessment agent")
        self.policy_assessor = policy_assessor

    @message_handler
    async def handle_policy(self, message: PolicyAssessmentRequest, ctx: MessageContext) -> PolicyAssessmentResponse:
        return PolicyAssessmentResponse(assessment=self.policy_assessor(message.active_policy))


class ComplianceExecutionAgent(RoutedAgent):
    def __init__(
        self,
        compliance_runner: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]],
    ) -> None:
        super().__init__("Compliance execution agent")
        self.compliance_runner = compliance_runner

    @message_handler
    async def handle_compliance(self, message: ComplianceRunRequest, ctx: MessageContext) -> ComplianceRunResponse:
        return ComplianceRunResponse(
            compliance_result=self.compliance_runner(message.ocr_result, message.active_policy)
        )


class MemoryContextAgent(RoutedAgent):
    def __init__(self, case_memory: CaseMemory) -> None:
        super().__init__("Memory context agent")
        self.case_memory = case_memory

    @message_handler
    async def handle_memory_query(self, message: MemoryQueryRequest, ctx: MessageContext) -> MemoryQueryResponse:
        return MemoryQueryResponse(
            case_context=self.case_memory.summarize_case_context(
                message.receipt,
                message.active_policy,
                compliance_result=message.compliance_result,
                reviewer_result=message.reviewer_result,
            )
        )

    @message_handler
    async def handle_case_save(
        self,
        message: SaveCaseSummaryRequest,
        ctx: MessageContext,
    ) -> SaveCaseSummaryResponse:
        return SaveCaseSummaryResponse(
            saved_case_summary=self.case_memory.save_case_summary(
                receipt=message.receipt,
                active_policy=message.active_policy,
                compliance_result=message.compliance_result,
                workflow_decision=message.workflow_decision,
                reviewer_result=message.reviewer_result,
            )
        )


class CoordinationResolutionAgent(RoutedAgent):
    def __init__(self, coordinator: CoordinatorAgent) -> None:
        super().__init__("Coordination resolution agent")
        self.coordinator = coordinator

    @message_handler
    async def handle_coordination(
        self,
        message: CoordinationRequest,
        ctx: MessageContext,
    ) -> CoordinationResponse:
        workflow_decision, resolution = self.coordinator.resolve_route(
            workflow_decision=message.workflow_decision,
            policy_assessment=message.policy_assessment,
            memory_context=message.memory_context,
        )
        return CoordinationResponse(workflow_decision=workflow_decision, resolution=resolution)


class ReviewDecisionAgent(RoutedAgent):
    def __init__(self, reviewer: ComplianceReviewer) -> None:
        super().__init__("Review decision agent")
        self.reviewer = reviewer

    @message_handler
    async def handle_review(self, message: ReviewRequest, ctx: MessageContext) -> ReviewResponse:
        return ReviewResponse(
            reviewer_result=self.reviewer.review(
                message.compliance_result,
                message.workflow_decision,
                message.active_policy,
            )
        )


class AuditAgent:
    """Goal-driven audit controller around the existing workflow components.

    This adds an explicit action loop and trace so the system is no longer just
    a fixed request -> function chain. The agent chooses what to do next based
    on route decisions, prior-case context, and compliance output.
    """

    def __init__(
        self,
        *,
        orchestrator: AuditOrchestrator | None = None,
        reviewer: ComplianceReviewer | None = None,
        case_memory: CaseMemory | None = None,
        coordinator: CoordinatorAgent | None = None,
    ) -> None:
        self.case_memory = case_memory or CaseMemory()
        self.orchestrator = orchestrator or AuditOrchestrator(case_memory=self.case_memory)
        self.reviewer = reviewer or ComplianceReviewer(case_memory=self.case_memory)
        self.coordinator = coordinator or CoordinatorAgent()

    def _post_message(
        self,
        *,
        messages: list[AgentMessage],
        sender: str,
        receiver: str,
        message_type: str,
        content: dict[str, Any] | None = None,
        conversation_id: str,
        correlation_id: str | None = None,
        priority: int = 1,
        requires_ack: bool = False,
        status: str = "sent",
    ) -> None:
        messages.append(
            AgentMessage(
                sender=sender,
                receiver=receiver,
                message_type=message_type,
                content=content or {},
                conversation_id=conversation_id,
                correlation_id=correlation_id or f"msg-{uuid4()}",
                priority=priority,
                requires_ack=requires_ack,
                status=status,
            )
        )

    def _policy_agent_assess(self, active_policy: dict[str, Any] | None) -> dict[str, Any]:
        if not active_policy:
            raise RuntimeError("PolicyAssessmentAgent requires an active policy.")
        policy_json = normalize_policy_json((active_policy or {}).get("policy_json"))
        hard_rules = policy_json.get("hard_rules", {})
        hard_rule_count = len([key for key, value in hard_rules.items() if value not in (None, "", [], {})])
        risk_flags: list[str] = []
        if hard_rule_count <= 2:
            risk_flags.append("sparse_policy_rules")
        if policy_json.get("currency") in ("", None):
            risk_flags.append("policy_currency_missing")
        return {
            "is_available": True,
            "policy_name": (active_policy or {}).get("policy_name") or policy_json.get("policy_name"),
            "policy_version": (active_policy or {}).get("policy_version") or policy_json.get("policy_version"),
            "hard_rule_count": hard_rule_count,
            "risk_flags": risk_flags,
        }

    def _strong_prior_pattern(self, case_context: dict[str, Any]) -> tuple[bool, str | None]:
        matches = [
            match
            for match in case_context.get("matched_cases", [])
            if isinstance(match, dict) and int(match.get("match_score", 0) or 0) >= 4
        ]
        manual_review_matches = [
            match
            for match in matches
            if str(match.get("reviewer_final_status") or match.get("final_workflow_status") or "").strip().lower()
            in {"manual_review", "request_additional_documents"}
        ]
        if len(manual_review_matches) >= 2:
            return True, "Similar prior cases were also escalated, so this case was routed conservatively."
        return False, None

    async def _register_runtime_agents(
        self,
        runtime: SingleThreadedAgentRuntime,
        *,
        compliance_runner: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]],
    ) -> None:
        await runtime.register_factory(
            "intake_agent",
            lambda: IntakeRoutingAgent(self.orchestrator),
            expected_class=RoutedAgent,
        )
        await runtime.register_factory(
            "policy_agent",
            lambda: PolicyAssessmentAgent(self._policy_agent_assess),
            expected_class=RoutedAgent,
        )
        await runtime.register_factory(
            "compliance_agent",
            lambda: ComplianceExecutionAgent(compliance_runner),
            expected_class=RoutedAgent,
        )
        await runtime.register_factory(
            "memory_agent",
            lambda: MemoryContextAgent(self.case_memory),
            expected_class=RoutedAgent,
        )
        await runtime.register_factory(
            "review_agent",
            lambda: ReviewDecisionAgent(self.reviewer),
            expected_class=RoutedAgent,
        )
        await runtime.register_factory(
            "coordinator_agent",
            lambda: CoordinationResolutionAgent(self.coordinator),
            expected_class=RoutedAgent,
        )

    def _run_async_in_worker(
        self,
        coroutine_factory: Callable[[], dict[str, Any]],
    ) -> dict[str, Any]:
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(coroutine_factory).result()

    async def _run_autogen_flow(
        self,
        *,
        ocr_result: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_runner: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]],
        initial_workflow_decision: WorkflowDecision | None,
    ) -> dict[str, Any]:
        runtime = SingleThreadedAgentRuntime()
        await self._register_runtime_agents(runtime, compliance_runner=compliance_runner)
        runtime.start()
        try:
            return await self._execute_autogen_plan(
                runtime=runtime,
                ocr_result=ocr_result,
                active_policy=active_policy,
                initial_workflow_decision=initial_workflow_decision,
            )
        finally:
            await runtime.stop_when_idle()

    async def _execute_autogen_plan(
        self,
        *,
        runtime: SingleThreadedAgentRuntime,
        ocr_result: dict[str, Any],
        active_policy: dict[str, Any] | None,
        initial_workflow_decision: WorkflowDecision | None,
    ) -> dict[str, Any]:
        receipt = normalize_receipt_json(ocr_result)
        trace: list[AgentStep] = []
        messages: list[AgentMessage] = []
        conversation_id = f"audit-{receipt.get('receipt_id') or receipt.get('receipt_hash') or uuid4()}"
        state: dict[str, Any] = {
            "workflow_decision": initial_workflow_decision,
            "policy_assessment": None,
            "pre_memory_context": None,
            "coordination_resolution": None,
            "compliance_result": None,
            "reviewer_result": None,
            "saved_case_summary": None,
        }
        plan: list[str] = [
            "observe",
            "route",
            "parallel_context_assessment",
            "coordination",
            "run_compliance",
            "retrieve_memory",
            "review",
            "save_memory",
        ]
        max_steps = 12
        step_count = 0
        intake_id = AgentId("intake_agent", "default")
        policy_id = AgentId("policy_agent", "default")
        compliance_id = AgentId("compliance_agent", "default")
        memory_id = AgentId("memory_agent", "default")
        review_id = AgentId("review_agent", "default")
        coordinator_id = AgentId("coordinator_agent", "default")

        while plan and step_count < max_steps:
            action = plan.pop(0)
            step_count += 1

            if action == "observe":
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="intake_agent",
                    message_type="receipt_observed",
                    content={
                        "receipt_id": receipt.get("receipt_id"),
                        "invoice_number": receipt.get("invoice_number"),
                        "line_item_count": len(receipt.get("line_items", [])),
                    },
                    conversation_id=conversation_id,
                    priority=2,
                )
                trace.append(
                    AgentStep(
                        action="observe_receipt",
                        outcome="completed",
                        summary="Observed the receipt and initialized the audit goal.",
                        metadata={"line_item_count": len(receipt.get("line_items", []))},
                    )
                )
                continue

            if action == "route":
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="intake_agent",
                    message_type="route_request",
                    content={"has_initial_route": state["workflow_decision"] is not None},
                    conversation_id=conversation_id,
                    requires_ack=True,
                )
                route_response = await runtime.send_message(
                    RouteCaseRequest(
                        ocr_result=ocr_result,
                        active_policy=active_policy,
                        initial_workflow_decision=state["workflow_decision"],
                    ),
                    intake_id,
                )
                workflow_decision = route_response.workflow_decision
                state["workflow_decision"] = workflow_decision
                self._post_message(
                    messages=messages,
                    sender="intake_agent",
                    receiver="audit_manager",
                    message_type="routing_decision",
                    content={"decision": workflow_decision.decision, "flags": workflow_decision.flags},
                    conversation_id=conversation_id,
                    requires_ack=True,
                )
                trace.append(
                    AgentStep(
                        action="route_case",
                        outcome=workflow_decision.decision,
                        summary=f"Routed case as {workflow_decision.decision}.",
                        metadata={"flags": workflow_decision.flags, "reasons": workflow_decision.reasons},
                    )
                )
                continue

            if action == "parallel_context_assessment":
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="policy_agent",
                    message_type="policy_assessment_request",
                    content={"policy_available": bool(active_policy)},
                    conversation_id=conversation_id,
                )
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="memory_agent",
                    message_type="pre_memory_request",
                    content={"phase": "pre_compliance"},
                    conversation_id=conversation_id,
                )
                policy_response, pre_memory_response = await asyncio.gather(
                    runtime.send_message(
                        PolicyAssessmentRequest(active_policy=active_policy),
                        policy_id,
                    ),
                    runtime.send_message(
                        MemoryQueryRequest(
                            receipt=ocr_result,
                            active_policy=active_policy,
                            compliance_result=None,
                            reviewer_result=None,
                        ),
                        memory_id,
                    ),
                )
                policy_assessment = policy_response.assessment
                pre_memory_context = pre_memory_response.case_context
                state["policy_assessment"] = policy_assessment
                state["pre_memory_context"] = pre_memory_context
                self._post_message(
                    messages=messages,
                    sender="policy_agent",
                    receiver="audit_manager",
                    message_type="policy_assessment",
                    content=policy_assessment,
                    conversation_id=conversation_id,
                )
                self._post_message(
                    messages=messages,
                    sender="memory_agent",
                    receiver="audit_manager",
                    message_type="pre_compliance_context",
                    content={
                        "has_prior_context": pre_memory_context.get("has_prior_context"),
                        "memory_notes": pre_memory_context.get("memory_notes", []),
                    },
                    conversation_id=conversation_id,
                )
                trace.append(
                    AgentStep(
                        action="parallel_context_assessment",
                        outcome="completed",
                        summary="Requested policy assessment and early case-memory context through AutoGen agents.",
                        metadata={
                            "policy_risk_flags": policy_assessment.get("risk_flags", []),
                            "has_prior_context": pre_memory_context.get("has_prior_context"),
                            "framework": "autogen_core",
                        },
                    )
                )
                continue

            if action == "coordination":
                workflow_decision = state["workflow_decision"]
                if workflow_decision is None:
                    continue
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="coordinator_agent",
                    message_type="coordination_request",
                    content={"current_route": workflow_decision.decision},
                    conversation_id=conversation_id,
                    priority=2,
                    requires_ack=True,
                )
                coordination_response = await runtime.send_message(
                    CoordinationRequest(
                        workflow_decision=workflow_decision,
                        policy_assessment=state["policy_assessment"] or {},
                        memory_context=state["pre_memory_context"] or {},
                    ),
                    coordinator_id,
                )
                state["workflow_decision"] = coordination_response.workflow_decision
                state["coordination_resolution"] = coordination_response.resolution
                self._post_message(
                    messages=messages,
                    sender="coordinator_agent",
                    receiver="audit_manager",
                    message_type="coordination_resolution",
                    content=coordination_response.resolution,
                    conversation_id=conversation_id,
                    priority=2,
                    requires_ack=True,
                )
                trace.append(
                    AgentStep(
                        action="coordination_resolution",
                        outcome=coordination_response.workflow_decision.decision,
                        summary="Resolved route conflicts through the AutoGen coordination agent.",
                        metadata=coordination_response.resolution,
                    )
                )
                continue

            if action == "run_compliance":
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="compliance_agent",
                    message_type="compliance_request",
                    content={"route": (state["workflow_decision"] or WorkflowDecision(decision="")).decision},
                    conversation_id=conversation_id,
                )
                compliance_response = await runtime.send_message(
                    ComplianceRunRequest(ocr_result=ocr_result, active_policy=active_policy),
                    compliance_id,
                )
                compliance_result = compliance_response.compliance_result
                state["compliance_result"] = compliance_result
                self._post_message(
                    messages=messages,
                    sender="compliance_agent",
                    receiver="audit_manager",
                    message_type="compliance_result",
                    content={
                        "status": compliance_result.get("status"),
                        "warnings": compliance_result.get("policy_warnings", []),
                    },
                    conversation_id=conversation_id,
                )
                trace.append(
                    AgentStep(
                        action="run_compliance",
                        outcome=str(compliance_result.get("status") or "ok"),
                        summary="Ran compliance through the AutoGen compliance agent.",
                        metadata={"policy_warnings": compliance_result.get("policy_warnings", [])},
                    )
                )
                continue

            if action == "retrieve_memory":
                workflow_decision = state["workflow_decision"]
                compliance_result = state["compliance_result"] or {}
                if workflow_decision is None:
                    continue
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="memory_agent",
                    message_type="case_context_request",
                    content={"phase": "post_compliance"},
                    conversation_id=conversation_id,
                )
                memory_response = await runtime.send_message(
                    MemoryQueryRequest(
                        receipt=ocr_result,
                        active_policy=active_policy,
                        compliance_result=compliance_result,
                        reviewer_result=None,
                    ),
                    memory_id,
                )
                workflow_decision.case_context = memory_response.case_context
                self._post_message(
                    messages=messages,
                    sender="memory_agent",
                    receiver="audit_manager",
                    message_type="case_context",
                    content={
                        "has_prior_context": workflow_decision.case_context.get("has_prior_context"),
                        "memory_notes": workflow_decision.case_context.get("memory_notes", []),
                    },
                    conversation_id=conversation_id,
                )
                trace.append(
                    AgentStep(
                        action="retrieve_case_memory",
                        outcome="matched" if workflow_decision.case_context.get("has_prior_context") else "none",
                        summary="Retrieved post-compliance case context through the AutoGen memory agent.",
                        metadata={"memory_notes": workflow_decision.case_context.get("memory_notes", [])},
                    )
                )
                should_escalate, escalation_reason = self._strong_prior_pattern(workflow_decision.case_context)
                if should_escalate and workflow_decision.decision == "proceed_direct":
                    workflow_decision.decision = "manual_review"
                    workflow_decision.reasons.append(escalation_reason or "Historical escalation pattern detected.")
                    workflow_decision.flags.append("historical_pattern_escalation")
                    self._post_message(
                        messages=messages,
                        sender="memory_agent",
                        receiver="review_agent",
                        message_type="escalation_hint",
                        content={"reason": escalation_reason, "flag": "historical_pattern_escalation"},
                        conversation_id=conversation_id,
                        priority=3,
                        requires_ack=True,
                    )
                    trace.append(
                        AgentStep(
                            action="escalate_from_memory",
                            outcome="manual_review",
                            summary="Escalated the case because similar prior cases were not auto-approved.",
                            metadata={"flag": "historical_pattern_escalation"},
                        )
                    )
                continue

            if action == "review":
                workflow_decision = state["workflow_decision"]
                compliance_result = state["compliance_result"] or {}
                if workflow_decision is None:
                    continue
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="review_agent",
                    message_type="review_request",
                    content={"route": workflow_decision.decision},
                    conversation_id=conversation_id,
                    requires_ack=True,
                )
                review_response = await runtime.send_message(
                    ReviewRequest(
                        compliance_result=compliance_result,
                        workflow_decision=workflow_decision,
                        active_policy=active_policy,
                    ),
                    review_id,
                )
                reviewer_result = review_response.reviewer_result
                state["reviewer_result"] = reviewer_result
                self._post_message(
                    messages=messages,
                    sender="review_agent",
                    receiver="audit_manager",
                    message_type="review_result",
                    content={
                        "final_status": reviewer_result.final_status,
                        "recommended_action": reviewer_result.recommended_action,
                    },
                    conversation_id=conversation_id,
                    requires_ack=True,
                )
                trace.append(
                    AgentStep(
                        action="review_case",
                        outcome=reviewer_result.final_status,
                        summary="Reviewed the case through the AutoGen review agent.",
                        metadata={"recommended_action": reviewer_result.recommended_action},
                    )
                )
                continue

            if action == "save_memory":
                workflow_decision = state["workflow_decision"]
                compliance_result = state["compliance_result"] or {}
                reviewer_result = state["reviewer_result"]
                if workflow_decision is None or reviewer_result is None:
                    continue
                self._post_message(
                    messages=messages,
                    sender="audit_manager",
                    receiver="memory_agent",
                    message_type="persist_case_summary",
                    content={"status": reviewer_result.final_status},
                    conversation_id=conversation_id,
                )
                workflow_decision.case_context = (
                    await runtime.send_message(
                        MemoryQueryRequest(
                            receipt=ocr_result,
                            active_policy=active_policy,
                            compliance_result=compliance_result,
                            reviewer_result=reviewer_result,
                        ),
                        memory_id,
                    )
                ).case_context
                save_response = await runtime.send_message(
                    SaveCaseSummaryRequest(
                        receipt=ocr_result,
                        active_policy=active_policy,
                        compliance_result=compliance_result,
                        workflow_decision=workflow_decision,
                        reviewer_result=reviewer_result,
                    ),
                    memory_id,
                )
                saved_case_summary = save_response.saved_case_summary
                state["saved_case_summary"] = saved_case_summary
                self._post_message(
                    messages=messages,
                    sender="memory_agent",
                    receiver="audit_manager",
                    message_type="case_summary_saved",
                    content={"case_id": saved_case_summary.get("case_id")},
                    conversation_id=conversation_id,
                )
                trace.append(
                    AgentStep(
                        action="save_case_memory",
                        outcome="completed",
                        summary="Saved the current case summary through the AutoGen memory agent.",
                        metadata={"case_id": saved_case_summary.get("case_id")},
                    )
                )

        workflow_decision = state["workflow_decision"]
        compliance_result = state["compliance_result"]
        reviewer_result = state["reviewer_result"]
        saved_case_summary = state["saved_case_summary"]

        if workflow_decision is None:
            raise RuntimeError("AuditAgent planning completed without a workflow decision.")
        if compliance_result is None:
            raise RuntimeError("AuditAgent planning completed without a compliance result.")
        if reviewer_result is None:
            raise RuntimeError("AuditAgent planning completed without a reviewer result.")
        if saved_case_summary is None:
            raise RuntimeError("AuditAgent planning completed without saving case memory.")

        return {
            "compliance_result": compliance_result,
            "workflow_decision": workflow_decision,
            "reviewer_result": reviewer_result,
            "saved_case_summary": saved_case_summary,
            "agent_trace": [step.to_dict() for step in trace],
            "agent_messages": [message.to_dict() for message in messages],
            "agent_profile": {
                "agent_type": "ai_audit_agent",
                "framework": "autogen_core",
                "goal": "Assess the receipt, plan next actions, coordinate specialist agents, and produce a final audit workflow outcome.",
                "ai_components": ["gemini_semantic_item_evaluation", "policy_rule_engine", "case_memory"],
                "collaborating_agents": [
                    "audit_manager",
                    "intake_agent",
                    "policy_agent",
                    "compliance_agent",
                    "memory_agent",
                    "review_agent",
                    "coordinator_agent",
                ],
                "coordination_model": "autogen_message_passing_with_planning_loop",
                "active_execution_model": "autogen_runtime_async_dispatch",
            },
        }

    def run(
        self,
        *,
        ocr_result: dict[str, Any],
        active_policy: dict[str, Any] | None,
        compliance_runner: Callable[[dict[str, Any], dict[str, Any] | None], dict[str, Any]],
        initial_workflow_decision: WorkflowDecision | None = None,
    ) -> dict[str, Any]:
        return self._run_async_in_worker(
            lambda: asyncio.run(
                self._run_autogen_flow(
                    ocr_result=ocr_result,
                    active_policy=active_policy,
                    compliance_runner=compliance_runner,
                    initial_workflow_decision=initial_workflow_decision,
                )
            )
        )
