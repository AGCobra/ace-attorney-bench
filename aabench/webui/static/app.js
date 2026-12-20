'use strict';
// Ace Attorney Bench web UI. Plain JS, no dependencies.

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const media = (p) => '/media/' + p.split('/').map(encodeURIComponent).join('/');
const STATUS_LABEL = {
  running: 'playing', solved: 'won', lost: 'lost', error: 'error', out_of_actions: 'out of actions', stopped: 'stopped',
  pending: 'queued', no_tool_calls: 'stopped using tools', paused: 'cut off', finished: 'finished', quota: 'daily limit reached',
  interrupted: 'interrupted', failing: 'API failing', crashed: 'crashed', incomplete: 'incomplete',
};
const RUN_STATE = { running: 'running', queued: 'queued', finished: 'finished', quota: 'daily limit', stopped: 'stopped', interrupted: 'interrupted',
  failing: 'API failing', crashed: 'crashed', incomplete: 'incomplete' };

function outcome(status, penalties) {
  if (status === 'solved') return penalties === 0 ? '0-shot win' : 'Game Mode win';
  return STATUS_LABEL[status] || status;
}
function score(count, finished) {
  return count == null || !finished ? '—' : (100 * count / finished).toFixed(1) + '%';
}
function scoreLine(row) {
  return `<div class="scoreline"><strong>0-shot ${score(row.clean, row.scored)}</strong> <span class="meta">Game Mode ${score(row.solved, row.scored)}</span></div>`;
}

let META = null;
let MODELS = [];

// ------------------------------------------------------------------ view state
function makeView() {
  return { eps: {}, order: [], current: null, follow: true };
}
const views = { live: makeView(), replay: makeView() };
let active = 'live';
const live = { dir: null, session: null, since: 0, caught: false, running: false, config: null, tasks: [], skipped: [],
  finished: {}, summary: null, logs: [], state: null, note: null };
let RUNS = [];          // /api/live
let LATEST_BATCH = null;
const chosen = [];      // models picked in the form
const recTab = { kind: 'evidence' };

function view() { return views[active]; }

// ------------------------------------------------------------------ applying events
function apply(v, ev, animate) {
  let ep = ev.ep ? v.eps[ev.ep] : null;
  if (ev.state && !ev.state.record && ep && ep.state) ev.state.record = ep.state.record; // unchanged, so not resent
  switch (ev.type) {
    case 'episode_start':
      ep = v.eps[ev.ep] = { id: ev.ep, task: ev.task, mode: ev.mode, state: ev.state, prev: null, items: [],
        thinking: false, thinkSince: 0, status: 'running', result: null, flash: null };
      if (!v.order.includes(ev.ep)) v.order.push(ev.ep);
      if (v.follow || !v.current) v.current = ev.ep;
      break;
    case 'thinking':
      if (ep) { ep.thinking = true; ep.thinkSince = Date.now(); }
      break;
    case 'model':
      if (ep) { ep.thinking = false; ep.items.push({ k: 'model', content: ev.content, reasoning: ev.reasoning, calls: ev.tool_calls }); }
      break;
    case 'action':
      if (!ep) break;
      ep.prev = ep.state;
      ep.state = ev.state;
      ep.flash = { name: ev.name, args: ev.args || {} };
      ep.items.push({ k: 'action', name: ev.name, args: ev.args, result: ev.result, images: ev.images || [] });
      if (animate && v.current === ev.ep && v === view()) effects(ep, ev);
      break;
    case 'episode_end':
      if (!ep) break;
      ep.thinking = false;
      ep.status = ev.result.status;
      ep.result = ev.result;
      ep.error = ev.error;
      ep.state = ev.state || ep.state;
      ep.items.push({ k: 'end', result: ev.result, error: ev.error });
      if (animate && v.current === ev.ep && v === view()) banner(ev.result);
      break;
    case 'episode_paused':
      if (!ep) break;
      ep.thinking = false;
      ep.status = 'paused';
      ep.state = ev.state || ep.state;
      ep.items.push({ k: 'paused', reason: ev.reason, error: ev.error });
      break;
    case 'log':
      if (ep) ep.items.push({ k: 'log', text: ev.text, level: ev.level });
      else live.logs.push(ev);
      break;
    case 'run_start':
      live.config = ev.config; live.tasks = ev.tasks; live.skipped = ev.skipped || []; live.dir = ev.dir;
      live.finished = ev.finished || {}; live.running = true; live.summary = null; live.state = 'running'; live.note = null;
      break;
    case 'run_end':
      live.running = false; live.summary = ev.summary || null; live.state = ev.state || null; live.note = ev.note || null;
      break;
  }
}

// ------------------------------------------------------------------ effects
function effects(ep, ev) {
  if (ev.name === 'press') shout('Hold it!', 'blue');
  else if (ev.name === 'present') shout(ev.args && ev.args.statement ? 'Objection!' : 'Take that!', '');
  if (ep.prev && ev.state.penalties > ep.prev.penalties) {
    document.body.classList.remove('shake'); void document.body.offsetWidth; document.body.classList.add('shake');
  }
}
function shout(text, cls) {
  const el = $('#shout');
  el.className = 'shout ' + cls; el.textContent = text; void el.offsetWidth; el.classList.add('go');
}
function banner({ status, penalties }) {
  const el = $('#banner');
  const txt = status === 'lost' ? 'GUILTY' : String(outcome(status, penalties)).toUpperCase();
  el.className = 'banner ' + (status === 'solved' ? 'solved' : 'lost'); el.textContent = txt; void el.offsetWidth; el.classList.add('go');
}

// ------------------------------------------------------------------ rendering
function render() {
  renderCourt();
  renderQueue();
  renderRecord();
}

function renderCourt() {
  const v = view();
  const ep = v.current ? v.eps[v.current] : null;
  if (!ep) {
    $('#cGame').textContent = '—';
    $('#cCase').textContent = active === 'live' ? (live.dir ? 'Waiting for the next cross-examination…' : 'Start a run, or pick one to watch') : 'Pick a past run and an episode';
    $('#cCE').textContent = '';
    $('#cBadges').innerHTML = ''; $('#cPen').innerHTML = '';
    $('#testimony').innerHTML = '<div class="empty">The testimony will appear here.</div>';
    $('#feed').innerHTML = ''; $('#pending').classList.add('hidden');
    return;
  }
  const t = ep.task;
  $('#cGame').textContent = t.game_title;
  $('#cCase').textContent = t.case;
  $('#cCE').textContent = `${t.title ? 'Cross-examination: ' + t.title : 'Cross-examination'} · Witness: ${t.witnesses.join(', ')} · ${t.id}`;
  $('#cBadges').innerHTML = `<span class="pill">${esc(ep.mode)} mode</span><span class="pill ${esc(ep.status)}">${esc(outcome(ep.status, ep.state.penalties))}</span>`;
  const st = ep.state;
  $('#cPen').innerHTML = Array.from({ length: st.max_penalties }, (_, i) => `<span class="${i < st.penalties ? 'used' : ''}">!</span>`).join('');

  // testimony
  const prevIdx = new Set((ep.prev ? ep.prev.testimony : st.testimony).map((s) => s.idx));
  let flashIdx = null, flashKind = null;
  if (ep.flash && ep.prev && (ep.flash.name === 'press' || ep.flash.name === 'present') && ep.flash.args.statement) {
    const s = ep.prev.testimony[Number(ep.flash.args.statement) - 1];
    if (s) { flashIdx = s.idx; flashKind = ep.flash.name; }
  }
  $('#testimony').innerHTML = st.testimony.map((s) => {
    const cls = ['stmt'];
    if (s.idx === flashIdx) cls.push(flashKind === 'press' ? 'pressed-now' : 'presented-now');
    const isNew = ep.prev && !prevIdx.has(s.idx);
    if (isNew) cls.push('new');
    const tags = [];
    if (s.pressed) tags.push(`<span class="tag press">pressed${s.pressed > 1 ? ' ×' + s.pressed : ''}</span>`);
    if (isNew || s.revealed) tags.push('<span class="tag new">new</span>');
    return `<div class="${cls.join(' ')}"><div class="n">${s.n}</div><div><span class="sp">${esc(s.speaker)}</span><span class="txt">${esc(s.text)}</span></div><div class="tags">${tags.join('')}</div></div>`;
  }).join('');

  // pending choice / request
  const pend = $('#pending');
  if (st.pending && ep.status === 'running') {
    pend.classList.remove('hidden');
    pend.innerHTML = st.pending.kind === 'evidence'
      ? '<b>The court asks for evidence.</b> Waiting for the model to present an item…'
      : '<b>Choice:</b> ' + st.pending.options.map((o, i) => `<span class="opt">${i + 1}) ${esc(o)}</span>`).join('');
  } else pend.classList.add('hidden');

  // feed
  const feed = $('#feed');
  const atBottom = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 80;
  feed.innerHTML = ep.items.map((it) => renderItem(it, ep)).join('') +
    (ep.thinking ? `<div class="thinking"><span class="dots"><span></span><span></span><span></span></span> the model is thinking… <span id="thinkSecs"></span></div>` : '');
  if (atBottom || active === 'live') feed.scrollTop = feed.scrollHeight;
}

function renderItem(it, ep) {
  if (it.k === 'model') {
    const calls = (it.calls || []).map((c) => {
      let args = c.arguments;
      try { args = JSON.stringify(JSON.parse(c.arguments || '{}')); } catch (e) { /* keep raw */ }
      return `<span class="call ${esc(c.name)}">${esc(c.name)}(${esc(args)})</span>`;
    }).join('');
    const reason = it.reasoning ? `<details><summary>reasoning (${it.reasoning.length.toLocaleString()} chars)</summary><div class="reason">${esc(it.reasoning)}</div></details>` : '';
    const content = it.content ? `<div class="content">${esc(it.content)}</div>` : '';
    return `<div class="turn"><div class="who">model</div>${content}${reason}${calls || '<span class="muted">(no tool call)</span>'}</div>`;
  }
  if (it.k === 'action') {
    const imgs = it.images.length
      ? `<div class="imgs">${it.images.map((p) => `<img src="${media(p)}" alt="" data-zoom="${esc(p)}">`).join('')}</div><div class="muted" style="font-size:11px">${ep.mode === 'multimodal' ? 'shown to the model' : 'shown here for you — the model got the description above'}</div>`
      : '';
    return `<div class="act">${renderResult(it.result)}${imgs}</div>`;
  }
  if (it.k === 'log') return `<div class="log ${esc(it.level || '')}">⚠ ${esc(it.text)}</div>`;
  if (it.k === 'paused') {
    const why = { quota: 'the daily free-request limit ran out', api_error: 'OpenRouter kept failing', stopped: 'the run was stopped' }[it.reason] || it.reason;
    return `<div class="endcard paused">Cut off: ${esc(why)}. Not scored — resuming continues it from here.${it.error ? '<div class="log error">' + esc(it.error) + '</div>' : ''}</div>`;
  }
  if (it.k === 'end') {
    const r = it.result;
    const cls = r.status === 'solved' ? 'solved' : (r.status === 'lost' || r.status === 'error' || r.status === 'no_tool_calls') ? 'lost' : 'other';
    const how = outcome(r.status, r.penalties) + (r.solved_by ? ` (${r.solved_by === 'press_until' ? 'by pressing' : r.solved_by})` : '');
    return `<div class="endcard ${cls}">${esc(how)} · ${r.penalties} penalt${r.penalties === 1 ? 'y' : 'ies'} · ${r.actions} actions (${r.presses} press, ${r.presents} present, ${r.inspects || 0} inspect)${it.error && it.error !== 'stopped' ? '<div class="log error">' + esc(it.error) + '</div>' : ''}</div>`;
  }
  return '';
}

function withThoughts(t) {
  return esc(t).replace(/\([^()]*\)/g, (m) => `<span class="think">${m}</span>`);
}

function renderResult(text) {
  const out = [];
  for (const line of String(text || '').split('\n')) {
    if (!line.trim()) continue;
    let m;
    if ((m = /^\[Image: ([\s\S]*)\]$/.exec(line))) out.push(`<div class="imgdesc">🖼 ${esc(m[1])}</div>`);
    else if (/^\[Penalties: /.test(line)) continue;
    else if (/^\[Penalty/.test(line)) out.push(`<div class="ln mark pen">${esc(line)}</div>`);
    else if (/^\[The cross-examination is over/.test(line) || /the defense has lost/i.test(line)) out.push(`<div class="ln mark over">${esc(line)}</div>`);
    else if ((m = /^\[Statement (\d+): "(.*)"\]$/.exec(line))) out.push(`<div class="ln mark head">Press · statement ${m[1]}: <span class="stmtq">"${esc(m[2])}"</span></div>`);
    else if ((m = /^\[(.+) → statement (\d+): "(.*)"\]$/.exec(line))) out.push(`<div class="ln mark head">Present <b>${esc(m[1])}</b> · statement ${m[2]}: <span class="stmtq">"${esc(m[3])}"</span></div>`);
    else if (/^\[/.test(line)) out.push(`<div class="ln mark">${esc(line)}</div>`);
    else if ((m = /^(\d+)\. ([^:]{1,40}): (.*)$/.exec(line))) out.push(`<div class="ln"><span class="muted">${m[1]}.</span> <span class="spk">${esc(m[2])}:</span> <span class="stmtq">${esc(m[3])}</span></div>`);
    else if ((m = /^([^:\[\]"]{1,40}): (.*)$/.exec(line))) out.push(`<div class="ln"><span class="spk">${esc(m[1])}:</span> ${withThoughts(m[2])}</div>`);
    else out.push(`<div class="ln">${withThoughts(line)}</div>`);
  }
  return out.join('');
}

function renderRecord() {
  const v = view();
  const ep = v.current ? v.eps[v.current] : null;
  const box = $('#record');
  if (!ep) { box.innerHTML = '<div class="empty">—</div>'; return; }
  const items = ep.state.record.filter((r) => r.kind === recTab.kind);
  const lastName = ep.flash && (ep.flash.args.item || ep.flash.args.evidence);
  const prevNames = new Set((ep.prev ? ep.prev.record : ep.state.record).map((r) => r.name));
  box.innerHTML = items.length ? items.map((r, i) => {
    const hit = lastName && (lastName.toLowerCase() === r.name.toLowerCase() || lastName.toUpperCase() === r.slot)
      ? (ep.flash.name === 'inspect' ? ' hit-inspect' : ep.flash.name === 'present' ? ' hit-present' : '') : '';
    const fresh = ep.prev && !prevNames.has(r.name) ? '<span class="badge">new</span>' : '';
    const img = r.icon ? `<img src="${media(r.icon)}" alt="" loading="lazy">` : '<div class="noimg"></div>';
    return `<div class="item${hit}" data-i="${esc(r.slot)}">${img}<div><div class="nm"><span class="muted">${esc(r.slot)}</span> ${esc(r.name)}${fresh}</div>${r.meta ? `<div class="mt">${esc(r.meta)}</div>` : ''}<div class="ds">${esc(r.description)}</div></div></div>`;
  }).join('') : '<div class="empty">None</div>';
}

function watchedRow() { return RUNS.find((r) => r.dir === live.dir) || null; }

function renderQueue() {
  if (active !== 'live') return;
  const v = views.live;
  const info = $('#runInfo');
  const row = watchedRow();
  if (live.dir) {
    const c = live.config || {};
    const state = row ? row.state : live.state;
    info.classList.remove('muted');
    info.innerHTML = `<b>${esc(c.model || (row && row.model) || '')}</b> · ${esc(c.mode || (row && row.mode) || '')} mode` +
      ` · <span class="pill ${esc(state || '')}">${esc(RUN_STATE[state] || state || '…')}</span>` +
      (live.skipped.length ? `<br><span class="muted">${live.skipped.length} image-answer task(s) left out (text mode)</span>` : '') +
      ((row && row.note) || live.note ? `<div class="log">${esc((row && row.note) || live.note)}</div>` : '') +
      `<div class="muted">${esc(live.dir)}</div>` +
      live.logs.slice(-3).map((l) => `<div class="log ${esc(l.level || '')}">⚠ ${esc(l.text)}</div>`).join('');
    const canResume = row && ['quota', 'stopped', 'interrupted', 'failing', 'crashed', 'incomplete'].includes(row.state);
    $('#stopBtn').classList.toggle('hidden', !(row && row.state === 'running'));
    $('#resumeBtn').classList.toggle('hidden', !canResume);
  } else {
    info.classList.add('muted'); info.textContent = RUNS.length ? 'Pick a run above.' : 'No runs yet.';
    $('#stopBtn').classList.add('hidden'); $('#resumeBtn').classList.add('hidden');
  }
  $('#queue').innerHTML = live.tasks.map((t) => {
    const ep = v.eps[t.id];
    const earlier = live.finished[t.id];
    const status = ep ? ep.status : earlier ? earlier.status : 'pending';
    const pen = ep && ep.state ? ep.state.penalties : earlier ? earlier.penalties : null;
    return `<li class="${v.current === t.id ? 'sel' : ''}" data-ep="${esc(t.id)}"><span class="id">${esc(t.id)}</span><span class="t">${esc(t.title || t.case)}</span><span class="pill ${esc(status)}">${esc(outcome(status, pen))}${pen !== null ? ' · ' + pen + '!' : ''}</span></li>`;
  }).join('');
  if (row && row.finished) {
    const avg = row.penalties != null && row.scored ? row.penalties / row.scored : row.avg_penalties;
    $('#tally').innerHTML = `<table><tr><td>Finished</td><td>${row.finished} / ${row.tasks}${row.cut_off ? ` (+${row.cut_off} cut off)` : ''}</td></tr>
      <tr><td>Scored</td><td>${row.scored}</td></tr>
      <tr><td><strong>0-shot</strong></td><td><strong>${row.clean ?? '—'} (${score(row.clean, row.scored)})</strong></td></tr>
      <tr><td>Game Mode</td><td>${row.solved ?? '—'} (${score(row.solved, row.scored)})</td></tr>
      <tr><td>Avg penalties</td><td>${avg == null ? '—' : avg.toFixed(2)}</td></tr></table>`;
  } else $('#tally').innerHTML = '';
}

function renderRuns() {
  const box = $('#liveRuns');
  box.innerHTML = RUNS.length ? RUNS.map((r) => {
    const name = (r.model || '').split('/').pop();
    const pctDone = r.tasks ? (100 * r.finished / r.tasks) : 0;
    const pctClean = r.tasks ? (100 * (r.clean ?? 0) / r.tasks) : 0;
    return `<li data-dir="${esc(r.dir)}" class="${live.dir === r.dir ? 'sel' : ''}" title="${esc(r.model)} · ${esc(r.dir)}${r.note ? '\n' + esc(r.note) : ''}">
      <span class="nm">${esc(name)}</span>
      <span class="right"><span class="pill">${esc(r.mode === 'multimodal' ? 'mm' : 'text')}</span><span class="pill ${esc(r.state)}">${esc(RUN_STATE[r.state] || r.state)}</span></span>
      ${scoreLine(r)}
      <span class="meta">${r.finished}/${r.tasks} done${r.cut_off ? ` · ${r.cut_off} cut off` : ''}</span><span class="meta">${r.in_progress && r.in_progress.length ? esc(r.in_progress.join(' ')) : ''}</span>
      <div class="bar" title="Green shows 0-shot wins. Gold shows other finished episodes."><span class="won" style="width:${pctClean}%"></span><span style="width:${pctDone - pctClean}%;float:left"></span></div></li>`;
  }).join('') : '<li class="muted">No runs yet.</li>';
  const running = RUNS.filter((r) => r.state === 'running' || r.state === 'queued').length;
  $('#stopAll').disabled = !running;
  const resumable = LATEST_BATCH && RUNS.some((r) => r.batch && LATEST_BATCH.endsWith(r.batch) && ['quota', 'stopped', 'interrupted', 'failing', 'crashed', 'incomplete'].includes(r.state));
  $('#batchInfo').innerHTML = (running ? `${running} running or queued` : '') +
    (LATEST_BATCH ? `<div>Latest batch: ${esc(LATEST_BATCH)}${resumable && !running ? ` <button class="small" id="resumeBatch">▶ Resume batch</button>` : ''}</div>` : '');
}

async function pollRuns() {
  try {
    const j = await (await fetch('/api/live')).json();
    RUNS = j.runs || []; LATEST_BATCH = j.latest_batch;
    if (!live.dir) { // watch something: the first running run
      const r = RUNS.find((x) => x.state === 'running');
      if (r) watch(r.dir);
    }
    renderRuns();
    if (active === 'live') renderQueue();
  } catch (e) { /* server restarting */ }
}
setInterval(pollRuns, 3000);

// ------------------------------------------------------------------ live connection
let es = null;
function watch(dir) {
  if (live.dir !== dir) {
    views.live = makeView(); views.live.follow = $('#follow').checked;
    Object.assign(live, { dir, session: null, since: 0, caught: false, running: false, config: null, tasks: [], skipped: [],
      finished: {}, summary: null, logs: [], state: null, note: null });
  }
  connect();
  renderRuns(); render();
}
function connect() {
  if (es) es.close();
  if (!live.dir) return;
  const dir = live.dir;
  es = new EventSource(`/api/events?dir=${encodeURIComponent(dir)}&session=${encodeURIComponent(live.session || '')}&since=${live.since}`);
  es.onopen = () => { $('#conn').className = 'conn ok'; $('#conn').textContent = '● connected'; };
  es.onerror = () => { $('#conn').className = 'conn bad'; $('#conn').textContent = '● reconnecting'; setTimeout(() => { if (live.dir === dir && es.readyState === 2) connect(); }, 2000); };
  es.onmessage = (msg) => {
    if (live.dir !== dir) return;
    const ev = JSON.parse(msg.data);
    if (ev.type === 'hello') {
      if (ev.session !== live.session) { // a new session of this run (or first connect): start the view over
        views.live = makeView(); views.live.follow = $('#follow').checked;
        Object.assign(live, { session: ev.session, since: 0, config: null, tasks: [], skipped: [], finished: {}, logs: [] });
        if (live.caught) render(); // a new session while connected: its events are live
      }
      return;
    }
    if (ev.type === 'caught_up') { live.caught = true; if (active === 'live') render(); return; }
    if (typeof ev.seq === 'number') {
      if (ev.seq < live.since) return; // already applied (reconnect)
      live.since = ev.seq + 1;
    }
    // History (events before this page connected, or a cut-off attempt being restored): no effects.
    const fresh = live.caught && !ev.history && (typeof ev.t !== 'number' || ev.t * 1000 > Date.now() - 4000);
    apply(views.live, ev, fresh);
    if (live.caught && active === 'live') render();
  };
}
setInterval(() => { // live "thinking" timer
  const v = view(); const ep = v.current && v.eps[v.current];
  const el = $('#thinkSecs');
  if (el && ep && ep.thinking) el.textContent = Math.round((Date.now() - ep.thinkSince) / 1000) + 's';
}, 1000);

// ------------------------------------------------------------------ run form
function modelInfo(id) { return MODELS.find((x) => x.id === id); }
function formModels() {
  const typed = $('#model').value.trim();
  return [...chosen, ...(typed && !chosen.includes(typed) ? [typed] : [])];
}
function renderChips() {
  $('#chips').innerHTML = chosen.map((m, i) => {
    const info = modelInfo(m);
    const k = info ? (modeFor(m) === 'multimodal' ? 'images' : 'text') : '?';
    return `<span class="chip" title="${esc(m)}">${esc(m.split('/').pop())} <span class="k">${k}</span><button type="button" class="x" data-i="${i}" aria-label="Remove">✕</button></span>`;
  }).join('');
}
function addModel() {
  const m = $('#model').value.trim();
  if (m && !chosen.includes(m)) chosen.push(m);
  $('#model').value = '';
  renderChips(); updateCount();
}
$('#addModel').addEventListener('click', addModel);
$('#model').addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); addModel(); } });
$('#chips').addEventListener('click', (e) => {
  const b = e.target.closest('button.x'); if (!b) return;
  chosen.splice(Number(b.dataset.i), 1); renderChips(); updateCount();
});

function modeFor(model) {
  const m = $('#mode').value;
  if (m !== 'auto') return m;
  const info = modelInfo(model);
  return info && info.vision ? 'multimodal' : 'text';
}
function updateCount() {
  if (!META) return;
  const game = $('#game').value, kase = $('#case').value;
  const ids = $('#ids').value.split(/[\s,]+/).filter(Boolean);
  const ts = META.tasks.filter((t) => (!game || t.game === game) && (!kase || t.case === kase) &&
    (!ids.length || ids.some((i) => t.id === i || t.id.startsWith(i + '-'))));
  const sample = parseInt($('#sample').value, 10);
  const count = (mode) => { const n = ts.filter((t) => t.modes.includes(mode)).length; return sample ? Math.min(sample, n) : n; };
  const ms = formModels();
  const modes = [...new Set((ms.length ? ms : ['']).map(modeFor))];
  $('#taskCount').textContent = ms.length > 1
    ? `${ms.length} models at once · ` + modes.map((m) => `${count(m)} task(s) each in ${m} mode`).join(', ')
    : `${count(modes[0])} task(s) will run in ${modes[0]} mode` + (count('multimodal') > count('text') && modes[0] === 'text' && !sample ? ` (${count('multimodal') - count('text')} image-answer task(s) need multimodal mode)` : '');
  const info = modelInfo($('#model').value.trim());
  $('#modelHint').textContent = info ? `${info.vision ? 'takes images' : 'text only'}${info.handset ? ' (hand-set)' : ''}${info.free ? ' · free' : ''} — press Enter or + Add`
    : ($('#model').value.trim() && MODELS.length ? 'not in OpenRouter’s tool-calling model list' : '');
}
function fillCases() {
  const g = $('#game').value;
  $('#case').innerHTML = '<option value="">All cases</option>' + META.cases.filter((c) => !g || c.game === g)
    .map((c) => `<option value="${esc(c.case)}">${esc(c.case)} (${c.text}/${c.multimodal})</option>`).join('');
}

$('#runForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('#formMsg').textContent = '';
  const models = formModels();
  const body = {
    models, mode: $('#mode').value, game: $('#game').value, case: $('#case').value,
    ids: $('#ids').value, sample: $('#sample').value, concurrency: $('#concurrency').value,
    max_penalties: $('#max_penalties').value, max_actions: $('#max_actions').value, reasoning_effort: $('#reasoning_effort').value,
    wait_for_quota: $('#wait_for_quota').checked, sequential: $('#sequential').checked,
  };
  $('#startBtn').disabled = true;
  $('#formMsg').textContent = 'Checking the model(s)…';
  try {
    const r = await fetch('/api/run', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const j = await r.json();
    if (j.error) $('#formMsg').textContent = j.error;
    else {
      $('#formMsg').textContent = `Starting ${j.models.map((m) => m.model.split('/').pop() + ' (' + m.mode + ')').join(', ')} — each model gets one test request first.`;
      live.dir = null; // watch the new runs when they appear
      chosen.length = 0; $('#model').value = ''; renderChips();
    }
  } finally { $('#startBtn').disabled = false; }
});
$('#stopBtn').addEventListener('click', async () => {
  if (!live.dir) return;
  await fetch('/api/stop', { method: 'POST', body: JSON.stringify({ dir: live.dir }) });
  $('#formMsg').textContent = 'Stopping after the current model call… (cut-off cross-examinations can be resumed)';
});
$('#stopAll').addEventListener('click', async () => {
  if (!confirm('Stop every running model? Cut-off cross-examinations can be resumed later.')) return;
  await fetch('/api/stop', { method: 'POST', body: JSON.stringify({ all: true }) });
  $('#formMsg').textContent = 'Stopping every run after its current model call…';
});
async function resume(dir) {
  const r = await fetch('/api/resume', { method: 'POST', body: JSON.stringify({ dir }) });
  const j = await r.json();
  $('#formMsg').textContent = j.error || 'Resuming…';
  setTimeout(pollRuns, 800);
}
$('#resumeBtn').addEventListener('click', () => live.dir && resume(live.dir));
$('#batchInfo').addEventListener('click', (e) => { if (e.target.id === 'resumeBatch') resume(LATEST_BATCH); });
$('#liveRuns').addEventListener('click', (e) => {
  const li = e.target.closest('li[data-dir]'); if (!li) return;
  watch(li.dataset.dir);
});
['#model', '#mode', '#game', '#case', '#ids', '#sample'].forEach((s) => $(s).addEventListener('input', () => { if (s === '#game') fillCases(); if (s === '#mode') renderChips(); updateCount(); }));
$('#follow').addEventListener('change', (e) => { views.live.follow = e.target.checked; if (e.target.checked) { const v = views.live; v.current = v.order[v.order.length - 1] || v.current; render(); } });

$('#queue').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-ep]'); if (!li) return;
  const v = view();
  const id = li.dataset.ep;
  if (!v.eps[id] && active === 'live' && live.finished[id]) { // finished in an earlier session of this run
    const evs = await (await fetch(`/api/replay?dir=${encodeURIComponent(live.dir)}&id=${encodeURIComponent(id)}`)).json();
    if (evs.error) { $('#formMsg').textContent = evs.error; return; }
    const follow = v.follow; v.follow = false;
    for (const ev of evs) apply(v, ev, false);
    v.follow = follow;
  }
  if (v.eps[id]) {
    v.current = id;
    if (active === 'live') { v.follow = false; $('#follow').checked = false; }
    render();
  }
});

// ------------------------------------------------------------------ court record + modal
$('#recTabs').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return;
  recTab.kind = b.dataset.kind;
  [...$('#recTabs').children].forEach((x) => x.classList.toggle('on', x === b));
  renderRecord();
});
$('#record').addEventListener('click', (e) => {
  const el = e.target.closest('.item'); if (!el) return;
  const v = view(); const ep = v.eps[v.current]; if (!ep) return;
  const r = ep.state.record.find((x) => x.slot === el.dataset.i); if (!r) return;
  const imgs = (r.images.length ? r.images : (r.icon ? [r.icon] : [])).map((p) => `<img src="${media(p)}" alt="">`).join('');
  openModal(`<h3>${esc(r.name)}</h3>${r.meta ? `<div class="muted">${esc(r.meta)}</div>` : ''}<p>${esc(r.description)}</p>${imgs}`);
});
$('#feed').addEventListener('click', (e) => {
  const img = e.target.closest('img[data-zoom]'); if (!img) return;
  openModal(`<img src="${media(img.dataset.zoom)}" alt="">`);
});
function openModal(html) { $('#modalBody').innerHTML = html; $('#modal').classList.remove('hidden'); }
$('#modalClose').addEventListener('click', () => $('#modal').classList.add('hidden'));
$('#modal').addEventListener('click', (e) => { if (e.target.id === 'modal') $('#modal').classList.add('hidden'); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') $('#modal').classList.add('hidden'); });

// ------------------------------------------------------------------ tabs + past runs
document.querySelectorAll('.tab').forEach((b) => b.addEventListener('click', () => {
  active = b.dataset.tab === 'live' ? 'live' : 'replay';
  document.querySelectorAll('.tab').forEach((x) => x.classList.toggle('active', x === b));
  $('#pane-live').classList.toggle('hidden', active !== 'live');
  $('#pane-past').classList.toggle('hidden', active === 'live');
  if (active === 'replay') loadRuns();
  render();
}));

let pastDir = null;
async function loadRuns() {
  const runs = await (await fetch('/api/runs')).json();
  $('#runs').innerHTML = runs.length ? runs.map((r) => {
    const prog = r.finished < r.tasks ? ` · ${RUN_STATE[r.state] || r.state}` : '';
    return `<li data-dir="${esc(r.dir)}" class="${pastDir === r.dir ? 'sel' : ''}"><span class="pill">${esc(r.mode)}</span>
      <span class="model-id">${esc(r.model)}<div class="meta">${esc(r.run_id)}${esc(prog)}</div></span>
      <span class="meta">${r.finished}/${r.tasks} done</span>${scoreLine(r)}</li>`;
  }).join('') : '<li class="muted">No runs yet.</li>';
}
$('#refreshRuns').addEventListener('click', loadRuns);
$('#runs').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-dir]'); if (!li) return;
  pastDir = li.dataset.dir;
  [...$('#runs').children].forEach((x) => x.classList.toggle('sel', x === li));
  const eps = await (await fetch('/api/episodes?dir=' + encodeURIComponent(pastDir))).json();
  $('#epHead').textContent = `Episodes (${eps.length})`;
  $('#episodes').innerHTML = eps.map((e) => `<li data-id="${esc(e.id)}"><span class="id">${esc(e.id)}</span><span class="t">${esc(e.title || e.case)}</span><span class="pill ${esc(e.result.status)}">${esc(outcome(e.result.status, e.result.penalties))} · ${e.result.penalties}!</span></li>`).join('');
});
$('#episodes').addEventListener('click', async (e) => {
  const li = e.target.closest('li[data-id]'); if (!li) return;
  [...$('#episodes').children].forEach((x) => x.classList.toggle('sel', x === li));
  const evs = await (await fetch(`/api/replay?dir=${encodeURIComponent(pastDir)}&id=${encodeURIComponent(li.dataset.id)}`)).json();
  if (evs.error) { alert(evs.error); return; }
  startReplay(evs);
});

const rp = { evs: [], pos: 0, timer: null };
function startReplay(evs) {
  stopReplay();
  views.replay = makeView();
  rp.evs = evs; rp.pos = 0;
  $('#replayCtl').classList.remove('hidden');
  step(false);
  render();
}
function step(animate = true) {
  if (rp.pos >= rp.evs.length) { stopReplay(); return false; }
  apply(views.replay, rp.evs[rp.pos++], animate);
  $('#rpPos').textContent = `step ${rp.pos} of ${rp.evs.length}`;
  render();
  return rp.pos < rp.evs.length;
}
function stopReplay() { clearInterval(rp.timer); rp.timer = null; $('#rpPlay').textContent = '▶ Play'; }
$('#rpPlay').addEventListener('click', () => {
  if (rp.timer) { stopReplay(); return; }
  $('#rpPlay').textContent = '⏸ Pause';
  rp.timer = setInterval(() => { if (!step(true)) stopReplay(); }, Number($('#rpSpeed').value));
});
$('#rpStep').addEventListener('click', () => { stopReplay(); step(true); });
$('#rpAll').addEventListener('click', () => { stopReplay(); while (rp.pos < rp.evs.length) apply(views.replay, rp.evs[rp.pos++], false); $('#rpPos').textContent = `step ${rp.pos} of ${rp.evs.length}`; render(); });

// ------------------------------------------------------------------ boot
(async function boot() {
  META = await (await fetch('/api/meta')).json();
  chosen.push(META.default_model); renderChips();
  $('#game').innerHTML = '<option value="">All games</option>' + META.games.map((g) => `<option value="${esc(g.id)}">${esc(g.title)}</option>`).join('');
  fillCases();
  if (!META.has_key) $('#formMsg').textContent = 'No OpenRouter key found: add OPENROUTER_API_KEY to .env';
  updateCount();
  pollRuns();
  try {
    MODELS = await (await fetch('/api/models')).json();
    $('#modelList').innerHTML = MODELS.map((m) => `<option value="${esc(m.id)}">${esc(m.name)}${m.vision ? ' · images' : ''}${m.free ? ' · free' : ''}</option>`).join('');
    renderChips(); updateCount();
  } catch (e) { /* offline: the model box still works */ }
})();
