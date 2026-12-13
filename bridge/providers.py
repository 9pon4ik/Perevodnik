"""Small synchronous adapters for LM Studio, Ollama and OpenAI."""

import http.client
import json
import math
import re
from urllib.parse import urlsplit


class ProviderError(Exception):
    """A message safe to display, with no request data or provider error body."""


_MAX_RESPONSE = 4 * 1024 * 1024
_SUFFIX = {"lmstudio": "/v1", "ollama": "/api"}
_NAMES = {"lmstudio": "LM Studio", "ollama": "Ollama", "openai": "OpenAI"}
_LOCAL = re.compile(
    r"http://(127\.0\.0\.1|localhost|\[::1\]):([0-9]{1,5})(/v1|/api)?/?",
    re.IGNORECASE | re.ASCII,
)


def validate_base_url(provider: str, value: str) -> str:
    """Return a canonical loopback origin. The OpenAI host is never configurable."""
    if not isinstance(provider, str) or provider not in _NAMES:
        raise ProviderError("Выберите LM Studio, Ollama или OpenAI.")
    if not isinstance(value, str):
        raise ProviderError("Укажите адрес сервера.")
    value = value.strip()
    if provider == "openai":
        if value:
            raise ProviderError("Для OpenAI оставьте адрес пустым.")
        return ""

    match = _LOCAL.fullmatch(value)
    if not match or (match[3] and match[3].lower() != _SUFFIX[provider]):
        raise ProviderError("Укажите локальный HTTP-адрес с портом, например http://127.0.0.1:1234.")
    port = int(match[2])
    if not 1 <= port <= 65535:
        raise ProviderError("Порт должен быть от 1 до 65535.")
    host = "[::1]" if match[1] == "[::1]" else "127.0.0.1"
    return f"http://{host}:{port}"


def _status_error(status: int) -> ProviderError:
    if 300 <= status < 400:
        return ProviderError("Сервер запросил перенаправление. Проверьте адрес.")
    hints = {
        400: "Проверьте модель и длину сообщения.",
        401: "Проверьте ключ API.",
        403: "Проверьте доступ к модели и ключ API.",
        404: "Проверьте адрес сервера и название модели.",
        413: "Уменьшите длину сообщения или историю.",
        429: "Проверьте лимиты и баланс API или повторите позже.",
        503: "Подождите загрузки модели и повторите запрос.",
    }
    hint = hints.get(status, "Повторите запрос позже.")
    return ProviderError(f"Ошибка сервера ИИ (HTTP {status}). {hint}")


def _request(config: dict, path: str, payload: dict | None = None) -> dict:
    provider = config.get("provider")
    origin = validate_base_url(provider, config.get("base_url", ""))
    headers = {"Accept": "application/json"}
    key = config.get("api_key", "") if provider != "ollama" else ""
    if not isinstance(key, str) or (key and not re.fullmatch(r"[!-~]+", key)):
        raise ProviderError("Проверьте формат ключа API.")
    if provider == "openai" and not key:
        raise ProviderError("Укажите ключ API OpenAI.")
    if key:
        headers["Authorization"] = "Bearer " + key

    try:
        timeout = float(config.get("timeout", 120))
        if not math.isfinite(timeout) or not 1 <= timeout <= 3600:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        raise ProviderError("Укажите время ожидания от 1 до 3600 секунд.") from None

    body = None
    if payload is None:
        timeout = min(timeout, 12)
    else:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    # One direct connection per call. HTTPConnection never follows redirects or
    # sends loopback traffic through a proxy configured in the environment.
    if provider == "openai":
        conn = http.client.HTTPSConnection("api.openai.com", timeout=timeout)
    else:
        local = urlsplit(origin)
        conn = http.client.HTTPConnection(local.hostname, local.port, timeout=timeout)
    try:
        conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise _status_error(response.status)
        raw = response.read(_MAX_RESPONSE + 1)
        if len(raw) > _MAX_RESPONSE:
            raise ProviderError("Слишком большой ответ сервера ИИ.")
        data = json.loads(raw.decode("utf-8"))
    except TimeoutError:
        raise ProviderError("Истекло время ожидания ответа модели. Повторите запрос.") from None
    except (OSError, http.client.HTTPException):
        hint = "Проверьте интернет." if provider == "openai" else "Запустите сервер и проверьте порт."
        raise ProviderError(f"Нет соединения с {_NAMES[provider]}. {hint}") from None
    except (ValueError, RecursionError):
        raise ProviderError("Сервер ИИ вернул некорректный JSON.") from None
    finally:
        conn.close()
    if not isinstance(data, dict) or data.get("error"):
        raise ProviderError("Сервер ИИ не смог обработать запрос. Проверьте модель.")
    return data


def list_models(config: dict) -> list[str]:
    """Return the model identifiers advertised by the selected server."""
    ollama = config.get("provider") == "ollama"
    data = _request(config, "/api/tags" if ollama else "/v1/models")
    rows = data.get("models" if ollama else "data")
    if not isinstance(rows, list):
        raise ProviderError("Сервер ИИ не вернул список моделей.")
    ids = set()
    for row in rows:
        if isinstance(row, dict):
            name = (row.get("name") or row.get("model")) if ollama else row.get("id")
            if isinstance(name, str) and name.strip() and name.isprintable():
                ids.add(name.strip())
    return sorted(ids)


def _openai_text(data: dict) -> str:
    if data.get("status", "completed") != "completed":
        raise ProviderError("OpenAI не завершил ответ. Попробуйте сократить запрос.")
    output = data.get("output")
    if not isinstance(output, list):
        return ""
    parts = []
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        if item.get("phase") == "commentary" or not isinstance(item.get("content"), list):
            continue
        for part in item["content"]:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "refusal":
                raise ProviderError("Модель отклонила запрос. Попробуйте изменить текст.")
            if part.get("type") == "output_text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
    return "".join(parts)


def complete(config: dict, messages: list[dict]) -> str:
    """Send an entire conversation and return only the final text."""
    model = config.get("model")
    if not isinstance(model, str) or not model.strip():
        raise ProviderError("Выберите модель в настройках.")
    provider = config.get("provider")
    if provider == "openai":
        data = _request(config, "/v1/responses", {
            "model": model.strip(), "input": messages, "store": False,
        })
        text = _openai_text(data)
    else:
        ollama = provider == "ollama"
        path = "/api/chat" if ollama else "/v1/chat/completions"
        data = _request(config, path, {
            "model": model.strip(), "messages": messages, "stream": False,
        })
        if ollama:
            item, reason = data, data.get("done_reason")
        else:
            choices = data.get("choices")
            item = choices[0] if isinstance(choices, list) and choices else {}
            item = item if isinstance(item, dict) else {}
            reason = item.get("finish_reason")
        if reason == "length":
            raise ProviderError("Ответ обрезан. Сократите запрос или увеличьте контекст модели.")
        message = item.get("message")
        text = message.get("content") if isinstance(message, dict) else ""
        if isinstance(text, str):
            # Some local models include their thinking inline instead of a separate field.
            text = re.sub(r"<think>.*?(?:</think>|$)", "", text, flags=re.DOTALL | re.IGNORECASE)

    if not isinstance(text, str) or not text.strip():
        raise ProviderError("Модель не вернула текст ответа. Проверьте выбор модели и её настройки.")
    return text.strip().encode("utf-8", "replace").decode("utf-8")
