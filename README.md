# Readwise → Anki Flashcard Bot

Syncs Readwise highlights to Anki flashcards using GPT-4o Mini.

## Setup

1. **Install Anki-Connect** in Anki: Tools → Add-ons → Get Add-ons → code `2055492159`

2. **Configure environment:**
   ```bash
   export READWISE_API_TOKEN="your_readwise_token"
   export OPENAI_API_KEY="your_openai_key"
   ```

3. **Run:**
   ```bash
   docker compose up -d
   ```

4. Open http://localhost:8080 → fill in tokens → click "Sync Now"

## Usage

- **Manual sync:** Click "Sync Now" in the UI or `docker exec <container> python -m app.sync`
- **Auto sync:** Runs daily at midnight UTC via cron

## Deck naming

Cards land in `Readwise::{Book Title}` decks, auto-created in Anki.

## Requirements

- Docker + Docker Compose
- Anki with Anki-Connect plugin running on localhost:8765
- Readwise account (free tier works)
- OpenAI API key
