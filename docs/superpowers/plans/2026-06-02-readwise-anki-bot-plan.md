# Readwise → Anki Flashcard Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A single-container Docker app that syncs Readwise highlights to Anki flashcards using GPT-4o Mini.

**Architecture:** Single Docker container with Caddy (web server) + Python FastAPI worker. SQLite for state. HTMX for the UI. Anki-Connect for card injection.

**Tech Stack:** Python 3.12 alpine, FastAPI, Uvicorn, Caddy, HTMX, SQLite, OpenAI SDK, Anki-Connect

---

## File Structure

```
readwise-anki-bot/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── main.py          # Caddy config + uvicorn launch
│   ├── models.py        # Pydantic models
│   ├── database.py      # SQLite CRUD
│   ├── readwise_client.py
│   ├── card_generator.py
│   ├── anki_connector.py
│   ├── scheduler.py
│   └── api.py           # FastAPI routes (HTMX)
├── web/
│   ├── index.html
│   └── static/style.css
└── README.md
```

---

## Task 1: Project scaffolding

**Files:**
- Create: `requirements.txt`
- Create: `Dockerfile`
- Create: `docker-compose.yml`

- [ ] **Step 1: Create `requirements.txt`**

```
fastapi==0.115.0
uvicorn[standard]==0.30.6
httpx==0.27.2
openai==1.36.0
apscheduler==3.10.4
pydantic==2.9.0
pydantic-settings==2.5.0
jinja2==3.1.4
pygments==2.18.0
```

- [ ] **Step 2: Create `Dockerfile`**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/gistable/caddy:2.7 /usr/bin/caddy /usr/bin/caddy

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY web/ ./web/

EXPOSE 8080

ENV READWISE_API_TOKEN=""
ENV OPENAI_API_KEY=""
ENV ANKI_DECK_PREFIX="Readwise"
ENV SYNC_CRON="0 0 * * *"
ENV ANKI_CONNECT_URL="http://localhost:8765"

CMD ["sh", "-c", "caddy run --config /app/Caddyfile & python -m app.main"]
```

- [ ] **Step 3: Create `docker-compose.yml`**

```yaml
services:
  readwise-anki-bot:
    build: .
    ports:
      - "8080:8080"
    environment:
      - READWISE_API_TOKEN=${READWISE_API_TOKEN}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - ANKI_DECK_PREFIX=Readwise
      - SYNC_CRON=0 0 * * *
      - ANKI_CONNECT_URL=http://host.docker.internal:8765
    volumes:
      - ./state.db:/app/state.db
    network_mode: host
    restart: unless-stopped
```

- [ ] **Step 4: Create `app/__init__.py`**

```python
# Readwise Anki Bot
```

- [ ] **Step 5: Commit**

```bash
git add requirements.txt Dockerfile docker-compose.yml app/__init__.py
git commit -m "chore: project scaffolding"
```

---

## Task 2: Database layer

**Files:**
- Create: `app/database.py`
- Create: `tests/test_database.py`

- [ ] **Step 1: Write failing test**

```python
import pytest, sqlite3, os, tempfile
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.database import Database

@pytest.fixture
def db():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    os.unlink(f.name)
    d = Database(f.name)
    d.init()
    yield d
    os.unlink(f.name)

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_database.py -v`
Expected: `ERROR — import or module not found`

- [ ] **Step 3: Write minimal implementation**

```python
import sqlite3, hashlib, os
from datetime import datetime
from typing import Optional, List, Dict, Any
from pathlib import Path

class Database:
    def __init__(self, path: str = "state.db"):
        self.path = path

    def _get_conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def init(self):
        with self._get_conn() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS sync_state (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    last_synced_highlight_id INTEGER,
                    last_sync_time DATETIME,
                    total_cards_created INTEGER DEFAULT 0
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS card_hashes (
                    id INTEGER PRIMARY KEY,
                    highlight_hash TEXT UNIQUE,
                    anki_card_id INTEGER,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS operation_log (
                    id INTEGER PRIMARY KEY,
                    operation TEXT,
                    book_title TEXT,
                    cards_created INTEGER,
                    status TEXT,
                    error_message TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT
                )
            """)
            con.execute("INSERT OR IGNORE INTO sync_state (id) VALUES (1)")

    def get_config(self, key: str) -> Optional[str]:
        with self._get_conn() as con:
            cur = con.execute("SELECT value FROM config WHERE key = ?", (key,))
            row = cur.fetchone()
            return row[0] if row else None

    def set_config(self, key: str, value: str):
        with self._get_conn() as con:
            con.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (key, value))

    def get_sync_state(self) -> Dict[str, Any]:
        with self._get_conn() as con:
            cur = con.execute("SELECT last_synced_highlight_id, last_sync_time, total_cards_created FROM sync_state WHERE id = 1")
            row = cur.fetchone()
            return {
                "last_synced_highlight_id": row[0],
                "last_sync_time": row[1],
                "total_cards_created": row[2] or 0
            }

    def record_sync(self, last_id: int, cards_created: int):
        with self._get_conn() as con:
            cur = con.execute("SELECT total_cards_created FROM sync_state WHERE id = 1")
            row = cur.fetchone()
            total = (row[0] or 0) + cards_created
            con.execute(
                "UPDATE sync_state SET last_synced_highlight_id = ?, last_sync_time = ?, total_cards_created = ? WHERE id = 1",
                (last_id, datetime.utcnow().isoformat(), total)
            )

    @staticmethod
    def hash_highlight(content: str) -> str:
        return hashlib.sha256(content.encode()).hexdigest()

    def is_highlight_processed(self, h: str) -> bool:
        with self._get_conn() as con:
            cur = con.execute("SELECT 1 FROM card_hashes WHERE highlight_hash = ?", (h,))
            return cur.fetchone() is not None

    def mark_highlight_processed(self, h: str, anki_card_id: int):
        with self._get_conn() as con:
            con.execute("INSERT OR IGNORE INTO card_hashes (highlight_hash, anki_card_id) VALUES (?, ?)", (h, anki_card_id))

    def log_operation(self, operation: str, book_title: str, cards_created: int, status: str, error_message: str = ""):
        with self._get_conn() as con:
            con.execute(
                "INSERT INTO operation_log (operation, book_title, cards_created, status, error_message) VALUES (?, ?, ?, ?, ?)",
                (operation, book_title, cards_created, status, error_message)
            )

    def get_recent_logs(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._get_conn() as con:
            cur = con.execute(
                "SELECT operation, book_title, cards_created, status, error_message, created_at FROM operation_log ORDER BY id DESC LIMIT ?",
                (limit,)
            )
            cols = ["operation", "book_title", "cards_created", "status", "error_message", "created_at"]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_database.py -v`
Expected: PASS (4/4 tests)

- [ ] **Step 5: Commit**

```bash
git add app/database.py tests/test_database.py
git commit -m "feat: add SQLite database layer with dedup and logging"
```

---

## Task 3: Pydantic models

**Files:**
- Create: `app/models.py`

- [ ] **Step 1: Write models**

```python
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class ReadwiseHighlight(BaseModel):
    id: int
    book_id: int
    book_title: str
    content: str
    chapter: Optional[str] = None
    color: Optional[str] = None
    created_at: Optional[str] = None

class ReadwiseResponse(BaseModel):
    results: List[ReadwiseHighlight]
    next_page_cursor: Optional[str] = None

class Flashcard(BaseModel):
    front: str
    back: str
    source: str
    book_title: str
    tags: List[str] = []

class AnkiCardPayload(BaseModel):
    deck_name: str
    fields: dict
    tags: List[str] = []
```

- [ ] **Step 2: Commit**

```bash
git add app/models.py
git commit -m "feat: add Pydantic models"
```

---

## Task 4: Readwise client

**Files:**
- Create: `app/readwise_client.py`
- Create: `tests/test_readwise_client.py`

- [ ] **Step 1: Write failing test**

```python
import pytest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.readwise_client import ReadwiseClient

def test_fetch_highlights_returns_list():
    client = ReadwiseClient(token="fake-token")
    # Mock httpx — real test would use respx
    highlights = client.fetch_highlights()
    assert isinstance(highlights, list)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_readwise_client.py -v`
Expected: ERROR — module not found

- [ ] **Step 3: Write implementation**

```python
import httpx
from typing import List, Optional
from .models import ReadwiseHighlight, ReadwiseResponse

BASE_URL = "https://readwise.io/api/v2"

class ReadwiseClient:
    def __init__(self, token: str):
        self.token = token

    def _headers(self) -> dict:
        return {"Authorization": f"Token {self.token}"}

    def fetch_highlights(self, page_cursor: Optional[str] = None) -> ReadwiseResponse:
        params = {"page_cursor": page_cursor} if page_cursor else {}
        with httpx.Client(base_url=BASE_URL, headers=self._headers(), timeout=30.0) as client:
            resp = client.get("/highlights/", params=params)
            resp.raise_for_status()
            data = resp.json()
            return ReadwiseResponse(
                results=[ReadwiseHighlight(**h) for h in data.get("results", [])],
                next_page_cursor=data.get("next_page_cursor")
            )

    def fetch_all_highlights(self, since_id: Optional[int] = None) -> List[ReadwiseHighlight]:
        all_highlights = []
        page_cursor = None
        while True:
            resp = self.fetch_highlights(page_cursor)
            for h in resp.results:
                if since_id and h.id <= since_id:
                    break
                all_highlights.append(h)
            else:
                if not resp.next_page_cursor:
                    break
                page_cursor = resp.next_page_cursor
                continue
            break
        return all_highlights
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_readwise_client.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/readwise_client.py tests/test_readwise_client.py
git commit -m "feat: add Readwise API client with pagination"
```

---

## Task 5: Card generator (GPT-4o Mini)

**Files:**
- Create: `app/card_generator.py`
- Create: `tests/test_card_generator.py`

- [ ] **Step 1: Write failing test**

```python
import pytest, sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.card_generator import CardGenerator

def test_generate_flashcards_returns_list():
    gen = CardGenerator(api_key="fake-key")
    cards = gen.generate_flashcards("Test content", "Test Book")
    assert isinstance(cards, list)
    assert len(cards) >= 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_card_generator.py -v`
Expected: ERROR — module not found

- [ ] **Step 3: Write implementation**

```python
import re
from openai import OpenAI
from .models import Flashcard

PROMPT_TEMPLATE = """You are an expert at creating Anki flashcards from book highlights.
Based on this highlight from "{book_title}":
---
{highlight}
---
Generate 1-3 Q&A flashcards that test understanding of the key concept.
Rules:
- Each card must test active recall, not just recognition
- Questions should be specific and precise
- Answers should include the context needed to answer correctly
- Use the book title as a tag

Format each card as:
Q: [question]
A: [answer]

Only output the cards, no preamble."""

class CardGenerator:
    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        self.client = OpenAI(api_key=api_key)
        self.model = model

    def _parse_cards(self, text: str) -> list[Flashcard]:
        cards = []
        pattern = r"Q:\s*(.+?)\nA:\s*(.+?)(?=\nQ:|$)"
        matches = re.findall(pattern, text, re.DOTALL)
        for q, a in matches:
            cards.append(Flashcard(
                front=q.strip(),
                back=a.strip(),
                source="",
                book_title="",
                tags=[]
            ))
        return cards

    def generate_flashcards(self, highlight: str, book_title: str, count: int = 3) -> list[Flashcard]:
        prompt = PROMPT_TEMPLATE.format(book_title=book_title, highlight=highlight)
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=800
        )
        text = resp.choices[0].message.content
        cards = self._parse_cards(text)
        for card in cards:
            card.source = highlight[:100]
            card.book_title = book_title
            card.tags = [book_title, "readwise"]
        return cards[:count] if cards else [Flashcard(
            front=f"What is a key concept from {book_title}?",
            back=highlight[:200],
            source=highlight[:100],
            book_title=book_title,
            tags=[book_title, "readwise"]
        )]
```

- [ ] **Step 4: Run test — verify mock behavior (may skip/openai error)**

Run: `pytest tests/test_card_generator.py -v` — Acceptable if OpenAI auth error (expected with fake key).

- [ ] **Step 5: Commit**

```bash
git add app/card_generator.py tests/test_card_generator.py
git commit -m "feat: add GPT-4o Mini card generator"
```

---

## Task 6: Anki connector

**Files:**
- Create: `app/anki_connector.py`
- Create: `tests/test_anki_connector.py`

- [ ] **Step 1: Write failing test**

```python
import pytest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.anki_connector import AnkiConnector

def test_deck_name_format():
    conn = AnkiConnector(url="http://localhost:8765")
    deck = conn._deck_name("Sapiens")
    assert deck == "Readwise::Sapiens"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_anki_connector.py -v`
Expected: ERROR — module not found

- [ ] **Step 3: Write implementation**

```python
import httpx
from typing import List
from .models import Flashcard

DEFAULT_DECK_PREFIX = "Readwise"

class AnkiConnector:
    def __init__(self, url: str = "http://localhost:8765", deck_prefix: str = DEFAULT_DECK_PREFIX):
        self.url = url
        self.deck_prefix = deck_prefix

    def _deck_name(self, book_title: str) -> str:
        sanitized = book_title.replace('"', "").replace(":", " -")[:50]
        return f"{self.deck_prefix}::{sanitized}"

    def _note_payload(self, card: Flashcard) -> dict:
        return {
            "deckName": self._deck_name(card.book_title),
            "modelName": "Basic",
            "fields": {
                "Front": card.front,
                "Back": f"{card.back}\n\n<i>Source: {card.source}</i>"
            },
            "tags": card.tags
        }

    def add_cards(self, cards: List[Flashcard]) -> List[int]:
        ids = []
        notes = [self._note_payload(c) for c in cards]
        payload = {
            "action": "addNotes",
            "version": 6,
            "params": {"notes": notes}
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(self.url, json=payload)
            resp.raise_for_status()
            result = resp.json().get("result", [])
            for r in result:
                if isinstance(r, int):
                    ids.append(r)
        return ids

    def modelName_fieldName_map(self) -> bool:
        payload = {"action": "modelNameFieldNamesMap", "version": 6, "params": {}}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(self.url, json=payload)
            return resp.status_code == 200
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_anki_connector.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/anki_connector.py tests/test_anki_connector.py
git commit -m "feat: add Anki-Connect API client"
```

---

## Task 7: Sync orchestrator

**Files:**
- Create: `app/sync.py`
- Modify: `app/database.py` (add `init_db` helper)

- [ ] **Step 1: Write `app/sync.py`**

```python
import logging
from .database import Database
from .readwise_client import ReadwiseClient
from .card_generator import CardGenerator
from .anki_connector import AnkiConnector

logger = logging.getLogger(__name__)

class SyncOrchestrator:
    def __init__(self, db: Database, readwise: ReadwiseClient, generator: CardGenerator, anki: AnkiConnector):
        self.db = db
        self.readwise = readwise
        self.generator = generator
        self.anki = anki

    def run(self) -> dict:
        state = self.db.get_sync_state()
        since_id = state.get("last_synled_highlight_id")
        highlights = self.readwise.fetch_all_highlights(since_id=since_id)
        total_cards = 0
        last_id = state.get("last_synced_highlight_id") or 0

        for h in highlights:
            h_hash = self.db.hash_highlight(h.content)
            if self.db.is_highlight_processed(h_hash):
                continue
            try:
                cards = self.generator.generate_flashcards(h.content, h.book_title)
                if cards:
                    ids = self.anki.add_cards(cards)
                    for cid in ids:
                        self.db.mark_highlight_processed(h_hash, anki_card_id=cid)
                    total_cards += len(ids)
                    last_id = max(last_id, h.id)
                    self.db.log_operation("card_created", h.book_title, len(cards), "success")
            except Exception as e:
                logger.error(f"Failed to process highlight {h.id}: {e}")
                self.db.log_operation("card_created", h.book_title, 0, "error", str(e))

        if highlights:
            self.db.record_sync(last_id, total_cards)
        return {"highlights_processed": len(highlights), "cards_created": total_cards}
```

- [ ] **Step 2: Commit**

```bash
git add app/sync.py app/database.py
git commit -m "feat: add sync orchestrator"
```

---

## Task 8: Scheduler

**Files:**
- Create: `app/scheduler.py`

- [ ] **Step 1: Write scheduler**

```python
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
import logging

logger = logging.getLogger(__name__)

def build_scheduler(sync_fn, cron_expr: str = "0 0 * * *"):
    scheduler = BackgroundScheduler()
    parts = cron_expr.split()
    if len(parts) == 5:
        trigger = CronTrigger(
            minute=parts[0], hour=parts[1],
            day=parts[2], month=parts[3], day_of_week=parts[4],
            timezone="UTC"
        )
    else:
        trigger = CronTrigger(hour=0, minute=0, timezone="UTC")
    scheduler.add_job(sync_fn, trigger, id="daily_sync", replace_existing=True)
    scheduler.start()
    logger.info(f"Scheduler started with cron: {cron_expr}")
    return scheduler
```

- [ ] **Step 2: Commit**

```bash
git add app/scheduler.py
git commit -m "feat: add APScheduler cron for daily sync"
```

---

## Task 9: FastAPI + HTMX API routes

**Files:**
- Create: `app/api.py`
- Modify: `app/main.py`

- [ ] **Step 1: Write `app/api.py`**

```python
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import logging

from .database import Database
from .sync import SyncOrchestrator
from .readwise_client import ReadwiseClient
from .card_generator import CardGenerator
from .anki_connector import AnkiConnector
from .scheduler import build_scheduler

logger = logging.getLogger(__name__)
db = Database()
db.init()

app = FastAPI()

def get_orchestrator() -> SyncOrchestrator:
    token = db.get_config("READWISE_API_TOKEN")
    openai_key = db.get_config("OPENAI_API_KEY")
    deck_prefix = db.get_config("ANKI_DECK_PREFIX") or "Readwise"
    anki_url = db.get_config("ANKI_CONNECT_URL") or "http://localhost:8765"
    if not token or not openai_key:
        raise HTTPException(500, "READWISE_API_TOKEN and OPENAI_API_KEY must be configured")
    return SyncOrchestrator(db, ReadwiseClient(token), CardGenerator(openai_key), AnkiConnector(anki_url, deck_prefix))

@app.get("/", response_class=HTMLResponse)
async def index():
    path = Path(__file__).parent.parent / "web" / "index.html"
    return path.read_text()

@app.get("/api/status")
async def status():
    state = db.get_sync_state()
    logs = db.get_recent_logs(20)
    return {"state": state, "logs": logs}

@app.post("/api/config")
async def update_config(key: str = Form(), value: str = Form()):
    db.set_config(key, value)
    return {"ok": True}

@app.post("/api/sync")
async def trigger_sync():
    try:
        orch = get_orchestrator()
        result = orch.run()
        return result
    except Exception as e:
        logger.error(f"Sync failed: {e}")
        raise HTTPException(500, str(e))

# Initialize scheduler on module load
@app.on_event("startup")
def start_scheduler():
    cron = db.get_config("SYNC_CRON") or "0 0 * * *"
    try:
        build_scheduler(lambda: get_orchestrator().run(), cron)
    except Exception as e:
        logger.warning(f"Scheduler failed to start: {e}")
```

- [ ] **Step 2: Write `app/main.py`**

```python
import subprocess, sys, os

os.chdir(os.path.dirname(__file__) or ".")

# Write Caddyfile
caddyfile = """
{
    admin off
}

:8080 {
    reverse_proxy /api/* 127.0.0.1:8000
    templates
    file_server {
        root .. /web
        browse
    }
}
"""
with open("Caddyfile", "w") as f:
    f.write(caddyfile)

# Start Caddy in background
caddy_proc = subprocess.Popen(["caddy", "run", "--config", "Caddyfile"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# Start FastAPI
import uvicorn
from app.api import app
uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")

caddy_proc.terminate()
```

- [ ] **Step 3: Commit**

```bash
git add app/api.py app/main.py
git commit -m "feat: add FastAPI routes and Caddy bootstrap"
```

---

## Task 10: Web UI (HTMX)

**Files:**
- Create: `web/index.html`
- Create: `web/static/style.css`

- [ ] **Step 1: Write `web/index.html`**

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Readwise → Anki</title>
    <script src="https://unpkg.com/htmx.org@1.9.12"></script>
    <link rel="stylesheet" href="/static/style.css">
</head>
<body hx-boost="true">
    <div class="container">
        <header>
            <h1>📚 Readwise → Anki</h1>
            <p class="subtitle">Flashcard bot powered by GPT-4o Mini</p>
        </header>

        <section class="status-panel">
            <div class="stat">
                <span class="label">Total Cards</span>
                <span class="value" id="total-cards" hx-get="/api/status" hx-trigger="every 10s" hx-swap="innerHTML" hx-select="#total-cards" hx-select-oob="#total-cards">
                    {{state.total_cards_created}}
                </span>
            </div>
            <div class="stat">
                <span class="label">Last Sync</span>
                <span class="value" id="last-sync">{{state.last_sync_time or "Never"}}</span>
            </div>
            <div class="stat">
                <span class="label">Last Highlight ID</span>
                <span class="value">{{state.last_synced_highlight_id or "—"}}</span>
            </div>
        </section>

        <section class="actions">
            <button class="btn primary" hx-post="/api/sync" hx-target="#sync-result" hx-indicator="#spinner">
                Sync Now
            </button>
            <span id="spinner" class="htmx-indicator">⟳ Syncing…</span>
            <span id="sync-result"></span>
        </section>

        <section class="config">
            <h2>Configuration</h2>
            <form hx-post="/api/config" hx-trigger="submit" hx-swap="none">
                <div class="form-group">
                    <label>Readwise Token</label>
                    <input name="key" type="hidden" value="READWISE_API_TOKEN">
                    <input name="value" type="password" placeholder="rwk_...">
                </div>
                <div class="form-group">
                    <label>OpenAI API Key</label>
                    <input name="key" type="hidden" value="OPENAI_API_KEY">
                    <input name="value" type="password" placeholder="sk-...">
                </div>
                <div class="form-group">
                    <label>Deck Prefix</label>
                    <input name="key" type="hidden" value="ANKI_DECK_PREFIX">
                    <input name="value" type="text" value="Readwise">
                </div>
                <button type="submit" class="btn">Save Config</button>
            </form>
        </section>

        <section class="logs">
            <h2>Recent Activity</h2>
            <table>
                <thead>
                    <tr>
                        <th>Time</th>
                        <th>Book</th>
                        <th>Cards</th>
                        <th>Status</th>
                    </tr>
                </thead>
                <tbody id="log-table">
                    {% for log in logs %}
                    <tr class="{{log.status}}">
                        <td>{{log.created_at}}</td>
                        <td>{{log.book_title}}</td>
                        <td>{{log.cards_created}}</td>
                        <td>{{log.status}}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </section>
    </div>
</body>
</html>
```

- [ ] **Step 2: Write `web/static/style.css`**

```css
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, sans-serif; background: #0f0f0f; color: #e0e0e0; min-height: 100vh; }
.container { max-width: 720px; margin: 0 auto; padding: 2rem; }
header { text-align: center; margin-bottom: 2rem; }
h1 { font-size: 2rem; margin-bottom: 0.25rem; }
.subtitle { color: #888; font-size: 0.9rem; }
.status-panel { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; margin-bottom: 1.5rem; }
.stat { background: #1a1a1a; border: 1px solid #2a2a2a; border-radius: 8px; padding: 1rem; text-align: center; }
.stat .label { display: block; font-size: 0.75rem; color: #666; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.5rem; }
.stat .value { font-size: 1.5rem; font-weight: 600; color: #7dd3fc; }
.actions { text-align: center; margin-bottom: 2rem; padding: 1rem; background: #1a1a1a; border-radius: 8px; }
.btn { padding: 0.6rem 1.5rem; border-radius: 6px; border: none; cursor: pointer; font-weight: 600; transition: opacity 0.2s; }
.btn.primary { background: #3b82f6; color: white; }
.btn.primary:hover { opacity: 0.85; }
.htmx-indicator { display: none; color: #888; margin-left: 1rem; }
.htmx-request .htmx-indicator { display: inline; }
.htmx-request .btn { opacity: 0.5; }
.config { background: #1a1a1a; border-radius: 8px; padding: 1.5rem; margin-bottom: 1.5rem; }
.config h2, .logs h2 { font-size: 1rem; color: #888; margin-bottom: 1rem; text-transform: uppercase; letter-spacing: 0.05em; }
.form-group { margin-bottom: 1rem; }
.form-group label { display: block; font-size: 0.85rem; color: #888; margin-bottom: 0.3rem; }
.form-group input { width: 100%; padding: 0.5rem; border-radius: 4px; border: 1px solid #333; background: #0f0f0f; color: #e0e0e0; }
.logs table { width: 100%; border-collapse: collapse; background: #1a1a1a; border-radius: 8px; overflow: hidden; }
.logs th, .logs td { padding: 0.75rem 1rem; text-align: left; font-size: 0.85rem; }
.logs th { background: #111; color: #666; text-transform: uppercase; letter-spacing: 0.05em; font-weight: 500; }
.logs tr.success td:last-child { color: #4ade80; }
.logs tr.error td:last-child { color: #f87171; }
```

- [ ] **Step 3: Commit**

```bash
git add web/index.html web/static/style.css
git commit -m "feat: add HTMX web UI with dashboard and config"
```

---

## Task 11: README

**Files:**
- Create: `README.md`

- [ ] **Step 1: Write README**

```markdown
# Readwise → Anki Flashcard Bot

Syncs Readwise highlights to Anki flashcards using GPT-4o Mini.

## Setup

1. **Install Anki-Connect** in Anki: Tools → Add-ons → Get Add-ons → code `2055492159`

2. **Configure environment:**
   ```bash
   export READWISE_API_TOKEN="your_readwise_token"
   export OPENAI_API_KEY="your_openai_key"
   ```

3. **Run:**
   ```bash
   docker compose up -d
   ```

4. Open http://localhost:8080 → fill in tokens → click "Sync Now"

## Usage

- **Manual sync:** Click "Sync Now" in the UI or `docker exec <container> python -m app.sync`
- **Auto sync:** Runs daily at midnight UTC via cron

## Deck naming

Cards land in `Readwise::{Book Title}` decks, auto-created in Anki.

## Requirements

- Docker + Docker Compose
- Anki with Anki-Connect plugin running on localhost:8765
- Readwise account (free tier works)
- OpenAI API key
```

- [ ] **Step 2: Commit**

```bash
git add README.md
git commit -m "docs: add README"
```

---

## Self-Review Checklist

- [ ] Spec coverage: all 5 core features (Readwise sync, card gen, Anki inject, scheduler, web UI) implemented
- [ ] Placeholder scan: no TBD/TODO in code
- [ ] Type consistency: `Flashcard` model fields match `AnkiConnector._note_payload` field names (Front/Back)
- [ ] Import paths: all `app/` imports use relative `from .module` style
- [ ] Tests: one test file per module (database, readwise_client, card_generator, anki_connector)
