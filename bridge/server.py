"""A loopback-only browser UI. All requests with state or data use one POST API."""
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from .engine import InputError
from .providers import ProviderError
from .telegram import TelegramError

STATIC = Path(__file__).parent / "static"
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "text/javascript"), "/mark.svg": ("mark.svg", "image/svg+xml")}


class LocalServer(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer does a reverse DNS lookup, which can stall even on loopback.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def __init__(self, port, app):
        super().__init__(("127.0.0.1", port), Handler)
        self.app = app
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.authority
        self.nonce = secrets.token_hex(24)


class Handler(BaseHTTPRequestHandler):
    server_version = "Hiko"
    sys_version = ""

    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send_bytes(self, status, content, mime):
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; "
                         "object-src 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def reply(self, status, payload):
        self.send_bytes(status, json.dumps(payload).encode(), "application/json")

    def do_GET(self):
        if self.headers.get("Host") != self.server.authority:
            return self.reply(403, {})
        if self.path not in FILES:
            return self.reply(404, {})
        name, mime = FILES[self.path]
        content = (STATIC / name).read_bytes()
        if self.path == "/":
            content = content.replace(b"{{NONCE}}", self.server.nonce.encode())
        self.send_bytes(200, content, mime)

    def do_POST(self):
        if (self.headers.get("Host") != self.server.authority
                or self.headers.get("Origin") != self.server.origin
                or self.headers.get("X-Panel-Key") != self.server.nonce
                or self.headers.get_content_type() != "application/json"):
            return self.reply(403, {"error": "Перезагрузите страницу панели."})
        try:
            length = int(self.headers.get("Content-Length", -1))
            if not 0 < length <= 65536:
                raise ValueError
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError
            json.dumps(data, ensure_ascii=False).encode("utf-8")
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "Проверьте формат запроса."})
        try:
            result = self.server.app.request(self.path, data)
        except (InputError, ProviderError, TelegramError) as exc:
            return self.reply(400, {"error": str(exc)})
        except Exception:
            return self.reply(500, {"error": "Ошибка панели. Проверьте доступ к локальной базе."})
        self.reply(200, result)
