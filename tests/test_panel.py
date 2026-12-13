"""Round trips through the local HTTP panel, real SQLite, and offline model/bot stubs."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from bridge.app import Application
from bridge.engine import profile
from bridge.providers import ProviderError
from bridge.server import LocalServer
from bridge.storage import Store
from bridge.telegram import TelegramError

LM = {"provider": "lmstudio", "model": "sample", "base_url": "http://localhost:1234/v1/"}
OLLAMA = {"provider": "ollama", "model": "sample", "base_url": "http://127.0.0.1:11434"}
PREFS = {"mode": "chat", "lang": "es", "memory": 2, "instruction": "Answer briefly."}
CHAT = {"text": "Привет! 👋", "mode": "chat", "lang": "es"}
BOT = {"action": "save", "ids": "83, 21 21", "token": "42:test_token", "autostart": True}


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "panel.sqlite"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)

        self.complete = self.stub("bridge.providers.complete")
        self.complete.return_value = "Hola 👋"
        self.models = self.stub("bridge.providers.list_models")
        self.models.return_value = ["sample", "another"]
        self.bot = self.stub("bridge.app.TelegramBot").return_value
        self.bot.status.return_value = {"running": False, "username": "", "error": ""}
        self.app = Application(self.store)

        self.server = LocalServer(0, self.app)
        self.addCleanup(self.server.server_close)
        worker = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def stub(self, name):
        mock = patch(name, autospec=True)
        self.addCleanup(mock.stop)
        return mock.start()

    def post(self, endpoint, data=None, *, status=200, **headers):
        defaults = {
            "Content-Type": "application/json",
            "X-Panel-Key": self.server.nonce,
            "Origin": self.server.origin,
        }
        body = json.dumps({} if data is None else data, ensure_ascii=False).encode()
        client = http.client.HTTPConnection(*self.server.server_address, timeout=4)
        try:
            client.request("POST", "/api/" + endpoint, body=body, headers={**defaults, **headers})
            response = client.getresponse()
            result = json.loads(response.read())
            self.assertEqual(response.status, status, result)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            if status != 200:
                self.assertTrue(result["error"])
            return result
        finally:
            client.close()

    def test_select_model_translate_and_send_to_chat(self):
        state = self.post("state")
        self.assertIn("es", state["languages"])
        self.assertFalse(state["has_token"])
        self.post("send", CHAT, status=400)
        self.complete.assert_not_called()
        self.assertEqual(self.post("models", LM)["models"], ["sample", "another"])
        self.assertEqual(self.post("state"), state)  # Discovery does not select a model.
        chosen = self.post("model", LM)["profiles"]["lmstudio"]
        self.assertEqual(chosen["base_url"], "http://127.0.0.1:1234")
        self.assertEqual(self.post("prefs", PREFS)["lang"], "es")
        self.assertEqual(self.post("send", {**CHAT, "mode": "auto"})["reply"], "Hola 👋")
        self.assertIn("Spanish", self.complete.call_args.args[1][0]["content"])
        self.assertEqual(self.post("history")["history"], [])
        self.post("send", CHAT)
        config, messages = self.complete.call_args.args
        self.assertEqual(config["model"], LM["model"])
        self.assertEqual(messages[0]["content"], PREFS["instruction"])
        self.assertEqual(self.post("history")["history"], [
            {"role": "user", "content": CHAT["text"]},
            {"role": "assistant", "content": "Hola 👋"},
        ])

    def test_retention_and_panel_clear_across_models(self):
        self.post("model", LM)
        self.post("prefs", {**PREFS, "memory": 1})
        self.post("send", CHAT)
        self.post("send", {**CHAT, "text": "next"})
        history = self.post("history")["history"]
        self.assertEqual([msg["content"] for msg in history], ["next", "Hola 👋"])
        self.app.engine.telegram(21, "independent")
        self.post("model", OLLAMA)
        self.assertEqual(self.post("history")["history"], [])
        self.post("send", CHAT)
        self.post("clear")
        self.assertEqual(self.post("history")["history"], [])
        self.post("model", LM)
        self.assertEqual(self.post("history")["history"], [])
        cfg = profile(self.store.settings())
        self.assertEqual(self.store.history(21, cfg, 1)[0]["content"], "independent")
        self.post("prefs", {**PREFS, "memory": 0})
        self.assertEqual(self.store.history(21, cfg, 1), [])
        self.post("send", CHAT)
        self.post("prefs", PREFS)
        self.assertEqual(self.post("history")["history"], [])

    def test_model_keys_stay_in_their_profiles(self):
        self.post("model", {**LM, "api_key": "test-key"})
        self.post("model", {**OLLAMA, "api_key": "ignored"})
        self.post("send", CHAT)
        self.assertEqual(self.complete.call_args.args[0]["api_key"], "")
        self.post("models", {"provider": "openai"}, status=400)
        self.post("models", {**LM, "base_url": "http://localhost:4321"}, status=400)
        self.models.assert_not_called()
        state = self.post("model", LM)
        self.assertNotIn("test-key", json.dumps(state))
        self.assertTrue(state["profiles"]["lmstudio"]["has_key"])
        self.post("send", CHAT)
        self.assertEqual(self.complete.call_args.args[0]["api_key"], "test-key")
        state = self.post("model", {**LM, "forget": True})
        self.assertFalse(state["profiles"]["lmstudio"]["has_key"])

    def test_telegram_save_restart_start_stop(self):
        state = self.post("telegram", BOT)
        self.assertTrue(state["has_token"])
        self.assertNotIn(BOT["token"], json.dumps(state))
        self.assertEqual(state["allowed_ids"], [21, 83])
        self.bot.start.assert_not_called()
        reopened = Store(self.path)
        self.addCleanup(reopened.close)
        Application(reopened).autostart()
        self.bot.start.assert_called_once_with(BOT["token"], [21, 83])
        self.post("telegram", {"action": "start", "ids": "21"})
        self.bot.start.assert_called_with(BOT["token"], [21])
        self.bot.status.return_value = {"running": True, "username": "sample_bot", "error": ""}
        self.assertTrue(self.post("status")["running"])
        self.post("telegram", BOT, status=400)
        self.assertFalse(self.post("telegram", {"action": "stop"})["autostart"])
        self.bot.stop.assert_called_once()
        self.bot.status.return_value["running"] = False
        state = self.post("telegram", {"action": "save", "forget": True})
        self.assertFalse(state["has_token"])

    def test_invalid_settings_are_not_committed(self):
        old = self.post("state")
        for endpoint, data in [
            ("model", {**LM, "model": ""}),
            ("model", {"provider": "openai", "model": "sample"}),
            ("prefs", {**PREFS, "memory": True}),
            ("prefs", {**PREFS, "memory": 21}),
            ("prefs", {**PREFS, "lang": "xx"}),
            ("telegram", {**BOT, "ids": "21, user"}),
            ("telegram", {"action": "start"}),
            ("state", ["bad shape"]),
        ]:
            with self.subTest(endpoint=endpoint, data=data):
                self.post(endpoint, data, status=400)
                self.assertEqual(self.post("state"), old)
        self.bot.start.assert_not_called()

    def test_provider_and_telegram_failures_are_recoverable(self):
        self.post("model", LM)
        self.bot.start.side_effect = TelegramError("Unavailable")
        self.post("telegram", {**BOT, "action": "start"}, status=400)
        self.assertFalse(self.post("state")["has_token"])
        self.complete.side_effect = ProviderError("Unavailable")
        self.post("send", CHAT, status=400)
        self.assertEqual(self.post("history")["history"], [])
        self.complete.side_effect = None
        self.assertEqual(self.post("send", CHAT)["reply"], "Hola 👋")

    def test_stale_panel_must_reload(self):
        self.post("model", LM, status=403, **{"X-Panel-Key": "old-panel"})
        self.assertFalse(self.post("state")["profiles"]["lmstudio"]["model"])


if __name__ == "__main__":
    unittest.main()
