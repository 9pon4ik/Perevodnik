"""First-launch and command-flow tests with no paid network calls."""
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from bridge.app import Application
from bridge.server import LocalServer
from bridge.storage import Store


class FirstRunTests(unittest.TestCase):
    def test_local_server_starts_without_reverse_dns(self):
        with patch("socket.getfqdn", side_effect=AssertionError("Unexpected DNS lookup")):
            with LocalServer(0, None) as server:
                self.assertEqual(server.server_name, "127.0.0.1")
                self.assertGreater(server.server_port, 0)
                self.assertEqual(server.server_port, server.socket.getsockname()[1])
                self.assertEqual(server.origin, f"http://127.0.0.1:{server.server_port}")

    def test_launch_and_read_initial_settings(self):
        root = Path(__file__).parent.parent
        with tempfile.TemporaryDirectory(prefix="Panel test ") as tmp:
            directory = Path(tmp) / "Тест запуска"
            with subprocess.Popen(
                [sys.executable, "-B", "-X", "utf8", str(root / "run.py"),
                 "--no-browser", "--data-dir", str(directory), "--port", "0"],
                cwd=tmp, stdout=subprocess.PIPE, encoding="utf-8"
            ) as process:
                watchdog = threading.Timer(15, process.kill)
                watchdog.start()
                try:
                    line = process.stdout.readline()
                    ready = re.search(r"127[.]0[.]0[.]1:(\d+)", line)
                    self.assertIsNotNone(
                        ready, f"Panel did not report its URL within 15s. "
                        f"First output line {line!r}, exit code {process.poll()!r}."
                    )
                    port = int(ready[1])
                    client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                    try:
                        client.request("GET", "/")
                        response = client.getresponse()
                        self.assertEqual(response.status, 200)
                        html = response.read().decode()
                        key = re.search(r'name="panel-key" content="([^"]+)"', html)[1]
                        self.assertNotIn("{{NONCE}}", html)
                        client.request("POST", "/api/state", b"{}", {
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{port}",
                            "X-Panel-Key": key,
                        })
                        response = client.getresponse()
                        self.assertEqual(response.status, 200)
                        state = json.loads(response.read())
                        self.assertEqual(state["mode"], "auto")
                        self.assertEqual(state["provider"], "lmstudio")
                        self.assertFalse(state["has_token"])
                        self.assertFalse(state["bot"]["running"])
                        self.assertTrue((directory / "state.sqlite3").is_file())
                    finally:
                        client.close()
                finally:
                    watchdog.cancel()
                    if process.poll() is None:
                        process.terminate()
                    process.wait(timeout=5)

    def test_question_and_translation_use_different_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "state.sqlite3")
            try:
                app = Application(store)
                app.request("/api/model", dict(provider="lmstudio", model="test",
                                               base_url="http://127.0.0.1:1234"))
                send = app.engine.telegram
                question = "Как перенести встречу на пятницу?"
                with patch("bridge.providers.complete", return_value="OK") as reply:
                    send(17, question)
                    self.assertIn("translator", reply.call_args.args[1][0]["content"])
                    send(17, "/chat")
                    send(17, question)
                    self.assertNotIn("translator", reply.call_args.args[1][0]["content"])
                    self.assertEqual(len(reply.call_args.args[1]), 2)
                    send(17, "Короче")
                    self.assertEqual(len(reply.call_args.args[1]), 4)
                    send(17, "/auto")
                    send(17, question)
                    self.assertIn("translator", reply.call_args.args[1][0]["content"])
                    self.assertEqual(len(reply.call_args.args[1]), 2)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
