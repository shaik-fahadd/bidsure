"""Works out what each bid document is and pulls out the fields an evaluator needs."""
from __future__ import annotations

import re
from datetime import date, datetime

from . import ids

DOC_TYPES = {
    "gst": ("GST registration", ["gstin", "goods and services tax", "gst registration", "date of liability", "constitution of business"]),
    "pan": ("PAN", ["permanent account number", "income tax", "pan details"]),
    "udyam": ("Udyam (MSME) certificate", ["udyam", "msme", "type of enterprise"]),
    "turnover": ("CA turnover certificate", ["turnover", "chartered accountant", "udin", "financial year"]),
    "work": ("Work order / completion", ["work order", "completion certificate", "value of work", "satisfactorily completed"]),
    "iso": ("ISO certificate", ["iso 9001", "quality management system", "certificate no"]),
    "oem": ("OEM authorisation", ["authorisation", "authorization", "manufacturer", "oem", "authorise"]),
    "emd": ("EMD / bank guarantee", ["earnest money", "emd", "bank guarantee", "utr", "transaction reference"]),
    "blacklist": ("Not-blacklisted declaration", ["blacklisted", "debarred", "self-declaration"]),
    "local": ("Local content certificate", ["local content", "make in india", "class-i local supplier"]),
    "tender": ("Tender document", ["notice inviting tender", "eligibility criteria", "bid due date", "estimated cost"]),
}
LABEL = {k: v[0] for k, v in DOC_TYPES.items()} | {"other": "Other document"}

AMOUNT_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d+)?)\s*(crore|cr\.?|lakh|lac)?", re.I)
DATE_RE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
STATE_NAMES = sorted(set(ids.STATES.values()), key=len, reverse=True)


def _scores(text: str, filename: str = "") -> dict:
    low = (text + " " + filename.replace("_", " ")).lower()
    scores = {k: sum(low.count(w) * (2 if i == 0 else 1) for i, w in enumerate(words)) for k, (_, words) in DOC_TYPES.items()}
    # strong signals
    if "udyam registration number" in low:
        scores["udyam"] += 6
    if "certificate of turnover" in low or "average annual turnover" in low:
        scores["turnover"] += 6
    if "manufacturer's authorisation" in low or "manufacturers authorisation" in low:
        scores["oem"] += 6
    if "eligibility criteria" in low and "notice inviting tender" in low:
        scores["tender"] += 10
    return scores


def classify(text: str, filename: str = "") -> tuple[str, float]:
    scores = _scores(text, filename)
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    if scores[best] == 0:
        return "other", 0.0
    return best, round(min(0.99, scores[best] / max(total, 1) + 0.25), 2)


def classify_scores(text: str, filename: str = "") -> dict:
    sc = _scores(text, filename)
    tot = sum(sc.values()) or 1
    return {k: round(v / tot, 3) for k, v in sorted(sc.items(), key=lambda kv: -kv[1]) if v}


def to_rupees(num: str, unit: str | None) -> int:
    v = float(num.replace(",", ""))
    u = (unit or "").lower()
    if u.startswith("cr"):
        v *= 1e7
    elif u.startswith("la"):
        v *= 1e5
    return int(round(v))


def parse_date(s: str) -> date | None:
    m = DATE_RE.search(s or "")
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def _after(label: str, text: str) -> str | None:
    m = re.search(rf"{label}\s*[:\-]\s*(.+)", text, re.I)
    return m.group(1).strip() if m else None


def _where(text_pages: list[str], needle: str) -> tuple[int, str]:
    for i, t in enumerate(text_pages):
        for line in t.splitlines():
            if needle and needle.lower() in line.lower():
                return i + 1, line.strip()
    return 1, ""


NAME_LABELS = ["Legal name of business", "Name of enterprise", "Work order issued to", "Name", "On behalf of", "Paid by"]


def fields(doc_type: str, pages: list[str]) -> dict:
    text = "\n".join(pages)
    f: dict = {"gstins": sorted(set(ids.GSTIN_RE.findall(text))), "pans": sorted(set(ids.PAN_RE.findall(text))),
               "udyams": sorted(set(ids.UDYAM_RE.findall(text))),
               "phones": sorted(set(re.sub(r"\s", "", p) for p in re.findall(r"\+91[\s\d]{10,13}", text))),
               "emails": sorted(set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text)))}
    name = None
    for lab in NAME_LABELS:
        name = _after(lab, text)
        if name:
            break
    m = re.search(r"turnover of (.+?), PAN", text, re.S)
    if m:
        name = " ".join(m.group(1).split())
    m = m or re.search(r"authorise (.+?) to submit", text, re.S)
    if m and doc_type == "oem":
        name = " ".join(m.group(1).split())
    m2 = re.search(r"declare that (.+?) has not been", text, re.S) or re.search(r"Authorised signatory, (.+)", text)
    if not name and m2:
        name = " ".join(m2.group(1).split())
    if doc_type == "iso":
        m3 = re.search(r"System of\s*\n?(.+)", text)
        if m3:
            name = m3.group(1).strip()
    if name:
        f["name"] = name.split("  ")[0].strip(" .,")
    st = next((s for s in STATE_NAMES if s.lower() in text.lower()), None)
    if st:
        f["state"] = st
    if doc_type == "gst":
        f["status"] = _after("Status", text)
    if doc_type == "turnover":
        years = {}
        for m in re.finditer(r"(?:Financial Year|FY)\s*(20\d\d\s*-\s*\d\d)\s*[:\-]?\s*(?:Rs\.?|INR|₹)\s*([\d,.]+)\s*(crore|cr|lakh)?", text, re.I):
            years[m.group(1).replace(" ", "")] = to_rupees(m.group(2), m.group(3))
        f["turnover"] = years
        f["udin"] = bool(re.search(r"UDIN\s*[:\-]?\s*\w{10,}", text))
    if doc_type == "work":
        vals = [to_rupees(m.group(1), m.group(2)) for m in re.finditer(r"Value of work[^:]*:\s*(?:Rs\.?|INR|₹)\s*([\d,.]+)\s*(crore|lakh)?", text, re.I)]
        f["work_value"] = max(vals) if vals else None
        d = parse_date(_after("Date of completion", text) or "")
        f["completed_on"] = d.isoformat() if d else None
        f["has_completion"] = "completion certificate" in text.lower() or "completed" in text.lower()
        f["work_name"] = _after("Name of work", text)
    if doc_type == "iso":
        d = parse_date(_after("Valid until", text) or _after("Valid till", text) or _after("Expiry", text) or "")
        f["valid_until"] = d.isoformat() if d else None
        f["standard"] = "ISO 9001" if "9001" in text else None
        f["cert_no"] = _after("Certificate No.", text)
    if doc_type == "emd":
        a = AMOUNT_RE.search(_after("Amount", text) or "")
        f["amount"] = to_rupees(a.group(1), a.group(2)) if a else None
        d = parse_date(_after("Valid until", text) or "")
        f["valid_until"] = d.isoformat() if d else None
        f["kind"] = "bank guarantee" if "guarantee" in text.lower() else "online payment"
        f["ref"] = _after("Bank Guarantee No.", text) or _after(r"Transaction reference \(UTR\)", text)
    if doc_type == "udyam":
        f["enterprise_type"] = (_after("Type of enterprise", text) or "").split(" ")[0]
    if doc_type == "local":
        m4 = re.search(r"local content of\s*(\d{1,3})\s*%", text, re.I)
        f["local_pct"] = int(m4.group(1)) if m4 else None
    if doc_type == "oem":
        f["mentions_tender"] = bool(re.search(r"tender", text, re.I))
    return f


def read_date(iso: str | None) -> date | None:
    return datetime.fromisoformat(iso).date() if iso else None
