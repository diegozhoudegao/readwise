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