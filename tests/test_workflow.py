"""Run a real local provider adapter against a minimal, temporary test server."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest

from bridge.app import Application
from bridge.engine import InputError
from bridge.storage import Store


@contextmanager
def local_model():
    requests = []

    class Model(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, obj):
            data = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/v1/models":
                self.respond({"data": [{"id": "test"}]})
            elif self.path == "/api/tags":
                self.respond({"models": [{"name": "test"}]})
            else:
                self.send_error(404)

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(data)
            message = {"role": "assistant", "content": "Тестовый ответ"}
            if self.path == "/v1/chat/completions":
                self.respond({"choices": [{"message": message}]})
            elif self.path == "/api/chat":
                self.respond({"message": message, "done": True})
            else:
                self.send_error(404)

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
        worker = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            worker.join(2)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "state.sqlite3")
        self.addCleanup(self.store.close)
        self.app = Application(self.store)

    def test_change_servers_and_keep_telegram_separate(self):
        with local_model() as (base, requests):
            for name in ("lmstudio", "ollama"):
                params = {"provider": name, "base_url": base}
                self.assertEqual(self.app.request("/api/models", params)["models"], ["test"])
                self.app.request("/api/model", dict(params, model="test"))
                self.app.engine.telegram(50, "/chat")
                self.assertEqual(self.app.engine.telegram(50, "Привет"), "Тестовый ответ")
                self.assertEqual(len(requests[-1]["messages"]), 2)
                self.app.engine.telegram(50, "Как дела?")
                self.assertEqual(len(requests[-1]["messages"]), 4)
                self.app.engine.telegram(50, "/tr en Кто здесь?")
                self.assertEqual(len(requests[-1]["messages"]), 2)
                self.assertIn("into English", requests[-1]["messages"][0]["content"])
                self.assertEqual(self.app.request("/api/history", {})["history"], [])
                self.app.request("/api/send", {"mode": "chat", "text": "Hi", "lang": "en"})
                self.assertEqual(len(requests[-1]["messages"]), 2)
                self.assertEqual(requests[-1]["model"], "test")

    def test_remove_cloud_key_without_switching_services(self):
        self.app.request("/api/model", {"provider": "openai", "model": "sample", "api_key": "test"})
        self.app.request("/api/forget-key", {"provider": "openai"})
        self.assertFalse(self.app.state()["profiles"]["openai"]["has_key"])
        self.assertEqual(self.app.state()["provider"], "openai")
        with self.assertRaises(InputError):
            self.app.request("/api/send", dict(text="Hello", mode="chat", lang="en"))


if __name__ == "__main__":
    unittest.main()
