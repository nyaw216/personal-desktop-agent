import { panel } from './panel.js';
import { bar } from './bar.js';
import { card } from './card.js';
import { settings } from './settings.js';
import { obrolan } from './obrolan.js';

const TAMPILAN = { panel, bar, card, settings, chat: obrolan };
const diminta = new URLSearchParams(location.search).get('view');
const nama = Object.hasOwn(TAMPILAN, diminta) ? diminta : 'panel';

document.body.dataset.view = nama;
const tampilan = TAMPILAN[nama](document.getElementById('app'));
window.levian = { refresh: tampilan.refresh, focus: tampilan.focus };

document.addEventListener('visibilitychange', () => {
  if (document.hidden) tampilan.jeda?.();
  else tampilan.refresh();
});

tampilan.refresh();
