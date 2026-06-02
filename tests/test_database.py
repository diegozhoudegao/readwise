import pytest, sqlite3, os, tempfile, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.database import Database

@pytest.fixture
def db():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    fname = f.name
    f.close()
    os.unlink(fname)
    d = Database(fname)
    d.init()
    yield d
    try:
        os.unlink(fname)
    except PermissionError:
        pass  # Windows: SQLite may briefly retain file lock

def test_init_creates_tables(db: Database):
    con = db._get_conn()
    cur = con.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = {r[0] for r in cur.fetchall()}
    assert "sync_state" in tables
    assert "card_hashes" in tables
    assert "operation_log" in tables
    assert "config" in tables

def test_get_set_config(db: Database):
    db.set_config("OPENAI_API_KEY", "sk-test")
    assert db.get_config("OPENAI_API_KEY") == "sk-test"
    assert db.get_config("MISSING") is None

def test_record_sync_state(db: Database):
    db.record_sync(12345, cards_created=10)
    state = db.get_sync_state()
    assert state["last_synced_highlight_id"] == 12345
    assert state["total_cards_created"] == 10

def test_highlight_hash_dedup(db: Database):
    h = db.hash_highlight("hello world")
    assert db.is_highlight_processed(h) is False
    db.mark_highlight_processed(h, anki_card_id=1)
    assert db.is_highlight_processed(h) is True

def test_operation_log(db: Database):
    db.log_operation("sync", "Test Book", 5, "success")
    logs = db.get_recent_logs(limit=1)
    assert len(logs) == 1
    assert logs[0]["operation"] == "sync"
    assert logs[0]["cards_created"] == 5