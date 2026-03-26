# AI Dungeon Master

A local-first vertical slice for an AI-powered Dungeon Master using FastAPI, LiteLLM, Ollama, Postgres/pgvector, and a minimal Foundry VTT bridge.

## Project Structure

- `backend/` FastAPI orchestration service, LiteLLM integration, and memory layer
- `foundry-module/` TypeScript Foundry VTT bridge module
- `docker-compose.yml` local Postgres + pgvector

## Backend Quick Start

1. Copy `.env.example` to `.env` and adjust values.
2. Start Postgres:
   - `docker compose up -d postgres`
3. Make sure Ollama is running locally and the configured models are available.
4. Create a virtual environment and install backend dependencies:
   - `python -m venv .venv`
   - `.venv\Scripts\activate`
   - `pip install -r backend/requirements.txt`
5. Start the API:
   - PowerShell: `./run_backend.ps1`
   - direct command: `$env:PYTHONUTF8=1; uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8010`

## Bootstrap a Campaign

1. Check backend health:
   - `GET http://127.0.0.1:8010/health`
2. Check Ollama connectivity and available models:
   - `GET http://127.0.0.1:8010/api/v1/providers/ollama/status`
3. Create a campaign:
   - `POST http://127.0.0.1:8010/api/v1/campaigns`
   - body:
     - `{"name":"Stormwreck Campaign","description":"Local test campaign","system":"dnd5e"}`
4. Create a session using the returned `campaign_id`:
   - `POST http://127.0.0.1:8010/api/v1/sessions`
   - body:
     - `{"campaign_id":"<campaign-uuid>","name":"Session 1"}`
5. Put the resulting `campaign_id` and `session_id` into the Foundry module settings.

## Suggested Ollama Models

- `qwen3:14b` for reasoning
- `qwen3:8b` for narration
- `mxbai-embed-large` for embeddings

## Foundry Module Quick Start

1. Install Node.js.
2. In `foundry-module/`, install dependencies:
   - `npm install`
3. Build the module:
   - `npm run build`
4. Link or copy `foundry-module/` into your Foundry Data modules directory.
5. Enable the module in Foundry and set the backend URL in module settings.
6. In chat, use `/aidm your prompt here`.

## Remote Foundry VTT Setup

If Foundry is hosted remotely, such as in a Proxmox LXC, the browser must call the backend using the Windows machine's LAN IP instead of `127.0.0.1`.

- Example backend URL from this machine:
  - `http://192.168.0.190:8010`
- Make sure the Windows firewall allows inbound TCP traffic on port `8010`.
- If your Foundry site is served over HTTPS, the backend should also be exposed over HTTPS to avoid browser mixed-content blocking.
- Copy the module folder into the Foundry server's `Data/modules/ai-dm-bridge` directory.
- In Foundry module settings, set:
  - `AI DM Backend URL` = `http://192.168.0.190:8010`
  - `Campaign ID` = your backend campaign UUID
  - `Session ID` = your backend session UUID

## Key API Endpoints

- `GET /health`
- `GET /api/v1/providers/ollama/status`
- `GET /api/v1/tools/contracts`
- `GET /api/v1/campaigns`
- `POST /api/v1/campaigns`
- `GET /api/v1/campaigns/{campaign_id}/sessions`
- `POST /api/v1/sessions`
- `POST /api/v1/memories`
- `POST /api/v1/respond`
- `POST /api/v1/foundry/respond`
- `POST /api/v1/evals/run`
