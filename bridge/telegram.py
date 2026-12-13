"""Private Telegram conversations via the Bot API. No webhooks or SDK required."""

import http.client
import json
import re
import threading
from collections.abc import Callable, Iterator


class TelegramError(Exception):
    """Only locally defined messages are safe to display in the panel."""

    def __init__(self, message: str, code: int = 0, retry_after: int = 0):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def _api(token: str, method: str, **params):
    # A direct connection never follows redirects carrying a bot token.
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=params.get("timeout", 0) + 10)
    try:
        conn.request("POST", f"/bot{token}/{method}", json.dumps(params).encode(),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        status = response.status
        try:
            data = json.loads(response.read(4 * 1024 * 1024))
        except ValueError:
            data = {}
    except (OSError, http.client.HTTPException):
        raise TelegramError("Нет связи с Telegram. Проверьте подключение к интернету.") from None
    finally:
        conn.close()

    if not isinstance(data, dict):
        data = {}
    if status == 200 and data.get("ok") is True and "result" in data:
        return data["result"]
    code = data.get("error_code", status)
    if type(code) is not int:
        code = status
    hints = {
        400: "Telegram отклонил запрос.",
        401: "Telegram не принял токен. Проверьте его в @BotFather.",
        403: "Нет доступа к этому чату Telegram.",
        404: "Проверьте токен Telegram в @BotFather.",
        409: "Обновления уже получает другая копия бота или настроен webhook.",
        429: "Telegram ограничил частоту запросов. Повторите позже.",
    }
    options = data.get("parameters")
    delay = options.get("retry_after") if isinstance(options, dict) else None
    raise TelegramError(hints.get(code, "Неожиданный ответ Telegram."), code,
                        delay if type(delay) is int and delay > 0 else 0)


def _chunks(text: str) -> Iterator[str]:
    """Prefer word boundaries and stay within 4096 UTF-16 units even with emoji."""
    limit = 2048 if max(text, default="") > "\uffff" else 4096
    start = 0
    while len(text) - start > limit:
        midway, end = start + limit // 2, start + limit
        cut = max(text.rfind(" ", midway, end), text.rfind("\n", midway, end)) + 1 or end
        yield text[start:cut]
        start = cut
    if start < len(text):
        yield text[start:]


class TelegramBot:
    def __init__(self, handler: Callable[[int, str], str],
                 load_offset: Callable[[int], int], save_offset: Callable[[int, int], None]):
        self._handler = handler
        self._load_offset = load_offset
        self._save_offset = save_offset
        self._control = threading.Lock()
        self._state = threading.Lock()
        self._polling = threading.Lock()
        self._cancel = threading.Event()
        self._cancel.set()
        self._username = ""
        self._error = ""

    def status(self) -> dict:
        with self._state:
            return {"running": not self._cancel.is_set(),
                    "username": self._username, "error": self._error}

    def start(self, token: str, allowed_ids: list[int]) -> None:
        """Check configuration before launching. An empty list permits ID lookup only."""
        with self._control:
            if not self._cancel.is_set():
                raise TelegramError("Бот уже запущен. Сначала остановите его.")
            try:
                if not isinstance(token, str) or not re.fullmatch(r"[0-9]+:[a-zA-Z0-9_-]+", token):
                    raise TelegramError("Укажите токен Telegram от @BotFather.")
                if not isinstance(allowed_ids, list) or any(
                        type(uid) is not int or uid <= 0 for uid in allowed_ids):
                    raise TelegramError("Укажите числовые ID пользователей Telegram.")
                me = _api(token, "getMe")
                webhook = _api(token, "getWebhookInfo")
                if webhook["url"]:
                    raise TelegramError("У бота активен webhook. Используйте отдельного бота.")
                bot_id, username = me["id"], me["username"]
                offset = self._load_offset(bot_id)
                if type(offset) is not int or offset < 0:
                    raise TelegramError("Некорректная позиция очереди Telegram.")
            except Exception as exc:
                error = exc if isinstance(exc, TelegramError) else TelegramError(
                    "Не удалось запустить Telegram. Проверьте соединение и локальную базу.")
                with self._state:
                    self._error = str(error)
                    self._username = ""
                raise error from None

            cancel = threading.Event()
            worker = threading.Thread(target=self._run, name="telegram", daemon=True,
                                      args=(cancel, token, frozenset(allowed_ids),
                                            bot_id, username, offset))
            with self._state:
                self._error = ""
                self._username = username
                self._cancel = cancel
            try:
                worker.start()
            except RuntimeError:
                self._report(cancel, "Не удалось запустить фоновый поток Telegram.")
                cancel.set()
                raise TelegramError(self._error) from None

    def stop(self) -> None:
        # Serialize with sending, but never block on a poll or a slow model.
        with self._control:
            self._cancel.set()

    def _report(self, cancel, message):
        with self._state:
            if not cancel.is_set():
                self._error = message

    def _run(self, cancel, token, allowed, bot_id, username, offset):
        delay = 1
        try:
            while not cancel.is_set():
                try:
                    # A previous worker may still be finishing a poll after a fast restart.
                    with self._polling:
                        if cancel.is_set():
                            return
                        updates = _api(token, "getUpdates", offset=offset, timeout=10,
                                       limit=20, allowed_updates=["message"])
                except TelegramError as exc:
                    self._report(cancel, str(exc))
                    if 400 <= exc.code < 500 and exc.code != 429:
                        return
                    cancel.wait(exc.retry_after or delay)
                    delay = min(delay * 2, 30)
                    continue

                delay = 1
                self._report(cancel, "")
                for update in updates:
                    update_id = update["update_id"]
                    if update_id < offset:
                        continue
                    # Claim the update before invoking a potentially paid model.
                    # If interrupted, the user must resend the unfinished request.
                    with self._control:
                        if cancel.is_set():
                            return
                        offset = update_id + 1
                        self._save_offset(bot_id, offset)
                    message = update.get("message")
                    if message and not cancel.is_set():
                        self._respond(cancel, token, allowed, username, message)
        except Exception:
            self._report(cancel, "Обработка Telegram остановлена. "
                                 "Проверьте локальную базу и перезапустите бота.")
        finally:
            cancel.set()

    def _respond(self, cancel, token, allowed, username, message):
        chat, sender = message.get("chat", {}), message.get("from", {})
        uid = sender.get("id")
        if (chat.get("type") != "private" or sender.get("is_bot") or
                type(uid) is not int or uid <= 0 or chat.get("id") != uid):
            return
        text = (message.get("text") or "").strip()
        if not text:
            return
        mention = re.match(r"^(/\w+)@(\w+)(?=\s|$)", text)
        if mention:
            if mention[2].lower() != username.lower():
                return
            text = mention[1] + text[mention.end():]
        command = text.split(maxsplit=1)[0].lower()
        if uid not in allowed:
            if command not in ("/id", "/start"):
                return
            reply = f"Ваш Telegram ID — {uid}. Попросите владельца бота добавить его в список доступа."
        elif command == "/id":
            reply = f"Ваш Telegram ID — {uid}."
        else:
            try:
                reply = self._handler(uid, text)
            except Exception:
                reply = "Не удалось обработать сообщение. Проверьте настройки в панели бота."

        for part in _chunks(reply):
            if not part.strip():
                continue
            for attempt in range(3):
                try:
                    with self._control:
                        if cancel.is_set():
                            return
                        _api(token, "sendMessage", chat_id=uid, text=part,
                             link_preview_options={"is_disabled": True})
                    break
                except TelegramError as exc:
                    self._report(cancel, str(exc))
                    # A lost response may mean a successful send. Only retry
                    # explicitly refused requests to avoid duplicate replies.
                    if exc.code != 429 or attempt == 2:
                        return
                    if cancel.wait(exc.retry_after or 2 ** attempt):
                        return
