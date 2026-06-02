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
                    return all_highlights
                all_highlights.append(h)
            if not resp.next_page_cursor:
                break
            page_cursor = resp.next_page_cursor
        return all_highlights