"""Offline checks for provider payloads, response parsing and user-facing errors."""

import json
import unittest
from unittest.mock import patch

from bridge.providers import ProviderError, complete, list_models, validate_base_url


LM = {"provider": "lmstudio", "base_url": "http://localhost:1234/v1/", "model": "q"}
OLLAMA = {"provider": "ollama", "base_url": "http://[::1]:11434/api", "model": "r"}
CLOUD = {"provider": "openai", "api_key": "test-key", "model": "text-model"}
MESSAGES = [
    {"role": "system", "content": "Translate into Russian."},
    {"role": "user", "content": "Hello"},
]


class ProviderTests(unittest.TestCase):
    def setUp(self):
        for name in ("HTTPConnection", "HTTPSConnection"):
            mock = patch("bridge.providers.http.client." + name)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())

    def reply(self, body, *, cloud=False, status=200):
        factory = self.HTTPSConnection if cloud else self.HTTPConnection
        conn = factory.return_value
        response = conn.getresponse.return_value
        response.status = status
        response.read.return_value = json.dumps(body).encode()
        return conn

    def test_loopback_addresses(self):
        for config, expected in [(LM, "http://127.0.0.1:1234"), (OLLAMA, "http://[::1]:11434")]:
            self.assertEqual(validate_base_url(config["provider"], config["base_url"]), expected)
        for url in [
            "http://example.com:1234", "https://127.0.0.1:1234", "http://127.0.0.1:1234?key=test",
            "http://localhost:0", "http://localhost:66666", "http://127.0.0.1:1234/api",
            "http://localhost:1234/extra", "http://localhost:1234@example.com:80",
        ]:
            with self.subTest(url=url), self.assertRaises(ProviderError):
                list_models({**LM, "base_url": url})
        with self.assertRaises(ProviderError):
            list_models({**CLOUD, "base_url": "http://localhost:1234"})
        self.HTTPConnection.assert_not_called()
        self.HTTPSConnection.assert_not_called()

    def test_lmstudio_list(self):
        conn = self.reply({"data": [{"id": "z"}, {"id": "a"}, {"id": "a"}, {}]})
        self.assertEqual(list_models(LM), ["a", "z"])
        self.HTTPConnection.assert_called_once_with("127.0.0.1", 1234, timeout=12)
        self.assertEqual(conn.request.call_args.args, ("GET", "/v1/models"))

    def test_lmstudio_chat(self):
        conn = self.reply({"choices": [{"message": {
            "content": "<think>thinking\nmore</think> Привет! ", "reasoning_content": "ignored",
        }}]})
        self.assertEqual(complete({**LM, "api_key": "local-key"}, MESSAGES), "Привет!")
        self.assertEqual(conn.request.call_args.args, ("POST", "/v1/chat/completions"))
        kwargs = conn.request.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer local-key")
        self.assertEqual(json.loads(kwargs["body"]), {"model": "q", "messages": MESSAGES, "stream": False})

    def test_ollama_list_and_chat(self):
        conn = self.reply({"models": [{"name": "a:latest"}, {"model": "b"}]})
        self.assertEqual(list_models(OLLAMA), ["a:latest", "b"])
        self.assertEqual(conn.request.call_args.args, ("GET", "/api/tags"))
        self.reply({"message": {"content": "Привет!", "thinking": "ignored"}})
        self.assertEqual(complete({**OLLAMA, "api_key": "ignored"}, MESSAGES), "Привет!")
        self.HTTPConnection.assert_called_with("::1", 11434, timeout=120)
        self.assertEqual(conn.request.call_args.args, ("POST", "/api/chat"))
        kwargs = conn.request.call_args.kwargs
        self.assertNotIn("Authorization", kwargs["headers"])
        self.assertEqual(json.loads(kwargs["body"]), {"model": "r", "messages": MESSAGES, "stream": False})

    def test_openai_responses(self):
        conn = self.reply({"output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "phase": "commentary", "content": [{"type": "output_text", "text": "..."}]},
            {"type": "message", "content": [
                {"type": "output_text", "text": "Привет"},
                {"type": "output_text", "text": "!"},
            ]},
        ]}, cloud=True)
        self.assertEqual(complete(CLOUD, MESSAGES), "Привет!")
        self.HTTPSConnection.assert_called_once_with("api.openai.com", timeout=120)
        self.assertEqual(conn.request.call_args.args, ("POST", "/v1/responses"))
        kwargs = conn.request.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(json.loads(kwargs["body"]), {
            "model": "text-model", "input": MESSAGES, "store": False,
        })

    def test_openai_list_requires_key(self):
        with self.assertRaises(ProviderError):
            list_models({**CLOUD, "api_key": ""})
        self.HTTPSConnection.assert_not_called()
        conn = self.reply({"data": [{"id": "sample"}]}, cloud=True)
        self.assertEqual(list_models(CLOUD), ["sample"])
        self.assertEqual(conn.request.call_args.args, ("GET", "/v1/models"))

    def test_no_answer_or_incomplete_text(self):
        for cfg, data in [
            (LM, {"choices": []}),
            (LM, {"choices": [{"message": {"content": "<think>partial"}}]}),
            (LM, {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]}),
            (OLLAMA, {"message": {"thinking": "nothing here"}}),
            (CLOUD, {"output": [{"type": "reasoning"}]}),
            (CLOUD, {"status": "incomplete", "output": []}),
            (CLOUD, {"output": [{"type": "message", "content": [{"type": "refusal"}]}]}),
        ]:
            with self.subTest(data=data), self.assertRaises(ProviderError):
                self.reply(data, cloud=cfg == CLOUD)
                complete(cfg, MESSAGES)

    def test_no_redirects_or_raw_errors(self):
        for status in (301, 307, 401, 429, 500):
            with self.subTest(status=status):
                conn = self.reply({"error": "secret reply"}, cloud=True, status=status)
                conn.reset_mock()
                with self.assertRaises(ProviderError) as error:
                    list_models(CLOUD)
                self.assertNotIn("secret", str(error.exception))
                self.assertNotIn("test-key", str(error.exception))
                conn.request.assert_called_once()
                conn.getresponse.return_value.read.assert_not_called()
                conn.close.assert_called_once()

    def test_safe_transport_errors(self):
        conn = self.reply({})
        for exc in (TimeoutError("secret"), ConnectionRefusedError("secret")):
            conn.request.side_effect = exc
            with self.assertRaises(ProviderError) as error:
                list_models(LM)
            self.assertNotIn("secret", str(error.exception))
        conn.request.side_effect = None
        conn.getresponse.return_value.read.return_value = b"secret, not JSON"
        with self.assertRaises(ProviderError) as error:
            complete(LM, MESSAGES)
        self.assertNotIn("secret", str(error.exception))


if __name__ == "__main__":
    unittest.main()
