# Manual QA Checklist

Use this checklist to manually verify the system end to end.

## 1. Start the System

1. Open a terminal in the project root:

   ```bash
   cd /Users/zhangyichen/Documents/Playground/fyp
   ```

2. Start the backend:

   ```bash
   export GEMINI_API_KEY="your_api_key"
   uvicorn main:app --reload --app-dir backend
   ```

3. Start the frontend in another terminal:

   ```bash
   cd /Users/zhangyichen/Documents/Playground/fyp
   streamlit run frontend/app.py
   ```

4. Confirm backend health:

   - open `http://127.0.0.1:8000/health`
   - expected result:
     - `{"status":"ok"}`

## 2. Upload Policy

1. Open the Streamlit app.
2. Go to the `Submit Expense` page.
3. In the policy management area, upload a `.pdf` or `.docx` policy file.
4. Confirm:
   - upload succeeds
   - policy appears in the policy list
   - the uploaded policy becomes active automatically

Expected result:

- active policy name is shown
- policy summary is populated
- `View Policy Rules` / policy rules area shows parsed rule content

## 3. View Active Policy

1. Refresh the Streamlit page.
2. Confirm the same active policy still appears.
3. If multiple policies exist, switch the active policy.
4. Confirm the active policy display updates correctly.

Expected result:

- active policy state persists across refresh
- compliance panel reflects the selected active policy

## 4. Upload Receipt

1. Upload a receipt image in the receipt upload section.
2. Confirm OCR runs.
3. Confirm the UI displays:
   - structured fields
   - raw OCR text
   - line items

Expected result:

- seller, date, amount, and line items are shown when detectable
- if Gemini structured extraction fails, fallback parsing still returns usable fields

## 5. Run Compliance Check

1. Trigger compliance evaluation from the UI flow.
2. Confirm the compliance panel shows:
   - active policy name
   - active policy version
   - policy warnings if present
   - item-level decisions

Expected result:

- `workflow_decision` is present in the backend response
- `reviewer_result` is present in the backend response
- compliance status reflects the active policy, not a legacy mock policy

## 6. Verify Manual Review Path

Use a case likely to trigger review, for example:

- a receipt with weak OCR structure
- a high-value amount above the policy auto-approval threshold
- a receipt with missing key fields

Expected result:

- workflow decision becomes `manual_review`
- reviewer notes and flags are returned
- the UI still shows the compliance result without crashing

## 7. Verify Item Selection Behavior

1. In the reimbursement selection area:
   - uncheck an approved item
   - confirm it stays unchecked after rerun
2. If a dependent add-on item exists:
   - select only the add-on
   - confirm a validation warning appears
   - confirm report generation is blocked
3. Then select the related main item as well.

Expected result:

- selection state remains stable
- reimbursement total updates from `selected_item_ids`
- report generation proceeds only when validation issues are resolved

## 8. Generate Report

1. Select valid reimbursable items.
2. Click `Generate Report`.
3. Confirm the report displays:
   - receipt summary
   - policy used
   - compliance findings
   - approved items
   - warning items
   - rejected items
   - final reimbursement decision

Expected result:

- financial summary includes:
  - `original_receipt_total`
  - `selected_claim_amount`
  - `policy_blocked_amount`
  - `user_unselected_amount`
  - `final_claim_total`
- PDF download works if `reportlab` is installed

## 9. Verify Database Records

Use SQLite to inspect stored records:

```bash
cd /Users/zhangyichen/Documents/Playground/fyp
sqlite3 data/app.db
```

Then run:

```sql
SELECT id, policy_name, is_active FROM policies;
SELECT id, source_file, receipt_hash FROM receipts;
SELECT id, receipt_id, policy_id FROM reports;
```

Expected result:

- uploaded policies exist in `policies`
- OCR runs create rows in `receipts`
- generated reports create rows in `reports`

## 10. Run Tests

Run:

```bash
cd /Users/zhangyichen/Documents/Playground/fyp
python3 -m pytest tests -q
```

Expected result:

- schema normalizer tests pass
- report service tests pass
- API smoke tests pass

## 11. Final Sign-Off

Before presenting the project, confirm:

- backend starts without import errors
- frontend starts without import errors
- active policy persists
- OCR works on a real receipt
- compliance returns reviewer metadata
- report generation succeeds
- SQLite records are written
- tests run successfully
