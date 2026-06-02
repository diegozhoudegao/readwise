import pytest, sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.card_generator import CardGenerator

def test_generate_flashcards_returns_list():
    gen = CardGenerator(api_key="fake-key")
    cards = gen.generate_flashcards("Test content", "Test Book")
    assert isinstance(cards, list)
    assert len(cards) >= 1