import pytest, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.anki_connector import AnkiConnector

def test_deck_name_format():
    conn = AnkiConnector(url="http://localhost:8765")
    deck = conn._deck_name("Sapiens")
    assert deck == "Readwise::Sapiens"