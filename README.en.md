# Hiko

[Русский](README.md) · English · Version 0.1.3 · [MIT](LICENSE)

Translate text between Russian and 16 other languages, or chat with an AI that remembers recent exchanges. Start with the **Russian-language panel** on your computer. An optional Telegram bot uses the same model.

[Download for Windows x64](https://github.com/9pon4ik/Perevodnik/releases/download/v0.1.3/Hiko-0.1.3-Windows-x64.zip) · [All builds](https://github.com/9pon4ik/Perevodnik/releases) · [Five-minute test](docs/TESTING.md#english) · [Leave feedback](https://github.com/9pon4ik/Perevodnik/issues/new)

## Ask a question or translate it

Send `/chat` as a separate Telegram message. Ask “How can I politely reschedule a meeting?” and then “Make it shorter.” With memory enabled, the model can use its previous reply. Send `/tr es Could we meet on Friday?` for a single Spanish translation while staying in chat. Send `/auto en` to translate future messages between Russian and English.

In chat you can ask for explanations, code examples and drafts. Answers depend on the selected model. This version processes text only and has no web search, document access or desktop control.

## Start the panel

The Windows x64 package includes a private Python runtime. If you choose the Python ZIP or download the source, install Python 3.10 or later. No pip dependencies are required. Both builds need a browser and access to a text model. Telegram is optional.

1. Extract the whole archive into a writable folder.
2. On **Windows**, double-click `START.bat`. On **macOS or Linux**, open a terminal in the project folder and run `python3 run.py`.
3. If the browser does not open, visit [http://127.0.0.1:8765](http://127.0.0.1:8765) on the same computer. Keep the terminal open. Press **Ctrl+C** there to stop the app and bot.

For a different port or data folder, run `python3 run.py --port 8766 --data-dir ./my-data`. Add `--no-browser` to skip automatic browser launch.

## Connect a model

Click **Выбрать модель** (Choose model) and select a provider.

| Provider | What to prepare | Default connection |
| --- | --- | --- |
| LM Studio | Load a multilingual chat model and start the local server. Enter its API key if required. | `http://127.0.0.1:1234` |
| Ollama | Start Ollama with a multilingual text model installed. | `http://127.0.0.1:11434` |
| OpenAI | Enter a separate API key and choose a text model compatible with the Responses API. Requests may incur charges. | `https://api.openai.com` |

Click **Получить список** (Fetch list), select a model or type its exact ID, then click **Сохранить** (Save). A model list may include models that cannot generate chat replies. Test with a short message.

In **Перевод** (Translation), enter `Hello` and click **Перевести** (Translate). With **Авто** enabled, the model translates Russian into the selected language and other languages into Russian. Use the arrow between the languages to set a direction manually. For a conversation, switch to **Чат с ИИ** (AI chat).

## Add Telegram if needed

1. Send `/newbot` to [@BotFather](https://t.me/BotFather) to create a dedicated bot. Keep its token private.
2. Click **Настроить бота** (Configure bot). Paste the token, leave the ID list empty and click **Запустить** (Start). At this stage the bot only shows callers their own Telegram ID.
3. In a private chat with your new bot, send `/id`. Copy the number.
4. In the panel, click **Управление ботом** (Manage bot), then **Остановить бота** (Stop bot). Put your ID in **Кому разрешён доступ** (Allowed users) and start the bot again. Separate additional IDs with commas.
5. Send `/status`, then try `/tr en Доброе утро`. Expect a reply like “Good morning.”

**Запускать бота вместе с панелью** starts the bot when you launch Hiko. Stopping the bot in the panel disables this setting. The computer and app must stay on. Keep the model server running if using a local model.

### Commands

| Command | Effect |
| --- | --- |
| `/lang` | List language codes. |
| `/auto es` or `/lang es` | Enable automatic translation paired with Spanish. |
| `/auto` | Return to translation with the current language. |
| `/tr ru Hello` | Translate once into Russian while keeping the current mode. |
| `/chat` | Switch to AI chat. |
| `/reset` | Clear your local Telegram chat history across all models. Keep your mode and language. |
| `/start`, `/help`, `/status`, `/id` | Show help, current settings or your own ID. |

The bot accepts text in private chats. With an empty access list or an unlisted ID, only `/start` and `/id` respond, both with ID instructions. Telegram users can override the default mode and language with commands.

## Data and memory

- Choose **Язык и память** (Language and memory) to set Telegram defaults, the chat instruction and memory size. Save up to 20 question–answer pairs per user, provider and model. The default is six. The panel has its own history. For long chats the app sends only the most recent pairs that fit its context limit.
- Reducing memory trims older turns **for everyone**. Setting it to zero deletes all local chat history and disables future storage. **Очистить** (Clear) in the browser removes the panel's chat history across models. Translations never enter the app's chat history.
- **Keep the data directory private.** By default, `data/state.sqlite3` stores settings, saved API keys, bot token, user IDs, preferences and chat history without encryption. Use a trusted computer. The panel listens only on this computer and has no user login.
- Hiko connects to LM Studio and Ollama only on this computer. Choose a model running locally for local inference. There is no automatic cloud fallback. Selecting OpenAI sends input and applicable context to OpenAI with `store` set to `false`. Telegram messages pass through Telegram even with a local model. Clearing local history does not remove copies held by other services.

## Limits and troubleshooting

- **No model response** — Check the server port, model ID and credentials. Try a shorter message. The panel accepts up to 6,000 characters per input. Verify important names and numbers in translations.
- **Telegram conflict** — Run one copy per bot and use a bot without a webhook. Hiko checks for an existing webhook and leaves it in place.
- **Delayed or missing reply** — The bot handles one message at a time. It saves its position in the Telegram queue before calling the model to avoid duplicate requests on restart. If you interrupt a request, resend it after restarting.

## Updating

Extract the new version into a separate folder. Stop the old instance with Ctrl+C. To keep your settings and conversations, copy the old `data` folder into the new Hiko folder before launching. Keep the original until you have checked the update.

## Development

Download the [source code](https://github.com/9pon4ik/Perevodnik) and run `python -m unittest discover` from the project folder. Use `python3` if required on your system. See [Contributing](CONTRIBUTING.md) for the code layout and testing workflow.
