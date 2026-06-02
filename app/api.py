from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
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

ALLOWED_CONFIG_KEYS = {"ANKI_DECK_PREFIX", "SYNC_CRON", "ANKI_CONNECT_URL"}

templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "web"))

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
    state = db.get_sync_state()
    logs = db.get_recent_logs(20)
    return templates.TemplateResponse("index.html", {"request": {}, "state": state, "logs": logs})

@app.get("/api/status")
async def status():
    state = db.get_sync_state()
    logs = db.get_recent_logs(20)
    return {"state": state, "logs": logs}

@app.post("/api/config")
async def update_config(key: str = Form(), value: str = Form()):
    if key not in ALLOWED_CONFIG_KEYS:
        raise HTTPException(400, f"Cannot modify key: {key}. Only {', '.join(sorted(ALLOWED_CONFIG_KEYS))} are allowed.")
    db.set_config(key, value)
    return {"ok": True}

@app.post("/api/sync")
async def trigger_sync():
    try:
        orch = get_orchestrator()
        result = orch.run()
        return result
    except HTTPException:
        raise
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