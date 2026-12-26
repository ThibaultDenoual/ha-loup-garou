import { has, ref, setLanguage, storedLanguage, translate } from './i18n.js';
import { h, $ } from './dom.js';
import { connect, send } from './ws.js';
import * as tts from './tts.js';
import { ROLE_ORDER } from './roles.js';
import { SOURCES, card } from './prints.js';
import { setConnection, setTime, watchKeyboard } from './ui.js';

let _cfg = {};
let _speakers = [];
// Lights picker state — selection is a Set of entity_ids so entity-list
// refreshes never drop the user's picks. Available lights are normalized
// to {entity_id, name, area, state} (backend sends objects; old string[]
// payloads still work).
let _lights = [];
let _picked = new Set();
let _filter = '';
let _activeLight = null;  // the option Tab goes to

// ── Tabs ─────────────────────────────────────────────────────────────────────

function initTabs() {
  const tabs = [...document.querySelectorAll('[role="tab"]')];
  const select = tab => {
    tabs.forEach(t => {
      const on = t === tab;
      t.setAttribute('aria-selected', String(on));
      t.tabIndex = on ? 0 : -1;
      $(t.getAttribute('aria-controls')).hidden = !on;
    });
  };
  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => select(tab));
    tab.addEventListener('keydown', e => {
      const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      const jump = { Home: 0, End: tabs.length - 1 }[e.key];
      if (step === undefined && jump === undefined) return;
      e.preventDefault();
      const next = tabs[jump ?? (i + step + tabs.length) % tabs.length];
      select(next);
      next.focus();
    });
  });
}

function renderRoleReference() {
  $('role-ref').replaceChildren(...ROLE_ORDER.map(id =>
    h('div', { class: 'role-row' },
      card(id),
      h('span', { class: 'role-name', i18n: `role.${id}.name` }),
      h('span', { class: 'role-desc', i18n: `role.${id}.description` }))));
}

function renderCredits() {
  $('print-credits').replaceChildren(...Object.entries(SOURCES).map(([name, href]) =>
    h('li', {},
      card(name),
      h('a', { href, target: '_blank', rel: 'noopener', i18n: `credit.${name}` }))));
}

// ── Config form ──────────────────────────────────────────────────────────────

const audioSource = () => $('cfg-audio-source');
const audioOutput = () => $('cfg-audio-output');

function applyAudioVisibility() {
  const isHa = audioOutput().value === 'ha';
  $('cfg-ha-fields').hidden = !isHa;
  $('cfg-tts-engine-group').hidden = !(isHa && audioSource().value === 'tts');
}

function renderSpeakers() {
  const sel = $('cfg-speaker');
  const ids = ['', ..._speakers];
  sel.replaceChildren(...ids.map(id => (id
    ? h('option', { value: id, text: id })
    : h('option', { value: '', i18n: 'launcher.config.speaker_none' }))));
  sel.value = _cfg.speaker || '';
}

function renderSummary() {
  const items = [];
  if (_cfg.language) {
    items.push(['launcher.summary.language', { language: ref(`launcher.lang.${_cfg.language}`) }]);
  }
  if (_cfg.audio_output === 'ha') {
    items.push(_cfg.speaker
      ? ['launcher.summary.voice_ha', { speaker: _cfg.speaker }]
      : ['launcher.summary.voice_ha_none']);
  } else {
    items.push(['launcher.summary.voice_browser']);
  }
  items.push(_picked.size
    ? ['launcher.summary.lights', { count: _picked.size }]
    : ['launcher.summary.no_lights']);
  $('config-summary').replaceChildren(...items.map(i => h('li', { i18n: i })));
}

function applyConfig(cfg) {
  _cfg = cfg;
  audioSource().value = cfg.audio_source || 'tts';
  audioOutput().value = cfg.audio_output || 'browser';
  applyAudioVisibility();
  // A reply to another setting's save must not wipe what is being typed.
  if (document.activeElement !== $('cfg-tts-engine')) $('cfg-tts-engine').value = cfg.tts_engine || '';
  $('cfg-language').value = cfg.language || 'fr';
  _picked = new Set(cfg.lights || []);
  renderSpeakers();
  renderLights();
  renderSummary();
  if (cfg.language) setLanguage(cfg.language);
  if (cfg.version) translate($('version-footer'), 'ui.app.version', { version: cfg.version });
}

function applyEntities(entities) {
  _speakers = entities.speakers || [];
  _lights = (entities.lights || []).map(e => (typeof e === 'string'
    ? { entity_id: e, name: e, area: null, state: null }
    : {
      entity_id: e.entity_id || e.id || '',
      name: e.name || e.entity_id || e.id || '',
      area: e.area || null,
      state: e.state || null,
    })).filter(e => e.entity_id);
  renderSpeakers();
  renderLights();
}

function feedback(id, key, tone) {
  const el = $(id);
  if (!key) { el.textContent = ''; el.removeAttribute('data-i18n'); return; }
  translate(el, key);
  el.dataset.tone = tone || '';
}

// ── Lights picker ────────────────────────────────────────────────────────────

const lightLabel = e => (e.name && e.name !== e.entity_id ? e.name : e.entity_id);

function filteredLights() {
  const q = _filter.trim().toLowerCase();
  if (!q) return _lights;
  return _lights.filter(e =>
    (e.name || '').toLowerCase().includes(q)
    || e.entity_id.toLowerCase().includes(q)
    || (e.area || '').toLowerCase().includes(q));
}

function pickedChanged() {
  _cfg.lights = [..._picked];
  renderLights();
  renderSummary();
  saveConfig($('cfg-lights-field'));
}

function renderLights() {
  // Selected lights that HA no longer reports stay as chips and are saved.
  const known = new Map(_lights.map(e => [e.entity_id, e]));
  $('cfg-lights-chips').replaceChildren(...[..._picked].map(id => {
    const e = known.get(id) || { entity_id: id, name: id };
    return h('span', { class: 'chip' },
      h('span', { title: id, text: lightLabel(e) }),
      h('button', {
        type: 'button',
        class: 'cross',
        i18nLabel: ['ui.config.lights_remove', { name: lightLabel(e) }],
        on: { click: ev => { ev.stopPropagation(); _picked.delete(id); pickedChanged(); $('cfg-lights-field').focus(); } },
      }));
  }));
  $('cfg-lights-placeholder').hidden = _picked.size > 0;
  translate($('cfg-lights-count'), 'ui.config.lights_selected', { n: _picked.size });

  const rows = filteredLights();
  const list = $('cfg-lights-list');
  const hadFocus = list.contains(document.activeElement);
  if (!rows.some(e => e.entity_id === _activeLight)) _activeLight = rows[0]?.entity_id;
  if (!rows.length) {
    list.replaceChildren(h('li', {
      class: 'lights-empty',
      i18n: _lights.length ? 'ui.config.lights_no_results' : 'ui.config.lights_empty',
    }));
    return;
  }
  list.replaceChildren(...rows.map(e => {
    const on = _picked.has(e.entity_id);
    const unavail = e.state === 'unavailable' || e.state === 'unknown';
    return h('li', { role: 'presentation' },
      h('button', {
        type: 'button',
        class: 'lights-opt' + (unavail ? ' unavail' : ''),
        role: 'option',
        tabindex: e.entity_id === _activeLight ? '0' : '-1',
        data: { light: e.entity_id },
        'aria-selected': String(on),
        on: {
          click: () => {
            if (_picked.has(e.entity_id)) _picked.delete(e.entity_id);
            else _picked.add(e.entity_id);
            pickedChanged();
          },
        },
      },
        h('span', { class: 'box' }),
        h('span', {},
          h('span', { text: lightLabel(e) }),
          h('span', { class: 'eid', text: e.entity_id })),
        e.area ? h('span', { class: 'area', text: e.area }) : null));
  }));
  if (hadFocus) list.querySelector('[tabindex="0"]').focus();
}

function initLightsPicker() {
  const field = $('cfg-lights-field');
  const panel = $('cfg-lights-panel');
  const search = $('cfg-lights-search');
  const setOpen = open => {
    panel.hidden = !open;
    field.setAttribute('aria-expanded', String(open));
    if (open) search.focus();
  };
  field.addEventListener('click', () => setOpen(panel.hidden));
  field.addEventListener('keydown', e => {
    if (e.target !== field) return;  // a light's own × button
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(panel.hidden); }
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); }
  });
  panel.addEventListener('keydown', e => {
    const options = [...$('cfg-lights-list').querySelectorAll('[role="option"]')];
    const at = options.indexOf(e.target);
    // In the search box only the down arrow leaves; Home and End move the caret.
    if (at < 0 && (e.target !== search || e.key !== 'ArrowDown')) return;
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: options.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    (to < 0 ? search : options[to])?.focus();
  });
  $('cfg-lights-list').addEventListener('focusin', e => {
    _activeLight = e.target.dataset.light;
    $('cfg-lights-list').querySelectorAll('[role="option"]').forEach(o => { o.tabIndex = o === e.target ? 0 : -1; });
  });
  document.addEventListener('click', e => {
    // Not contains(): a light just ticked was redrawn, so its row has left the page.
    if (!panel.hidden && !e.composedPath().includes($('lights-picker'))) setOpen(false);
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !panel.hidden) { setOpen(false); field.focus(); }
  });
  search.addEventListener('input', () => { _filter = search.value; renderLights(); });
  $('cfg-lights-all').addEventListener('click', () => {
    filteredLights().forEach(e => _picked.add(e.entity_id));
    pickedChanged();
  });
  $('cfg-lights-clear').addEventListener('click', () => {
    // Clear only the filtered rows when a search is active, else everything.
    if (_filter.trim()) filteredLights().forEach(e => _picked.delete(e.entity_id));
    else _picked.clear();
    pickedChanged();
  });
}

// ── Demo ─────────────────────────────────────────────────────────────────────

function setDemoRunning(running, key, tone) {
  $('btn-run-demo').disabled = running;
  $('btn-stop-demo').disabled = !running;
  $('demo-preset').disabled = running;
  if (key) feedback('demo-log', key, tone);
}

function showDemoStep(step) {
  const key = `demo.step.${step}`;
  feedback('demo-log', has(key) ? key : 'demo.running');
}

function renderPresets(presets, status) {
  const wasRunning = $('demo-preset').disabled;
  $('demo-preset').replaceChildren(...presets.map(p => h('option', { value: p.key, i18n: p.label_key })));
  // This page may have opened, or come back, in the middle of a demo or after it.
  if (status) $('demo-preset').value = status.preset;
  if (status?.running) {
    setDemoRunning(true);
    showDemoStep(status.step);
  } else if (status) {
    const ok = status.result === 'finished';
    setDemoRunning(false, ok ? 'demo.finished' : 'demo.failed', ok ? 'ok' : 'error');
  } else {
    setDemoRunning(false);
    if (wasRunning) feedback('demo-log', null);
  }
}

// ── Saving ───────────────────────────────────────────────────────────────────
// Every change is saved at once. The setting's label says "Saving…", then
// "Saved" when the server answers, or "Not saved" if it never does.

const SAVE_TIMEOUT_MS = 5000;
const SAVE_TEXT = { busy: 'launcher.config.saving', ok: 'launcher.config.saved', error: 'launcher.config.save_failed' };
let _pendingSaves = [];
let _saveTimer = null;

function showSaveState(el, state) {
  clearTimeout(el._clear);
  if (!state) {
    el.replaceChildren();
    delete el.dataset.tone;
    return;
  }
  el.dataset.tone = state;
  el.replaceChildren(h('span', { i18n: SAVE_TEXT[state] }));
  if (state === 'ok') el._clear = setTimeout(() => showSaveState(el, null), 2500);
}

function saveConfig(field) {
  const state = field.closest('.field-group').querySelector('.save-state');
  showSaveState(state, 'busy');
  if (!_pendingSaves.includes(state)) _pendingSaves.push(state);
  send('save_config', {
    audio_source: audioSource().value,
    audio_output: audioOutput().value,
    speaker: $('cfg-speaker').value,
    lights: [..._picked],
    language: $('cfg-language').value,
    tts_engine: $('cfg-tts-engine').value,
  });
  clearTimeout(_saveTimer);
  _saveTimer = setTimeout(() => settleSaves('error'), SAVE_TIMEOUT_MS);
}

function settleSaves(state) {
  clearTimeout(_saveTimer);
  _pendingSaves.forEach(el => showSaveState(el, state));
  _pendingSaves = [];
}

// ── Messages ─────────────────────────────────────────────────────────────────

function handleMessage(msg) {
  switch (msg.type) {
    case 'config':
      applyConfig(msg.config || {});
      settleSaves('ok');
      break;
    case 'entities': applyEntities(msg.data || {}); break;
    case 'demo_presets': renderPresets(msg.presets || [], msg.status); break;
    case 'demo_started': setDemoRunning(true, 'demo.running'); break;
    case 'demo_step': showDemoStep(msg.data.step); break;
    case 'demo_finished': setDemoRunning(false, 'demo.finished', 'ok'); break;
    case 'demo_stopped': setDemoRunning(false, 'demo.stopped'); break;
    case 'demo_error': setDemoRunning(false, 'demo.failed', 'error'); break;
    // Refused because one is already running: keep Stop within reach.
    case 'demo_rejected': setDemoRunning(msg.data.reason === 'already_running', `demo.rejected.${msg.data.reason}`, 'error'); break;
    // "Test the narration" and demos speak through this page in browser mode.
    case 'narrate': tts.speak(msg.data.text, msg.data.lang, msg.data.audio_url ?? null, msg.data.audio_seconds ?? null); break;
    case 'test_audio_done': {
      $('btn-test-audio').disabled = false;
      // On a Home Assistant speaker, the server says what the speaker did.
      const key = `launcher.config.test_audio_result.${msg.result}`;
      const ok = !msg.result || msg.result === 'played' || msg.result === 'sent';
      feedback('test-audio-feedback', msg.result && has(key) ? key : 'launcher.config.test_audio_done', ok ? 'ok' : 'error');
      // A problem stays on screen until the next test.
      if (ok) setTimeout(() => feedback('test-audio-feedback', null), 6000);
      break;
    }
  }
}

function initActions() {
  audioSource().addEventListener('change', applyAudioVisibility);
  audioOutput().addEventListener('change', applyAudioVisibility);
  // Text is saved when the field is left or Enter is pressed.
  ['cfg-audio-source', 'cfg-audio-output', 'cfg-speaker', 'cfg-tts-engine', 'cfg-language'].forEach(id => {
    $(id).addEventListener('change', () => saveConfig($(id)));
  });

  $('btn-test-audio').addEventListener('click', () => {
    $('btn-test-audio').disabled = true;
    feedback('test-audio-feedback', 'launcher.config.test_audio_running');
    send('test_audio');
  });

  $('btn-run-demo').addEventListener('click', () => {
    const preset = $('demo-preset').value;
    if (!preset) return;
    setDemoRunning(true, 'demo.running');
    send('run_demo', { preset });
  });
  $('btn-stop-demo').addEventListener('click', () => send('stop_demo'));
}

// ── Init ─────────────────────────────────────────────────────────────────────

async function init() {
  await setLanguage(storedLanguage() || document.documentElement.lang);
  watchKeyboard();
  setTime('night');

  initTabs();
  renderRoleReference();
  renderCredits();
  initLightsPicker();
  initActions();
  applyAudioVisibility();
  renderSpeakers();
  renderLights();
  $('config-summary').replaceChildren(h('li', { i18n: 'launcher.summary.loading' }));

  tts.init(send);
  connect({
    onMessage: handleMessage,
    onReady: () => { send('get_config'); send('get_entities'); send('get_demos'); },
    onStatus: s => {
      setConnection($('ha-connection'), s, 'launcher.connection');
      if (s === 'open_from_ha') feedback('save-feedback', 'ui.ws.open_from_ha', 'error');
    },
  });
}

init();
