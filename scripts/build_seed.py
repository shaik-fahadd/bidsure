"""Run at image build time: loads the sample tender and bids and draws every page,
so the server starts with a ready database instead of re-reading 26 documents."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import main, store  # noqa: E402

store.init()
if not store.tenders():
    main.seed_sample()
main.prerender()
print("seeded:", store.tenders()[0]["title"], "bids:", store.tenders()[0]["bids"])
