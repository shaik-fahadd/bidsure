"""API tests through FastAPI's test client."""
import os
import tempfile
import time

os.environ["BIDSURE_DATA"] = tempfile.mkdtemp()
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def _client():
    c = TestClient(app)
    c.__enter__()
    for _ in range(120):
        t = c.get("/api/tenders").json()
        if t and t[0]["bids"] == 3:
            break
        time.sleep(1)
    return c


c = _client()


def test_pages_load():
    for u in ["/", "/officer", "/vendor", "/how", "/healthz"]:
        assert c.get(u).status_code == 200


def test_evaluation_ranking():
    ev = c.get("/api/tenders/1/evaluation").json()
    assert [b["verdict"] for b in ev["bids"]] == ["Qualified", "Not qualified", "Not qualified"]
    assert ev["stats"]["documents"] == 26


def test_simulate_does_not_save():
    r = c.post("/api/tenders/1/simulate", json={"params": {"C3": {"min_avg": 1}}}).json()
    assert r["bids"]
    ev = c.get("/api/tenders/1").json()
    assert next(x for x in ev["criteria"] if x["id"] == "C3")["params"]["min_avg"] == 15_000_000


def test_officer_override_needs_reason():
    assert c.post("/api/bids/2/decision", json={"criterion": "C5", "status": "pass", "note": ""}).status_code == 422
    assert c.post("/api/bids/2/decision", json={"criterion": "C5", "status": "pass", "note": "Renewed certificate seen"}).status_code == 200
    c.post("/api/bids/2/decision", json={"criterion": "C5", "status": "auto"})


def test_reject_bad_upload():
    r = c.post("/api/tenders/1/bids", data={"name": "X", "mode": "draft"}, files=[("files", ("a.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 200 and r.json()["errors"]


def test_page_image_and_report():
    assert c.get("/api/documents/2/page/1.png").headers["content-type"] == "image/png"
    assert "Technical evaluation report" in c.get("/report/1").text
    assert c.get("/api/tenders/1/export.csv").text.startswith("Rank,")


def test_live_stream_events():
    with c.stream("GET", "/api/tenders/1/run") as s:
        lines = [line for line in s.iter_lines() if line.startswith("data:")]
    assert any('"type": "done"' in x for x in lines) and sum('"type": "doc"' in x for x in lines) == 26
