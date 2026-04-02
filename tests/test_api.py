from __future__ import annotations

import importlib
import sys
import types
from pathlib import Path

from fastapi.testclient import TestClient


BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

#test interface 
def install_external_stubs() -> None:
    if "paddleocr" not in sys.modules:
        paddleocr_module = types.ModuleType("paddleocr")

        class DummyPaddleOCR:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def ocr(self, *args, **kwargs):
                return []

        paddleocr_module.PaddleOCR = DummyPaddleOCR
        sys.modules["paddleocr"] = paddleocr_module

    if "google" not in sys.modules:
        google_module = types.ModuleType("google")
        sys.modules["google"] = google_module
    else:
        google_module = sys.modules["google"]

    genai_module = types.ModuleType("google.genai")

    class DummyClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

    genai_module.Client = DummyClient

    types_module = types.ModuleType("google.genai.types")

    class DummyGenerateContentConfig:
        def __init__(self, *args, **kwargs) -> None:
            self.kwargs = kwargs

    types_module.GenerateContentConfig = DummyGenerateContentConfig
    genai_module.types = types_module
    google_module.genai = genai_module
    sys.modules["google.genai"] = genai_module
    sys.modules["google.genai.types"] = types_module

#create test client and db
def create_test_client(tmp_path: Path) -> TestClient:
    install_external_stubs()

    import db as db_module

    db_module.DATA_DIR = tmp_path
    db_module.DB_PATH = tmp_path / "test_app.db"
    db_module.init_db()

    import main as main_module

    importlib.reload(main_module)
    return TestClient(main_module.app)


def test_health_endpoint_returns_ok(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_policies_endpoint_returns_200(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)

    response = client.get("/policies")

    assert response.status_code == 200
    assert "policies" in response.json()


def test_generate_report_endpoint_returns_expected_keys(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    payload = {
        "ocr_result": {
            "invoice_number": "INV-200",
            "seller": "Demo Store",
            "date": "2026-03-22",
            "total_amount": 12.5,
            "tax_amount": 1.0,
            "currency": "USD",
            "raw_text": "Demo Store receipt",
            "line_items": [
                {"item_id": "ITEM-1", "description": "Taxi", "category": "taxi", "total": 12.5}
            ],
        },
        "compliance_result": {
            "active_policy_name": "Travel Policy",
            "active_policy_version": "v1",
            "active_policy_company": "Demo Corp",
            "active_policy_source": "uploaded_policy",
            "valid_receipt": True,
            "policy_warnings": [],
            "non_reimbursable_items": [],
            "item_evaluations": [
                {
                    "original_item_name": "Taxi",
                    "detected_category": "taxi",
                    "final_decision": "approved",
                    "final_reason": "Taxi is allowed.",
                }
            ],
        },
        "selected_item_ids": ["ITEM-1"],
    }

    response = client.post("/generate-report", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert "receipt" in body
    assert "policy_used" in body
    assert "financial_summary" in body
    assert "reimbursement_decision" in body
