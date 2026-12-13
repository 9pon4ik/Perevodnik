"""Offline Bot API checks. No token, network or Telegram account required."""
import json
import threading
import unittest
from unittest.mock import Mock, call, patch

from bridge.telegram import TelegramBot, TelegramError, _api, _chunks


TOKEN = "123:fake_test_only"


def incoming(n, uid, text, chat_type="private"):
    return {"update_id": n, "message": {
        "from": {"id": uid, "is_bot": False},
        "chat": {"type": chat_type, "id": uid},
        "text": text,
    }}


class PollingTests(unittest.TestCase):
    def setUp(self):
        self.handler = Mock(return_value="OK")
        self.positions = {}
        self.bot = TelegramBot(self.handler, lambda key: self.positions.get(key, 0),
                               self.positions.__setitem__)
        self.addCleanup(self.bot.stop)
        self.webhook = ""
        self.updates = []
        self.sent = []
        self.polls = []
        api = patch("bridge.telegram._api", side_effect=self.fake_api)
        self.api = api.start()
        self.addCleanup(api.stop)

    def fake_api(self, token, method, **params):
        if method == "getMe":
            return {"id": 123, "username": "My_Bot"}
        if method == "getWebhookInfo":
            return {"url": self.webhook}
        if method == "getUpdates":
            self.polls.append(params["offset"])
            if self.updates:
                updates, self.updates = self.updates, []
                return updates
            # A conflict terminates this run, instead of an unbounded polling loop.
            raise TelegramError("Конфликт", 409)
        if method == "sendMessage":
            self.sent.append((params["chat_id"], params["text"]))
            return {}
        raise AssertionError(method)

    def run_batch(self, updates, ids):
        self.updates = updates
        self.bot.start(TOKEN, ids)
        self.assertTrue(self.bot._cancel.wait(2))
        self.assertEqual(self.bot.status(), {"running": False, "username": "My_Bot",
                                              "error": "Конфликт"})

    def test_bad_configuration_does_not_contact_telegram(self):
        for token, ids in [("", [7]), (TOKEN, [-1]), (TOKEN, [True]), (TOKEN, ["7"])]:
            with self.assertRaises(TelegramError):
                self.bot.start(token, ids)
        self.api.assert_not_called()

    def test_webhook_is_preserved(self):
        self.webhook = "https://example.invalid/opaque"
        with self.assertRaisesRegex(TelegramError, "webhook"):
            self.bot.start(TOKEN, [7])
        self.assertFalse(self.bot.status()["running"])
        self.assertNotIn(self.webhook, self.bot.status()["error"])
        self.assertEqual(self.api.call_args_list, [call(TOKEN, "getMe"),
                                                  call(TOKEN, "getWebhookInfo")])

    def test_empty_list_only_allows_id_lookup(self):
        self.run_batch([incoming(1, 7, "/id"), incoming(2, 8, "/start@My_Bot"),
                        incoming(3, 7, "/help"), incoming(4, 8, "Hello")], [])
        self.handler.assert_not_called()
        self.assertEqual([uid for uid, text in self.sent], [7, 8])
        for uid, text in self.sent:
            self.assertIn(str(uid), text)

    def test_private_messages_and_commands(self):
        spoofed = incoming(2, 7, "Hello")
        spoofed["message"]["chat"]["id"] = 8
        self.run_batch([incoming(1, 7, "/id", "group"), spoofed, incoming(3, 8, "Hello"),
                        incoming(4, 7, "/tr@other hello"), incoming(5, 7, "/id"),
                        incoming(6, 7, "/tr@my_bot ru hello")], [7])
        self.handler.assert_called_once_with(7, "/tr ru hello")
        self.assertIn("7", self.sent[0][1])
        self.assertEqual(self.sent[1:], [(7, "OK")])

    def test_offsets_claimed_once_across_restarts(self):
        batch = [incoming(4, 7, "one"), incoming(4, 7, "one"), incoming(5, 7, "two")]
        self.run_batch(batch, [7])
        self.run_batch(batch + [incoming(6, 7, "three")], [7])
        self.assertEqual(self.polls, [0, 6, 6, 7])
        self.assertEqual(self.positions, {123: 7})
        self.assertEqual(self.handler.call_args_list,
                         [call(7, "one"), call(7, "two"), call(7, "three")])

    def test_stop_during_model_call_suppresses_reply_and_preserves_pending(self):
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()

        def slow_model(*args):
            started.set()
            release.wait(2)
            finished.set()
            return "late"

        self.handler.side_effect = slow_model
        self.updates = [incoming(1, 7, "question"), incoming(2, 7, "pending")]
        self.bot.start(TOKEN, [7])
        try:
            self.assertTrue(started.wait(2))
            self.assertTrue(self.bot.status()["running"])
            self.assertEqual(self.positions, {123: 2})
            with self.assertRaises(TelegramError):
                self.bot.start(TOKEN, [7])
            self.bot.stop()
        finally:
            release.set()
        self.assertTrue(finished.wait(2))
        self.assertFalse(self.bot.status()["running"])
        self.assertEqual(self.sent, [])
        self.handler.assert_called_once()

    def test_model_errors_are_never_sent_verbatim(self):
        self.handler.side_effect = RuntimeError(TOKEN)
        self.run_batch([incoming(1, 7, "question")], [7])
        self.assertNotIn(TOKEN, self.sent[0][1])

    def test_rate_limit_retry_is_interruptible(self):
        # Exercise only the sending loop, without a real sleep.
        cancel = threading.Event()
        cancel.wait = Mock(return_value=False)
        self.api.side_effect = [TelegramError("Лимит", 429, 17), {}]
        self.bot._respond(cancel, TOKEN, {7}, "My_Bot", incoming(1, 7, "hello")["message"])
        cancel.wait.assert_called_once_with(17)
        self.assertEqual(self.api.call_count, 2)
        self.handler.assert_called_once()

    def test_network_failure_during_poll_backs_off(self):
        cancel = threading.Event()
        cancel.wait = Mock(return_value=False)
        self.api.side_effect = [TelegramError("Сеть"), TelegramError("Лимит", 429, 5),
                                TelegramError("Конфликт", 409)]
        self.bot._run(cancel, TOKEN, {7}, 123, "My_Bot", 0)
        self.assertEqual(cancel.wait.call_args_list, [call(1), call(5)])
        self.assertTrue(cancel.is_set())


class TransportTests(unittest.TestCase):
    def test_chunking_is_lossless_and_bounded(self):
        for text in ["Привет " * 1111, "😄" * 5500, "X" * 8192, "A📌B" * 4000]:
            pieces = list(_chunks(text))
            self.assertEqual("".join(pieces), text)
            self.assertTrue(all(0 < len(part.encode("utf-16-le")) <= 8192 for part in pieces))

    @patch("bridge.telegram.http.client.HTTPSConnection")
    def test_api_errors_ignore_remote_descriptions(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 429
        response.read.return_value = json.dumps({"ok": False, "description": TOKEN,
                                                 "parameters": {"retry_after": 25}}).encode()
        with self.assertRaises(TelegramError) as caught:
            _api(TOKEN, "getMe")
        self.assertEqual(caught.exception.retry_after, 25)
        self.assertNotIn(TOKEN, str(caught.exception))

    @patch("bridge.telegram.http.client.HTTPSConnection")
    def test_no_follow_redirect(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 302
        response.read.return_value = b""
        with self.assertRaises(TelegramError):
            _api(TOKEN, "getMe")
        connection.return_value.request.assert_called_once()
        connection.return_value.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
