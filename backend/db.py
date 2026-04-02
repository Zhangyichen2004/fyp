from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator


ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "app.db"


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True)


def _json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_db() -> None:
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS policies (
                id TEXT PRIMARY KEY,
                original_file_name TEXT,
                stored_file_name TEXT,
                uploaded_at TEXT,
                policy_name TEXT,
                policy_version TEXT,
                company_name TEXT,
                currency TEXT,
                summary_json TEXT,
                policy_json TEXT,
                is_active INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS receipts (
                id TEXT PRIMARY KEY,
                source_file TEXT,
                receipt_hash TEXT,
                uploaded_at TEXT,
                raw_text TEXT,
                raw_lines_json TEXT,
                structured_data_json TEXT,
                structured_data_source TEXT,
                ocr_payload_json TEXT
            );

            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                created_at TEXT,
                receipt_id TEXT,
                policy_id TEXT,
                ocr_result_json TEXT,
                compliance_result_json TEXT,
                selected_item_ids_json TEXT,
                report_json TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_case_history (
                id TEXT PRIMARY KEY,
                created_at TEXT,
                policy_id TEXT,
                receipt_id TEXT,
                categories_json TEXT,
                item_decisions_summary_json TEXT,
                final_workflow_status TEXT,
                reviewer_final_status TEXT,
                warning_types_json TEXT,
                triggered_policy_rules_json TEXT,
                short_summary TEXT,
                case_summary_json TEXT
            );
            """
        )


def upsert_policy(
    *,
    policy_id: str,
    original_file_name: str,
    stored_file_name: str,
    uploaded_at: str,
    policy_name: str,
    policy_version: str,
    company_name: str,
    currency: str,
    summary: dict[str, Any],
    policy_json: dict[str, Any],
    is_active: bool = False,
) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO policies (
                id, original_file_name, stored_file_name, uploaded_at,
                policy_name, policy_version, company_name, currency,
                summary_json, policy_json, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                policy_id,
                original_file_name,
                stored_file_name,
                uploaded_at,
                policy_name,
                policy_version,
                company_name,
                currency,
                _json_dumps(summary),
                _json_dumps(policy_json),
                1 if is_active else 0,
            ),
        )


def _row_to_policy(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    policy_json = _json_loads(row["policy_json"], {})
    return {
        "policy_id": row["id"],
        "original_file_name": row["original_file_name"],
        "stored_file_name": row["stored_file_name"],
        "uploaded_at": row["uploaded_at"],
        "policy_name": row["policy_name"],
        "policy_version": row["policy_version"],
        "company_name": row["company_name"],
        "summary": _json_loads(row["summary_json"], {}),
        "policy_json": policy_json,
        "currency": row["currency"],
        "is_active": bool(row["is_active"]),
    }


def list_policies_db() -> list[dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT * FROM policies ORDER BY uploaded_at DESC, id DESC"
        ).fetchall()
    policies: list[dict[str, Any]] = []
    for row in rows:
        policy = _row_to_policy(row)
        if policy is not None:
            policies.append(policy)
    return policies


def get_policy_by_id(policy_id: str) -> dict[str, Any] | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM policies WHERE id = ?",
            (policy_id,),
        ).fetchone()
    return _row_to_policy(row)


def set_active_policy_db(policy_id: str) -> dict[str, Any] | None:
    with get_connection() as connection:
        connection.execute("UPDATE policies SET is_active = 0")
        connection.execute(
            "UPDATE policies SET is_active = 1 WHERE id = ?",
            (policy_id,),
        )
        row = connection.execute(
            "SELECT * FROM policies WHERE id = ?",
            (policy_id,),
        ).fetchone()
    return _row_to_policy(row)


def get_active_policy_db() -> dict[str, Any] | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM policies WHERE is_active = 1 ORDER BY uploaded_at DESC, id DESC LIMIT 1"
        ).fetchone()
    return _row_to_policy(row)


def insert_receipt(
    *,
    receipt_id: str,
    source_file: str,
    receipt_hash: str,
    raw_text: str,
    raw_lines: list[dict[str, Any]],
    structured_data: dict[str, Any] | None,
    structured_data_source: str,
    ocr_payload: dict[str, Any],
    uploaded_at: str | None = None,
) -> str:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO receipts (
                id, source_file, receipt_hash, uploaded_at, raw_text,
                raw_lines_json, structured_data_json, structured_data_source, ocr_payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt_id,
                source_file,
                receipt_hash,
                uploaded_at or _now_iso(),
                raw_text,
                _json_dumps(raw_lines),
                _json_dumps(structured_data),
                structured_data_source,
                _json_dumps(ocr_payload),
            ),
        )
    return receipt_id


def insert_report(
    *,
    report_id: str,
    receipt_id: str | None,
    policy_id: str | None,
    ocr_result: dict[str, Any],
    compliance_result: dict[str, Any],
    selected_item_ids: list[str],
    report_json: dict[str, Any],
    created_at: str | None = None,
) -> str:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO reports (
                id, created_at, receipt_id, policy_id,
                ocr_result_json, compliance_result_json, selected_item_ids_json, report_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                created_at or _now_iso(),
                receipt_id,
                policy_id,
                _json_dumps(ocr_result),
                _json_dumps(compliance_result),
                _json_dumps(selected_item_ids),
                _json_dumps(report_json),
            ),
        )
    return report_id


def list_reports_history(limit: int = 200) -> list[dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, created_at, receipt_id, policy_id, report_json
            FROM reports
            ORDER BY created_at ASC, id ASC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    reports: list[dict[str, Any]] = []
    for row in rows:
        report_json = _json_loads(row["report_json"], {})
        if not isinstance(report_json, dict):
            report_json = {}
        reports.append(
            {
                "report_id": row["id"],
                "created_at": row["created_at"],
                "receipt_id": row["receipt_id"],
                "policy_id": row["policy_id"],
                "report": report_json,
            }
        )
    return reports


def insert_case_memory(case_summary: dict[str, Any]) -> str:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO audit_case_history (
                id, created_at, policy_id, receipt_id, categories_json,
                item_decisions_summary_json, final_workflow_status, reviewer_final_status,
                warning_types_json, triggered_policy_rules_json, short_summary, case_summary_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_summary["case_id"],
                case_summary.get("created_at") or _now_iso(),
                case_summary.get("policy_id"),
                case_summary.get("receipt_id"),
                _json_dumps(case_summary.get("categories_involved", [])),
                _json_dumps(case_summary.get("item_decisions_summary", {})),
                case_summary.get("final_workflow_status"),
                case_summary.get("reviewer_final_status"),
                _json_dumps(case_summary.get("warning_types", [])),
                _json_dumps(case_summary.get("triggered_policy_rules", [])),
                case_summary.get("short_summary", ""),
                _json_dumps(case_summary),
            ),
        )
    return case_summary["case_id"]


def list_case_memory(limit: int = 50) -> list[dict[str, Any]]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT * FROM audit_case_history
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    cases: list[dict[str, Any]] = []
    for row in rows:
        cases.append(
            {
                "case_id": row["id"],
                "created_at": row["created_at"],
                "policy_id": row["policy_id"],
                "receipt_id": row["receipt_id"],
                "categories_involved": _json_loads(row["categories_json"], []),
                "item_decisions_summary": _json_loads(row["item_decisions_summary_json"], {}),
                "final_workflow_status": row["final_workflow_status"],
                "reviewer_final_status": row["reviewer_final_status"],
                "warning_types": _json_loads(row["warning_types_json"], []),
                "triggered_policy_rules": _json_loads(row["triggered_policy_rules_json"], []),
                "short_summary": row["short_summary"],
                "case_summary": _json_loads(row["case_summary_json"], {}),
            }
        )
    return cases
