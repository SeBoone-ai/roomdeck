'use strict';
const get = id => document.getElementById(id);
const read = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } };
const save = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch {} };
let japanese = read('roomdeck-language', navigator.language.startsWith('ja') ? 'ja' : 'en') === 'ja';
const t = (ja, en) => japanese ? ja : en;
const names = {codex:'Codex', claude:'Claude Code', grok:'Grok', agy:'Antigravity', gemini:'Gemini'};
const roomLink = (name,id) => '../?embed=1&from=tasks&room=' + encodeURIComponent(name) + '&id=' + encodeURIComponent(id);
let data;
let loading = false;
let sending = false;
let jobSignature = '';
try {
  for (const key of Object.keys(localStorage)) {
    if (key.startsWith('task-reviewed:[')) localStorage.removeItem(key);
  }
} catch {}
save('landing', 'tasks');
function copyLabels() {
  document.documentElement.lang = japanese ? 'ja' : 'en';
  const labels = {
    language:t('English','日本語'), demo:t('操作例','Try the demo'), heading:t('AIに頼んだ仕事','Your AI tasks'),
    ask:t('何を頼みますか？','What would you like to ask?'), destination:t('送信先','Send to'),
    'empty-title':t('このPCで使うAIを設定しましょう','Connect an AI on this computer'),
    'empty-info':t('Codex・Claude Code・Antigravity・Gemini・Grok のいずれかが、このPCに入っているか確認してください。','RoomDeck looks for Codex, Claude Code, Antigravity, Gemini, or Grok on this computer.'),
    setup:t('使うAIを設定する','Set up an AI'), recheck:t('もう一度確認','Check again'), 'project-label':t('既存のフォルダを使う（任意）','Use an existing project folder (optional)'), terminal:t('端末画面を開く','Open terminal view')
  };
  for (const [id, value] of Object.entries(labels)) get(id).textContent = value;
  get('demo').href = 'try.html?lang=' + document.documentElement.lang + '&from=tasks';
  get('setup').href = get('demo').href + '#ai';
}
function updateForm() {
  if (!data) return;
  const setup = new URL(get('demo').href);
  setup.searchParams.set('runtime', data.runtime.distro ? 'wsl' : data.runtime.os);
  if (data.runtime.distro) setup.searchParams.set('distro', data.runtime.distro);
  setup.hash = 'ai';
  get('setup').href = setup.href;
  const clients = data.clients.filter(c => c !== 'shell');
  if (clients.length && get('message').dataset.problem === 'path') {
    get('message').textContent = '';
    delete get('message').dataset.problem;
  }
  const select = get('client');
  if (JSON.stringify([...select.options].map(o => o.value)) !== JSON.stringify(clients)) {
    const previous = select.value || read('task-client','');
    select.replaceChildren(...clients.map(c => new Option(names[c] || c,c)));
    if (clients.includes(previous)) select.value = previous;
  }
  get('empty').hidden = clients.length > 0;
  get('request').hidden = !clients.length;
  const direct = data.taskClients.includes(select.value);
  get('prompt').hidden = !direct;
  get('prompt').setAttribute('aria-label', t('依頼内容','Request text'));
  get('prompt').required = direct;
  get('submit').textContent = direct ? t('依頼を端末で開く','Open request in terminal') : t('AIの画面を開く','Open AI terminal');
  get('terms').textContent = direct ? t('依頼文は次の端末で貼り付けます。AIのサインインとフォルダ承認を済ませてください。','Sign in and confirm the folder if asked. Paste the request when the AI is ready.') : t('このAIには専用の入力画面があります。開いたら、そこで依頼を入力してください。','This client uses its own input screen. Open it and type your request there.');
}
function troubleText(code) {
  return ({
    missing: t('入っていません。同じPCにインストールして「もう一度確認」を押してください。','This AI is not installed. Install it on this computer, then press Check again.'),
    login: t('サインインが必要です。端末を開いて案内に従ってください。','Sign-in is needed. Open the terminal and follow the login steps.'),
    quota: t('利用上限に達しています。時間をおくか、契約を確認してください。他の仕事はそのままです。','This AI has used up its allowance. Wait, or check the plan. Other tasks keep running.'),
    timeout: t('応答が遅すぎました。他の仕事はそのままです。端末を開くか、もう一度送ってください。','This AI took too long. Other tasks keep running. Open the terminal or try again.'),
    failed: t('途中で止まりました。端末を開いて最後の表示を確認してください。他の仕事はそのままです。','This AI stopped. Open the terminal to read the last message. Other tasks keep running.'),
  })[code] || '';
}
function friendlyError(message) {
  const text = String(message || '');
  if (/not installed/i.test(text)) return troubleText('missing');
  if (/folder was not found|existing absolute path/i.test(text)) {
    return t('そのフォルダが見つかりません。空欄にするか、先頭が / のフルパスを入れてください。','That folder was not found. Leave it blank, or enter a full path starting with /.');
  }
  if (/No free (room|slot)/i.test(text)) {
    return t('空きがありません。終わった仕事の「部屋を閉じる」を押してから、もう一度送ってください。','No free slot. Close a finished task, then try again.');
  }
  if (/Choose an (installed )?AI/i.test(text)) {
    return t('入っているAIを一覧から選んでください。','Choose an AI that is installed on this computer.');
  }
  if (/timed out|too long to respond/i.test(text)) return troubleText('timeout');
  if (/own input screen|Open this AI terminal/i.test(text)) {
    return t('このAIは専用の入力画面があります。開いた端末で依頼を書いてください。','This AI has its own input screen. Open the terminal and type the request there.');
  }
  return text;
}
function updateJobs() {
  const jobs = data.rooms.filter(r => r.client && r.client !== 'shell');
  const signature = JSON.stringify([japanese,jobs]);
  if (jobSignature === signature) return;
  jobSignature = signature;
  const panel = get('jobs');
  const oldFocus = document.activeElement.dataset.job;
  const cards = jobs.sort((a,b) => Number(b.state === 'approval') - Number(a.state === 'approval')).map(r => {
    const card = document.createElement('article');
    const status = document.createElement('small');
    const key = 'task-reviewed:' + r.id;
    const done = read(key,false) && r.state === 'input';
    const labels = {approval:t('返事待ち','Needs your reply'),working:t('作業中','Working'),input:t('入力可能','Ready for input'),failed:t('途中で止まりました','Stopped'),ended:t('終了・画面を確認','Session ended · check screen')};
    const hint = troubleText(r.trouble);
    status.textContent = (done ? t('完了（確認済み）','Done · reviewed') : hint || labels[r.state] || t('画面を確認','Check screen')) + ' · ' + (names[r.client] || r.client);
    if (r.state === 'working' || r.state === 'approval') save(key,false);
    const link = document.createElement('a');
    link.href = roomLink(r.name,r.id); link.dataset.job = r.name;
    link.textContent = r.label || r.name;
    card.dataset.state = r.state;
    if (r.trouble) card.dataset.trouble = r.trouble;
    card.append(status,document.createElement('br'),link);
    if (r.state === 'input') {
      const button = document.createElement('button');
      button.textContent = done ? t('一覧に戻す','Reopen task') : t('確認済みにする','Mark reviewed');
      button.onclick = () => { save(key,!done); jobSignature=''; updateJobs(); panel.querySelectorAll('a')[jobs.indexOf(r)]?.focus(); };
      card.append(document.createElement('br'),button);
    }
    if (/^room-[0-9]+$/.test(r.name)) {
      const close = document.createElement('button');
      close.textContent = t('部屋を閉じる','Close room');
      close.onclick = async () => {
        if (!confirm(t('この端末を終了します。必要な出力は保存しましたか？','End this terminal? Save any output you need first.'))) return;
        close.disabled = true;
        try {
          const response = await fetch('../api/close', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({room:r.name,id:r.id})});
          if (!response.ok) throw new Error((await response.json()).error);
          await refresh();
        } catch (err) {get('message').textContent=friendlyError(err.message); close.disabled=false;}
      };
      card.append(document.createTextNode(' '), close);
    }
    return card;
  });
  panel.replaceChildren(...cards);
  if (oldFocus) [...panel.querySelectorAll('a')].find(a => a.dataset.job === oldFocus)?.focus();
}
async function refresh() {
  if (loading) return;
  loading = true;
  try {
    const response = await fetch('../api/rooms');
    if (!response.ok) throw new Error(String(response.status));
    data = await response.json();
    updateForm(); updateJobs();
    if (get('message').dataset.problem === 'connection') {get('message').textContent='';delete get('message').dataset.problem;}
  } catch {
    get('message').dataset.problem = 'connection';
    get('message').textContent = t('RoomDeckに接続できません。起動を確認してください。','Cannot reach RoomDeck. Check that the launcher is running.');
  } finally { loading = false; }
}
get('request').onsubmit = async event => {
  event.preventDefault();
  if (sending || !data) return;
  const client = get('client').value;
  const direct = data.taskClients.includes(client);
  const prompt = get('prompt').value;
  if (direct && !prompt.trim()) { get('prompt').focus(); return; }
  sending = true; get('submit').disabled = true; save('task-client',client);
  try {
    const response = await fetch('../api/task', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({client,dir:get('project').value.trim(),...(direct ? {prompt} : {})})});
    const result = await response.json();
    if (!response.ok || !result.room) throw new Error(result.error || String(response.status));
    location.assign(roomLink(result.room,result.id));
  } catch (error) {
    get('message').textContent = friendlyError(error.message);
    sending = false; get('submit').disabled = false; refresh();
  }
};
get('terminal').onclick = () => save('landing','terminal');
get('client').onchange = updateForm;
get('recheck').onclick = async () => {
  await refresh();
  if (!data || get('empty').hidden || get('message').dataset.problem === 'connection') return;
  get('message').dataset.problem = 'path';
  get('message').textContent = t('見つからない場合は、AIが動くターミナルで sh launch.sh を再実行してください。','Still missing? Run sh launch.sh again from the terminal where your AI works.');
};
get('language').onclick = () => {japanese=!japanese; save('roomdeck-language',japanese?'ja':'en'); copyLabels(); updateForm(); if(data)updateJobs();};
window.addEventListener('pageshow', () => {sending=false;get('submit').disabled=false;refresh();});
copyLabels(); refresh(); setInterval(() => {if (!document.hidden) refresh();},3000);
