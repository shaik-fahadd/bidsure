# BidSure

AI-assisted **bid compliance verification** for government tenders. BidSure reads a tender document,
extracts its eligibility rules, checks every bidder's documents against them, and flags tampered
documents and signs of collusion, so an evaluation officer can make a faster, fairer decision.

**Live demo:** https://bidsure-bidar.onrender.com

## Features
- **Officer desk:** upload a tender, see every bid checked rule by rule with a risk score
- **Vendor desk:** bidders check their own documents before submitting
- **Rule extraction** from the tender PDF (turnover, experience, EMD, certificates, deadlines)
- **ID checks:** GSTIN (with check digit), PAN and Udyam registration validation
- **Document forensics:** detects edited PDFs, mismatched fonts, metadata and date anomalies
- **Collusion detection:** finds shared details and near-identical documents across bidders
- **What-if analysis:** see how a decision changes if a rule is relaxed
- Works with scanned documents through OCR (Tesseract)

## Tech stack
Python 3.11 · FastAPI · pdfplumber · Tesseract OCR (pytesseract) · Pillow · ReportLab · SQLite ·
HTML/CSS/JavaScript · Docker · Render

## Project structure
```
app/        backend: API, rule engine, document extraction, forensics, ID checks
static/     web pages (home, officer desk, vendor desk, how it works)
samples/    sample tender and bidder documents for the demo
scripts/    tools that build the sample data
tests/      automated tests (pytest)
```

## Run locally
```bash
pip install -r requirements.txt     # also install Tesseract OCR for scanned PDFs
python -m uvicorn app.main:app --port 8000
# open http://localhost:8000
python -m pytest -q
```
The Dockerfile installs everything, including Tesseract, for deployment.

## Team (Dept. of CSE, GNDEC Bidar)
| Name | USN | Role |
| --- | --- | --- |
| Shaik Fahad | 3GN24CS131 | Team Lead |
| Shaik Adnan | 3GN24CS130 | Member |
| Shivsharan Reddy | 3GN24CS138 | Member |
