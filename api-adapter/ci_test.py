import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app


TOKEN = "a" * 64
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class AdapterCITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app)
        self.upstream = patch.object(
            app, "upstream_post", return_value=(200, {
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hello"},
                    "finish_reason": "stop",
                }],
                "usage": {
                    "prompt_tokens": 2,
                    "completion_tokens": 1,
                    "total_tokens": 3,
                },
            })
        )
        self.mock_upstream = self.upstream.start()
        self.addCleanup(self.upstream.stop)

    def test_root_is_public(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["version"], "0.3.0")

    def test_models_requires_authentication(self):
        self.assertEqual(self.client.get("/v1/models").status_code, 401)
        response = self.client.get("/v1/models", headers=AUTH)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"][0]["id"], "bitnet")

    def test_chat_requires_authentication(self):
        response = self.client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
        self.assertEqual(response.status_code, 401)
        self.mock_upstream.assert_not_called()

    def test_chat_completion_maps_model_and_token_alias(self):
        response = self.client.post(
            "/v1/chat/completions",
            headers=AUTH,
            json={
                "model": "any-client-model",
                "messages": [{"role": "user", "content": "Hello"}],
                "max_completion_tokens": 12,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["model"], "bitnet")
        sent_payload = self.mock_upstream.call_args.args[1]
        self.assertEqual(sent_payload["model"], "bitnet")
        self.assertEqual(sent_payload["max_tokens"], 12)
        self.assertNotIn("max_completion_tokens", sent_payload)

    def test_invalid_message_is_rejected_before_upstream(self):
        response = self.client.post(
            "/v1/chat/completions",
            headers=AUTH,
            json={"messages": [{"role": "tool", "content": "Hello"}]},
        )
        self.assertEqual(response.status_code, 400)
        self.mock_upstream.assert_not_called()

    def test_streaming_is_rejected(self):
        response = self.client.post(
            "/v1/chat/completions",
            headers=AUTH,
            json={
                "messages": [{"role": "user", "content": "Hello"}],
                "stream": True,
            },
        )
        self.assertEqual(response.status_code, 501)
        self.mock_upstream.assert_not_called()

    def test_upstream_error_is_returned(self):
        self.mock_upstream.return_value = (
            502,
            {"error": {"message": "BitNet inference server is unavailable."}},
        )
        response = self.client.post(
            "/v1/chat/completions",
            headers=AUTH,
            json={"messages": [{"role": "user", "content": "Hello"}]},
        )
        self.assertEqual(response.status_code, 502)
        self.assertIn("unavailable", response.json()["error"]["message"])

    def test_json_object_mode_uses_completion_endpoint(self):
        self.mock_upstream.return_value = (
            200,
            {
                "content": '{"ok": true}',
                "tokens_evaluated": 4,
                "tokens_predicted": 3,
                "stop": True,
            },
        )
        response = self.client.post(
            "/v1/chat/completions",
            headers=AUTH,
            json={
                "messages": [{"role": "user", "content": "Return an object"}],
                "response_format": {"type": "json_object"},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["choices"][0]["message"]["content"], '{"ok": true}')
        self.assertEqual(self.mock_upstream.call_args.args[0], "/completion")
        self.assertIn("grammar", self.mock_upstream.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
