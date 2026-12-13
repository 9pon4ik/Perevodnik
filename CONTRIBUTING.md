# Contributing to Perevodnik

A useful bug report includes the operating system, Python version, selected provider, steps to reproduce, expected result and actual result. Use fictional messages and redact IDs, tokens, API keys and private data from screenshots. Keep your database and local data folder out of submissions.

## Run locally

Use Python 3.10 or later. Run these commands from the project root, substituting `python3` if needed.

```sh
python -m unittest discover
python run.py --data-dir ./data/dev --port 8766 --no-browser
```

Open [http://127.0.0.1:8766](http://127.0.0.1:8766). The separate data directory keeps development settings and history apart from the default database. Tests use mock services and temporary databases. They need no Telegram token, paid API key or running model.

## Find the right module

| Area | Files |
| --- | --- |
| Startup and local HTTP server | `run.py`, `bridge/server.py` |
| Panel actions and settings | `bridge/app.py`, `bridge/static/` |
| Prompts, language codes and bot commands | `bridge/engine.py` |
| Provider requests and responses | `bridge/providers.py` |
| Telegram polling and access checks | `bridge/telegram.py` |
| Local SQLite state | `bridge/storage.py` |

## Submit a change

1. Keep the change focused. Explain the user-visible problem and how you tested the fix.
2. Add a regression test under `tests/` for behavior changes. Mock external calls and use temporary directories for persistent state.
3. Run the full suite. For UI changes, check narrow and wide layouts, keyboard navigation and a failure case.
4. Update both [Russian](README.md) and [English](README.en.md) instructions if the workflow changes. Keep user-facing panel text in Russian.
