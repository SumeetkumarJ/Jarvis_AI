from types import SimpleNamespace

from channels.generic.websocket import JsonWebsocketConsumer
from django.contrib.auth import get_user
from django.contrib.sessions.backends.db import SessionStore

from .chat import ChatError, identify, owned_chat, parse, send


class ChatConsumer(JsonWebsocketConsumer):
    """Synchronous Channels consumer runs ORM and model calls in a worker thread."""

    def owner(self):
        session = SessionStore(session_key=self.scope["session"].session_key)
        return identify(get_user(SimpleNamespace(session=session)), session)

    def connect(self):
        self.chat_id = self.scope["url_route"]["kwargs"]["conversation_id"]
        try:
            owned_chat(self.owner(), self.chat_id)
        except ChatError:
            self.close(code=4404)
            return
        self.accept()

    def receive(self, text_data=None, bytes_data=None, **kwargs):
        try:
            data = parse(text_data)
            data["conversation_id"] = self.chat_id
            result = send(self.owner(), data)
            self.send_json({**result, "message": result["response"], "is_user": False})
        except ChatError as exc:
            self.send_json({"error": exc.detail})
