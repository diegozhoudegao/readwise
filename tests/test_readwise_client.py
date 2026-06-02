import pytest, sys
from pathlib import Path
from unittest.mock import patch, MagicMock
sys.path.insert(0, str(Path(__file__).parent.parent))
from app.readwise_client import ReadwiseClient

def test_fetch_highlights_returns_list():
    mock_response = MagicMock()
    mock_response.json.return_value = {"results": [], "next_page_cursor": None}
    mock_response.raise_for_status = MagicMock()

    with patch("httpx.Client") as mock_client_class:
        mock_client = MagicMock()
        mock_client.get.return_value = mock_response
        mock_client_class.return_value.__enter__.return_value = mock_client

        client = ReadwiseClient(token="fake-token")
        resp = client.fetch_highlights()
        assert isinstance(resp.results, list)