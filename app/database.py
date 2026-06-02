import sqlite3, hashlib, os
from datetime import datetime, timezone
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
                (last_id, datetime.now(timezone.utc).isoformat(), total)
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