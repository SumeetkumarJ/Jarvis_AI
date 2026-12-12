"""Network integrations. Provider keys and error bodies stay on the server."""

from dataclasses import dataclass, field
from urllib.parse import quote

import httpx
from django.conf import settings

from . import ollama


@dataclass
class Answer:
    text: str
    sources: list = field(default_factory=list)
    remember: bool = True


def fetch(url, *, payload=None, params=None, headers=None):
    response = httpx.request(
        "POST" if payload else "GET",
        url,
        json=payload,
        params=params,
        headers=headers,
        timeout=httpx.Timeout(75 if payload else 8, connect=5),
    )
    response.raise_for_status()
    return response.json()


def weather(city):
    places = fetch(
        "https://geocoding-api.open-meteo.com/v1/search", params={"name": city, "count": 1}
    ).get("results")
    if not places:
        return Answer("I couldn't locate that city. Try another spelling.", remember=False)
    place = places[0]
    current = fetch(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m",
            "timezone": "auto",
        },
    )["current"]
    location = ", ".join(filter(None, [place["name"], place.get("admin1"), place.get("country")]))
    return Answer(
        f"{location} · {current['time'].replace('T', ' ')} local time\n"
        f"{current['temperature_2m']:g}°C, feels like {current['apparent_temperature']:g}°C. "
        f"Humidity {current['relative_humidity_2m']:g}%, wind {current['wind_speed_10m']:g} km/h.",
        [{"title": "Open-Meteo", "url": "https://open-meteo.com/"}],
    )


def wikipedia(topic):
    result = fetch(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "generator": "search",
            "gsrsearch": topic,
            "gsrlimit": 1,
            "prop": "extracts",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 850,
        },
        headers={"User-Agent": "JarvisAI/2.0 (https://github.com/SumeetkumarJ/Jarvis_AI)"},
    )
    pages = result.get("query", {}).get("pages", [])
    if not pages or not pages[0].get("extract"):
        return Answer("No Wikipedia summary found. Try a more specific topic.", remember=False)
    page = pages[0]
    url = "https://en.wikipedia.org/wiki/" + quote(page["title"].replace(" ", "_"))
    return Answer(
        page["extract"].strip(),
        [
            {"title": f"Wikipedia · {page['title']} (contributors)", "url": url},
            {"title": "CC BY-SA 4.0", "url": "https://creativecommons.org/licenses/by-sa/4.0/"},
        ],
    )


def openai(instructions, messages):
    payload = {
        "model": settings.OPENAI_MODEL,
        "input": messages,
        "instructions": instructions,
        "store": False,
        "max_output_tokens": 3000,
    }
    if settings.OPENAI_WEB_SEARCH:
        payload["tools"] = [{"type": "web_search"}]
    result = fetch(
        "https://api.openai.com/v1/responses",
        payload=payload,
        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
    )
    parts, sources = [], {}
    for item in result["output"]:
        if item["type"] != "message":
            continue
        for part in item["content"]:
            if part["type"] == "refusal":
                parts.append(part["refusal"])
            elif part["type"] == "output_text":
                parts.append(part["text"])
                for citation in part.get("annotations", []):
                    if citation["type"] == "url_citation":
                        url = citation["url"]
                        sources[url] = {"title": citation.get("title") or url, "url": url}
    text = "\n".join(parts).strip()
    if result.get("status") == "incomplete" and text:
        text += "\n\nThe answer was cut short. Ask me to continue."
    return Answer(text, list(sources.values()))


def ask_model(message, conversation, now):
    if settings.AI_PROVIDER == "builtin":
        return Answer(
            "I need a language model to answer that. Open Settings for Ollama or OpenAI setup. "
            "For a reference summary, try “Look up” followed by a topic.",
            remember=False,
        )
    messages = []
    if conversation:
        recent = conversation.messages.filter(include_in_context=True).order_by("-id")[:12]
        messages = [
            {"role": "user" if m.is_user else "assistant", "content": m.content[:3000]}
            for m in reversed(list(recent))
        ]
    if settings.AI_PROVIDER == "ollama":
        # Drop the oldest complete turns first on smaller local context windows.
        while messages and sum(len(m["content"]) for m in messages) + len(message) > 10000:
            messages = messages[2:]
    messages.append({"role": "user", "content": message})
    prompt = (
        "You are Jarvis, a helpful personal assistant. Answer directly in the user's language. "
        "Use prior turns for follow-ups. Be precise, clarify ambiguity, and admit uncertainty. "
        "Keep everyday answers brief. For study questions give clear examples. When asked for "
        "code, provide runnable code in fenced blocks. Use modern language versions, e.g. Python 3.12. "
        "Never claim to perform actions, set alarms, see private data or access a device. "
        "Task commands are handled separately by the app. Use plain text or simple Markdown. "
        f"Local date and time: {now.isoformat(timespec='minutes')}. "
    )
    if settings.AI_PROVIDER == "openai" and settings.OPENAI_WEB_SEARCH:
        prompt += "Search for time-sensitive information and cite your sources."
    else:
        prompt += "You have no live search. Don't invent current facts."
    if settings.AI_PROVIDER == "ollama":
        answer = Answer(ollama.chat(prompt, messages))
    else:
        answer = openai(prompt, messages)
    if not answer.text:
        raise ValueError("Empty answer")
    return answer


def external(function, *args):
    try:
        return function(*args)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        if function == ask_model and settings.AI_PROVIDER == "ollama":
            if isinstance(error, httpx.TimeoutException):
                detail = "The local model took too long. Try a shorter request or a smaller model."
            elif isinstance(error, httpx.ConnectError):
                detail = "Ollama is offline. Start Ollama on the server and try again."
            elif isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 404:
                detail = f"The model is missing. Run `ollama pull {settings.OLLAMA_MODEL}` on the server."
            else:
                detail = "Ollama couldn't answer. Check the model in Settings and the server's available memory."
            return Answer(detail + " Tasks and calculations still work.", remember=False)
        if function == ask_model:
            return Answer(
                f"I couldn't get an answer from {settings.AI_PROVIDER.title()}. "
                "Check the model and connection in Settings, then try again.",
                remember=False,
            )
        return Answer(
            "That lookup is unavailable right now. Please try again later.", remember=False
        )
