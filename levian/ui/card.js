import { api, h, ikon, panggil, galatKotak } from './core.js';
import { maskot } from './maskot.js';

export function card(akar) {
  const wadah = h('main', { class: 'kartu-jendela', 'aria-live': 'polite' });
  akar.replaceChildren(wadah);

  async function refresh() {
    try {
      const { card: k } = await api('GET', '/api/card');
      if (!k) { wadah.replaceChildren(); return; }
      const tutup = h('button', { type: 'button', class: 'tombol-ikon', 'aria-label': 'Tutup pengingat', title: 'Tutup pengingat' }, ikon('silang'));
      tutup.addEventListener('click', async () => {
        tutup.disabled = true;
        try {
          await api('POST', `/api/card/${encodeURIComponent(k.id)}/dismiss`);
          wadah.replaceChildren();
          panggil('hide');
        } catch (err) {
          wadah.replaceChildren(galatKotak(err, refresh));
        }
      });
      const sosok = maskot();
      sosok.rupa(k.urgent ? 'waspada' : 'simak', 6000);
      wadah.replaceChildren(h('article', { class: k.urgent ? 'kartu mendesak' : 'kartu' },
        sosok.el,
        h('div', { class: 'kartu-teks' },
          h('h1', { text: k.title, title: k.title }),
          h('p', { title: k.body }, k.urgent && h('strong', { text: 'Mendesak. ' }), k.body)),
        tutup));
    } catch (err) {
      wadah.replaceChildren(galatKotak(err, refresh));
    }
  }

  return { refresh, focus() {} };
}
