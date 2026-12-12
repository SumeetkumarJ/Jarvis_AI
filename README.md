# Jarvis AI

A personal assistant built with Django. Type a question or dictate it, review the transcript, then send. Reopen a conversation to continue it, or manage your to-do list from the sidebar.

![Jarvis on desktop](docs/jarvis.png)

## Run locally

Use Python 3.12 or 3.13. From the project directory on macOS or Linux, run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

On Windows PowerShell, create the environment with `py -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`. Run the same three remaining commands.

Open [localhost:8000](http://localhost:8000). The first run uses built-in tools. No Redis, API key, microphone or separate frontend build is required.

**Upgrading an existing checkout?** Back up your local database outside the repository before switching branches or pulling changes. Jarvis starts with a fresh `jarvis.sqlite3` and leaves old data out of the app. Previous guest conversations had no verified owner and are never automatically assigned to a new visitor.

## Try it

| Message or control | What happens |
| --- | --- |
| What is 18% of 1250? | Calculates 225 locally |
| What time is it? | Uses the browser’s time zone |
| Add task: Revise Django models | Saves a task and returns its number |
| Show my tasks | Lists open tasks |
| Complete task #1 | Completes your task with that number |
| Weather in Kalaburagi | Gets current conditions from Open-Meteo |
| Look up photosynthesis | Retrieves a short English Wikipedia extract with a source link |
| Settings → Answer topic questions with Wikipedia | Enables automatic topic lookups for questions such as “Who was Ada Lovelace?” |
| Shift + Enter | Adds a line without sending |
| Speaker button | Toggles reading new replies aloud |

Use **My tasks** to reopen or delete tasks. Deleting a conversation removes its messages and keeps your task list. Deleting a task does not erase mentions of it in past messages.

## Enable general questions and follow-ups

Choose one provider. Copy `.env.example` to `.env` if you don't already have one. Edit the values in that file and restart Django. Keep secrets out of Git, chat and browser code.

### Local model with Ollama

Install [Ollama](https://ollama.com/download), start its desktop app or run `ollama serve`, then download a model with `ollama pull llama3.2`. Set these values in `.env`.

```dotenv
AI_PROVIDER=ollama
OLLAMA_MODEL=llama3.2
OLLAMA_URL=http://127.0.0.1:11434
```

Check `ollama list` if there is no reply. The model name must match an installed model on the machine running Django. A local model needs enough memory and may take time to load.

### OpenAI

Create a server-side [API key](https://platform.openai.com/api-keys) with API billing available. Replace the example value in your private `.env`.

```dotenv
AI_PROVIDER=openai
OPENAI_API_KEY=replace_with_your_key
OPENAI_MODEL=gpt-4.1-mini
OPENAI_WEB_SEARCH=false
```

Set `OPENAI_WEB_SEARCH=true` to let a compatible model use [web search](https://developers.openai.com/api/docs/guides/tools-web-search) for current information. Replies show returned citations. Model calls and searches may incur charges. With `AI_PROVIDER=auto`, a configured key enables OpenAI. Set `AI_PROVIDER=builtin` to explicitly disable language models.

Try “Explain binary search in Python” followed by “Show me a worked example.” Each general question includes up to 12 recent eligible messages from that chat, capped at 3,000 characters each. Task commands and failed lookups are excluded. Answers can be incomplete or inaccurate. Jarvis cannot send emails, control devices or schedule background alarms.

## Voice and data

- Dictation needs a compatible browser, microphone permission and localhost or HTTPS. Choose English, Hindi or Kannada in Settings. Installed voices and recognition support vary. Browser speech services may process audio online. Jarvis receives the submitted text. Built-in commands use English.
- Local guest history belongs to the current browser session. Losing its cookie or letting the session expire loses access. Use a Django account for cross-device history. Chats and tasks remain in the server database until deleted. Server administrators can access stored data.
- General questions and recent context go to the configured model provider. OpenAI requests specify `store=false`. Weather sends a city name and coordinates to [Open-Meteo](https://open-meteo.com/). Topic lookups send a query to [Wikipedia](https://en.wikipedia.org/). Check service terms before commercial deployment.
- Keyboard input works without voice permissions. Chat text renders as text nodes with limited formatting. Jarvis never executes model-generated code.

## Development and deployment

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

The tests use a separate database and simulated network services. The browser uses CSRF-protected HTTP requests. Clients with an existing session and chat can also use `/ws/chat/<id>/` with a matching origin. Both transports share authorization, storage and command handling.

The default configuration is for local development. Before hosting:

1. Set `DEBUG=false`, a unique high-entropy `SECRET_KEY` and a comma-separated `ALLOWED_HOSTS` list of your own domains. Use HTTPS. Configure trusted proxy headers appropriately if TLS terminates upstream.
2. Run migrations, create an administrator with `python manage.py createsuperuser`, then create individual non-staff accounts in Django admin. With debug off, chat requires login.
3. Run `python manage.py collectstatic --noinput`, serve the collected static files and use an ASGI server such as `daphne jarvis_ai.asgi:application` behind your HTTPS endpoint. Keep the SQLite database on persistent storage and back it up.
4. Review `python manage.py check --deploy`. Set upstream login and request limits, enforce provider spending limits and plan data retention. The built-in chat throttle allows 30 requests per minute per account or guest per process. For multi-worker use, configure a shared cache and a suitable database.
