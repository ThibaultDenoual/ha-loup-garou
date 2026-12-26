import { translate } from '../i18n.js';
import { $ } from '../dom.js';
import { print } from '../prints.js';
import { cast } from '../ui.js';

const WINNERS = {
  wolves:  { key: 'phase.game_over.wolves_win', print: 'beast' },
  village: { key: 'phase.game_over.village_win', print: 'sun' },
  lovers:  { key: 'phase.game_over.lovers_win', print: 'cupid' },
};

let _getState;

export function init(answer, getState) {
  _getState = getState;
  $('btn-restart').addEventListener('click', () => answer());
}

export function render() {
  const state = _getState();
  const winner = WINNERS[state.winner] ? state.winner : 'village';
  $('go-banner').dataset.winner = winner;
  $('go-print').replaceChildren(print(WINNERS[winner].print));
  translate($('go-msg'), WINNERS[winner].key);
  $('go-grid').replaceChildren(cast(state.players));
  $('btn-restart').hidden = !state.prompt;
}
