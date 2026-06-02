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
        since_id = state.get("last_synced_highlight_id")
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
                    self.db.mark_highlight_processed(h_hash, anki_card_id=ids[0] if ids else 0)
                    total_cards += len(ids)
                    last_id = max(last_id, h.id)
                    self.db.log_operation("card_created", h.book_title, len(ids), "success")
            except Exception as e:
                logger.error(f"Failed to process highlight {h.id}: {e}")
                self.db.log_operation("card_created", h.book_title, 0, "error", str(e))

        if highlights:
            self.db.record_sync(last_id, total_cards)
        return {"highlights_processed": len(highlights), "cards_created": total_cards}
