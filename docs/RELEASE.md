# Hiko 0.1.3

Локальная панель перевода и чата с ИИ для компьютера и Telegram. Попробуйте перевод между русским и 16 языками или задайте вопрос в режиме чата.

## Какую сборку скачать

- **Hiko-0.1.3-Windows-x64.zip** — для Windows на Intel и AMD. Распакуйте весь ZIP в отдельную папку и откройте `START.bat`. Python уже внутри.
- **Hiko-0.1.3-Python.zip** — для macOS, Linux и Windows с Python 3.10+. На macOS и Linux запустите `python3 run.py`.
- **SHA256SUMS.txt** — контрольные суммы двух архивов.

Для ответов потребуется модель в LM Studio, Ollama или API-ключ OpenAI. Модель в архив не входит. Telegram подключается по желанию. Для теста достаточно панели на ПК.

[Проверка за пять минут](https://github.com/9pon4ik/Perevodnik/blob/v0.1.3/docs/TESTING.md) · [Сообщить о проблеме](https://github.com/9pon4ik/Perevodnik/issues/new)

Настройки, токены и история чата сохраняются без шифрования в папке `data`. Не публикуйте её. При обновлении закройте старую версию и перенесите свою папку `data` в новую папку Hiko до первого запуска.

## English

The Windows x64 ZIP includes Python. Extract the entire archive and run `START.bat`. The smaller Python ZIP works on macOS, Linux and Windows with Python 3.10+. Both require a separate text model or OpenAI API access. The panel is in Russian. Telegram is optional.

[English guide](https://github.com/9pon4ik/Perevodnik/blob/v0.1.3/README.en.md) · [Five-minute test](https://github.com/9pon4ik/Perevodnik/blob/v0.1.3/docs/TESTING.md#english)

Keep your local `data` directory private. It contains unencrypted settings and conversation history.
