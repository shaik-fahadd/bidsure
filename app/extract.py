"""Reads uploaded files: digital PDFs through their text layer, scans and photos with OCR.

Besides plain text, every page keeps a layout: each line with its position on the page
(0-1 coordinates), the fonts used on it and, for OCR, the recognition confidence. The
layout is what lets the app draw a box around the evidence on the real page and spot a
value typed in a different font from the rest of the certificate."""
from __future__ import annotations

import hashlib
import io
import logging
import re
import shutil
import threading
import time
from collections import Counter

log = logging.getLogger("bidsure.extract")

try:
    import pytesseract
    HAS_OCR = shutil.which("tesseract") is not None
except Exception:  # noqa: BLE001
    HAS_OCR = False

# pdfium (used to draw pages and to rasterise scanned PDFs) is not thread-safe:
# every call into it goes through this lock, or the server can crash with SIGSEGV.
PDFIUM_LOCK = threading.Lock()

WATERMARK = re.compile(r"SAMPLE\s*-\s*FOR DEMONSTRATION ONLY")


def _keep(o):
    return o.get("object_type") != "char" or (o.get("upright", True) and o.get("size", 10) < 30)


def _pdf_lines(page) -> list[dict]:
    W, H = float(page.width), float(page.height)
    words = page.filter(_keep).extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False, use_text_flow=True)
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0]["top"] - w["top"]) < 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    out = []
    for r in rows:
        r.sort(key=lambda w: w["x0"])
        text = " ".join(w["text"] for w in r)
        if len(text.strip()) <= 1 or WATERMARK.search(text):
            continue
        fonts = Counter()
        for w in r:
            fonts[w["fontname"].split("+")[-1]] += len(w["text"])
        out.append({"text": text, "bbox": [min(w["x0"] for w in r) / W, min(w["top"] for w in r) / H, max(w["x1"] for w in r) / W, max(w["bottom"] for w in r) / H],
                    "fonts": dict(fonts), "size": round(sum(w["size"] for w in r) / len(r), 1),
                    "words": [{"t": w["text"], "b": [w["x0"] / W, w["top"] / H, w["x1"] / W, w["bottom"] / H], "f": w["fontname"].split("+")[-1]} for w in r]})
    return out


def _ocr_lines(img) -> list[dict]:
    if not HAS_OCR:
        return []
    try:
        g = img.convert("L")
        d = pytesseract.image_to_data(g, config="--psm 4", output_type=pytesseract.Output.DICT)
    except Exception as e:  # noqa: BLE001
        log.warning("OCR failed: %s", e)
        return []
    W, H = img.size
    groups: dict[tuple, list[int]] = {}
    for i, t in enumerate(d["text"]):
        if t.strip() and float(d["conf"][i]) >= 0:
            groups.setdefault((d["block_num"][i], d["par_num"][i], d["line_num"][i]), []).append(i)
    out = []
    for idx in groups.values():
        text = " ".join(d["text"][i] for i in idx)
        if len(text.strip()) <= 1 or WATERMARK.search(text):
            continue
        x0 = min(d["left"][i] for i in idx); y0 = min(d["top"][i] for i in idx)
        x1 = max(d["left"][i] + d["width"][i] for i in idx); y1 = max(d["top"][i] + d["height"][i] for i in idx)
        conf = sum(float(d["conf"][i]) for i in idx) / len(idx)
        out.append({"text": text, "bbox": [x0 / W, y0 / H, x1 / W, y1 / H], "conf": round(conf, 1), "fonts": {}, "size": None,
                    "words": [{"t": d["text"][i], "b": [d["left"][i] / W, d["top"][i] / H, (d["left"][i] + d["width"][i]) / W, (d["top"][i] + d["height"][i]) / H], "c": float(d["conf"][i])} for i in idx]})
    out.sort(key=lambda l: (round(l["bbox"][1], 3), l["bbox"][0]))
    return out


def _text(lines):
    return "\n".join(l["text"] for l in lines).replace(" ", " ").strip()


def read_file(name: str, data: bytes) -> dict:
    """Returns {pages, layout, method, sha256, meta, steps, kind}."""
    t0 = time.perf_counter()
    steps = []
    sha = hashlib.sha256(data).hexdigest()
    steps.append({"step": "Fingerprint", "ms": round((time.perf_counter() - t0) * 1000, 1), "detail": f"SHA-256 {sha[:16]}…, {len(data) / 1024:.0f} KB"})
    meta: dict = {}
    layout: list[list[dict]] = []
    method = "text"
    kind = "pdf"
    if name.lower().endswith(".pdf") or data[:4] == b"%PDF":
        import pdfplumber
        t1 = time.perf_counter()
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            meta = {k: str(v) for k, v in (pdf.metadata or {}).items() if k in ("Producer", "Creator", "CreationDate", "ModDate", "Title", "Author")}
            n_ocr = 0
            for p in pdf.pages[:40]:
                lines = _pdf_lines(p)
                if len(_text(lines)) < 20 and HAS_OCR:
                    with PDFIUM_LOCK:
                        img = p.to_image(resolution=200).original
                    lines = _ocr_lines(img)
                    n_ocr += 1
                layout.append(lines)
            method = "ocr" if n_ocr and n_ocr == len(layout) else "text+ocr" if n_ocr else "text"
        steps.append({"step": "Read PDF text layer" if method == "text" else "Read PDF and OCR scanned pages", "ms": round((time.perf_counter() - t1) * 1000, 1),
                      "detail": f"{len(layout)} page(s), {sum(len(l) for l in layout)} lines" + (f", {n_ocr} page(s) by OCR" if n_ocr else "")})
    else:
        from PIL import Image, ImageOps
        kind = "image"
        t1 = time.perf_counter()
        im = Image.open(io.BytesIO(data))
        exif = {}
        try:
            ex = im.getexif()
            exif = {"Software": str(ex.get(305, "")), "DateTime": str(ex.get(306, ""))}
        except Exception:  # noqa: BLE001
            pass
        meta = {k: v for k, v in exif.items() if v}
        im = ImageOps.exif_transpose(im)
        layout = [_ocr_lines(im)]
        method = "ocr" if HAS_OCR else "none"
        confs = [l["conf"] for l in layout[0] if l.get("conf") is not None]
        steps.append({"step": "OCR (Tesseract)", "ms": round((time.perf_counter() - t1) * 1000, 1),
                      "detail": f"{im.size[0]}×{im.size[1]} px image, {len(layout[0])} lines" + (f", mean confidence {sum(confs) / len(confs):.0f}%" if confs else "")})
    pages = [_text(l) for l in layout]
    return {"pages": pages, "layout": layout, "method": method, "sha256": sha, "meta": meta, "steps": steps, "kind": kind}


def render_page(path: str, n: int, width: int = 1000) -> bytes:
    """PNG of page n (0-based) of a stored file."""
    from PIL import Image, ImageOps
    buf = io.BytesIO()
    with open(path, "rb") as f:
        head = f.read(4)
    if head == b"%PDF":
        import pypdfium2 as pdfium
        with PDFIUM_LOCK:
            doc = pdfium.PdfDocument(path)
            try:
                pg = doc[n]
                img = pg.render(scale=width / pg.get_width()).to_pil()
                pg.close()
            finally:
                doc.close()
    else:
        img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        img.thumbnail((width, width * 2))
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
