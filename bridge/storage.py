"""Small, local SQLite store. Only completed chat turns enter history."""
import json
import sqlite3
import threading
import time
from pathlib import Path


def initial_settings():
    return {
        "provider": "lmstudio",
        "profiles": {
            name: {"model": "", "base_url": url, "api_key": ""}
            for name, url in [
                ("lmstudio", "http://127.0.0.1:1234"),
                ("ollama", "http://127.0.0.1:11434"),
                ("openai", ""),
            ]
        },
        "token": "",
        "allowed_ids": [],
        "autostart": False,
        "mode": "auto",
        "lang": "en",
        "memory": 6,
        "instruction": "",
    }


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
            PRAGMA secure_delete = ON;
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                uid INTEGER PRIMARY KEY, mode TEXT, lang TEXT
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY, uid INTEGER NOT NULL,
                provider TEXT NOT NULL, model TEXT NOT NULL,
                question TEXT NOT NULL, answer TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS turns ON history(uid, provider, model, id);
            CREATE TABLE IF NOT EXISTS offsets (
                bot_id INTEGER PRIMARY KEY, pos INTEGER NOT NULL, saved_at INTEGER NOT NULL
            );
        """)
        if not self.db.execute("SELECT 1 FROM settings").fetchone():
            self.save(initial_settings())

    def close(self):
        with self.lock:
            self.db.close()

    def settings(self):
        with self.lock:
            row = self.db.execute("SELECT payload FROM settings WHERE id=1").fetchone()
            return json.loads(row[0])

    def save(self, data):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)",
                            (json.dumps(data, ensure_ascii=False),))
            # The cap applies to each user and model. A zero cap purges old turns.
            self.db.execute("""
                DELETE FROM history WHERE id IN (
                    SELECT id FROM (
                        SELECT id, row_number() OVER (
                            PARTITION BY uid, provider, model ORDER BY id DESC
                        ) AS n FROM history
                    ) WHERE n > ?
                )
            """, (data["memory"],))

    def preferences(self, uid, settings):
        with self.lock:
            row = self.db.execute("SELECT mode,lang FROM users WHERE uid=?", (uid,)).fetchone()
            mode, lang = row or (None, None)
            return mode or settings["mode"], lang or settings["lang"]

    def prefer(self, uid, mode=None, lang=None):
        with self.lock, self.db:
            self.db.execute("""
                INSERT INTO users VALUES (?,?,?) ON CONFLICT(uid) DO UPDATE SET
                    mode=coalesce(excluded.mode,mode), lang=coalesce(excluded.lang,lang)
            """, (uid, mode, lang))

    def history(self, uid, config, limit):
        with self.lock:
            pairs = self.db.execute("""
                SELECT question,answer FROM history
                WHERE uid=? AND provider=? AND model=? ORDER BY id DESC LIMIT ?
            """, (uid, config["provider"], config["model"], limit)).fetchall()
        return [dict(role=role, content=text) for question, answer in reversed(pairs)
                for role, text in [("user", question), ("assistant", answer)]]

    def remember(self, uid, config, question, answer):
        with self.lock, self.db:
            limit = self.settings()["memory"]
            if not limit:
                return
            key = (uid, config["provider"], config["model"])
            self.db.execute("""
                INSERT INTO history(uid,provider,model,question,answer) VALUES (?,?,?,?,?)
            """, (*key, question, answer))
            self.db.execute("""
                DELETE FROM history WHERE id IN (
                    SELECT id FROM history WHERE uid=? AND provider=? AND model=?
                    ORDER BY id DESC LIMIT -1 OFFSET ?
                )
            """, (*key, limit))

    def clear(self, uid=None):
        with self.lock, self.db:
            if uid is None:
                self.db.execute("DELETE FROM history")
            else:
                self.db.execute("DELETE FROM history WHERE uid=?", (uid,))

    def load_offset(self, bot_id):
        with self.lock:
            row = self.db.execute("SELECT pos FROM offsets WHERE bot_id=? AND saved_at>?",
                                  (bot_id, int(time.time()) - 86400)).fetchone()
            return row[0] if row else 0

    def save_offset(self, bot_id, pos):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO offsets VALUES (?,?,?)",
                            (bot_id, pos, int(time.time())))
