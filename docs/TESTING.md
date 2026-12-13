# Hiko 0.1.3 · Проверка за пять минут

[English](#english) · [Настройка](../README.md) · [Оставить отзыв](https://github.com/9pon4ik/Perevodnik/issues/new)

Подготовьте многоязычную модель для чата. Запустите сервер LM Studio или Ollama. Можно выбрать OpenAI, если у вас есть API-ключ и вы готовы оплачивать запросы.

1. **Откройте панель.** На Windows x64 распакуйте весь переносной архив и запустите `START.bat`. На macOS и Linux нужен Python 3.10 или новее. Выполните `python3 run.py` из папки проекта. Оставьте терминал открытым.
2. **Подключите модель.** В панели нажмите **Выбрать модель** → выберите сервис → **Получить список**. Выберите текстовую модель и нажмите **Сохранить**.
3. **Выполните проверки.** Для каждой строки отметьте, что получилось. Точный текст ответа зависит от модели.

| Проверка | Что сделать | Что должно получиться |
| --- | --- | --- |
| На английский | В разделе **Перевод** выберите английский и включите **Авто**. Введите `Мы встречаемся в пятницу?` и нажмите **Перевести**. | Вопрос по-английски, например «Are we meeting on Friday?» |
| На русский | Замените текст на `The train leaves at 14:25.` и снова нажмите **Перевести**. | Фраза о поезде на русском. Время сохранилось. |
| Память чата | Проверьте, что в разделе **Язык и память** указана хотя бы одна пара сообщений. Откройте **Чат с ИИ**. Отправьте `Назовём корабль «Ирис».` Дождитесь ответа и спросите `Как называется корабль?` | В ответе есть «Ирис». |
| После обновления | С включённой памятью обновите страницу и снова откройте **Чат с ИИ**. | Последний вопрос и ответ остались в истории. |
| Telegram по желанию | Если бот уже настроен и у вас есть доступ, в личном чате по очереди отправьте `/chat`, `/tr ru Hello` и `/status`. | Бот перевёл приветствие на русский. В статусе остался режим «Чат с ИИ». |

**Обратная связь.** Укажите шаг, ожидаемый результат и то, что увидели. Если всё получилось, расскажите, в чём Hiko помог и какой шаг был непонятен. Hiko не отправляет отзывы автоматически. Опубликованный на GitHub отзыв увидят все. Используйте вымышленные примеры. Удалите личные данные, ID и ключи. Никогда не прикладывайте токены, переписку или папку `data`.

## English

[Setup](../README.en.md) · [Share feedback](https://github.com/9pon4ik/Perevodnik/issues/new)

Allow five minutes once your multilingual chat model is ready. Start LM Studio or Ollama, or use OpenAI if you accept API charges.

1. **Launch Hiko.** On Windows x64 extract the full portable ZIP and run `START.bat`. On macOS or Linux run `python3 run.py` from the project folder with Python 3.10 or later. Leave the terminal open.
2. **Connect a model.** Click **Выбрать модель** (Choose model), select the provider, click **Получить список** (Fetch list), choose a chat model and click **Сохранить** (Save).
3. **Try the checks below.** Note each result. Exact wording can vary by model.

| Check | What to try | Expected result |
| --- | --- | --- |
| Into English | In **Перевод** (Translation), select English and enable **Авто** (Auto). Enter `Мы встречаемся в пятницу?` and click **Перевести** (Translate). | A question such as “Are we meeting on Friday?” |
| Into Russian | Replace the input with `The train leaves at 14:25.` and translate again. | A Russian sentence about a train, with the same departure time. |
| Chat memory | If **Язык и память** (Language and memory) allows at least one pair, open **Чат с ИИ** (AI chat). Send `Let's name the ship Iris.` Wait for the reply, then ask `What is the ship called?` | The reply mentions Iris. |
| Reload | With memory enabled, reload the page and reopen **Чат с ИИ**. | The last question and reply are still visible. |
| Optional Telegram | If your bot is connected and you have access, send `/chat`, `/tr ru Hello` and `/status` as separate private messages. | The greeting is translated into Russian. The status still shows “Чат с ИИ” (AI chat). |

**Feedback.** Include the step, what you expected and what actually happened. If everything worked, tell us what helped and what was confusing. Hiko does not send reports automatically. GitHub issues are public. Use fictional examples and omit personal data, IDs, keys, tokens, private conversations and the `data` folder.
