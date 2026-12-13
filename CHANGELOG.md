# Changelog

## 0.1.3

- Package the Windows x64 app with a dedicated CPython runtime for PCs without a Python installation.
- Forward startup options from the Windows launcher and verify the extracted app before distribution.
- Add a five-minute translation and chat walkthrough alongside a bilingual issue template.

## 0.1.2

- Rename the app to Hiko in the web panel, Telegram help, startup messages and guides. Existing settings and chat history use the same local data folder.
- Skip hostname lookup when opening the loopback panel to prevent slow startup on macOS.

## 0.1.1

- Clarify when a question gets translated and when it gets answered. Add example conversations to Telegram help, the panel and both guides.
- Exercise the first launch from a temporary directory, including loading the initial settings. Add tests for switching between chat and translation.
- Update the test workflow to include macOS alongside Windows and Linux.
- Add a bug report template with guidance on sharing example data.

## 0.1.0

- Provide a Russian-language local web panel, optional private Telegram chats and a Windows launcher.
- Add automatic and one-off translation, per-user chat memory, LM Studio, Ollama and OpenAI support.
