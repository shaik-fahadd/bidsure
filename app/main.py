"""BidSure web app: officer and vendor sides of bid compliance verification."""
from __future__ import annotations

import html
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import docs, extract, forensics, ids, rules, store

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
SAMPLES = ROOT / "samples"
TEAM = {"college": "Guru Nanak Dev Engineering College, Bidar", "branch": "Computer Science and Engineering",
        "members": [("Shaik Fahad", "3GN24CS131"), ("Shaik Adnan", "3GN24CS130"), ("Shivsharan Reddy", "3GN24CS138")], "guide": "Mr. Guruprasad", "team_name": "Team ClearBid"}
MAX_BYTES = 12 * 1024 * 1024
OK_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff")

app = FastAPI(title="BidSure")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
E = html.escape


# ------------------------------------------------------------------ helpers
def _store_file(owner, owner_id, name, data):
    safe = re.sub(r"[^\w.\-]", "_", name)[-80:]
    folder = store.FILES / f"{owner}{owner_id}"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{int(time.time() * 1000)}_{safe}"
    path.write_bytes(data)
    return path


def _analyse(name, data, force_type=None):
    """Runs the full document pipeline and returns everything it found, with timings."""
    rd = extract.read_file(name, data)
    text = "\n".join(rd["pages"])
    t = time.perf_counter()
    scores = docs.classify_scores(text, name)
    dt, conf = (force_type, 1.0) if force_type else docs.classify(text, name)
    rd["steps"].append({"step": "Recognise document type", "ms": round((time.perf_counter() - t) * 1000, 1),
                        "detail": f"{docs.LABEL.get(dt, dt)} ({round(conf * 100)}% sure)"})
    t = time.perf_counter()
    f = docs.fields(dt, rd["pages"])
    found = [k for k, v in f.items() if v not in (None, [], {}, "", False)]
    rd["steps"].append({"step": "Extract fields", "ms": round((time.perf_counter() - t) * 1000, 1), "detail": ", ".join(found) or "none"})
    t = time.perf_counter()
    findings = forensics.check(rd)
    rd["steps"].append({"step": "Forensic checks", "ms": round((time.perf_counter() - t) * 1000, 1),
                        "detail": f"{len(findings)} finding(s)" if findings else "nothing unusual"})
    return rd, dt, conf, f, findings, scores


def _ingest(owner, owner_id, name, data, force_type=None):
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"{name} is larger than 12 MB.")
    if not name.lower().endswith(OK_EXT):
        raise HTTPException(415, f"{name}: upload PDF or image files (PNG, JPG, TIFF).")
    rd, dt, conf, f, findings, scores = _analyse(name, data, force_type)
    if not "".join(rd["pages"]).strip():
        raise HTTPException(422, f"No text could be read from {name}. Upload a clearer scan.")
    path = _store_file(owner, owner_id, name, data)
    return store.save_doc(owner, owner_id, name, path, rd, dt, conf, f, findings, scores), dt


def _create_tender(name, data, actor="officer"):
    rd = extract.read_file(name, data)
    parsed = rules.parse_tender(rd["pages"])
    if not parsed["criteria"]:
        raise HTTPException(422, "No eligibility clauses were found. Check that the tender has numbered eligibility criteria (e.g. 2.1, 2.2).")
    title = rules.short_title(parsed["info"].get("work")) if parsed["info"].get("work") else name
    with store.db() as c:
        tid = c.execute("insert into tenders(title,info,criteria,created) values(?,?,?,?)",
                        (title, json.dumps(parsed["info"]), json.dumps(parsed["criteria"]), time.time())).lastrowid
    path = _store_file("tender", tid, name, data)
    store.save_doc("tender", tid, name, path, rd, "tender", 1.0, {}, [], {})
    store.log(actor, "Tender uploaded; rules extracted", tid, detail=f"{len(parsed['criteria'])} rules from {name}")
    return tid


def _create_bid(tid, name, contact="", status="submitted"):
    with store.db() as c:
        bid_id = c.execute("insert into bids(tender_id,name,contact,status,created,submitted) values(?,?,?,?,?,?)",
                           (tid, name, contact, status, time.time(), time.time() if status == "submitted" else None)).lastrowid
    return bid_id


def evaluate(tid, only_bid=None, with_flags=True, override=None):
    t = store.tender(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    if override:
        for c in t["criteria"]:
            for k, v in (override.get(c["id"]) or {}).items():
                if k in c["params"]:
                    c["params"][k] = v
    bl = store.bids_of(tid, include_drafts=only_bid is not None)
    if only_bid is not None:
        bl = [b for b in bl if b["id"] == only_bid or b["status"] == "submitted"]
    packs = [{"id": b["id"], "name": b["name"], "bid": b, "docs": store.docs_of("bid", b["id"])} for b in bl]
    flags = rules.cross_flags([{"id": p["id"], "name": p["name"], "docs": p["docs"]} for p in packs]) if with_flags else []
    out = []
    for p in packs:
        if only_bid is not None and p["id"] != only_bid:
            continue
        mine = [f for f in flags if p["id"] in f["bids"]]
        v = rules.verify_bid(t, p["docs"], p["name"], mine)
        dec = p["bid"]["decisions"]
        for r in v["results"]:
            if r["id"] in dec:
                r["auto_status"] = r["status"]
                r["status"] = dec[r["id"]]["status"]
                r["officer_note"] = dec[r["id"]].get("note", "")
        fails = sum(r["status"] == "fail" for r in v["results"])
        reviews = sum(r["status"] == "review" for r in v["results"])
        passed = sum(r["status"] == "pass" for r in v["results"])
        v.update(passed=passed, fails=fails, reviews=reviews, score=round(100 * passed / max(v["total"], 1)),
                 verdict="Not qualified" if fails else "Clarification needed" if reviews else "Qualified")
        docs_public = [{k: d[k] for k in ("id", "filename", "doc_type", "confidence", "method", "fields", "findings")}
                       | {"label": docs.LABEL.get(d["doc_type"], d["doc_type"]), "pages": len(d["pages"]),
                          "ms": round(sum(s["ms"] for s in d.get("steps") or []), 1)} for d in p["docs"]]
        out.append({"id": p["id"], "name": p["name"], "contact": p["bid"]["contact"], "status": p["bid"]["status"],
                    "submitted": p["bid"]["submitted"], "docs": docs_public, "flags": mine, **v})
    order = {"Qualified": 0, "Clarification needed": 1, "Not qualified": 2}
    out.sort(key=lambda b: (order[b["verdict"]], -b["score"], b["risk"]["score"], b["id"]))
    for i, b in enumerate(out):
        b["rank"] = i + 1
    return t, out, flags


def stats_for(t, out):
    per_rule = []
    for c in t["criteria"]:
        row = {"id": c["id"], "clause": c["clause"], "label": c["label"], "pass": 0, "fail": 0, "review": 0}
        for b in out:
            for r in b["results"]:
                if r["id"] == c["id"]:
                    row[r["status"]] += 1
        per_rule.append(row)
    alld = [d for b in out for d in b["docs"]]
    return {"bids": len(out), "qualified": sum(b["verdict"] == "Qualified" for b in out),
            "documents": len(alld), "ocr_docs": sum(d["method"] != "text" for d in alld),
            "pages": sum(d["pages"] for d in alld), "checks": sum(b["total"] for b in out),
            "findings": sum(len(b["findings"]) for b in out), "avg_ms": round(sum(d["ms"] for d in alld) / max(len(alld), 1)),
            "avg_score": round(sum(b["score"] for b in out) / max(len(out), 1)), "per_rule": per_rule,
            "doc_types": {k: sum(d["doc_type"] == k for d in alld) for k in {d["doc_type"] for d in alld}}}


def prerender(owner=None):
    """Draws every page image ahead of time so the first visitor never waits."""
    with store.db() as c:
        rows = c.execute("select id, path, pages from documents").fetchall()
    for r in rows:
        for n in range(1, len(json.loads(r["pages"])) + 1):
            cache = Path(r["path"] + f".p{n}.png")
            if not cache.exists() and Path(r["path"]).exists():
                try:
                    cache.write_bytes(extract.render_page(r["path"], n - 1))
                except Exception:
                    pass


def seed_sample():
    tf = SAMPLES / "tender_BUSB_ELEC_2026-27_014.pdf"
    tid = _create_tender(tf.name, tf.read_bytes(), actor="system")
    names = {"sunrise": ("Sunrise Electricals Private Limited", "tenders@sunrise-elec.example"),
             "deccan": ("Deccan Lighting Solutions", "bids@deccanlighting.example"),
             "brightway": ("Brightway Infra Projects LLP", "office@brightway.example")}
    for key, (nm, contact) in names.items():
        bid_id = _create_bid(tid, nm, contact)
        for fp in sorted((SAMPLES / "bidders" / key).iterdir()):
            _ingest("bid", bid_id, fp.name, fp.read_bytes())
        store.log("vendor", "Bid submitted", tid, bid_id, f"{nm}, {len(list((SAMPLES / 'bidders' / key).iterdir()))} documents")
    store.log("system", "Sample tender loaded", tid, detail="3 sample bidders")
    return tid


@app.on_event("startup")
def _startup():
    store.init()
    if not store.tenders():
        import threading
        threading.Thread(target=seed_sample, daemon=True).start()


# ------------------------------------------------------------------ pages
@app.get("/", response_class=HTMLResponse)
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/officer", response_class=HTMLResponse)
def officer_page():
    return FileResponse(STATIC / "officer.html")


@app.get("/vendor", response_class=HTMLResponse)
def vendor_page():
    return FileResponse(STATIC / "vendor.html")


@app.get("/how", response_class=HTMLResponse)
def how_page():
    return FileResponse(STATIC / "how.html")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/healthz")
def health():
    return {"ok": True}


# ------------------------------------------------------------------ API: tenders
@app.get("/api/meta")
def meta():
    return {"team": TEAM, "doc_types": docs.LABEL}


@app.get("/api/tenders")
def list_tenders():
    return store.tenders()


@app.post("/api/tenders")
async def upload_tender(file: UploadFile = File(...)):
    data = await file.read()
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "Upload the tender as a PDF.")
    return {"id": _create_tender(file.filename, data)}


@app.post("/api/tenders/sample")
def load_sample():
    return {"id": seed_sample()}


@app.get("/api/tenders/{tid}")
def get_tender(tid: int):
    t = store.tender(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    td = store.docs_of("tender", tid)
    t["document"] = {"id": td[0]["id"], "filename": td[0]["filename"], "pages": len(td[0]["pages"])} if td else None
    return t


@app.put("/api/tenders/{tid}/criteria/{cid}")
async def edit_rule(tid: int, cid: str, body: dict):
    t = store.tender(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    for c in t["criteria"]:
        if c["id"] == cid:
            changed = []
            for k, v in (body.get("params") or {}).items():
                if k in c["params"] and v != c["params"][k]:
                    changed.append(f"{k}: {c['params'][k]} → {v}")
                    c["params"][k] = v
            if "mandatory" in body:
                c["mandatory"] = bool(body["mandatory"])
            with store.db() as db:
                db.execute("update tenders set criteria=? where id=?", (json.dumps(t["criteria"]), tid))
            store.log("officer", f"Rule {cid} edited", tid, detail="; ".join(changed) or "no change")
            return c
    raise HTTPException(404, "Rule not found")


@app.get("/api/tenders/{tid}/evaluation")
def evaluation(tid: int):
    t, out, flags = evaluate(tid)
    return {"tender": t, "bids": out, "flags": flags, "stats": stats_for(t, out)}


@app.post("/api/tenders/{tid}/simulate")
async def simulate(tid: int, body: dict):
    """What-if: re-ranks every bid with changed thresholds, without saving anything."""
    t, out, flags = evaluate(tid, override=body.get("params") or {})
    base = {b["id"]: b for b in evaluate(tid)[1]}
    return {"bids": [{"id": b["id"], "name": b["name"], "rank": b["rank"], "verdict": b["verdict"], "score": b["score"],
                      "was_rank": base[b["id"]]["rank"], "was_verdict": base[b["id"]]["verdict"], "was_score": base[b["id"]]["score"],
                      "results": [{"id": r["id"], "status": r["status"], "detail": r["detail"]} for r in b["results"]]} for b in out],
            "qualified": sum(b["verdict"] == "Qualified" for b in out)}


@app.get("/api/tenders/{tid}/run")
def run_live(tid: int):
    """Server-sent events: re-reads every submitted document from disk and re-checks every
    rule, streaming each step so the screen can show the pipeline working."""
    t = store.tender(tid)
    if not t:
        raise HTTPException(404, "Tender not found")

    def ev(o):
        return "data: " + json.dumps(o, default=str) + "\n\n"

    def gen():
        t0 = time.perf_counter()
        bl = store.bids_of(tid)
        total = sum(len(store.docs_of("bid", b["id"])) for b in bl)
        yield ev({"type": "start", "tender": t["title"], "rules": len(t["criteria"]), "bids": len(bl), "documents": total})
        for c in t["criteria"]:
            yield ev({"type": "rule", "clause": c["clause"], "label": c["label"], "params": c["params"]})
        n = 0
        packs = []
        for b in bl:
            yield ev({"type": "bid", "id": b["id"], "name": b["name"]})
            dl = []
            for d in store.docs_of("bid", b["id"]):
                raw = Path(d["path"]).read_bytes()
                rd, dt, conf, f, findings, scores = _analyse(d["filename"], raw)
                n += 1
                d2 = d | {"pages": rd["pages"], "layout": rd["layout"], "fields": f, "findings": findings, "doc_type": dt}
                dl.append(d2)
                key = {k: v for k, v in f.items() if k in ("gstins", "pans", "udyams", "turnover", "work_value", "valid_until", "amount", "local_pct") and v}
                yield ev({"type": "doc", "bid": b["id"], "n": n, "of": total, "file": d["filename"], "label": docs.LABEL.get(dt), "conf": conf,
                          "method": rd["method"], "steps": rd["steps"], "fields": key, "findings": [x["title"] for x in findings]})
            packs.append({"id": b["id"], "name": b["name"], "docs": dl, "bid": b})
        flags = rules.cross_flags(packs)
        for fl in flags:
            yield ev({"type": "flag", "message": fl["message"], "names": fl["names"]})
        res = []
        for p in packs:
            v = rules.verify_bid(t, p["docs"], p["name"], [f for f in flags if p["id"] in f["bids"]])
            for r in v["results"]:
                yield ev({"type": "check", "bid": p["id"], "name": p["name"], "clause": r["clause"], "label": r["label"], "status": r["status"], "detail": r["detail"]})
            res.append({"id": p["id"], "name": p["name"], "verdict": v["verdict"], "score": v["score"], "risk": v["risk"]})
        order = {"Qualified": 0, "Clarification needed": 1, "Not qualified": 2}
        res.sort(key=lambda b: (order[b["verdict"]], -b["score"]))
        yield ev({"type": "done", "ranking": res, "ms": round((time.perf_counter() - t0) * 1000), "documents": n})

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/tenders/{tid}/export.csv")
def export_csv(tid: int):
    import csv
    t, out, _ = evaluate(tid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Rank", "Bidder", "Result", "Rules met", "Compliance %", "Risk", "Risk score"] + [f"{c['clause']} {c['label']}" for c in t["criteria"]])
    for b in out:
        w.writerow([b["rank"], b["name"], b["verdict"], f"{b['passed']}/{b['total']}", b["score"], b["risk"]["level"], b["risk"]["score"]] + [r["status"] for r in b["results"]])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="bidsure-evaluation-{tid}.csv"'})


@app.get("/api/stats")
def global_stats():
    with store.db() as c:
        q = lambda sql: c.execute(sql).fetchone()[0]
        return {"tenders": q("select count(*) from tenders"), "bids": q("select count(*) from bids where status='submitted'"),
                "documents": q("select count(*) from documents where owner='bid'"),
                "ocr": q("select count(*) from documents where owner='bid' and method!='text'"),
                "findings": q("select coalesce(sum(json_array_length(findings)),0) from documents where owner='bid'")}


@app.post("/api/inspect")
async def inspect_upload(file: UploadFile = File(...)):
    data = await file.read()
    did, _ = _ingest("inspect", 0, file.filename, data)
    return inspect_doc(did)


@app.get("/api/inspect/{did}")
def inspect_doc(did: int):
    d = store.doc(did)
    if not d:
        raise HTTPException(404, "Document not found")
    f = json.loads(d["fields"])
    idc = []
    for g in f.get("gstins", []):
        idc.append({"kind": "GSTIN"} | ids.check_gstin(g) | {"explain": ids.explain_gstin(g)})
    for p in f.get("pans", []):
        idc.append({"kind": "PAN"} | ids.check_pan(p))
    for u in f.get("udyams", []):
        idc.append({"kind": "Udyam"} | ids.check_udyam(u))
    return {"id": did, "filename": d["filename"], "doc_type": d["doc_type"], "label": docs.LABEL.get(d["doc_type"]),
            "confidence": d["confidence"], "method": d["method"], "pages": json.loads(d["pages"]), "layout": json.loads(d["layout"] or "[]"),
            "fields": f, "findings": json.loads(d["findings"] or "[]"), "steps": json.loads(d["steps"] or "[]"),
            "scores": json.loads(d["scores"] or "{}"), "meta": json.loads(d["meta"] or "{}"), "ids": idc, "sha256": d["sha256"]}


@app.get("/api/documents/{did}/page/{n}.png")
def page_png(did: int, n: int):
    d = store.doc(did)
    if not d or not Path(d["path"]).exists():
        raise HTTPException(404, "File not found")
    cache = Path(d["path"] + f".p{n}.png")
    if not cache.exists():
        try:
            png = extract.render_page(d["path"], n - 1)
        except Exception:
            raise HTTPException(404, "Page not found")
        tmp = cache.with_suffix(".tmp")
        tmp.write_bytes(png)
        tmp.replace(cache)
    return FileResponse(cache, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/tenders/{tid}/ask")
def ask(tid: int, q: str):
    td = store.docs_of("tender", tid)
    if not td:
        raise HTTPException(404, "Tender not found")
    words = {w for w in re.findall(r"[a-z0-9]{3,}", q.lower())} - {"what", "the", "and", "for", "does", "need", "how", "much", "which", "are", "there"}
    hits = []
    for pi, page in enumerate(td[0]["pages"]):
        paras = re.split(r"\n(?=\d\.\d{1,2}\s|Section)", page)
        for para in paras:
            low = para.lower()
            score = sum(2 if w in low.split() else 1 for w in words if w in low)
            if score:
                hits.append({"page": pi + 1, "text": " ".join(para.split())[:600], "score": score})
    hits.sort(key=lambda h: -h["score"])
    return {"question": q, "answers": hits[:3]}


# ------------------------------------------------------------------ API: bids
@app.post("/api/tenders/{tid}/bids")
async def submit_bid(tid: int, name: str = Form(...), contact: str = Form(""), mode: str = Form("submitted"),
                     files: list[UploadFile] = File(...)):
    if not store.tender(tid):
        raise HTTPException(404, "Tender not found")
    if not name.strip():
        raise HTTPException(422, "Enter the bidder's legal name.")
    status = "draft" if mode == "draft" else "submitted"
    bid_id = _create_bid(tid, name.strip(), contact.strip(), status)
    errors = []
    for f in files:
        try:
            _ingest("bid", bid_id, f.filename, await f.read())
        except HTTPException as e:
            errors.append(e.detail)
    store.log("vendor", "Pre-check started" if status == "draft" else "Bid submitted", tid, bid_id, f"{name}, {len(files) - len(errors)} documents")
    return {"id": bid_id, "errors": errors}


@app.post("/api/bids/{bid_id}/documents")
async def add_docs(bid_id: int, files: list[UploadFile] = File(...)):
    b = store.bid(bid_id)
    if not b:
        raise HTTPException(404, "Bid not found")
    errors = []
    for f in files:
        try:
            _ingest("bid", bid_id, f.filename, await f.read())
        except HTTPException as e:
            errors.append(e.detail)
    store.log("vendor", "Documents added", b["tender_id"], bid_id, ", ".join(f.filename for f in files))
    return {"errors": errors}


@app.delete("/api/documents/{did}")
def delete_doc(did: int):
    d = store.doc(did)
    if not d or d["owner"] != "bid":
        raise HTTPException(404, "Document not found")
    b = store.bid(d["owner_id"])
    if b and b["status"] == "submitted":
        raise HTTPException(409, "A submitted bid cannot be changed.")
    with store.db() as c:
        c.execute("delete from documents where id=?", (did,))
    store.log("vendor", "Document removed", b["tender_id"] if b else None, d["owner_id"], d["filename"])
    return {"ok": True}


@app.get("/api/bids/{bid_id}")
def get_bid(bid_id: int, view: str = "officer"):
    b = store.bid(bid_id)
    if not b:
        raise HTTPException(404, "Bid not found")
    if view == "officer" and b["status"] == "submitted":
        t, allb, _ = evaluate(b["tender_id"])
        out = [x for x in allb if x["id"] == bid_id]
    else:
        t, out, _ = evaluate(b["tender_id"], only_bid=bid_id, with_flags=view == "officer")
    if not out:
        raise HTTPException(404, "Bid not found")
    res = out[0]
    if view != "officer":
        res.pop("rank", None)
    return {"tender": {"id": t["id"], "title": t["title"], "info": t["info"]}, "bid": res}


@app.post("/api/bids/{bid_id}/submit")
def finalise(bid_id: int):
    b = store.bid(bid_id)
    if not b:
        raise HTTPException(404, "Bid not found")
    with store.db() as c:
        c.execute("update bids set status='submitted', submitted=? where id=?", (time.time(), bid_id))
    store.log("vendor", "Bid submitted after pre-check", b["tender_id"], bid_id, b["name"])
    return {"ok": True}


@app.post("/api/bids/{bid_id}/decision")
async def decide(bid_id: int, body: dict):
    b = store.bid(bid_id)
    if not b:
        raise HTTPException(404, "Bid not found")
    cid, status, note = body.get("criterion"), body.get("status"), (body.get("note") or "").strip()
    if status not in ("pass", "fail", "review", "auto"):
        raise HTTPException(422, "Status must be pass, fail, review or auto.")
    if status != "auto" and not note:
        raise HTTPException(422, "Write a reason for the decision; it goes into the audit trail.")
    dec = b["decisions"]
    if status == "auto":
        dec.pop(cid, None)
    else:
        dec[cid] = {"status": status, "note": note, "at": time.time()}
    with store.db() as c:
        c.execute("update bids set decisions=? where id=?", (json.dumps(dec), bid_id))
    store.log("officer", f"Decision on {cid}: {status}", b["tender_id"], bid_id, note or "returned to automatic result")
    return {"ok": True}


@app.get("/api/documents/{did}/file")
def doc_file(did: int):
    d = store.doc(did)
    if not d or not Path(d["path"]).exists():
        raise HTTPException(404, "File not found")
    return FileResponse(d["path"], filename=d["filename"], content_disposition_type="inline")


@app.get("/api/documents/{did}")
def doc_detail(did: int):
    d = store.doc(did)
    if not d:
        raise HTTPException(404, "Document not found")
    return inspect_doc(did)


@app.get("/api/audit")
def audit(tender_id: int | None = None):
    q, a = "select * from audit", ()
    if tender_id:
        q, a = q + " where tender_id=?", (tender_id,)
    with store.db() as c:
        rows = c.execute(q + " order by id desc limit 300", a).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/check-id")
async def check_id(body: dict):
    v = (body.get("value") or "").strip().upper()
    if ids.GSTIN_RE.fullmatch(v) or len(v) == 15:
        return {"kind": "GSTIN"} | ids.check_gstin(v)
    if v.startswith("UDYAM"):
        return {"kind": "Udyam"} | ids.check_udyam(v)
    return {"kind": "PAN"} | ids.check_pan(v)


@app.get("/api/samples")
def samples_list():
    out = {}
    for d in sorted((SAMPLES / "bidders").iterdir()):
        out[d.name] = [f.name for f in sorted(d.iterdir())]
    return {"tender": "tender_BUSB_ELEC_2026-27_014.pdf", "bidders": out,
            "names": {"sunrise": "Sunrise Electricals Private Limited", "deccan": "Deccan Lighting Solutions", "brightway": "Brightway Infra Projects LLP"}}


@app.get("/samples/{key}.zip")
def sample_zip(key: str):
    folder = SAMPLES / "bidders" / key
    if key == "tender":
        files = [SAMPLES / "tender_BUSB_ELEC_2026-27_014.pdf"]
    elif folder.is_dir():
        files = sorted(folder.iterdir())
    else:
        raise HTTPException(404, "No such sample")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.name)
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="bidsure-sample-{key}.zip"'})


@app.get("/samples/{key}/{name}")
def sample_file(key: str, name: str):
    p = (SAMPLES / "bidders" / key / name) if key != "tender" else SAMPLES / name
    if not p.resolve().is_relative_to(SAMPLES.resolve()) or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ------------------------------------------------------------------ printable report & letters
ICON = {"pass": "✓", "fail": "✕", "review": "!"}
WORD = {"pass": "Meets", "fail": "Does not meet", "review": "Needs review"}
CSS = """<style>
@page{size:A4;margin:16mm 14mm}body{font:10.5pt/1.5 'Segoe UI',Arial,sans-serif;color:#152238;margin:0}
.wrap{max-width:900px;margin:0 auto;padding:24px}h1{font-size:19pt;margin:0 0 2px}h2{font-size:13pt;margin:22px 0 6px;color:#0B5E5A}
.muted{color:#5b6779}.head{display:flex;justify-content:space-between;gap:16px;border-bottom:2px solid #152238;padding-bottom:10px;margin-bottom:14px}
table{border-collapse:collapse;width:100%;margin:6px 0 12px}th,td{border:1px solid #c9d1dc;padding:5px 7px;text-align:left;vertical-align:top;font-size:9.5pt}
th{background:#eef2f6}.pass{color:#127A4A;font-weight:600}.fail{color:#C4322B;font-weight:600}.review{color:#9a6512;font-weight:600}
.flag{border-left:4px solid #C4322B;background:#fdf1f0;padding:8px 10px;margin:6px 0}.sig{margin-top:40px;display:flex;justify-content:space-between}
.btn{position:fixed;right:18px;top:14px;background:#0B7A75;color:#fff;border:0;padding:9px 14px;border-radius:8px;font:600 13px sans-serif;cursor:pointer}
@media print{.btn{display:none}.wrap{padding:0}}</style>"""


def _fmt_date(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%d-%m-%Y")
    except Exception:
        return iso or "–"


@app.get("/report/{tid}", response_class=HTMLResponse)
def report(tid: int):
    t, out, flags = evaluate(tid)
    i = t["info"]
    rows = "".join(f"<tr><td>{b['rank']}</td><td><b>{E(b['name'])}</b></td><td>{b['passed']}/{b['total']}</td><td>{b['score']}%</td>"
                   f"<td class='{'pass' if b['verdict'] == 'Qualified' else 'fail' if b['verdict'] == 'Not qualified' else 'review'}'>{b['verdict']}</td></tr>" for b in out)
    head = "".join(f"<th>{E(c['clause'])} {E(c['label'])}</th>" for c in t["criteria"])
    matrix = "".join("<tr><td><b>" + E(b["name"]) + "</b></td>" + "".join(
        f"<td class='{r['status']}'>{ICON[r['status']]} {WORD[r['status']]}</td>" for r in b["results"]) + "</tr>" for b in out)
    detail = ""
    for b in out:
        detail += f"<h2>{b['rank']}. {E(b['name'])} — {b['verdict']}</h2><p class='muted'>GSTIN {E(b['identity'].get('gstin') or '–')} · PAN {E(b['identity'].get('pan') or '–')} · {len(b['docs'])} documents</p><table><tr><th>Clause</th><th>Requirement</th><th>Result</th><th>Finding and evidence</th></tr>"
        for r in b["results"]:
            evs = "<br>".join(f"<span class='muted'>{E(e['doc'])}, p.{e['page']}{': “' + E(e['quote'][:120]) + '”' if e['quote'] else ''}</span>" for e in r["evidence"])
            note = f"<br><i>Officer: {E(r['officer_note'])}</i>" if r.get("officer_note") else ""
            detail += f"<tr><td>{E(r['clause'])}</td><td>{E(r['label'])}</td><td class='{r['status']}'>{ICON[r['status']]} {WORD[r['status']]}</td><td>{E(r['detail'])}<br>{evs}{note}</td></tr>"
        detail += "</table>"
    fl = "".join(f"<div class='flag'>{E(f['message'])}</div>" for f in flags) or "<p>No common contacts, identifiers or files were found between bidders.</p>"
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Evaluation report {E(i.get('tender_no') or '')}</title>{CSS}</head><body>
<button class='btn' onclick='print()'>Print / Save as PDF</button><div class='wrap'>
<div class='head'><div><h1>Technical evaluation report</h1><div>{E(i.get('issuer') or '')}</div><div class='muted'>Tender {E(i.get('tender_no') or '–')} · {E(t['title'])}</div></div>
<div class='muted' style='text-align:right'>Prepared with BidSure<br>{datetime.now():%d-%m-%Y %H:%M}<br>Bid due {_fmt_date(i.get('due_date'))}</div></div>
<p>Estimated cost {rules.money(i.get('estimated_cost'))}; EMD {rules.money(i.get('emd'))}. {len(out)} bids were checked against {len(t['criteria'])} eligibility rules read from the tender document. Every result below cites the document and page it is based on. Results marked “Needs review” must be decided by the evaluation committee.</p>
<h2>Summary and ranking</h2><table><tr><th>Rank</th><th>Bidder</th><th>Rules met</th><th>Score</th><th>Result</th></tr>{rows}</table>
<h2>Compliance matrix</h2><div style='overflow-x:auto'><table><tr><th>Bidder</th>{head}</tr>{matrix}</table></div>
<h2>Risk flags across bids</h2>{fl}{detail}
<div class='sig'><div>Member, evaluation committee<br><br>______________________</div><div>Chairperson, evaluation committee<br><br>______________________</div></div>
<p class='muted' style='margin-top:30px;font-size:8.5pt'>BidSure is a decision-support tool. Automatic results are based on the documents uploaded and must be confirmed by the committee. Sample data is fictional.</p></div></body></html>"""


@app.get("/letter/{bid_id}", response_class=HTMLResponse)
def letter(bid_id: int):
    b = store.bid(bid_id)
    if not b:
        raise HTTPException(404, "Bid not found")
    t, out, _ = evaluate(b["tender_id"], only_bid=bid_id)
    r = out[0]
    i = t["info"]
    issues = [x for x in r["results"] if x["status"] != "pass"]
    items = "".join(f"<li><b>Clause {E(x['clause'])} – {E(x['label'])}.</b> {E(x['detail'])}" + (f" <i>Please: {E(x['fix'])}</i>" if x.get("fix") else "") + "</li>" for x in issues)
    body = (f"<p>On examination of your bid, the following points need your clarification or additional documents:</p><ol>{items}</ol>"
            "<p>Please submit your reply with supporting documents within <b>5 working days</b> of this letter. No change in price or substance of the bid will be permitted. If no reply is received, the bid will be evaluated on the documents already submitted.</p>") if issues else \
           "<p>On examination, your bid meets all eligibility criteria of the tender. No clarification is required at this stage.</p>"
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Clarification letter – {E(b['name'])}</title>{CSS}</head><body>
<button class='btn' onclick='print()'>Print / Save as PDF</button><div class='wrap'>
<div class='head'><div><h1 style='font-size:15pt'>{E(i.get('issuer') or '')}</h1></div><div class='muted'>{datetime.now():%d-%m-%Y}</div></div>
<p>No. {E(i.get('tender_no') or '')}/CL/{bid_id:03d}</p><p>To,<br><b>{E(b['name'])}</b><br>{E(b['contact'] or '')}</p>
<p><b>Subject:</b> Request for clarification – Tender {E(i.get('tender_no') or '')}, {E(t['title'])}</p><p>Sir/Madam,</p>{body}
<div class='sig'><div></div><div>Yours faithfully,<br><br><br>Tender Inviting Authority</div></div>
<p class='muted' style='margin-top:30px;font-size:8.5pt'>Draft prepared with BidSure for the officer's review. Sample data is fictional.</p></div></body></html>"""


@app.exception_handler(HTTPException)
async def http_err(_, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
