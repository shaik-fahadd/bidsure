"""Automated tests for the BidSure engine (run: python -m pytest -q)."""
import glob
import os

import pytest

from app import docs, extract, forensics, ids, rules

ROOT = os.path.dirname(os.path.dirname(__file__))
S = os.path.join(ROOT, "samples")


# ---------------- identity numbers
@pytest.mark.parametrize("g", ["27AAPFU0939F1ZV", "29AAGCB7383J1Z4"])
def test_real_gstin_format_passes(g):
    assert ids.check_gstin(g)["valid"]


def test_gstin_wrong_check_digit():
    r = ids.check_gstin("29AARFB2209Q1ZX")
    assert not r["valid"] and any("heck" in p for p in r["problems"])


def test_gstin_explain_matches_check():
    e = ids.explain_gstin("27AAPFU0939F1ZV")
    assert e["expected"] == "V" and e["ok"]


def test_make_gstin_roundtrip():
    g = ids.make_gstin("29", "AAKCS4821M")
    assert ids.check_gstin(g)["valid"] and g[2:12] == "AAKCS4821M"


@pytest.mark.parametrize("p,ok", [("AAKCS4821M", True), ("AAKZS4821M", False), ("AAKCS482M", False)])
def test_pan(p, ok):
    assert ids.check_pan(p)["valid"] is ok


def test_udyam():
    assert ids.check_udyam("UDYAM-KR-04-0031872")["valid"]
    assert not ids.check_udyam("UDYAM-XX-04-0031872")["valid"]


# ---------------- reading and recognising
def _read(path):
    return extract.read_file(path, open(path, "rb").read())


def test_watermark_removed_from_text():
    r = _read(os.path.join(S, "bidders/deccan/01_GST_registration.pdf"))
    assert "DEMONSTRATION" not in "\n".join(r["pages"])


@pytest.mark.skipif(not extract.HAS_OCR, reason="tesseract not installed")
def test_ocr_reads_scanned_turnover():
    r = _read(os.path.join(S, "bidders/sunrise/04_CA_turnover_certificate.png"))
    f = docs.fields("turnover", r["pages"])
    assert r["method"] == "ocr" and len(f["turnover"]) == 3


@pytest.mark.parametrize("name,kind", [("01_GST_registration.pdf", "gst"), ("02_PAN_details.pdf", "pan"), ("06_ISO_9001_certificate.pdf", "iso"),
                                       ("05_Work_order_and_completion.pdf", "work"), ("10_Local_content_certificate.pdf", "local")])
def test_classifier(name, kind):
    r = _read(os.path.join(S, "bidders/deccan", name))
    assert docs.classify("\n".join(r["pages"]), name)[0] == kind


def test_money_parsing():
    assert docs.to_rupees("1.50", "crore") == 15_000_000
    assert docs.to_rupees("4,80,000", None) == 480_000


# ---------------- tender rules
@pytest.fixture(scope="module")
def tender():
    return rules.parse_tender(_read(os.path.join(S, "tender_BUSB_ELEC_2026-27_014.pdf"))["pages"])


def test_tender_rules_extracted(tender):
    kinds = [c["kind"] for c in tender["criteria"]]
    assert len(kinds) == 11 and {"turnover", "experience", "iso", "emd", "local", "collusion"} <= set(kinds)
    t = next(c for c in tender["criteria"] if c["kind"] == "turnover")
    assert t["params"]["min_avg"] == 15_000_000


def test_tender_info(tender):
    assert tender["info"]["emd"] == 480_000 and tender["info"]["due_date"] == "2026-12-20"


# ---------------- end-to-end verdicts
@pytest.fixture(scope="module")
def bids():
    out = []
    for key in ["sunrise", "deccan", "brightway"]:
        ds = []
        for i, fp in enumerate(sorted(glob.glob(os.path.join(S, "bidders", key, "*")))):
            r = _read(fp)
            dt, _ = docs.classify("\n".join(r["pages"]), os.path.basename(fp))
            ds.append({"id": f"{key}{i}", "filename": os.path.basename(fp), "doc_type": dt, "pages": r["pages"], "layout": r["layout"],
                       "fields": docs.fields(dt, r["pages"]), "sha256": r["sha256"], "findings": forensics.check(r)})
        out.append({"id": key, "name": key, "docs": ds})
    return out


def _verdict(tender, bids, key):
    fl = rules.cross_flags(bids)
    b = next(x for x in bids if x["id"] == key)
    return rules.verify_bid(tender, b["docs"], flags=[f for f in fl if key in f["bids"]])


def test_sunrise_qualifies(tender, bids):
    v = _verdict(tender, bids, "sunrise")
    assert v["verdict"] == "Qualified" and v["risk"]["level"] == "Low"


def test_deccan_fails_turnover_and_iso(tender, bids):
    v = _verdict(tender, bids, "deccan")
    fails = {r["kind"] for r in v["results"] if r["status"] == "fail"}
    assert v["verdict"] == "Not qualified" and fails == {"turnover", "iso"}


def test_brightway_problems(tender, bids):
    v = _verdict(tender, bids, "brightway")
    fails = {r["kind"] for r in v["results"] if r["status"] == "fail"}
    assert {"gst", "pan", "experience", "oem"} <= fails and v["risk"]["level"] == "High"


def test_edited_gstin_font_detected(bids):
    b = next(x for x in bids if x["id"] == "brightway")
    titles = [f["title"] for d in b["docs"] for f in d["findings"]]
    assert "Value in a different font" in titles and "Saved by an editing tool" in titles


def test_collusion_shared_phone(bids):
    fl = rules.cross_flags(bids)
    assert any(f["kind"] == "phone number" and set(f["bids"]) == {"deccan", "brightway"} for f in fl)


def test_evidence_has_page_box(tender, bids):
    v = _verdict(tender, bids, "deccan")
    r = next(r for r in v["results"] if r["kind"] == "turnover")
    assert r["evidence"] and r["evidence"][0]["bbox"] is not None


def test_threshold_change_flips_result(tender, bids):
    import copy
    t = copy.deepcopy(tender)
    next(c for c in t["criteria"] if c["kind"] == "turnover")["params"]["min_avg"] = 12_000_000
    b = next(x for x in bids if x["id"] == "deccan")
    r = next(r for r in rules.verify_bid(t, b["docs"])["results"] if r["kind"] == "turnover")
    assert r["status"] == "pass"
