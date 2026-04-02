from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types
from paddleocr import PaddleOCR

from schema_normalizer import normalize_receipt_json


_OCR_ENGINE: PaddleOCR | None = None
_GEMINI_CLIENT: genai.Client | None = None
GEMINI_MODEL_NAME = "gemini-2.5-flash"

print(
    "BACKEND STARTUP:",
    f"python={sys.executable}",
    f"gemini_api_key_present={bool(os.getenv('GEMINI_API_KEY'))}",
    f"gemini_model={GEMINI_MODEL_NAME}",
    flush=True,
)


def get_ocr_engine() -> PaddleOCR:
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        _OCR_ENGINE = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    return _OCR_ENGINE


def get_gemini_client() -> genai.Client:
    global _GEMINI_CLIENT
    if _GEMINI_CLIENT is None:
        if not os.getenv("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY is not set.")
        _GEMINI_CLIENT = genai.Client()
    return _GEMINI_CLIENT


def extract_raw_lines(ocr_result: Any) -> list[dict[str, Any]]:
    raw_lines: list[dict[str, Any]] = []
    if not ocr_result:
        return raw_lines

    pages = ocr_result if isinstance(ocr_result, list) else [ocr_result]
    for page_index, page in enumerate(pages, start=1):
        if not page:
            continue
        for block in page:
            if not isinstance(block, list) or len(block) < 2:
                continue
            text_info = block[1]
            if not isinstance(text_info, (list, tuple)) or len(text_info) < 2:
                continue
            text = str(text_info[0]).strip()
            confidence = float(text_info[1])
            if text:
                raw_lines.append(
                    {
                        "page": page_index,
                        "text": text,
                        "confidence": round(confidence, 4),
                    }
                )
    return raw_lines


def run_ocr(image_path: str) -> dict[str, Any]:
    ocr_engine = get_ocr_engine()
    ocr_result = ocr_engine.ocr(image_path, cls=True)
    raw_lines = extract_raw_lines(ocr_result)
    raw_text = "\n".join(entry["text"] for entry in raw_lines)
    return {
        "raw_text": raw_text,
        "raw_lines": raw_lines,
    }


def strip_code_fences(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    return stripped


def parse_json_response(text: str) -> Any:
    cleaned = strip_code_fences(text)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, (dict, list)):
        raise ValueError("Gemini response is not valid JSON content.")
    return parsed


def _normalize_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized_items: list[dict[str, Any]] = []
    for index, item in enumerate(items, start=1):
        normalized_items.append(
            {
                "item_id": item.get("item_id", f"ITEM-{index}"),
                "description": item.get("description") or item.get("name") or "",
                "category": item.get("category", "uncategorized"),
                "quantity": item.get("quantity", 1.0),
                "unit_price": item.get("unit_price", 0.0),
                "total": item.get("total", 0.0),
            }
        )
    return normalized_items


def normalize_receipt_structured_data(structured_data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not structured_data:
        return None

    normalized = normalize_receipt_json(structured_data)
    normalized["line_items"] = _normalize_items(normalized["line_items"])
    return normalized


def extract_invoice_structured(raw_text: str) -> tuple[dict[str, Any] | None, str]:
    if not raw_text.strip():
        raise ValueError("OCR text is empty; cannot extract structured receipt data.")

    prompt = f"""
You are an invoice extraction system.
Return JSON only and use snake_case.
If a field is missing, return an empty string for text fields and null for numeric fields.
For line_items, return an empty array if unavailable.

Required schema:
{{
  "invoice_number": "",
  "date": "",
  "seller": "",
  "client": "",
  "total_amount": null,
  "tax_amount": null,
  "currency": "",
  "line_items": [
    {{
      "description": "",
      "quantity": null,
      "unit_price": null,
      "total": null
    }}
  ]
}}

OCR text:
{raw_text}
""".strip()
    print("GEMINI EXTRACTION START", flush=True)
    print(f"GEMINI MODEL: {GEMINI_MODEL_NAME}", flush=True)
    client = get_gemini_client()
    response = client.models.generate_content(
        model=GEMINI_MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0,
        ),
    )
    response_text = getattr(response, "text", "") or ""
    print("==== GEMINI RAW RESPONSE ====", flush=True)
    print(response_text, flush=True)
    print("==== END RESPONSE ====", flush=True)
    if not response_text.strip():
        print("GEMINI JSON PARSE ERROR: empty response", flush=True)
        raise RuntimeError("Gemini returned an empty response for OCR structured extraction.")

    try:
        parsed = parse_json_response(response_text)
        return normalize_receipt_structured_data(parsed), "gemini"
    except Exception as exc:
        print(f"GEMINI JSON PARSE ERROR: {exc}", flush=True)
        print("GEMINI RAW OUTPUT FOR DEBUG:", response_text, flush=True)
        raise RuntimeError("Gemini returned invalid OCR structured extraction JSON.") from exc


def build_ocr_payload(
    source_file: str,
    receipt_hash: str,
    raw_text: str,
    raw_lines: list[dict[str, Any]],
    structured_data: dict[str, Any] | None,
    structured_data_source: str,
) -> dict[str, Any]:
    if structured_data_source != "gemini":
        raise ValueError(f"Unsupported structured OCR source: {structured_data_source}")

    normalized_receipt = normalize_receipt_structured_data(structured_data)
    if normalized_receipt is None:
        raise ValueError("Structured OCR data is missing; cannot build OCR payload.")

    payload: dict[str, Any] = {
        "source_file": source_file,
        "receipt_hash": receipt_hash,
        "ocr_status": "completed",
        "raw_text": raw_text,
        "raw_ocr_text": raw_text,
        "raw_lines": raw_lines,
        "structured_data": normalized_receipt,
        "structured_data_source": structured_data_source,
        "structured_extraction_mode": "gemini",
        "structured_extraction_warning": None,
    }
    payload.update(normalize_receipt_json(normalized_receipt))
    return payload


def image_suffix(file_name: str) -> str:
    return Path(file_name).suffix or ".png"
