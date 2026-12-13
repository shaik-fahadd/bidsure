"""Document forensics: signs that a certificate may have been edited after it was issued.

These are warnings for the evaluator, never automatic rejections:
  * a key value (GSTIN, PAN, amount, date) set in a different font from the rest of the page
  * the file was last saved by an online PDF editor or an image editor
  * the PDF was modified long after it was created
  * a scan so unclear that the OCR is unreliable
  * the same file submitted by two different bidders (checked across bids elsewhere)"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime

from . import ids

EDITORS = ["ilovepdf", "smallpdf", "sejda", "pdfescape", "photoshop", "gimp", "canva", "pdf-xchange", "foxit phantom", "pdfelement", "inkscape", "paint", "picsart", "snapseed"]
KEY_RE = re.compile(r"(" + ids.GSTIN_RE.pattern + r"|" + ids.PAN_RE.pattern + r"|Rs\.?\s*[\d,]{4,}|\d{2}-\d{2}-\d{4}|UDYAM-[A-Z]{2}-\d{2}-\d{7})")


def _pdf_date(s: str | None):
    m = re.search(r"D:(\d{14})", s or "")
    return datetime.strptime(m.group(1), "%Y%m%d%H%M%S") if m else None


def check(doc: dict) -> list[dict]:
    """doc: {filename, layout, meta, method}. Returns [{level, title, detail, page, bbox}]."""
    out = []
    meta = doc.get("meta") or {}
    tool = " ".join(str(meta.get(k, "")) for k in ("Producer", "Creator", "Software")).lower()
    hit = next((e for e in EDITORS if e in tool), None)
    if hit:
        out.append({"level": "warn", "title": "Saved by an editing tool",
                    "detail": f"The file was last produced by “{meta.get('Producer') or meta.get('Creator') or meta.get('Software')}”. Certificates are normally downloaded from the issuing portal, not edited.",
                    "page": None, "bbox": None})
    c, m = _pdf_date(meta.get("CreationDate")), _pdf_date(meta.get("ModDate"))
    if c and m and (m - c).days >= 2:
        out.append({"level": "info", "title": "Modified after creation", "detail": f"Created {c:%d-%m-%Y}, last modified {m:%d-%m-%Y}.", "page": None, "bbox": None})
    for pi, lines in enumerate(doc.get("layout") or []):
        body = Counter()
        for l in lines:
            for f, n in (l.get("fonts") or {}).items():
                body[f] += n
        if body:
            main_font = body.most_common(1)[0][0]
            total = sum(body.values())
            for l in lines:
                for w in l.get("words") or []:
                    if not w.get("f") or not KEY_RE.fullmatch(w["t"].strip(".,:;")):
                        continue
                    share = body[w["f"]] / total
                    line_fonts = {x.get("f") for x in l["words"] if x.get("f")}
                    if w["f"] != main_font and share < 0.12 and len(line_fonts) > 1:
                        out.append({"level": "alert", "title": "Value in a different font",
                                    "detail": f"“{w['t']}” is set in {w['f']} while the rest of the line and page use {main_font}. A value pasted over an original certificate often looks like this.",
                                    "page": pi + 1, "bbox": w["b"]})
        confs = [l["conf"] for l in lines if l.get("conf") is not None]
        if confs and sum(confs) / len(confs) < 60:
            out.append({"level": "warn", "title": "Unclear scan", "detail": f"OCR confidence on page {pi + 1} is only {sum(confs) / len(confs):.0f}%. Ask for a clearer copy before relying on its figures.",
                        "page": pi + 1, "bbox": None})
    return out


def find_bbox(layout: list | None, page: int, needle: str):
    """Box of the line on page (1-based) that contains needle."""
    if not layout or not needle or page < 1 or page > len(layout):
        return None
    n = needle.strip().lower()
    for l in layout[page - 1]:
        if n in l["text"].lower() or l["text"].lower() in n and len(l["text"]) > 8:
            return l["bbox"]
    return None
