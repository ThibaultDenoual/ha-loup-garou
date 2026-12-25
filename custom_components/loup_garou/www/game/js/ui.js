import { has, translate } from './i18n.js';
import { h, $ } from './dom.js';
import { card } from './prints.js';
import { teamOf } from './roles.js';

// Text fields that open the on-screen keyboard.
const TYPING = 'input:not([type="checkbox"]):not([type="radio"]):not([type="button"]), textarea';

// The bottom bar is pinned to the screen: while the on-screen keyboard is
// open it would ride up over the field being typed in, so it steps aside.
// The keyboard counts as open when a text field has focus and the visible
// height has shrunk; closing the keyboard (even with focus kept) brings the
// bar back, and desktops never hide it.
const KEYBOARD_MIN_PX = 150;

export function watchKeyboard() {
  let fullHeight = 0;
  let width = 0;
  const visibleHeight = () => window.visualViewport?.height ?? window.innerHeight;
  const sync = () => {
    if (window.innerWidth !== width) {
      width = window.innerWidth;
      fullHeight = 0;
    }
    fullHeight = Math.max(fullHeight, visibleHeight());
    const keyboard = visibleHeight() < fullHeight - KEYBOARD_MIN_PX;
    const typing = keyboard && Boolean(document.activeElement?.matches(TYPING));
    document.body.classList.toggle('typing', typing);
  };
  sync();
  document.addEventListener('focusin', sync);
  document.addEventListener('focusout', () => setTimeout(sync));
  window.addEventListener('resize', sync);
  window.visualViewport?.addEventListener('resize', sync);
}

// night | day | dusk: the page's ground colour, and the browser's around it.
export function setTime(time) {
  document.body.dataset.time = time;
  const ground = getComputedStyle(document.body).getPropertyValue('--ground').trim();
  document.querySelector('meta[name="theme-color"]').content = ground;
}

// ── Status bar ───────────────────────────────────────────────────────────────

export function setPhase(phase) {
  translate($('st-phase'), `ui.phase.${phase}`);
}

// status: connecting | connected | reconnecting | open_from_ha
export function setConnection(el, status, keyPrefix = 'ui.ws') {
  el.classList.toggle('connected', status === 'connected');
  translate(el.querySelector('.conn-text'), `${keyPrefix}.${status}`);
}

// ── Toast ────────────────────────────────────────────────────────────────────

export function toast(key, vars, ms = 4000) {
  const el = $('toast');
  translate(el, key, vars);
  el.hidden = false;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => { el.hidden = true; }, ms);
}

// Server errors carry a code; show its translation, never the raw English msg.
export function toastError(msg) {
  // The server repeats the setup screen's checks and names the same hint.
  const hint = `ui.setup.hint.${msg.reason}`;
  if (msg.code === 'invalid_setup' && has(hint)) return toast(hint);
  const key = `ui.error.${msg.code}`;
  toast(has(key) ? key : 'ui.error.generic');
}

// ── Players ──────────────────────────────────────────────────────────────────

// showRole: true, or a predicate per player, to print the role under the name.
// face: the player's role card, face up, above the name.
export function playerCard(player, { selectable = false, showRole = false, face = false } = {}) {
  const reveal = typeof showRole === 'function' ? showRole(player) : showRole;
  return h(selectable ? 'button' : 'div', {
    class: 'player-card' + (player.alive ? '' : ' dead'),
    type: selectable ? 'button' : null,
    'aria-pressed': selectable ? 'false' : null,
    data: { playerId: player.id },
  },
    face ? card(player.role_id) : null,
    h('span', { class: 'player-name', text: player.name }),
    player.sheriff ? h('span', { class: 'sheriff-mark', i18n: 'role.sheriff.name' }) : null,
    reveal ? h('span', { class: `player-role team-${teamOf(player.role_id)}`, i18n: `role.${player.role_id}.name` }) : null,
    player.alive ? null : h('span', { class: 'sr-only', i18n: 'ui.player.dead' }),
  );
}

export function playerGrid(players, opts) {
  return h('div', { class: 'player-grid' }, players.map(p => playerCard(p, opts)));
}

// Everyone's card, face up, once the game is over.
export function cast(players) {
  return h('div', { class: 'cast' }, players.map(p => playerCard(p, { showRole: true, face: true })));
}

// Selectable grid. max = 1 behaves like a radio group that can be cleared;
// max > 1 lets up to max cards be pressed. variant colours the selection.
export function choiceGrid(players, { max = 1, variant = 'pick', onChange }) {
  const picked = [];
  const grid = h('div', { class: 'player-grid' });
  const sync = () => grid.querySelectorAll('.player-card').forEach(card => {
    card.setAttribute('aria-pressed', String(picked.includes(card.dataset.playerId)));
  });
  players.forEach(p => {
    const card = playerCard(p, { selectable: true });
    card.dataset.variant = variant;
    card.addEventListener('click', () => {
      const at = picked.indexOf(p.id);
      if (at >= 0) picked.splice(at, 1);
      else if (max === 1) picked.splice(0, picked.length, p.id);
      else if (picked.length < max) picked.push(p.id);
      else return;
      sync();
      onChange([...picked]);
    });
    grid.append(card);
  });
  return grid;
}
