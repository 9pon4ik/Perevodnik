"""Offline dialog tests using a real temporary SQLite database."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bridge.engine import MAX_INPUT, Engine, InputError, profile, useful_history
from bridge.providers import ProviderError
from bridge.storage import Store


class EngineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "data" / "test.sqlite"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.engine = Engine(self.store)
        self.select("lmstudio")
        mock = patch("bridge.engine.providers.complete", return_value="OK")
        self.complete = mock.start()
        self.addCleanup(mock.stop)

    def select(self, provider, model="test", **options):
        settings = self.store.settings()
        settings["provider"] = provider
        settings["profiles"][provider]["model"] = model
        settings.update(options)
        self.store.save(settings)

    def history(self, uid):
        return self.store.history(uid, profile(self.store.settings()), 100)

    def messages(self):
        return self.complete.call_args.args[1]

    def test_auto_direction_and_independent_languages(self):
        send = self.engine.telegram
        send(1, "/lang ZH")
        send(1, "/chat")
        send(1, "/auto")
        self.assertEqual(send(1, "Привет!"), "OK")
        prompt = self.messages()[0]["content"]
        self.assertIn("Simplified Chinese", prompt)
        self.assertIn("Russian", prompt)
        send(2, "Добрый день")
        self.assertIn("English", self.messages()[0]["content"])
        send(1, "/auto es")
        send(1, "Доброй ночи")
        self.assertIn("Spanish", self.messages()[0]["content"])
        self.assertEqual(self.history(1), [])

    def test_commands_work_offline(self):
        self.select("lmstudio", model="")
        send = self.engine.telegram
        for command in ["/start", "/help", "/lang", "/lang xx", "/auto xx", "/tr",
                        "/tr ru", "/tr invalid text", "/missing", "  "]:
            with self.subTest(command=command):
                self.assertTrue(send(1, command))
        self.assertIn("LM Studio", send(1, "/status"))
        self.assertTrue(send(1, "Привет"))
        self.complete.assert_not_called()

    def test_one_off_translation_never_uses_or_changes_chat_history(self):
        self.select("lmstudio", instruction="Custom prompt")
        send = self.engine.telegram
        send(1, "/chat")
        send(1, "question")
        for code, target in [("ru", "Russian"), ("es", "Spanish")]:
            send(1, f"/tr {code} Hello\n42 👋")
            self.assertEqual(len(self.messages()), 2)
            self.assertIn(f"into {target}", self.messages()[0]["content"])
            self.assertEqual(self.messages()[1]["content"], "Hello\n42 👋")
        send(1, "follow-up")
        self.assertEqual(self.messages(), [
            {"role": "system", "content": "Custom prompt"},
            {"role": "user", "content": "question"},
            {"role": "assistant", "content": "OK"},
            {"role": "user", "content": "follow-up"},
        ])

    def test_history_isolated_by_user_provider_and_model(self):
        for uid, provider, model in [(1, "lmstudio", "a"), (2, "lmstudio", "a"),
                                     (1, "ollama", "a"), (1, "ollama", "b")]:
            self.select(provider, model)
            self.engine.send(uid, f"{uid}/{provider}/{model}", "chat", "en")
            self.assertEqual(len(self.messages()), 2)
        self.select("lmstudio", "a")
        self.engine.send(1, "again", "chat", "en")
        self.assertEqual(self.messages()[1]["content"], "1/lmstudio/a")
        self.engine.telegram(1, "/reset")
        self.assertEqual(self.history(1), [])
        self.assertEqual(self.history(2)[0]["content"], "2/lmstudio/a")
        for model in ["a", "b"]:
            self.select("ollama", model)
            self.assertEqual(self.history(1), [])

    def test_memory_cap_shrink_and_disable(self):
        self.select("lmstudio", memory=2)
        for text in ["one", "two", "three"]:
            self.engine.send(1, text, "chat", "en")
        self.assertEqual([m["content"] for m in self.history(1)], ["two", "OK", "three", "OK"])
        self.select("lmstudio", memory=1)
        self.assertEqual([m["content"] for m in self.history(1)], ["three", "OK"])
        self.select("lmstudio", memory=0)
        self.engine.send(1, "temporary", "chat", "en")
        self.assertEqual(len(self.messages()), 2)
        self.select("lmstudio", memory=2)
        self.assertEqual(self.history(1), [])

    def test_character_budget_preserves_complete_turns(self):
        self.engine.send(1, "earlier", "chat", "en")
        self.engine.send(1, "new", "chat", "en")
        history = self.history(1)
        self.assertEqual(useful_history(history, budget=5), history[-2:])
        self.assertEqual(useful_history(history, budget=4), [])

    def test_restart_preserves_preferences_history_and_bot_offsets(self):
        self.engine.telegram(1, "/lang es")
        self.engine.telegram(1, "/chat")
        self.engine.telegram(1, "Привет!")
        self.store.save_offset(42, 500)
        self.store.close()
        self.store = Store(self.path)
        self.engine = Engine(self.store)
        self.assertEqual(self.store.load_offset(42), 500)
        self.assertEqual(self.store.load_offset(43), 0)
        self.assertEqual(self.history(1)[0]["content"], "Привет!")
        self.engine.telegram(1, "/reset")
        self.assertEqual(self.store.preferences(1, self.store.settings()), ("chat", "es"))
        self.assertEqual(self.history(1), [])

    def test_failed_call_does_not_save_or_block_future_turns(self):
        send = self.engine.telegram
        send(1, "/chat")
        self.complete.side_effect = ProviderError("local diagnostic")
        self.assertNotIn("local diagnostic", send(1, "failed"))
        self.assertEqual(self.history(1), [])
        self.complete.side_effect = None
        self.assertEqual(send(1, "retry"), "OK")
        self.assertEqual(len(self.messages()), 2)

    def test_clear_during_completion_prevents_late_write(self):
        def finish(config, messages):
            self.engine.clear(1)
            return "late"

        self.complete.side_effect = finish
        self.engine.send(1, "pending", "chat", "en")
        self.assertEqual(self.history(1), [])

    def test_overlapping_calls_for_one_user_do_not_interleave(self):
        def finish(config, messages):
            with self.assertRaises(InputError):
                self.engine.send(1, "overlap", "chat", "en")
            return "OK"

        self.complete.side_effect = finish
        self.engine.send(1, "first", "chat", "en")
        self.assertEqual([m["content"] for m in self.history(1)], ["first", "OK"])

    def test_pending_panel_call_does_not_block_an_unrelated_telegram_user(self):
        def finish(config, messages):
            # The panel and this ID formerly shared the same lock.
            if messages[-1]["content"] == "panel":
                self.engine.send(37, "telegram", "chat", "en")
            return "OK"

        self.complete.side_effect = finish
        self.engine.send(0, "panel", "chat", "en")
        self.assertEqual(self.history(0)[0]["content"], "panel")
        self.assertEqual(self.history(37)[0]["content"], "telegram")

    def test_reset_by_another_user_preserves_pending_panel_reply(self):
        def finish(config, messages):
            self.engine.telegram(1, "/reset")
            return "panel reply"

        self.complete.side_effect = finish
        self.engine.send(0, "panel", "chat", "en")
        self.assertEqual([m["content"] for m in self.history(0)], ["panel", "panel reply"])

    def test_bad_input_never_reaches_model(self):
        for args in [("", "chat", "en"), ("x" * (MAX_INPUT + 1), "chat", "en"),
                     ("x", "bad", "es"), ("x", "auto", "bad"), ("x", "auto", "es", "bad")]:
            with self.subTest(args=args), self.assertRaises(InputError):
                self.engine.send(1, *args)
        self.complete.assert_not_called()


if __name__ == "__main__":
    unittest.main()
