import { ref } from './i18n.js';

// Display order for setup and the rules reference.
export const ROLE_ORDER = [
  'villager', 'werewolf', 'seer', 'hunter', 'elder', 'scapegoat',
  'little_girl', 'witch', 'cupid', 'alpha_wolf', 'minion', 'sheriff',
];

// Mirrors BaseRole.is_wolf and BaseRole.team in roles/impl/.
export const isWolf = roleId => roleId === 'werewolf' || roleId === 'alpha_wolf';
export const teamOf = roleId => (isWolf(roleId) || roleId === 'minion' ? 'wolves' : 'village');

export const articleRef = roleId => ref(`role.${roleId}.article`);

export const roleNameRef = roleId => ref(`role.${roleId}.name`);
