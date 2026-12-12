import json
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, TransactionTestCase, override_settings

from jarvis_ai.asgi import application

from .models import Conversation, Message, Task


def ask(client, message, pk=None, **extra):
    return client.post(
        "/api/response/",
        {"message": message, "conversation_id": pk, **extra},
        content_type="application/json",
    )


@override_settings(DEBUG=True, AI_PROVIDER="builtin", SECURE_SSL_REDIRECT=False)
class ChatTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_home_creates_no_empty_chats(self):
        self.assertContains(self.client.get("/"), "How can I")
        self.client.get("/chat/")
        self.assertFalse(Conversation.objects.exists())

    def test_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.get("/")
        self.assertEqual(ask(client, "hi").status_code, 403)
        client.defaults["HTTP_X_CSRFTOKEN"] = client.cookies["csrftoken"].value
        self.assertEqual(ask(client, "hi").status_code, 200)

    def test_rejects_invalid_inputs(self):
        for data in ["{", "null", "[]", '{"message":"\\ud800"}']:
            self.assertEqual(
                self.client.post(
                    "/api/response/", data, content_type="application/json"
                ).status_code,
                400,
            )
        for msg in [None, {}, [], "   ", "a" * 6001]:
            self.assertEqual(ask(self.client, msg).status_code, 400)
        for zone in ["invalid", None, "a" * 300, [], "/etc"]:
            self.assertEqual(ask(self.client, "time", timezone=zone).status_code, 400)
        self.assertEqual(ask(self.client, "hi", True).status_code, 400)
        self.assertFalse(Conversation.objects.exists())

    def test_guests_cannot_read_modify_or_delete_other_chats(self):
        pk = ask(self.client, "hi").json()["conversation_id"]
        other = Client()
        path = f"/api/conversation/{pk}/"
        self.assertEqual(other.get(f"/chat/{pk}/").status_code, 404)
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.delete(path).status_code, 404)
        self.assertEqual(ask(other, "hello", pk).status_code, 404)
        self.assertEqual(len(self.client.get(path).json()["conversation"]["messages"]), 2)
        self.assertEqual(self.client.delete(path).status_code, 200)
        self.assertFalse(Message.objects.exists())

    def test_legacy_unowned_records_are_private(self):
        old = Conversation.objects.create(title="Old")
        self.assertEqual(self.client.get(f"/chat/{old.id}/").status_code, 404)

    @override_settings(DEBUG=False)
    def test_login_required_and_user_scoped(self):
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(ask(self.client, "hi").status_code, 401)
        first = get_user_model().objects.create_user("first")
        self.client.force_login(first)
        pk = ask(self.client, "hi").json()["conversation_id"]
        self.client.force_login(get_user_model().objects.create_user("second"))
        self.assertEqual(ask(self.client, "hi", pk).status_code, 404)
        self.client.force_login(first)
        self.assertEqual(ask(self.client, "hello", pk).status_code, 200)

    def test_tasks_in_chat_and_dialog(self):
        ask(self.client, "Jarvis, add task: Read notes")
        task = Task.objects.get()
        self.assertEqual(task.title, "Read notes")
        self.assertIn("Read notes", ask(self.client, "Show my tasks.").json()["response"])
        other = Client()
        path = f"/api/tasks/{task.id}/"
        self.assertEqual(other.delete(path).status_code, 404)
        ask(other, f"Complete task #{task.id}")
        task.refresh_from_db()
        self.assertFalse(task.completed)
        ask(self.client, f"Complete task #{task.id}")
        task.refresh_from_db()
        self.assertTrue(task.completed)
        self.assertEqual(
            self.client.patch(
                path, {"completed": False}, content_type="application/json"
            ).status_code,
            200,
        )
        self.assertFalse(self.client.get("/api/tasks/").json()["tasks"][0]["completed"])
        self.client.delete(path)
        self.assertFalse(Task.objects.exists())
        self.assertFalse(Message.objects.filter(include_in_context=True).exists())

    def test_calculator(self):
        for expr, expected in [
            ("What is 18% of 1250?", "225"),
            ("0.1 + 0.2", "0.3"),
            ("(3 + 4) × 2", "14"),
            ("2^8", "256"),
            ("4 ÷ 0", "Check"),
            ("9^999999999", "Check"),
        ]:
            self.assertIn(expected, ask(self.client, expr).json()["response"])

    @patch("core.chat.timezone.now", return_value=datetime(2026, 1, 1, 21, tzinfo=timezone.utc))
    def test_time_zone_rollover(self, now):
        result = ask(self.client, "What's today's date?", timezone="Asia/Kolkata").json()
        self.assertIn("02 January 2026", result["response"])
        self.assertEqual(datetime.fromisoformat(result["timestamp"]), now.return_value)

    @patch("core.commands.wikipedia")
    def test_optional_encyclopedia_answers(self, lookup):
        from .ai_service import Answer

        lookup.return_value = Answer("A web framework.")
        ask(self.client, "What is Django?")
        ask(self.client, "What is my schedule?", wiki_questions=True)
        lookup.assert_not_called()
        result = ask(self.client, "What is Django?", wiki_questions=True)
        lookup.assert_called_once_with("Django")
        self.assertEqual(result.json()["response"], "A web framework.")

    def test_builtin_is_honest(self):
        for text in ["history of Python", "explain time complexity", "update a model"]:
            self.assertIn("language model", ask(self.client, text).json()["response"])

    @override_settings(AI_PROVIDER="openai", OPENAI_WEB_SEARCH=True, OPENAI_API_KEY="test-only")
    @patch("core.ai_service.fetch")
    def test_openai_context_and_citations(self, fetch):
        fetch.return_value = {
            "output": [
                {"type": "web_search_call"},
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "A summary",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "title": "Source",
                                    "url": "https://example.org",
                                }
                            ],
                        }
                    ],
                },
            ]
        }
        pk = ask(self.client, "Explain time complexity").json()["conversation_id"]
        ask(self.client, "Add task: Private", pk)
        ask(self.client, "another conversation")
        result = ask(self.client, "Give an example", pk).json()
        payload = fetch.call_args.kwargs["payload"]
        self.assertEqual(
            [m["content"] for m in payload["input"]],
            ["Explain time complexity", "A summary", "Give an example"],
        )
        self.assertEqual(payload["tools"], [{"type": "web_search"}])
        self.assertFalse(payload["store"])
        self.assertEqual(result["sources"][0]["title"], "Source")
        saved = self.client.get(f"/api/conversation/{pk}/").json()["conversation"]
        self.assertEqual(saved["messages"][-1]["sources"], result["sources"])

    @override_settings(AI_PROVIDER="ollama", OLLAMA_MODEL="qwen3.5:4b")
    @patch("core.ollama.httpx.post")
    def test_local_answers_and_followups(self, post):
        post.return_value.json.return_value = {"message": {"content": "Local answer"}}
        data = ask(self.client, "Explain Python").json()
        self.assertEqual(data["response"], "Local answer")
        ask(self.client, "Give me an example", data["conversation_id"])
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "qwen3.5:4b")
        self.assertFalse(payload["stream"])
        self.assertFalse(payload["think"])
        self.assertFalse(post.call_args.kwargs["trust_env"])
        self.assertEqual(
            [m["content"] for m in payload["messages"][1:]],
            ["Explain Python", "Local answer", "Give me an example"],
        )

    @override_settings(AI_PROVIDER="ollama", OLLAMA_MODEL="qwen3.5:4b")
    @patch("core.ollama.httpx.get")
    def test_model_status(self, get):
        for models, expected in [
            ([], "missing"),
            ([{"name": "qwen3.5:4b"}], "ready"),
            ([{"name": "qwen3.5:2b"}], "missing"),
        ]:
            get.return_value.json.return_value = {"models": models}
            self.assertEqual(self.client.get("/api/assistant/").json()["status"], expected)
        get.side_effect = httpx.ConnectError("private error")
        self.assertEqual(self.client.get("/api/assistant/").json()["status"], "offline")

    @override_settings(AI_PROVIDER="ollama", OPENAI_API_KEY="unused")
    @patch("core.ai_service.openai")
    @patch("core.ollama.httpx.post")
    def test_no_cloud_failover_or_error_in_history(self, post, cloud):
        post.side_effect = httpx.ConnectError("private error")
        result = ask(self.client, "Explain Python").json()
        self.assertIn("offline", result["response"])
        self.assertNotIn("private error", result["response"])
        self.assertFalse(Message.objects.filter(include_in_context=True).exists())
        self.assertEqual(ask(self.client, "3+4").json()["response"], "7")
        self.assertEqual(post.call_count, 1)
        cloud.assert_not_called()

    @override_settings(AI_PROVIDER="ollama")
    @patch("core.ollama.httpx.post")
    def test_local_errors(self, post):
        post.side_effect = httpx.ReadTimeout("private error")
        self.assertIn("too long", ask(self.client, "Explain Python").json()["response"])
        post.side_effect = httpx.HTTPStatusError(
            "private error",
            request=httpx.Request("POST", "http://localhost"),
            response=httpx.Response(404),
        )
        self.assertIn("ollama pull", ask(self.client, "Explain Python").json()["response"])

    @override_settings(
        AI_PROVIDER="ollama", OLLAMA_URL="http://127.0.0.1:11434", OLLAMA_MODEL="qwen3.5:4b"
    )
    @patch("start.shutil.which", return_value="ollama")
    @patch("start.subprocess.run")
    @patch("core.ollama.model_status")
    def test_launcher_only_pulls_missing_model(self, status, run, which):
        from django.conf import settings

        from start import prepare_ollama

        status.side_effect = ["ready", "missing", "ready"]
        prepare_ollama(settings, [])
        run.assert_not_called()
        prepare_ollama(settings, [])
        self.assertEqual(run.call_args.args[0], ["ollama", "pull", "qwen3.5:4b"])
        self.assertEqual(run.call_count, 1)

    @override_settings(AI_PROVIDER="openai")
    @patch("core.ai_service.fetch", side_effect=httpx.ReadTimeout("private error"))
    def test_no_raw_errors_or_invented_weather(self, fetch):
        for prompt in ["Write a poem", "Weather in Delhi", "Look up Django"]:
            result = ask(self.client, prompt).json()
            self.assertNotIn("private error", result["response"])
            self.assertNotIn("Sunny", result["response"])
        self.assertFalse(Message.objects.filter(include_in_context=True).exists())

    @patch("core.ai_service.fetch")
    def test_weather_and_wiki(self, fetch):
        fetch.side_effect = [
            {"results": [{"name": "Delhi", "latitude": 28.6, "longitude": 77.2}]},
            {
                "current": {
                    "time": "2026-01-01T15:00",
                    "temperature_2m": 19,
                    "relative_humidity_2m": 50,
                    "wind_speed_10m": 10,
                    "apparent_temperature": 17,
                }
            },
            {
                "query": {
                    "pages": [{"title": "Django (web framework)", "extract": "A Python framework"}]
                }
            },
        ]
        result = ask(self.client, "What's the weather like in Delhi?").json()
        self.assertIn("19°C", result["response"])
        self.assertEqual(result["sources"][0]["title"], "Open-Meteo")
        self.assertEqual(
            ask(self.client, "Look up Django").json()["response"], "A Python framework"
        )

    def test_rate_limit(self):
        for _ in range(30):
            self.assertEqual(ask(self.client, "time").status_code, 200)
        self.assertEqual(ask(self.client, "time").status_code, 429)


@override_settings(DEBUG=True, AI_PROVIDER="builtin", SECURE_SSL_REDIRECT=False)
class SocketTests(TransactionTestCase):
    def test_socket_enforces_ownership_and_persists(self):
        pk = ask(self.client, "hello").json()["conversation_id"]
        cookie = self.client.cookies.output(header="", sep=";").strip().encode()

        async def exercise():
            path = f"/ws/chat/{pk}/"
            for origin, session in [(b"https://example.org", cookie), (b"http://localhost", b"")]:
                denied = WebsocketCommunicator(
                    application, path, headers=[(b"origin", origin), (b"cookie", session)]
                )
                self.assertFalse((await denied.connect())[0])
                await denied.disconnect()
            socket = WebsocketCommunicator(
                application, path, headers=[(b"origin", b"http://localhost"), (b"cookie", cookie)]
            )
            self.assertTrue((await socket.connect())[0])
            await socket.send_to(text_data="bad")
            self.assertIn("error", await socket.receive_json_from())
            await socket.send_to(text_data=json.dumps({"message": "2+2"}))
            self.assertEqual((await socket.receive_json_from())["message"], "4")
            await socket.disconnect()

        async_to_sync(exercise)()
        self.assertEqual(Message.objects.count(), 4)
