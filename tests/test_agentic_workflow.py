from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from agentic_workflow import AuditAgent, CaseMemory, ComplianceReviewer, ReviewerResult, WorkflowDecision


class MemoryStub(CaseMemory):
    def __init__(self, contexts: list[dict[str, object]]) -> None:
        self.contexts = contexts
        self.index = 0

    def summarize_case_context(  # type: ignore[override]
        self,
        receipt: dict[str, object],
        active_policy: dict[str, object] | None,
        compliance_result: dict[str, object] | None = None,
        reviewer_result: ReviewerResult | None = None,
    ) -> dict[str, object]:
        if self.index < len(self.contexts):
            context = self.contexts[self.index]
        else:
            context = self.contexts[-1]
        self.index += 1
        return dict(context)

    def save_case_summary(  # type: ignore[override]
        self,
        receipt: dict[str, object],
        active_policy: dict[str, object] | None,
        compliance_result: dict[str, object],
        workflow_decision: WorkflowDecision,
        reviewer_result: ReviewerResult,
    ) -> dict[str, object]:
        return {"case_id": "case_test_001"}


def test_audit_agent_adds_trace_and_profile() -> None:
    memory = MemoryStub(
        [
            {"has_prior_context": False, "matched_cases": [], "memory_notes": ["No similar prior cases found."]},
            {"has_prior_context": False, "matched_cases": [], "memory_notes": ["No similar prior cases found."]},
        ]
    )
    agent = AuditAgent(reviewer=ComplianceReviewer(case_memory=memory), case_memory=memory)
    workflow_decision = WorkflowDecision(decision="proceed_direct", case_context={})

    result = agent.run(
        ocr_result={"receipt_id": "receipt_1", "line_items": []},
        active_policy={"policy_id": "policy_1", "policy_name": "Demo Policy"},
        compliance_runner=lambda ocr, policy: {
            "status": "ok",
            "policy_warnings": [],
            "item_evaluations": [],
        },
        initial_workflow_decision=workflow_decision,
    )

    assert result["agent_profile"]["agent_type"] == "ai_audit_agent"
    assert [step["action"] for step in result["agent_trace"]] == [
        "observe_receipt",
        "route_case",
        "parallel_context_assessment",
        "coordination_resolution",
        "run_compliance",
        "retrieve_case_memory",
        "review_case",
        "save_case_memory",
    ]
    assert len(result["agent_messages"]) >= 5
    assert any(message["sender"] == "policy_agent" for message in result["agent_messages"])
    assert all(str(message.get("conversation_id") or "").startswith("audit-") for message in result["agent_messages"])
    assert all("correlation_id" in message for message in result["agent_messages"])


def test_audit_agent_escalates_from_strong_prior_manual_review_pattern() -> None:
    no_prior_context = {
        "has_prior_context": False,
        "matched_cases": [],
        "memory_notes": ["No similar prior cases found."],
    }
    strong_prior_context = {
        "has_prior_context": True,
        "matched_cases": [
            {"match_score": 5, "reviewer_final_status": "manual_review"},
            {"match_score": 4, "reviewer_final_status": "manual_review"},
        ],
        "memory_notes": ["Found 2 similar prior case(s)."],
    }
    memory = MemoryStub([no_prior_context, strong_prior_context, strong_prior_context])
    agent = AuditAgent(reviewer=ComplianceReviewer(case_memory=memory), case_memory=memory)
    workflow_decision = WorkflowDecision(decision="proceed_direct", case_context={})

    result = agent.run(
        ocr_result={"receipt_id": "receipt_2", "line_items": []},
        active_policy={"policy_id": "policy_1", "policy_name": "Demo Policy"},
        compliance_runner=lambda ocr, policy: {
            "status": "ok",
            "policy_warnings": [],
            "item_evaluations": [],
        },
        initial_workflow_decision=workflow_decision,
    )

    assert result["workflow_decision"].decision == "manual_review"
    assert "historical_pattern_escalation" in result["workflow_decision"].flags
    assert result["reviewer_result"].final_status == "manual_review"
    assert any(step["action"] == "escalate_from_memory" for step in result["agent_trace"])
    assert any(message["message_type"] == "escalation_hint" for message in result["agent_messages"])
