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
