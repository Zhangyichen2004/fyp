# Architecture Notes

## 1. Original Pipeline

The original design was a fixed linear pipeline:

1. upload receipt
2. run OCR
3. parse or load policy
4. run compliance check
5. generate reimbursement report

This was simple and easy to demo, but it had two main limitations:

- data was mostly transient
- every case followed the same path, even when a case should clearly be escalated for review

## 2. What Changed After Database Integration

The first upgrade was persistence with SQLite.

Instead of keeping everything only in memory or in temporary files, the system now stores:

- policies
- receipts
- generated reports

This changed the system in a practical way:

- active policy state is persisted
- OCR output can be traced back to a receipt record
- reports are stored as real artifacts
- the app is easier to inspect, debug, and explain

The database integration is intentionally lightweight:

- it uses `sqlite3` from the Python standard library
- tables are created automatically on startup
- nested objects are stored as JSON strings

This keeps the project easy to run while still making it feel like a real system.

## 3. What Changed After Testing

The second upgrade was adding a small pytest suite.

The tests focus on three useful layers:

- schema normalization
- report generation
- FastAPI smoke tests

This does not try to test everything.
It tests the parts most likely to break during refactoring:

- canonical schema handling
- financial summary logic
- API route readiness

The tests also avoid real Gemini and real OCR calls.
That matters because it keeps testing:

- deterministic
- fast
- cheap
- runnable offline

## 4. What Changed After Agentic Workflow

The third upgrade was adding a lightweight agentic workflow layer.

This did not replace the pipeline.
Instead, it added two decision points around the existing compliance stage:

### AuditOrchestrator

This runs before compliance evaluation.
It decides whether the case should:

- proceed directly
- be escalated to manual review
- stop because policy is missing

It uses simple deterministic signals such as:

- no active policy
- missing important receipt fields
- amount above auto-approval threshold
- weak or incomplete receipt structure

### ComplianceReviewer

This runs after compliance evaluation.
It checks whether the compliance result should still be flagged for review.

For example, it can consider:

- warnings
- reviewer flags
- orchestration concerns
- hard-rule conflicts

So the system is no longer only:

`input -> fixed process -> output`

It now becomes:

`input -> route case -> evaluate -> review -> output`

## 5. Why This Is Not a Full Multi-Agent Framework

This design is intentionally not a full multi-agent system.

There is:

- no agent chat
- no planner/executor swarm
- no external orchestration framework
- no complicated message-passing layer

That choice is deliberate.

For a reimbursement auditing prototype, a heavy agent framework would add complexity without adding much value.
The project goal is not to simulate many agents.
The goal is to make the workflow more intelligent and more realistic.

## 6. Why This Is Still More Intelligent Than a Fixed Pipeline

Even though it is not a full multi-agent system, it is still more intelligent than a fixed pipeline because:

- the case can be routed differently depending on policy and receipt quality
- compliance is not blindly trusted without review
- the system can attach workflow decisions and reviewer notes
- the pipeline can explain why a case should be escalated

In other words:

- the old version mostly processed cases
- the new version also interprets workflow risk

That is the practical meaning of the agentic upgrade in this project.

## 7. How To Explain This To A Supervisor

A clear way to explain it is:

"The original system was a deterministic receipt-to-report pipeline. I then added persistence with SQLite, a small automated test suite, and a lightweight agentic layer. The new layer does not replace the pipeline. It adds orchestration before compliance and review after compliance, so the system can route risky cases more intelligently while staying simple and runnable."
