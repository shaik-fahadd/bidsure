"""SQLite storage: tenders, bids, documents, officer decisions and the audit trail."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DATA = Path(os.environ.get("BIDSURE_DATA", Path(__file__).resolve().parent.parent / "data"))
FILES = DATA / "files"
DB = DATA / "bidsure.db"

SCHEMA = """
create table if not exists tenders(id integer primary key, title text, info text, criteria text, created real);
create table if not exists bids(id integer primary key, tender_id integer, name text, contact text, status text,
  created real, submitted real, decisions text default '{}');
create table if not exists documents(id integer primary key, owner text, owner_id integer, filename text, path text,
  doc_type text, confidence real, method text, pages text, fields text, sha256 text, meta text, created real,
  layout text, findings text, steps text, scores text);
create table if not exists audit(id integer primary key, ts real, actor text, action text, tender_id integer, bid_id integer, detail text);
"""


def init():
    FILES.mkdir(parents=True, exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)


@contextmanager
def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def log(actor, action, tender_id=None, bid_id=None, detail=""):
    with db() as c:
        c.execute("insert into audit(ts,actor,action,tender_id,bid_id,detail) values(?,?,?,?,?,?)",
                  (time.time(), actor, action, tender_id, bid_id, detail))


def J(v):
    return json.loads(v) if v else None


def tender(tid):
    with db() as c:
        r = c.execute("select * from tenders where id=?", (tid,)).fetchone()
    if not r:
        return None
    return {"id": r["id"], "title": r["title"], "info": J(r["info"]), "criteria": J(r["criteria"]), "created": r["created"]}


def tenders():
    with db() as c:
        rows = c.execute("select t.*, (select count(*) from bids b where b.tender_id=t.id and b.status='submitted') n from tenders t order by id desc").fetchall()
    return [{"id": r["id"], "title": r["title"], "info": J(r["info"]), "bids": r["n"], "rules": len(J(r["criteria"]) or [])} for r in rows]


def save_doc(owner, owner_id, filename, path, rd, doc_type, conf, fields, findings=None, scores=None):
    with db() as c:
        cur = c.execute("insert into documents(owner,owner_id,filename,path,doc_type,confidence,method,pages,fields,sha256,meta,created,layout,findings,steps,scores) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (owner, owner_id, filename, str(path), doc_type, conf, rd["method"], json.dumps(rd["pages"]), json.dumps(fields),
                         rd["sha256"], json.dumps(rd.get("meta") or {}), time.time(), json.dumps(rd.get("layout") or []),
                         json.dumps(findings or []), json.dumps(rd.get("steps") or []), json.dumps(scores or {})))
        return cur.lastrowid


def docs_of(owner, owner_id):
    with db() as c:
        rows = c.execute("select * from documents where owner=? and owner_id=? order by filename", (owner, owner_id)).fetchall()
    return [{"id": r["id"], "filename": r["filename"], "path": r["path"], "doc_type": r["doc_type"], "confidence": r["confidence"],
             "method": r["method"], "pages": J(r["pages"]), "fields": J(r["fields"]), "sha256": r["sha256"], "meta": J(r["meta"]),
             "layout": J(r["layout"]), "findings": J(r["findings"]) or [], "steps": J(r["steps"]) or [], "scores": J(r["scores"]) or {}} for r in rows]


def doc(did):
    with db() as c:
        r = c.execute("select * from documents where id=?", (did,)).fetchone()
    return dict(r) if r else None


def bids_of(tid, include_drafts=False):
    q = "select * from bids where tender_id=?" + ("" if include_drafts else " and status='submitted'") + " order by id"
    with db() as c:
        rows = c.execute(q, (tid,)).fetchall()
    return [dict(r) | {"decisions": J(r["decisions"]) or {}} for r in rows]


def bid(bid_id):
    with db() as c:
        r = c.execute("select * from bids where id=?", (bid_id,)).fetchone()
    return dict(r) | {"decisions": J(r["decisions"]) or {}} if r else None
