# Jarvis AI

A personal AI assistant built with Django, Channels, and vanilla JavaScript — plus a standalone zero-backend **Browser Edition**. Type a question or dictate it by voice, review the transcript, manage your to-do list from the sidebar, and keep conversations organized across sessions.

![Jarvis on desktop](docs/jarvis.png)

## Editions

Jarvis ships in two ready-to-run forms:

| Edition | How it runs | AI Backends | Persistence |
| --- | --- | --- | --- |
| **Django Web App** (root folder) | Local Python/ASGI server (`start.py` or `manage.py`) | Local **Ollama** (`qwen3.5:4b` default), **OpenAI** Responses API (optional web search), or **Built-in tools** | Server-side SQLite (`jarvis.sqlite3`) scoped per Django user or guest session |
| **Standalone Browser Edition** (`browser_edition/`) | Static files (`python3 -m http.server`) | On-device **WebGPU** (`Qwen 3.5 4B` / `0.8B` via WebLLM), **CPU WebAssembly** (`Qwen 2.5 0.5B` via Wllama), local **Ollama**, or **Built-in tools** | Browser `localStorage` (chats and tasks stay on the device) |

---

## Key Features

- **Local-First Conversational AI**: Runs out of the box with local **Qwen 3.5 4B** via Ollama using a one-command launcher, or connects to OpenAI (`gpt-4.1-mini` default, `store=false`) with optional web search citations.
- **Conversation Context**: General questions include up to 12 recent eligible messages from the active conversation (capped at 3,000 characters each; Ollama automatically trims the oldest turns to stay within 10,000 characters). Task commands and failed lookups are excluded from model context.
- **Built-in Assistant Tools** (work even without an AI model):
  - **Task Manager**: Add, list, and complete numbered tasks via chat commands or the interactive **My tasks** modal.
  - **Safe Calculator**: Evaluates arithmetic and percentages (`18% of 1250`, `2^8`, `(3 + 4) × 2`) locally using a strict AST-based `Decimal` evaluator (no `eval`).
  - **Time & Date**: Reports local time and date using the browser's IANA time zone.
  - **Live Weather**: Looks up current weather conditions via [Open-Meteo](https://open-meteo.com/).
  - **Wikipedia Lookups**: Fetches English Wikipedia extracts with source attribution (`Look up <topic>`), plus an optional setting in built-in mode to answer topic questions automatically.
- **Voice Input & Read-Aloud**: Browser-based speech dictation supporting English (India, US, UK), Hindi, and Kannada, alongside an optional speaker toggle to read new replies aloud.
- **Security & Privacy Controls**:
  - Strict ownership isolation — guest sessions and authenticated users can never read, modify, or delete each other's chats or tasks.
  - CSRF-protected HTTP endpoints and origin-validated WebSockets (`/ws/chat/<id>/`) sharing the same authorization, validation, and command pipeline.
  - Per-user/guest rate limit of 30 chat requests per minute per process.
  - Safe text-node rendering for Markdown replies and code blocks; Jarvis never executes model-generated code and never silently fails over from Ollama to OpenAI.

---

## Quick Start

### 1. Django App with Local AI (Recommended)

Install **Python 3.10+** (3.12 or 3.13 recommended) and [Ollama](https://ollama.com/download). Open Ollama once, then run from the repository root:

```bash
# macOS / Linux
python3 start.py

# Windows
py start.py
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) when the terminal reports the server is ready. Keep the terminal open and press `Ctrl+C` to stop.

`start.py` creates an isolated virtual environment in `.venv`, installs dependencies from `requirements.txt`, starts Ollama locally if needed, pulls [Qwen 3.5 4B](https://ollama.com/library/qwen3.5:4b) if missing (~3.3 GB on first run), runs Django migrations, and starts the development server. No OpenAI API key is required.

- Open **Settings → Check connection** in the UI to verify model status.
- Low on memory? Set `OLLAMA_MODEL=qwen3.5:2b` in `.env` and rerun `start.py`.
- Want tools only without Ollama? Copy `.env.example` to `.env` and set `AI_PROVIDER=builtin`.

### 2. Manual Django Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Manual startup does not start Ollama or pull model weights automatically.

> **Upgrading an existing checkout?** Back up your local database outside the repository before switching branches or pulling changes. Jarvis uses `jarvis.sqlite3`, and legacy unowned records are never automatically assigned to a visitor.

### 3. Standalone Browser Edition

Run the static browser edition directly from `browser_edition/` without Python dependencies or a Django backend:

```bash
python3 -m http.server 8080 --bind 127.0.0.1 --directory browser_edition
```

On Windows, replace `python3` with `py`. Visit [http://127.0.0.1:8080/](http://127.0.0.1:8080/) and open **Settings** to pick a mode:
- **Qwen 3.5 4B · Browser** or **Qwen 3.5 0.8B · Smaller download** (WebGPU via WebLLM)
- **Qwen 2.5 0.5B · CPU** (WebAssembly via Wllama, no WebGPU required)
- **Ollama · This computer** (connects to `127.0.0.1:11434`; on macOS, Settings provides the `OLLAMA_ORIGINS` command if needed)
- **Built-in tools only**

Chats and tasks in the browser edition are stored locally in `localStorage` and are separate from the Django database.

---

## Try It

| Message or control | What happens |
| --- | --- |
| `What is 18% of 1250?` | Calculates `225` locally |
| `What time is it?` | Uses the browser's time zone |
| `Add task: Revise Django models` | Saves a task and returns its number |
| `Show my tasks` | Lists open tasks |
| `Complete task #1` | Completes task `#1` |
| `Weather in Kalaburagi` | Fetches current conditions from Open-Meteo |
| `Look up photosynthesis` | Retrieves a short English Wikipedia extract with a source link |
| **Built-in mode → Settings → Answer topic questions with Wikipedia** | Enables automatic Wikipedia lookups for questions such as `"Who was Ada Lovelace?"` |
| `Shift + Enter` | Adds a new line without sending |
| **Speaker button** | Toggles reading new replies aloud |

Use **My tasks** in the sidebar to reopen or delete tasks. Deleting a conversation removes its messages while keeping your task list; deleting a task does not erase mentions of it in past messages.

---

## Optional Configuration (`.env`)

Ollama is the default provider. To customize settings, copy `.env.example` to `.env`, edit the values, and restart Django. Keep `.env` and API keys out of Git, chat, and browser code.

### Local Model with Ollama

Install [Ollama](https://ollama.com/download), start its desktop app or run `ollama serve`, pull a model (`ollama pull qwen3.5:4b`), and configure `.env`:

```dotenv
AI_PROVIDER=ollama
OLLAMA_MODEL=qwen3.5:4b
OLLAMA_URL=http://127.0.0.1:11434
```

`start.py` only manages the default localhost endpoint (`127.0.0.1:11434` / `localhost:11434`). For a remote Ollama server, start it and pull the model there yourself.

### OpenAI

Create a server-side [OpenAI API key](https://platform.openai.com/api-keys) with billing enabled and set it in `.env`:

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=replace_with_your_key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_WEB_SEARCH=false
```

- Set `OPENAI_WEB_SEARCH=true` to allow compatible models to use [OpenAI web search](https://developers.openai.com/api/docs/guides/tools-web-search) and display returned citations.
- Set `AI_PROVIDER=auto` to use OpenAI whenever `OPENAI_API_KEY` is non-empty, and Ollama otherwise. A failed Ollama request never falls back to OpenAI.
- Set `AI_PROVIDER=builtin` to disable language models and run built-in tools only.

---

## Endpoints

- **Pages**: `/` (home), `/chat/`, `/chat/<id>/`, `/login/`, `/logout/`, `/admin/`
- **JSON API**:
  - `GET /api/assistant/` — active provider and Ollama model availability (`ready`, `missing`, `offline`)
  - `POST /api/response/` — send a message and receive a reply with optional `sources`
  - `GET / DELETE /api/conversation/<id>/` — fetch or delete a conversation
  - `GET / POST /api/tasks/` and `PATCH / DELETE /api/tasks/<id>/` — manage tasks
- **WebSocket**: `/ws/chat/<id>/` (origin-validated ASGI Channels endpoint)

---

## Project Structure

```text
Jarvis_AI/
├── start.py                # One-command bootstrap & localhost launcher
├── manage.py               # Django management entrypoint
├── requirements.txt        # Python dependencies (Django 5.2, Channels/Daphne, httpx, python-dotenv, tzdata)
├── .env.example            # Example environment configuration
├── START_HERE.txt          # Quick-reference guide for Django & Browser editions
├── jarvis_ai/              # Django project config (settings, urls, asgi, wsgi)
├── core/                   # Models, chat/WebSocket handlers, commands, Ollama/OpenAI/weather/wiki services, tests
├── templates/              # HTML templates (base, chat, login)
├── static/                 # Frontend CSS, SVG mark, orb canvas animation, and chat client JS
├── browser_edition/        # Standalone static web edition (WebLLM, Wllama, Ollama connector, tools)
├── docs/                   # Screenshot (jarvis.png) and file integrity checksums (SHA256SUMS.txt)
└── history/                # Archived earlier revisions and TIMELINE.txt for reference
```

---

## Voice, Data & Limitations

- **Voice**: Dictation requires a compatible browser, microphone permission, and `localhost` or HTTPS. Language choices in Settings are English (`en-IN`, `en-US`, `en-GB`), Hindi (`hi-IN`), and Kannada (`kn-IN`). Browser speech recognition may process audio online; built-in commands use English.
- **Sessions & Accounts**: Guest history is tied to the current browser session cookie. Create a Django user account for persistent cross-device access. Chats and tasks stay in the server database until deleted.
- **External Requests**: General questions and context go to the configured provider (`store=false` for OpenAI). Weather sends city names and coordinates to Open-Meteo; topic lookups query English Wikipedia.
- **Limitations**: Model answers can be incomplete or inaccurate. Jarvis cannot send emails, control local devices, execute generated code, or schedule background alarms.

---

## Testing & Production Deployment

Run Django's system checks, migration check, and unit/WebSocket test suite (which uses an isolated test database and mocked external HTTP calls):

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The default configuration (`DEBUG=true`) is intended for local development. Before hosting publicly:

1. Set `DEBUG=false`, a unique high-entropy `SECRET_KEY`, and a comma-separated `ALLOWED_HOSTS` list of your domains. Serve over HTTPS and configure trusted proxy headers if TLS terminates upstream.
2. Run migrations, create an admin with `python manage.py createsuperuser`, and create non-staff user accounts in Django admin (`DEBUG=false` requires authentication).
3. Run `python manage.py collectstatic --noinput`, serve collected static files, and run an ASGI server such as `daphne jarvis_ai.asgi:application` behind your HTTPS proxy. Keep `jarvis.sqlite3` on persistent storage with backups.
4. Review `python manage.py check --deploy`, configure upstream login/request rate limits and provider spending caps, and plan data retention. For multi-worker deployments, configure a shared cache and a production database.
