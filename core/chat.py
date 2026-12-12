"""Shared authorization, validation and storage for HTTP and WebSocket chat."""

import json
import re
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from .commands import normalize, respond, run_task, task_command
from .models import Conversation, Message


class ChatError(Exception):
    def __init__(self, detail, status=400):
        self.detail = detail
        self.status = status
        super().__init__(detail)


def identify(user, session, *, create=False):
    if user.is_authenticated:
        return {"user_id": user.pk}
    if settings.DEBUG:
        if create and "guest" not in session:
            session["guest"] = str(uuid4())
        if session.get("guest"):
            return {"guest": session["guest"], "user_id": None}
    raise ChatError("Please reload the page and sign in.", 401)


def parse(raw):
    if not raw or len(raw) > 65536:
        raise ChatError("Expected a small JSON object.")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise ChatError("Invalid JSON.")
    if not isinstance(data, dict):
        raise ChatError("Expected a JSON object.")
    for field in ("message", "title"):
        value = data.get(field)
        if isinstance(value, str) and re.search(r"[\x00\ud800-\udfff]", value):
            raise ChatError("Invalid text.")
    return data


def owned_chat(owner, pk):
    if not isinstance(pk, (str, int)) or not re.fullmatch(r"[0-9]{1,18}", str(pk)):
        raise ChatError("Invalid conversation ID.")
    try:
        return Conversation.objects.get(**owner, pk=int(pk))
    except Conversation.DoesNotExist:
        raise ChatError("Conversation not found.", 404)


def send(owner, data):
    message = data.get("message")
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 6000:
        raise ChatError("Enter a message of 1 to 6,000 characters.")
    message = message.strip()
    try:
        name = data.get("timezone", "UTC")
        if not isinstance(name, str) or len(name) > 100:
            raise ValueError
        zone = ZoneInfo(name)
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        raise ChatError("Invalid text or time zone.")
    pk = data.get("conversation_id")
    conversation = owned_chat(owner, pk) if pk is not None else None
    key = f"chat:{owner.get('guest') or owner['user_id']}"
    try:
        count = cache.incr(key)
    except ValueError:  # First request or the previous window expired.
        cache.add(key, 1, timeout=60)
        count = 1
    if count > 30:
        raise ChatError("Too many requests. Please wait a minute.", 429)

    command = task_command(normalize(message))
    if not command:
        answer = respond(
            message,
            conversation,
            timezone.localtime(timezone.now(), zone),
            wiki_questions=data.get("wiki_questions") is True,
        )

    # Keep slow network requests outside the database transaction.
    with transaction.atomic():
        if conversation is None:
            conversation = Conversation.objects.create(
                **owner, title=" ".join(message.split())[:70]
            )
        else:
            conversation = owned_chat(owner, pk)
            conversation.save(update_fields=["updated_at"])
        if command:
            answer = run_task(owner, command)
        common = {"conversation": conversation, "include_in_context": answer.remember}
        Message.objects.create(**common, content=message)
        reply = Message.objects.create(
            **common, content=answer.text, user="Jarvis", is_user=False, sources=answer.sources
        )
    return {
        "response": answer.text,
        "sources": answer.sources,
        "timestamp": reply.timestamp.isoformat(),
        "conversation_id": conversation.id,
        "title": conversation.title,
        "tasks_changed": bool(command),
    }
