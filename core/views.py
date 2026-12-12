from functools import wraps

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .chat import ChatError, identify, owned_chat, parse, send
from .models import Conversation, Task
from .ollama import model_status


def endpoint(*methods):
    def decorate(view):
        @never_cache
        @require_http_methods(methods)
        @wraps(view)
        def wrapped(request, **kwargs):
            try:
                owner = identify(request.user, request.session, create=True)
                return JsonResponse(view(request, owner, **kwargs))
            except ChatError as exc:
                return JsonResponse({"error": exc.detail}, status=exc.status)

        return wrapped

    return decorate


@never_cache
@require_GET
def chat_view(request, conversation_id=None):
    if not settings.DEBUG and not request.user.is_authenticated:
        return redirect("login")
    owner = identify(request.user, request.session, create=True)
    chats = Conversation.objects.filter(**owner)
    current = get_object_or_404(chats, pk=conversation_id) if conversation_id is not None else None
    return render(
        request,
        "chat.html",
        {
            "conversation": current,
            "chats": chats,
            "provider": settings.AI_PROVIDER,
            "model": settings.OLLAMA_MODEL
            if settings.AI_PROVIDER == "ollama"
            else settings.OPENAI_MODEL,
            "web_search": settings.AI_PROVIDER == "openai" and settings.OPENAI_WEB_SEARCH,
            "pending": Task.objects.filter(**owner, completed=False).count(),
        },
    )


@endpoint("GET")
def assistant_status(request, owner):
    if settings.AI_PROVIDER != "ollama":
        return {"provider": settings.AI_PROVIDER}
    return {"provider": "ollama", "status": model_status()}


@endpoint("POST")
def get_ai_response(request, owner):
    return send(owner, parse(request.body))


@endpoint("GET", "DELETE")
def get_conversation(request, owner, conversation_id):
    chat = owned_chat(owner, conversation_id)
    if request.method == "DELETE":
        chat.delete()
        return {"deleted": True}
    messages = chat.messages.values("user", "content", "is_user", "timestamp", "sources")
    return {"conversation": {"id": chat.id, "title": chat.title, "messages": list(messages)}}


@endpoint("GET", "POST")
def tasks(request, owner):
    if request.method == "POST":
        title = parse(request.body).get("title")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 300:
            raise ChatError("Enter a task of 1 to 300 characters.")
        Task.objects.create(**owner, title=title.strip())
    return {"tasks": list(Task.objects.filter(**owner).values("id", "title", "completed"))}


@endpoint("PATCH", "DELETE")
def task_detail(request, owner, task_id):
    task = get_object_or_404(Task, **owner, pk=task_id)
    if request.method == "DELETE":
        task.delete()
    else:
        done = parse(request.body).get("completed")
        if not isinstance(done, bool):
            raise ChatError("Expected a completion status.")
        task.completed = done
        task.save(update_fields=["completed"])
    return {"ok": True}
