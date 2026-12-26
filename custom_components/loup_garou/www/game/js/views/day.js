import { translate } from '../i18n.js';
import { $ } from '../dom.js';
import { articleRef, roleNameRef } from '../roles.js';
import { card, print } from '../prints.js';
import { playerGrid } from '../ui.js';

let _answer;
let _getState;

export function init(answer, getState) {
  _answer = answer;
  _getState = getState;

  $('btn-day-vote').addEventListener('click', () => _answer({ next: 'vote' }));
  $('btn-day-night').addEventListener('click', () => _answer({ next: 'night' }));
}

// The buttons are what the core offers; without a prompt the narrator is speaking.
export function render(prompt) {
  const { night, news } = _getState();
  translate($('day-heading'), 'ui.day.heading', { n: night });
  _renderAnnouncement(news);
  _updateGrid();

  const options = prompt ? prompt.picks.next.options : [];
  $('btn-day-vote').hidden = !options.includes('vote');
  $('btn-day-night').hidden = !options.includes('night');
  $('day-wait').hidden = Boolean(prompt);
}

function _announcementKey({ source, deaths, tie }) {
  if (deaths.length > 1) return ['phase.day.start_multi_death', { names: deaths.map(d => d.name).join(', ') }];
  if (deaths.length === 1) {
    const [d] = deaths;
    const verdict = d.cause === 'scapegoat' ? 'elimination.scapegoat' : 'phase.vote.result';
    return [source === 'vote' ? verdict : 'phase.day.start_with_death', {
      name: d.name,
      article: articleRef(d.role),
      role: roleNameRef(d.role),
    }];
  }
  return [tie ? 'phase.vote.tie' : 'phase.day.start_no_death'];
}

// The dead show their cards, with Death laid over them.
function _renderAnnouncement(news) {
  translate($('day-announcement'), ..._announcementKey(news));
  $('day-print').className = news.deaths.length ? 'fan' : '';
  $('day-print').replaceChildren(...(news.deaths.length
    ? [...news.deaths.map(d => card(d.role)), card('death')]
    : [print('sun')]));
}

function _updateGrid() {
  const players = _getState().players;
  translate($('day-alive'), 'ui.day.alive_count', { count: players.filter(p => p.alive).length });
  // Dead players' roles are public knowledge.
  $('day-grid').replaceChildren(playerGrid(players, { showRole: p => !p.alive }));
}
