"""Local application entry point."""
import argparse
from pathlib import Path
import threading
import webbrowser

from bridge.app import Application
from bridge.server import LocalServer
from bridge.storage import Store


def main():
    parser = argparse.ArgumentParser(description="Perevodnik — local AI and Telegram")
    parser.add_argument("--no-browser", action="store_true", help="do not open the panel automatically")
    parser.add_argument("--port", type=int, default=8765, help="local browser port (default 8765)")
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Use a port between 0 and 65535.")
    store = Store(args.data_dir / "state.sqlite3")
    app = Application(store)
    try:
        server = LocalServer(args.port, app)
    except OSError:
        store.close()
        parser.exit(1, f"Port {args.port} unavailable. Check for another instance or try --port 8766.\n")
    with server:
        print(f"Perevodnik  |  {server.origin}/  |  Ctrl+C to stop", flush=True)
        threading.Thread(target=app.autostart, daemon=True).start()
        if not args.no_browser:
            threading.Timer(0.45, webbrowser.open, args=(server.origin + "/",)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            app.bot.stop()
            # HTTP requests and cancelled Telegram generation can still be unwinding.
            # SQLite transactions are scoped to each write. Process exit closes the DB.


if __name__ == "__main__":
    main()
