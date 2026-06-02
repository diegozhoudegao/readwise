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