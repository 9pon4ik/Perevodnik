"""Public JSON API for the local control panel."""
import re
import threading

from . import providers
from .engine import Engine, InputError, LANGUAGES, profile
from .telegram import TelegramBot, TelegramError


def field(data, name, size, fallback=""):
    value = data.get(name, fallback)
    if not isinstance(value, str) or len(value) > size:
        raise InputError("Проверьте длину и формат полей.")
    return value.strip()


def secret(data, name, old):
    if data.get("forget") is True:
        return ""
    return field(data, name, 2048) or old


def model_config(settings, data):
    provider = field(data, "provider", 20)
    if provider not in settings["profiles"]:
        raise InputError("Выберите провайдера.")
    old = settings["profiles"][provider]
    base = providers.validate_base_url(provider, field(data, "base_url", 160))
    key = "" if provider == "ollama" else secret(data, "api_key", old["api_key"])
    if provider == "openai" and not key:
        raise InputError("Укажите API-ключ OpenAI.")
    if key and not re.fullmatch(r"[!-~]+", key):
        raise InputError("Проверьте формат ключа.")
    if key and old["base_url"] != base and not data.get("api_key", "").strip():
        raise InputError("Для нового адреса введите ключ заново или удалите сохранённый.")
    model = field(data, "model", 256)
    if model and not model.isprintable():
        raise InputError("Проверьте название модели.")
    return provider, dict(model=model, base_url=base, api_key=key)


class Application:
    def __init__(self, store):
        self.store = store
        self.engine = Engine(store)
        self.bot = TelegramBot(self.engine.telegram, store.load_offset, store.save_offset)
        self.writing = threading.Lock()

    def autostart(self):
        with self.writing:
            cfg = self.store.settings()
            if cfg["autostart"] and cfg["token"]:
                try:
                    self.bot.start(cfg["token"], cfg["allowed_ids"])
                except TelegramError:
                    pass  # The worker exposes its error in status().

    def state(self):
        data = self.store.settings()
        data["has_token"] = bool(data.pop("token"))
        for item in data["profiles"].values():
            item["has_key"] = bool(item.pop("api_key"))
        data["bot"] = self.bot.status()
        data["languages"] = {k: v[0] for k, v in LANGUAGES.items()}
        return data

    def request(self, route, data):
        if route == "/api/state":
            return self.state()
        if route == "/api/status":
            return self.bot.status()
        if route == "/api/history":
            settings = self.store.settings()
            return dict(history=self.store.history(0, profile(settings), settings["memory"]))
        if route == "/api/send":
            result = self.engine.send(0, data.get("text"), data.get("mode"),
                                      data.get("lang"), data.get("direction", "auto"))
            return dict(reply=result)
        if route == "/api/models":
            name, params = model_config(self.store.settings(), data)
            return dict(models=providers.list_models(dict(params, provider=name)))
        if route == "/api/clear":
            self.engine.clear(0)
            return dict(ok=True)
        if route not in ("/api/model", "/api/forget-key", "/api/prefs", "/api/telegram"):
            raise InputError("Неизвестный запрос.")
        with self.writing:
            settings = self.store.settings()
            if route == "/api/forget-key":
                name = field(data, "provider", 20)
                if name not in ("openai", "lmstudio"):
                    raise InputError("Неизвестный сервис.")
                settings["profiles"][name]["api_key"] = ""
                if name == "openai":
                    settings["profiles"][name]["model"] = ""
            elif route == "/api/model":
                name, params = model_config(settings, data)
                if not params["model"]:
                    raise InputError("Укажите идентификатор модели.")
                settings["provider"] = name
                settings["profiles"][name] = params
            elif route == "/api/prefs":
                lang = field(data, "lang", 3)
                mode = field(data, "mode", 10)
                memory = data.get("memory")
                if lang not in LANGUAGES or mode not in ("auto", "chat"):
                    raise InputError("Проверьте язык и режим.")
                if type(memory) is not int or not 0 <= memory <= 20:
                    raise InputError("Память чата — от 0 до 20 пар сообщений.")
                settings.update(lang=lang, mode=mode, memory=memory,
                                instruction=field(data, "instruction", 2000))
                if not memory:
                    self.engine.clear()
            else:
                self._telegram(settings, data)
            self.store.save(settings)
            return self.state()

    def _telegram(self, settings, data):
        action = data.get("action")
        if action == "stop":
            self.bot.stop()
            settings["autostart"] = False
            return
        if self.bot.status()["running"]:
            raise InputError("Сначала остановите бота.")
        if action not in ("start", "save"):
            raise InputError("Неизвестное действие.")
        token = secret(data, "token", settings["token"])
        if token and not re.fullmatch(r"[0-9]+:[a-zA-Z0-9_-]+", token):
            raise InputError("Проверьте токен от @BotFather.")
        raw = field(data, "ids", 2000)
        ids = re.split(r"[,\s]+", raw) if raw else []
        if not all(re.fullmatch(r"[1-9][0-9]{0,15}", item) and int(item) < 2**53 for item in ids):
            raise InputError("Впишите числовые Telegram ID через запятую.")
        allowed = sorted(set(map(int, ids)))
        autostart = data.get("autostart") is True
        if action == "start" or autostart:
            if not token:
                raise InputError("Укажите токен Telegram от @BotFather.")
        if action == "start":
            self.bot.start(token, allowed)
        settings.update(token=token, allowed_ids=allowed, autostart=autostart)
