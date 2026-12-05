import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

import main


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.user = SimpleNamespace(id=uuid4(), email="user@example.com")
        self.session_id = uuid4()

    def tearDown(self):
        self.client.close()
        main.app.dependency_overrides.clear()

    def test_login_validates_email_and_sets_http_only_session_cookie(self):
        with patch.object(main, "create_user_session", new_callable=AsyncMock) as create:
            create.return_value = (self.user, self.session_id)
            invalid = self.client.post("/api/auth/login", json={"email": "not-an-email"})
            self.assertEqual(invalid.status_code, 422)
            create.assert_not_awaited()

            response = self.client.post("/api/auth/login", json={"email": " USER@EXAMPLE.COM "})
            self.assertEqual(response.status_code, 200)
            create.assert_awaited_once_with("user@example.com")
            self.assertEqual(response.json(), {"id": str(self.user.id), "email": self.user.email})
            self.assertEqual(self.client.cookies.get("finbot_session"), str(self.session_id))
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            self.assertIn("SameSite=lax", response.headers["set-cookie"])

    def test_session_lookup_and_logout(self):
        self.client.cookies.set("finbot_session", str(self.session_id), domain="testserver.local", path="/")
        with patch.object(main, "get_session_user", new_callable=AsyncMock, return_value=self.user) as lookup:
            response = self.client.get("/api/auth/me")
            self.assertEqual(response.status_code, 200)
            lookup.assert_awaited_once_with(self.session_id)
        with patch.object(main, "delete_user_session", new_callable=AsyncMock) as revoke:
            response = self.client.post("/api/auth/logout")
            self.assertEqual(response.status_code, 204)
            revoke.assert_awaited_once_with(self.session_id)
            self.assertIsNone(self.client.cookies.get("finbot_session"))

    def test_unauthenticated_or_expired_session_is_rejected(self):
        self.assertEqual(self.client.get("/api/conversations").status_code, 401)
        self.assertEqual(self.client.get("/api/chat/config").status_code, 401)
        self.client.cookies.set("finbot_session", str(self.session_id))
        with patch.object(main, "get_session_user", new_callable=AsyncMock, return_value=None):
            self.assertEqual(self.client.get("/api/conversations").status_code, 401)

    def test_untrusted_origin_cannot_modify_session(self):
        response = self.client.post(
            "/api/auth/login",
            json={"email": "user@example.com"},
            headers={"Origin": "https://untrusted.example"},
        )
        self.assertEqual(response.status_code, 403)

    def test_conversations_are_filtered_and_other_users_conversations_are_inaccessible(self):
        main.app.dependency_overrides[main.current_user] = lambda: self.user
        conversation_id = uuid4()
        conversation = SimpleNamespace(id=conversation_id, title="Chat", updated_at=datetime.now(timezone.utc))
        with patch.object(main, "get_conversations", new_callable=AsyncMock, return_value=[conversation]) as get:
            response = self.client.get("/api/conversations")
            self.assertEqual(response.json()[0]["id"], str(conversation_id))
            get.assert_awaited_once_with(user_id=self.user.id)
        with patch.object(main, "owns_conversation", new_callable=AsyncMock, return_value=False) as owns:
            with patch.object(main, "get_messages", new_callable=AsyncMock) as messages:
                self.assertEqual(self.client.get(f"/api/{conversation_id}").status_code, 404)
                self.assertEqual(
                    self.client.post(f"/api/{conversation_id}/messages", data={"query": "hello", "model": "demo"}).status_code,
                    404,
                )
                messages.assert_not_awaited()
                owns.assert_any_await(conversation_id, self.user.id)

    def test_first_and_follow_up_messages_stream_and_persist_responses(self):
        main.app.dependency_overrides[main.current_user] = lambda: self.user
        conversation_id = uuid4()
        history = [SimpleNamespace(role="user", content="Earlier question")]

        class FakeAgent:
            async def arun(self, query, previous):
                self.received = (query, previous)
                yield {"type": "complete", "response": "Agent answer"}

        agent = FakeAgent()
        main.app.state.default_chat_method = "general"
        main.app.state.chat_agents = {"general": agent}
        main.app.state.chat_agents_lock = asyncio.Lock()
        with (
            patch.object(main, "create_conversation", new_callable=AsyncMock, return_value=SimpleNamespace(id=conversation_id)),
            patch.object(main, "owns_conversation", new_callable=AsyncMock, return_value=True),
            patch.object(main, "get_messages", new_callable=AsyncMock, return_value=history),
            patch.object(main, "create_message", new_callable=AsyncMock) as create_message,
        ):
            first = self.client.post("/api/messages", data={"query": "First", "model": "demo"})
            self.assertEqual(first.status_code, 200)
            self.assertIn('"response": "Agent answer"', first.text)
            self.assertEqual(agent.received, ("First", []))
            create_message.assert_any_await(conversation_id=conversation_id, role="assistant", content="Agent answer")

            follow_up = self.client.post(
                f"/api/{conversation_id}/messages", data={"query": "Next", "model": "demo"}
            )
            self.assertEqual(follow_up.status_code, 200)
            self.assertEqual(agent.received, ("Next", [{"role": "user", "content": "Earlier question"}]))

    def test_chat_method_is_selected_per_request_and_default_is_preserved(self):
        main.app.dependency_overrides[main.current_user] = lambda: self.user
        conversation_id = uuid4()

        class FakeAgent:
            def __init__(self, name):
                self.name = name
                self.received = []

            async def arun(self, query, history):
                self.received.append((query, history))
                yield {"type": "complete", "response": self.name}

        general = FakeAgent("general")
        compiler = FakeAgent("compiler")
        main.app.state.default_chat_method = "general"
        main.app.state.chat_agents = {"general": general}
        main.app.state.chat_agents_lock = asyncio.Lock()
        history = [SimpleNamespace(role="user", content="Earlier question")]
        with (
            patch.object(main, "create_chat_agent", return_value=compiler) as factory,
            patch.object(main, "create_conversation", new_callable=AsyncMock, return_value=SimpleNamespace(id=conversation_id)) as create,
            patch.object(main, "owns_conversation", new_callable=AsyncMock, return_value=True),
            patch.object(main, "get_messages", new_callable=AsyncMock, return_value=history),
            patch.object(main, "create_message", new_callable=AsyncMock),
        ):
            self.assertEqual(self.client.get("/api/chat/config").json(), {"default_method": "general"})
            first = self.client.post("/api/messages", data={"query": "First", "model": "demo", "method": "llm_compiler"})
            self.assertIn('"response": "compiler"', first.text)
            follow_up = self.client.post(
                f"/api/{conversation_id}/messages",
                data={"query": "Next", "model": "demo", "method": "general"},
            )
            self.assertIn('"response": "general"', follow_up.text)
            legacy = self.client.post("/api/messages", data={"query": "Default", "model": "demo"})
            self.assertIn('"response": "general"', legacy.text)
            again = self.client.post("/api/messages", data={"query": "Again", "model": "demo", "method": "llm_compiler"})
            self.assertIn('"response": "compiler"', again.text)
            factory.assert_called_once_with("llm_compiler")
            self.assertEqual(general.received[0], ("Next", [{"role": "user", "content": "Earlier question"}]))
            before_invalid = create.await_count
            invalid = self.client.post("/api/messages", data={"query": "Hi", "model": "demo", "method": "invalid"})
            self.assertEqual(invalid.status_code, 422)
            self.assertEqual(create.await_count, before_invalid)

    def test_unavailable_method_returns_error_without_creating_conversation(self):
        main.app.dependency_overrides[main.current_user] = lambda: self.user
        main.app.state.default_chat_method = "general"
        main.app.state.chat_agents = {"general": object()}
        main.app.state.chat_agents_lock = asyncio.Lock()
        with (
            patch.object(main, "create_chat_agent", side_effect=ValueError("missing configuration")),
            patch.object(main, "create_conversation", new_callable=AsyncMock) as create,
        ):
            response = self.client.post(
                "/api/messages", data={"query": "Hi", "model": "demo", "method": "llm_compiler"}
            )
            self.assertEqual(response.status_code, 503)
            self.assertIn("unavailable", response.json()["detail"])
            create.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
