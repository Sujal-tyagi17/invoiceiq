# Demo script (5-minute video and live interview)

**Before recording:** Overview → **Reset demo data**. Confirm the top banner shows *Live AI extraction* (Gemini key set). Have `sample_data/invoices/` open in a file window.

## 0:00 – 0:30 · Framing
"AP teams match hundreds of PDF invoices to POs by hand. InvoiceIQ takes the PDF and returns a decision a buyer can trust: approve, review or reject, always with the reason. The key design choice: **AI only reads the document. All checks and decisions are deterministic rules**, so every outcome is explainable and repeatable."

## 0:30 – 1:45 · Happy path (01)
1. Process invoice → drag `01_happy_path_nimbus.pdf` → **Upload & process**.
2. While the stages run, narrate: "Text layer found, so OCR is skipped. Gemini returns strict JSON that's schema-validated. The vendor is matched by GSTIN, PO-1001 is matched by number, and each line is compared on description, quantity and unit price."
3. Open **AI information extraction** to show the fields, and **Purchase order matching** to show the line table.
4. Decision: **Approved** → *Open full report*: document preview next to the extracted data, PO remaining balance, audit trail.

## 1:45 – 2:30 · Edge case: duplicate (02)
Run `02_duplicate_nimbus_resent.pdf` (different layout and filename). → **Rejected**: "already processed as invoice #1". Show the red banner linking the original. Try **Approve** with a reason → blocked: "would create a second payable record."

## 2:30 – 3:20 · Edge case: amount mismatch (03)
→ **Needs review**. Show *Amount differences*: +₹9,750 (9.56%) against a tolerance of ₹1,020 (1% or ₹500, whichever is higher). The line table shows the unit price +9.56%. Recommended action: confirm the price change or request a credit note.

## 3:20 – 4:10 · Edge case: missing info → human review (04)
→ **Needs review**: "invoice number not found, and not guessed." Edit fields → enter the number → **Save & re-validate** → a new run skips stages 2–4 and returns **Approved**. The audit trail keeps both decisions and the correction.

## 4:10 – 4:45 · Edge case: scanned (06)
Text extraction finds almost no characters → **OCR** runs (~91% confidence) → extraction continues → all financial checks pass. If OCR confidence drops below 60%, the invoice goes to review instead.

## 4:45 – 5:00 · Close
Overview dashboard: KPIs, outcome mix and the "processing outcomes" chart all come from the database. "Next steps: email ingestion, an ERP connector for POs, and a per-vendor tolerance policy."

---

## Likely interview questions
- **Why not let the LLM decide?** Payments need determinism, auditability and exact arithmetic. LLMs are good at reading messy documents, not at being the control.
- **Why reject duplicates but only review mismatches?** A duplicate or an unapproved vendor is a confirmed control failure. A mismatch may be a legitimate price change, so a human decides.
- **Why not auto-pick the PO when there's no PO number?** A wrong match silently approves the wrong spend. Candidates are shown, and the reviewer confirms.
- **Split invoices?** Comparison is against the PO's *remaining* balance (PO minus approved invoices), so partial billing passes and cumulative over-billing is caught (see 12).
- **What if Gemini is down?** The stage fails visibly, the run is marked failed, and the invoice goes to review. Nothing is reported as a success.
- **Scaling?** Move to a queue worker, Postgres and object storage; add email or SFTP ingestion and vendor-specific extraction hints.
