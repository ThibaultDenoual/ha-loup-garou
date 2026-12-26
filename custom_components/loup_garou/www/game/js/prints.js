import { h } from './dom.js';
import { ref } from './i18n.js';

// Every picture in the game, and where its scan comes from: real prints in the
// public domain, cut out by scripts/make_prints.py. Role ids are print names.
const COMMONS = 'https://commons.wikimedia.org/wiki/File:';
const RIDER = card => `${COMMONS}${card}_(Rider-Waite_Smith_tarot_deck).png`;
const LEQUART = 'https://gallica.bnf.fr/ark:/12148/btv1b10539498w';
const RIJKS = 'https://id.rijksmuseum.nl/';
const DORE = 'https://www.gutenberg.org/ebooks/50316';

export const SOURCES = {
  villager: RIDER('Eight_of_Pentacles'),
  werewolf: `${RIJKS}200585328`,
  alpha_wolf: `${RIJKS}200585320`,
  seer: LEQUART,
  witch: 'https://wellcomecollection.org/works/h4r27epm',
  hunter: `${RIJKS}200585320`,
  cupid: LEQUART,
  little_girl: 'https://archive.org/details/gri_33125011156474',
  elder: LEQUART,
  scapegoat: RIDER('The_Hanged_Man'),
  minion: `${RIJKS}200585365`,
  sheriff: RIDER('The_Emperor'),
  death: RIDER('Death'),
  justice: `${RIJKS}200302467`,
  sun: RIDER('The_Sun'),
  moon: DORE,
  beast: DORE,
  back: `${COMMONS}Waite–Smith_Tarot_Roses_and_Lilies_cropped.jpg`,
};

export const creditRef = name => ref(`credit.${name}`);

const SIZES = { sun: [800, 737], beast: [942, 667] };  // the others are 4:5 cards

// The pictures repeat what the text beside them says, so screen readers skip them.
function picture(name, className, loading) {
  const [width, height] = SIZES[name] || [800, 1000];
  return h('img', {
    class: className, src: `img/${name}.webp`, alt: '', width, height, loading, draggable: 'false',
  });
}

// The bare print, on the page itself.
export const print = name => picture(name, 'print');

// The print trimmed as a playing card.
export const card = name => picture(name, 'card', 'lazy');
