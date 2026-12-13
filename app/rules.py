"""Tender rule extraction and bid verification.

Rules are read from the tender's eligibility clauses with explainable patterns (an
optional LLM can add rules the patterns miss). Every verdict keeps the evidence: the
document, the page and the line it was based on."""
from __future__ import annotations

import re
from datetime import date, timedelta
from difflib import SequenceMatcher

from . import docs, forensics, ids

KIND_LABEL = {
    "gst": "Valid GST registration", "pan": "Valid PAN", "turnover": "Minimum average annual turnover",
    "experience": "Similar work experience", "iso": "Valid ISO 9001 certificate", "oem": "OEM authorisation",
    "emd": "Earnest Money Deposit (or MSE exemption)", "blacklist": "Not-blacklisted declaration",
    "local": "Minimum local content (Make in India)", "consistency": "Same name, PAN and GSTIN on all documents", "collusion": "No common contacts with other bidders",
}
NEEDS_DOC = {"gst": "gst", "pan": "pan", "turnover": "turnover", "experience": "work", "iso": "iso", "oem": "oem",
             "blacklist": "blacklist", "local": "local"}


def _amount_in(text: str) -> int | None:
    vals = [docs.to_rupees(m.group(1), m.group(2)) for m in docs.AMOUNT_RE.finditer(text)]
    return vals[0] if vals else None


# ------------------------------------------------------------------ tender
def _work_name(text: str) -> str | None:
    m = re.search(r"Name of Work\s*[:\-]\s*(.+?)(?=\n[A-Z][\w ()]{3,40}:|\n\n|\Z)", text, re.S)
    return " ".join(m.group(1).split()) if m else None


def short_title(work: str | None) -> str:
    if not work:
        return "Untitled tender"
    w = re.sub(r"^(supply|providing),?\s*(installation,?\s*)?(testing\s*)?(and\s*)?(commissioning\s*)?of\s*", "", work, flags=re.I)
    w = re.split(r", | including | with ", w)[0]
    return w[:1].upper() + w[1:80]

def parse_tender(pages: list[str]) -> dict:
    text = "\n".join(pages)
    info = {
        "tender_no": docs._after("Tender No.", text), "work": _work_name(text),
        "estimated_cost": _amount_in(docs._after("Estimated cost of the work", text) or ""),
        "emd": _amount_in(docs._after(r"Earnest Money Deposit \(EMD\)", text) or ""),
        "due_date": (docs.parse_date(docs._after("Bid due date and time", text) or docs._after("Bid due date", text) or "") or None),
        "validity_days": int(m.group(1)) if (m := re.search(r"Bid validity\s*:\s*(\d+)\s*days", text, re.I)) else None,
        "issuer": pages[0].splitlines()[0].strip() if pages and pages[0] else "",
    }
    if info["due_date"]:
        info["due_date"] = info["due_date"].isoformat()
    clauses = []
    for pi, p in enumerate(pages):
        for m in re.finditer(r"(?m)^(\d\.\d{1,2})\s+(.+?)(?=^\d\.\d{1,2}\s|^Section|\Z)", p, re.S):
            clauses.append((m.group(1), " ".join(m.group(2).split()), pi + 1))
    crit = []
    def add(kind, clause, page, quote, **params):
        crit.append({"id": f"C{len(crit) + 1}", "kind": kind, "label": KIND_LABEL[kind], "clause": clause, "page": page,
                     "quote": quote[:360], "params": params, "mandatory": True})
    for no, q, pg in clauses:
        low = q.lower()
        if "same across all documents" in low or ("name" in low and "pan" in low and "gstin" in low and "same" in low):
            add("consistency", no, pg, q)
        elif "collusion" in low or "common" in low and "contact" in low:
            add("collusion", no, pg, q)
        elif "goods and services tax" in low or "gstin" in low:
            add("gst", no, pg, q)
        elif "permanent account number" in low:
            add("pan", no, pg, q)
        elif "turnover" in low:
            amt = _amount_in(q)
            yrs = re.findall(r"20\d\d-\d\d", q)
            add("turnover", no, pg, q, min_avg=amt, years=yrs)
        elif "similar work" in low or "experience" in low:
            amt = _amount_in(q)
            yrs = int(m.group(1)) if (m := re.search(r"last\s+(\w+)\s+years", low)) and m.group(1).isdigit() else 5
            add("experience", no, pg, q, min_value=amt, years=yrs)
        elif "iso" in low:
            add("iso", no, pg, q, standard="ISO 9001" if "9001" in q else "ISO")
        elif "original equipment manufacturer" in low or "oem" in low:
            add("oem", no, pg, q)
        elif "earnest money" in low or "emd" in low:
            add("emd", no, pg, q, amount=_amount_in(q) or info["emd"], mse_exempt="exempt" in low)
        elif "blacklist" in low or "debarred" in low:
            add("blacklist", no, pg, q)
        elif "local content" in low:
            pct = int(m.group(1)) if (m := re.search(r"(\d{1,3})\s*%", q)) else 50
            add("local", no, pg, q, min_pct=pct)
    return {"info": info, "criteria": crit}


# ------------------------------------------------------------------ helpers
SUFFIX = re.compile(r"\b(private|pvt|limited|ltd|llp|co|company|the|m/s|&|and)\b\.?", re.I)


def norm_name(n: str) -> str:
    return re.sub(r"[^a-z0-9]", "", SUFFIX.sub("", (n or "").lower()))


def same_name(a: str, b: str) -> float:
    return SequenceMatcher(None, norm_name(a), norm_name(b)).ratio()


def money(v: int | None) -> str:
    if v is None:
        return "–"
    if v >= 1e7:
        return f"₹{v / 1e7:.2f} crore"
    if v >= 1e5:
        return f"₹{v / 1e5:.2f} lakh"
    return f"₹{v:,}"


def ev(d, needle=""):
    p, line = docs._where(d["pages"], needle) if needle else (1, "")
    bbox = forensics.find_bbox(d.get("layout"), p, line) if line else None
    return {"doc_id": d["id"], "doc": d["filename"], "type": docs.LABEL.get(d["doc_type"], d["doc_type"]), "page": p, "quote": line, "bbox": bbox}


def risk_of(results: list, findings: list, flags: list) -> dict:
    """0-100, higher is riskier. Explainable: every point comes from a listed reason."""
    parts = []
    idf = [r for r in results if r["kind"] in ("gst", "pan") and r["status"] == "fail"]
    if idf:
        parts.append(("Identity numbers fail validation", 30))
    alerts = [f for f in findings if f["level"] == "alert"]
    warns = [f for f in findings if f["level"] == "warn"]
    if alerts:
        parts.append((f"{len(alerts)} sign(s) of an edited document", min(40, 25 * len(alerts))))
    if warns:
        parts.append((f"{len(warns)} document warning(s)", min(20, 8 * len(warns))))
    if flags:
        parts.append((f"Shares details with {len({b for f in flags for b in f['bids']}) - 1} other bidder(s)", 25))
    if any(r["kind"] == "consistency" and r["status"] != "pass" for r in results):
        parts.append(("Names differ across documents", 10))
    score = min(100, sum(p for _, p in parts))
    return {"score": score, "level": "High" if score >= 60 else "Medium" if score >= 25 else "Low",
            "reasons": [{"reason": r, "points": p} for r, p in parts]}


# ------------------------------------------------------------------ verification
def verify_bid(tender: dict, bid_docs: list[dict], bidder_name: str = "", flags: list | None = None) -> dict:
    """bid_docs: [{id, filename, doc_type, pages, fields}] -> results per criterion + flags."""
    info = tender["info"]
    due = docs.read_date(info.get("due_date")) or date.today()
    by = {}
    for d in bid_docs:
        by.setdefault(d["doc_type"], []).append(d)
    results = []

    def res(c, status, detail, evidence=None, fix=None):
        results.append({"id": c["id"], "kind": c["kind"], "label": c["label"], "clause": c["clause"], "status": status,
                        "detail": detail, "evidence": evidence or [], "fix": fix})

    all_pans = {p for d in bid_docs for p in d["fields"].get("pans", [])}
    gst_docs = by.get("gst", [])
    gstin = next((g for d in gst_docs for g in d["fields"].get("gstins", [])), None)
    if not gstin:
        gstin = next((g for d in bid_docs for g in d["fields"].get("gstins", [])), None)
    pan_doc = (by.get("pan") or [None])[0]
    pan = (pan_doc["fields"].get("pans") or [None])[0] if pan_doc else (sorted(all_pans)[0] if all_pans else None)
    udyam_doc = (by.get("udyam") or [None])[0]

    for c in tender["criteria"]:
        k, p = c["kind"], c["params"]
        need = NEEDS_DOC.get(k)
        if need and not by.get(need) and not (k == "pan" and pan):
            res(c, "fail", f"No {docs.LABEL[need]} found in the bid.", fix=f"Upload the {docs.LABEL[need]}.")
            continue
        if k == "gst":
            d = gst_docs[0] if gst_docs else bid_docs[0]
            g = ids.check_gstin(gstin or "")
            if not gstin:
                res(c, "fail", "No GSTIN could be read from the GST document.", [ev(d)], "Upload a clear copy of the GST registration certificate.")
            elif not g["valid"]:
                res(c, "fail", f"GSTIN {gstin}: " + "; ".join(g["problems"]) + ".", [ev(d, gstin)], "Check the GSTIN on the certificate; a wrong check digit usually means a typing error or an altered document.")
            else:
                st = (d["fields"].get("status") or "").lower()
                addr_state = d["fields"].get("state")
                if st and "active" not in st:
                    res(c, "fail", f"GST registration status is '{d['fields']['status']}'.", [ev(d, "Status")])
                elif addr_state and g["state"] and addr_state != g["state"]:
                    res(c, "review", f"GSTIN state code is {g['state']} but the address is in {addr_state}.", [ev(d, gstin)], "Confirm the place of business.")
                else:
                    res(c, "pass", f"GSTIN {gstin} is well formed, check digit correct, state {g['state']}, status active.", [ev(d, gstin)])
        elif k == "pan":
            pc = ids.check_pan(pan or "")
            d = pan_doc or bid_docs[0]
            if not pc["valid"]:
                res(c, "fail", f"PAN {pan or '(not found)'} is not valid: " + "; ".join(pc["problems"]) + ".", [ev(d, pan or "")], "Upload a clear copy of the PAN.")
            elif gstin and gstin[2:12] != pan:
                res(c, "fail", f"PAN {pan} does not match the PAN inside GSTIN {gstin} ({gstin[2:12]}). GST and PAN belong to different entities, or one was altered.",
                    [ev(d, pan)] + ([ev(gst_docs[0], gstin)] if gst_docs else []), "Submit GST and PAN of the same legal entity.")
            else:
                res(c, "pass", f"PAN {pan} is valid ({pc['holder_type']}) and matches the GSTIN.", [ev(d, pan)])
        elif k == "turnover":
            d = by["turnover"][0]
            years = d["fields"].get("turnover") or {}
            need_yrs = p.get("years") or []
            if not years:
                res(c, "review", "Turnover figures could not be read from the certificate.", [ev(d)], "Upload a readable CA certificate with year-wise turnover.")
                continue
            got = [years[y] for y in need_yrs if y in years] if need_yrs else list(years.values())
            missing = [y for y in need_yrs if y not in years]
            avg = sum(got) / len(got) if got else 0
            evid = [ev(d, "Financial Year")]
            if missing:
                res(c, "review", f"Turnover missing for {', '.join(missing)}.", evid, "Submit turnover for all required years.")
            elif p.get("min_avg") and avg < p["min_avg"]:
                res(c, "fail", f"Average turnover {money(int(avg))} is below the required {money(p['min_avg'])} (" + ", ".join(f"{y}: {money(v)}" for y, v in years.items()) + ").", evid)
            elif not d["fields"].get("udin"):
                res(c, "review", f"Average turnover {money(int(avg))} meets the requirement, but no UDIN was found on the CA certificate.", evid, "Submit the certificate with UDIN.")
            else:
                res(c, "pass", f"Average turnover {money(int(avg))} ≥ required {money(p.get('min_avg'))}. UDIN present.", evid)
        elif k == "experience":
            ws = by["work"]
            best = max(ws, key=lambda d: d["fields"].get("work_value") or 0)
            v = best["fields"].get("work_value")
            comp = docs.read_date(best["fields"].get("completed_on"))
            evid = [ev(best, "Value of work")]
            if v is None:
                res(c, "review", "Value of the completed work could not be read.", evid, "Submit the work order and completion certificate showing the value.")
            elif p.get("min_value") and v < p["min_value"]:
                res(c, "fail", f"Largest similar work is {money(v)}, below the required {money(p['min_value'])}.", evid, "Submit a completed similar work of the required value, if any.")
            elif comp and comp < due - timedelta(days=365 * p.get("years", 5)):
                res(c, "fail", f"Work completed on {comp:%d-%m-%Y}, outside the last {p.get('years', 5)} years.", evid)
            elif not best["fields"].get("has_completion"):
                res(c, "review", f"Work order of {money(v)} found, but no completion certificate.", evid, "Submit the completion certificate.")
            else:
                res(c, "pass", f"Completed similar work of {money(v)}" + (f" on {comp:%d-%m-%Y}" if comp else "") + f" ≥ required {money(p.get('min_value'))}.", evid)
        elif k == "iso":
            d = by["iso"][0]
            vu = docs.read_date(d["fields"].get("valid_until"))
            if d["fields"].get("standard") != "ISO 9001":
                res(c, "fail", "The certificate is not ISO 9001.", [ev(d)])
            elif not vu:
                res(c, "review", "Validity date of the ISO certificate could not be read.", [ev(d)])
            elif vu < due:
                res(c, "fail", f"ISO 9001 certificate expired on {vu:%d-%m-%Y}, before the bid due date {due:%d-%m-%Y}.", [ev(d, "Valid until")], "Submit a renewed certificate valid on the bid due date.")
            else:
                res(c, "pass", f"ISO 9001:2015 certificate valid until {vu:%d-%m-%Y}.", [ev(d, "Valid until")])
        elif k == "oem":
            d = by["oem"][0]
            if not d["fields"].get("mentions_tender"):
                res(c, "review", "OEM authorisation does not mention this tender.", [ev(d)], "Submit a tender-specific authorisation.")
            else:
                res(c, "pass", "Tender-specific OEM authorisation submitted.", [ev(d, "authorise")])
        elif k == "emd":
            need_amt = p.get("amount") or 0
            if by.get("emd"):
                d = by["emd"][0]
                a = d["fields"].get("amount")
                if a is not None and a >= need_amt:
                    res(c, "pass", f"EMD of {money(a)} by {d['fields'].get('kind')} (ref {d['fields'].get('ref') or '–'}).", [ev(d, "Amount")])
                else:
                    res(c, "fail", f"EMD amount {money(a)} is less than the required {money(need_amt)}.", [ev(d, "Amount")])
            elif p.get("mse_exempt") and udyam_doc:
                u = (udyam_doc["fields"].get("udyams") or [None])[0]
                uc = ids.check_udyam(u or "")
                et = (udyam_doc["fields"].get("enterprise_type") or "").lower()
                if uc["valid"] and et in ("micro", "small"):
                    res(c, "pass", f"Exempt from EMD as a {et.title()} enterprise, Udyam {u}.", [ev(udyam_doc, u or "")])
                else:
                    res(c, "review", f"EMD exemption claimed with Udyam {u or '(not read)'}; enterprise type '{et or 'unknown'}'.", [ev(udyam_doc)], "Only Micro and Small enterprises are exempt.")
            else:
                res(c, "fail", "No EMD payment, bank guarantee or Udyam exemption found.", fix=f"Pay EMD of {money(need_amt)} or submit a valid Udyam certificate.")
        elif k == "blacklist":
            res(c, "pass", "Self-declaration of not being blacklisted submitted.", [ev(by["blacklist"][0], "blacklisted")])
        elif k == "local":
            d = by["local"][0]
            pct = d["fields"].get("local_pct")
            if pct is None:
                res(c, "review", "Local content percentage could not be read.", [ev(d)])
            elif pct < p.get("min_pct", 50):
                res(c, "fail", f"Local content {pct}% is below the required {p.get('min_pct', 50)}%.", [ev(d, "local content")])
            else:
                res(c, "pass", f"Local content {pct}% ≥ {p.get('min_pct', 50)}% (Class-I local supplier).", [ev(d, "local content")])
        elif k == "collusion":
            if flags:
                res(c, "review", " ".join(f["message"] for f in flags), fix="Officer to examine the bids together before deciding (tender clause " + c["clause"] + ").")
            else:
                res(c, "pass", "No phone, e-mail, PAN, GSTIN, EMD reference or file is shared with another bidder.")
        elif k == "consistency":
            names = [(d, d["fields"]["name"]) for d in bid_docs if d["fields"].get("name") and d["doc_type"] not in ("oem",)]
            ref = bidder_name or (names[0][1] if names else "")
            off = [(d, n) for d, n in names if same_name(n, ref) < 0.9]
            pans = {pp for d in bid_docs for pp in d["fields"].get("pans", [])} | ({gstin[2:12]} if gstin else set())
            probs, evid = [], []
            if off:
                probs.append("Different names on documents: " + "; ".join(f"“{n}” in {docs.LABEL.get(d['doc_type'])}" for d, n in off[:3]))
                evid += [ev(d, n) for d, n in off[:3]]
            if len(pans) > 1:
                probs.append("More than one PAN appears: " + ", ".join(sorted(pans)))
            if probs:
                res(c, "review", ". ".join(probs) + ".", evid, "Explain the difference or submit documents in the exact legal name.")
            else:
                res(c, "pass", f"Name “{ref}”, PAN and GSTIN are the same on all {len(bid_docs)} documents.")
    total = len(results)
    passed = sum(r["status"] == "pass" for r in results)
    fails = [r for r in results if r["status"] == "fail"]
    reviews = [r for r in results if r["status"] == "review"]
    verdict = "Not qualified" if fails else "Clarification needed" if reviews else "Qualified"
    findings = []
    for d in bid_docs:
        for f in d.get("findings") or []:
            findings.append(f | {"doc_id": d["id"], "doc": d["filename"]})
    return {"results": results, "findings": findings, "risk": risk_of(results, findings, flags or []), "passed": passed, "total": total, "score": round(100 * passed / total) if total else 0,
            "verdict": verdict, "fails": len(fails), "reviews": len(reviews),
            "identity": {"gstin": gstin, "pan": pan, "udyam": (udyam_doc["fields"].get("udyams") or [None])[0] if udyam_doc else None}}


def cross_flags(bids: list[dict]) -> list[dict]:
    """bids: [{id, name, docs:[...]}] -> warnings about shared details between different bidders."""
    seen: dict[tuple, set] = {}
    for b in bids:
        for d in b["docs"]:
            f = d["fields"]
            for kind in ("phones", "emails", "gstins", "pans", "udyams"):
                for v in f.get(kind, []):
                    seen.setdefault((kind, v), set()).add(b["id"])
            seen.setdefault(("file", d["sha256"]), set()).add(b["id"])
            if f.get("ref"):
                seen.setdefault(("emd ref", f["ref"]), set()).add(b["id"])
    names = {b["id"]: b["name"] for b in bids}
    label = {"phones": "phone number", "emails": "e-mail", "gstins": "GSTIN", "pans": "PAN", "udyams": "Udyam number", "file": "identical file", "emd ref": "EMD reference"}
    out = []
    for (kind, v), who in seen.items():
        if len(who) > 1:
            out.append({"kind": label[kind], "value": v if kind != "file" else v[:12] + "…", "bids": sorted(who),
                        "names": [names[w] for w in sorted(who)],
                        "message": f"Same {label[kind]} {v if kind != 'file' else ''} in the bids of " + " and ".join(names[w] for w in sorted(who)) + ". Check for collusion (tender clause on common contacts)."})
    return out
