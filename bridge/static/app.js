'use strict';

const $ = id => document.getElementById(id);
const names = {lmstudio: 'LM Studio', ollama: 'Ollama', openai: 'OpenAI'};
const guides = {
  lmstudio: 'Загрузите модель для чата в LM Studio и запустите Local Server. По умолчанию используется порт 1234.',
  ollama: 'Запустите Ollama на этом компьютере. Для локальной работы выберите уже скачанную модель без облачной обработки.',
  openai: 'Запросы из панели и Telegram будут передаваться в OpenAI. API оплачивается отдельно. Выберите текстовую модель для Responses API.'
};
let state, draft, toastTimer, currentModal, busy = false, inChat = false, reversed = false;
let lastTranslation = '';

async function api(route, data = {}) {
  let res;
  try {
    res = await fetch('/api/' + route, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-Panel-Key': document.querySelector('meta[name=panel-key]').content},
      body: JSON.stringify(data)
    });
  } catch {
    throw new Error('Панель недоступна. Запустите приложение и обновите страницу.');
  }
  const value = await res.json();
  if (!res.ok) throw new Error(value.error || 'Не удалось выполнить запрос.');
  return value;
}

function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => $('toast').hidden = true, 3200);
}
function report(error, modal = false) {
  const box = $(modal ? 'modal-error' : 'work-error');
  box.textContent = error.message;
  box.hidden = false;
  if (modal) box.scrollIntoView({block: 'nearest'});
}
function working(button, label) {
  const old = [...button.childNodes];
  button.disabled = true;
  button.textContent = label;
  return () => { button.replaceChildren(...old); button.disabled = false; };
}
function tip() {
  $('mode-tip').textContent = inChat
    ? (state.memory ? 'Память чата · до ' + state.memory + ' пар сообщений' : 'Память выключена · сообщения видны до обновления страницы')
    : $('auto').checked ? 'С русского на выбранный язык, с остальных на русский.' : 'Перевод по направлению стрелки.';
}
function renderBot() {
  const bot = state.bot;
  const badge = $('tg-badge');
  badge.className = 'badge' + (bot.error ? ' error' : bot.running ? ' live' : '');
  badge.textContent = bot.error ? 'Ошибка' : bot.running ? (state.allowed_ids.length ? 'Запущен' : 'Только ID') : 'Выключен';
  $('tg-desc').textContent = bot.error || (bot.running
    ? '@' + bot.username + (state.allowed_ids.length ? ' · Доступ по ID. Пользователей в списке — ' + state.allowed_ids.length + '.' : ' · Отправьте /id и добавьте свой номер в список доступа.')
    : state.has_token ? 'Токен сохранён. Бота можно запустить в настройках.' : 'Подключите бота, чтобы переводить сообщения и общаться с ИИ в Telegram.');
  $('tg-open').firstChild.nodeValue = bot.running ? 'Управление ботом ' : 'Настроить бота ';
}
function render() {
  const model = state.profiles[state.provider].model;
  $('model-title').textContent = model ? names[state.provider] : 'Модель ИИ';
  $('model-desc').textContent = model ? model + (state.provider === 'openai' ? ' · Облачный API' : '') : 'Выберите LM Studio, Ollama или OpenAI для перевода и чата.';
  $('model-open').firstChild.nodeValue = model ? 'Сменить модель' : 'Выбрать модель';
  renderBot();
  tip();
}
function chooseMode(chat) {
  if (busy) return;
  inChat = chat;
  $('translate-pane').hidden = chat;
  $('chat-pane').hidden = $('clear-chat').hidden = !chat;
  $('chat-tab').setAttribute('aria-pressed', String(chat));
  $('translate-tab').setAttribute('aria-pressed', String(!chat));
  $('work-error').hidden = true;
  tip();
  if (chat) $('messages').scrollTop = $('messages').scrollHeight;
  $(chat ? 'question' : 'source').focus();
}
function output(text, placeholder = false) {
  $('output').textContent = text;
  $('output').classList.toggle('placeholder', placeholder);
  $('copy-result').disabled = placeholder;
  lastTranslation = placeholder ? '' : text;
}
function edited() {
  $('counter').textContent = $('source').value.length.toLocaleString('ru-RU') + ' / 6 000';
  $('clear-source').hidden = !$('source').value;
  $('work-error').hidden = true;
  output('Здесь появится перевод', true);
}
function language() {
  if ($('auto').checked) reversed = false;
  $('foreign').textContent = state.languages[$('lang').value];
  $('pair').classList.toggle('reverse', reversed);
  $('direction-icon').setAttribute('href', $('auto').checked ? '#swap' : '#arrow');
  tip();
  edited();
}
function pushMessage(role, text) {
  $('messages').querySelector('.empty')?.remove();
  const el = document.createElement('div');
  el.className = 'message ' + role;
  el.dir = 'auto';
  el.textContent = text;
  $('messages').appendChild(el);
  $('messages').scrollTop = $('messages').scrollHeight;
  return el;
}
async function loadHistory() {
  const {history} = await api('history');
  $('messages').replaceChildren();
  if (!history.length) {
    const empty = document.createElement('div');
    empty.className = 'empty';
    const title = document.createElement('strong');
    title.textContent = 'Чат с ИИ';
    empty.append(title, 'Задайте вопрос или попросите помочь с ответом. Эта переписка отделена от чатов в Telegram.');
    $('messages').append(empty);
  }
  for (const msg of history) pushMessage(msg.role, msg.content);
}
async function send() {
  if (busy || !state) return;
  const box = $(inChat ? 'question' : 'source');
  if (!state.profiles[state.provider].model) return openModal('model');
  if (!box.value.trim()) { box.focus(); return; }
  const text = box.value;
  $('work-error').hidden = true;
  const disabled = ['translate-tab','chat-tab','clear-chat','model-open','prefs-open','reverse','lang','auto','paste','clear-source'];
  busy = true;
  disabled.forEach(id => $(id).disabled = true);
  box.readOnly = true;
  const done = working($(inChat ? 'ask' : 'translate'), inChat ? '…' : 'Перевожу…');
  let waiting, pending;
  if (inChat) {
    pending = pushMessage('user', text);
    waiting = pushMessage('assistant', 'Пишу ответ…');
    box.value = '';
  } else output('Жду ответ модели…', true);
  try {
    const {reply} = await api('send', {text, lang:$('lang').value, mode:inChat ? 'chat' : 'auto',
      direction:$('auto').checked ? 'auto' : reversed ? 'ru' : 'foreign'});
    if (inChat) {
      waiting.textContent = reply;
      if (state.memory) {
        while ($('messages').children.length > state.memory * 2) $('messages').firstChild.remove();
      }
      $('messages').scrollTop = $('messages').scrollHeight;
    } else output(reply);
  } catch (e) {
    if (inChat) { pending.remove(); waiting.remove(); box.value = text; }
    else output('Нет результата', true);
    report(e);
  } finally {
    box.readOnly = false;
    disabled.forEach(id => $(id).disabled = false);
    done();
    busy = false;
  }
}

function provider(name) {
  draft = name;
  const cfg = state.profiles[name];
  for (const btn of $('providers').children) btn.setAttribute('aria-pressed', String(btn.dataset.provider === name));
  $('modal-error').hidden = true;
  $('model-guide').textContent = guides[name];
  $('base-field').hidden = name === 'openai';
  $('base').value = cfg.base_url;
  $('key-field').hidden = name === 'ollama';
  $('key-title').textContent = name === 'openai' ? 'API-ключ OpenAI' : 'Ключ LM Studio, если требуется';
  $('key').placeholder = cfg.has_key ? 'Сохранён · оставьте пустым для повтора' : 'Введите ключ';
  $('key').value = '';
  $('key').disabled = $('drop-key').checked = false;
  $('model-save').textContent = 'Сохранить';
  $('delete-key').hidden = !cfg.has_key;
  $('model-id').value = cfg.model;
  $('model-note').textContent = 'Укажите имя вручную или запросите список. Ключ хранится без шифрования в папке data на этом ПК.';
  $('detected').hidden = true;
}
function modelData() {
  return {provider:draft, base_url:$('base').value.trim(), api_key:$('key').value.trim(),
          model:$('model-id').value.trim(), forget:$('drop-key').checked};
}
function botForm() {
  const running = state.bot.running;
  $('bot-fields').hidden = $('bot-start').hidden = $('bot-save').hidden = running;
  $('bot-stop').hidden = $('active-info').hidden = !running;
  $('bot-note').textContent = running
    ? 'Бот запущен. Для изменения списка доступа остановите его. Остановка отключит автозапуск.'
    : 'В @BotFather создайте отдельного бота командой /newbot. Бот отвечает только в личных чатах.';
  $('active-info').textContent = '@' + state.bot.username + ' · ' + (state.allowed_ids.join(', ') || 'Доступна только команда /id. Добавьте свой номер для доступа к ИИ.');
  $('token').value = '';
  $('token').placeholder = state.has_token ? 'Сохранён · оставьте пустым для повтора' : 'Вставьте токен';
  $('delete-token').hidden = !state.has_token;
  $('drop-token').checked = $('token').disabled = false;
  $('ids').value = state.allowed_ids.join(', ');
  $('autostart').checked = state.autostart;
}
function openModal(name) {
  if (!state) return;
  currentModal = name;
  const titles = {model:'Модель ИИ',telegram:'Telegram-бот',prefs:'Язык и память',help:'Как начать'};
  for (const item of Object.keys(titles)) $(item+'-form').hidden = name !== item;
  $('modal-title').textContent = titles[name];
  $('modal-error').hidden = true;
  if (name === 'model') provider(state.provider);
  if (name === 'telegram') botForm();
  if (name === 'prefs') {
    $('default-lang').value = state.lang;
    $('default-mode').value = state.mode;
    $('memory').value = state.memory;
    $('instruction').value = state.instruction;
  }
  $('dialog').showModal();
  $('dialog').scrollTop = 0;
}
async function requestModal(button, run, label='Сохраняю…') {
  $('modal-error').hidden = true;
  const controls = [...$('dialog').querySelectorAll('button,input,textarea,select')].filter(el=>!el.disabled);
  const done = working($(button), label);
  controls.forEach(el => el.disabled = true);
  try { await run(); }
  catch (e) { report(e, true); }
  finally { controls.forEach(el => el.disabled = false); done(); }
}
async function save(route, data, message) {
  state = await api(route, data);
  render();
  if (route !== 'telegram') {
    $('work-error').hidden = true;
    if (route === 'model') edited();
    if (route === 'prefs') {
      $('lang').value = state.lang;
      language();
    }
    await loadHistory();
  }
  $('dialog').close();
  toast(message);
}

$('close').onclick = () => $('dialog').close();
$('dialog').oncancel = event => { if ($('close').disabled) event.preventDefault(); };
$('dialog').onclose = () => { $('key').value = $('token').value = ''; currentModal = ''; };
$('help-open').onclick = () => openModal('help');
$('model-open').onclick = () => openModal('model');
$('tg-open').onclick = () => openModal('telegram');
$('prefs-open').onclick = () => openModal('prefs');
for (const btn of $('providers').children) btn.onclick = () => provider(btn.dataset.provider);
$('drop-key').onchange = () => {
  $('key').disabled = $('drop-key').checked;
  $('model-save').textContent = $('drop-key').checked ? 'Удалить ключ' : 'Сохранить';
};
$('drop-token').onchange = () => {
  $('token').disabled = $('drop-token').checked;
  if ($('drop-token').checked) $('autostart').checked = false;
};
$('find-models').onclick = () => requestModal('find-models', async () => {
  const {models} = await api('models', modelData());
  $('detected').replaceChildren(new Option('Выберите модель из списка', ''));
  for (const model of models) $('detected').add(new Option(model, model));
  $('detected').hidden = !models.length;
  if (models.length === 1) $('model-id').value = models[0];
  $('detected').value = models.includes($('model-id').value) ? $('model-id').value : '';
  $('model-note').textContent = models.length ? 'Сервер отвечает. Моделей в списке — ' + models.length + '. Выберите текстовую модель.' : 'Список пуст. Загрузите модель на сервер и повторите запрос.';
}, 'Ищу модели…');
$('detected').onchange = () => { if ($('detected').value) $('model-id').value = $('detected').value; };
$('model-id').oninput = () => { $('detected').value = $('model-id').value; };
$('model-save').onclick = () => requestModal('model-save', async () => {
  const data = modelData();
  if (data.forget) {
    if (confirm('Удалить сохранённый ключ ' + names[draft] + '? Остальные изменения в этой форме не сохранятся.')) {
      await save('forget-key', {provider:draft}, 'Ключ удалён');
    }
    return;
  }
  if (!data.model) throw new Error('Укажите модель или нажмите «Получить список».');
  if (draft === 'openai' && state.provider !== 'openai' &&
      !confirm('Передавать новые запросы из панели и Telegram в OpenAI? Использование API может быть платным.')) return;
  await save('model', data, 'Модель сохранена');
});
$('prefs-save').onclick = () => {
  if (!$('memory').reportValidity()) return;
  const memory = Number($('memory').value);
  if (memory < state.memory && !confirm('Сократить историю чата для всех пользователей и моделей? Старые записи будут удалены.')) return;
  requestModal('prefs-save', () => save('prefs', {memory, lang:$('default-lang').value, mode:$('default-mode').value,
    instruction:$('instruction').value}, 'Настройки сохранены'));
};
for (const action of ['start','save','stop']) {
  $('bot-' + action).onclick = () => requestModal('bot-' + action, async () => {
    if (action === 'save' && $('drop-token').checked && !confirm('Удалить сохранённый токен бота?')) return;
    const data = {action, token:$('token').value, forget:$('drop-token').checked, ids:$('ids').value, autostart:$('autostart').checked};
    if (action === 'stop') {
      state = await api('telegram', {action});
      renderBot();
      botForm();
    } else {
      await save('telegram', data, action === 'start' ? 'Бот запущен' : 'Настройки сохранены');
    }
  }, {start:'Подключаю…',save:'Сохраняю…',stop:'Останавливаю…'}[action]);
}

$('translate-tab').onclick = () => chooseMode(false);
$('chat-tab').onclick = () => chooseMode(true);
$('auto').onchange = $('lang').onchange = language;
$('reverse').onclick = () => {
  $('auto').checked = false;
  reversed = !reversed;
  language();
};
$('source').oninput = edited;
$('clear-source').onclick = () => { $('source').value = ''; edited(); $('source').focus(); };
$('paste').onclick = async () => {
  try {
    const text = await navigator.clipboard.readText();
    if (text.length > 6000) return toast('Вставьте не более 6 000 символов за раз');
    $('source').value = text;
    edited();
  } catch { $('source').focus(); toast('Вставьте текст вручную с помощью Ctrl + V'); }
};
$('copy-result').onclick = async () => {
  try { await navigator.clipboard.writeText(lastTranslation); toast('Перевод скопирован'); }
  catch {
    window.getSelection().selectAllChildren($('output'));
    toast('Нажмите Ctrl + C, чтобы скопировать перевод');
  }
};
$('clear-chat').onclick = async () => {
  if (!confirm('Удалить историю панели для всех моделей? Переписка пользователей Telegram останется в базе.')) return;
  try { await api('clear'); await loadHistory(); toast('История панели очищена'); }
  catch (e) { report(e); }
};
$('translate').onclick = $('ask').onclick = send;
for (const el of [$('source'), $('question')]) {
  el.onkeydown = e => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); }
  };
}

async function init() {
  state = await api('state');
  for (const [code,name] of Object.entries(state.languages)) {
    $('lang').add(new Option(name, code));
    $('default-lang').add(new Option(name, code));
  }
  $('lang').value = state.lang;
  render();
  language();
  await loadHistory();
  setInterval(async () => {
    if (document.hidden || currentModal === 'telegram') return;
    try {
      state.bot = await api('status');
      renderBot();
    } catch (e) {
      state.bot = {running:false, username:'', error:e.message};
      renderBot();
    }
  }, 6000);
}
init().catch(e => report(e));
