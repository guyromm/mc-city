// Live player markers on the uNmINeD map (/map/index.html; scripts/render-map.sh injects this script).
// Polls PostgREST api.server_players (admins only: minecraft.is_admin(), the status worker refreshes it every ~5 s)
// with the token /auth/token hands to the signed-in site. Signed-out viewers make one /auth/token request per tab
// showing, and no others.
(() => {
  const EVERY = 5000, IDLE = 30000;
  let layer = null, timer = null, held = null;

  const expiry = (t) => { try { return JSON.parse(atob(t.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).exp * 1000; } catch { return 0; } };
  async function token() {
    if (held && expiry(held) - Date.now() > 60000) return held;
    const r = await fetch('/auth/token', { cache: 'no-store' });
    held = r.ok ? (await r.json()).token : null;
    return held;
  }

  function draw(players) {
    // `unmined` is the viewer's top-level const in index.html (a global binding, not a window property)
    if (typeof unmined === 'undefined' || !unmined.olMap) return;
    const markers = players
      .filter((p) => !p.dim || p.dim === 'minecraft:overworld' || p.dim === 'overworld')
      .map((p) => Object.assign(Unmined.playerToMarker({ name: p.name, x: p.pos[0], z: p.pos[2] }), {
        textBackgroundColor: '#1b2117cc', font: '600 13px system-ui, sans-serif', offsetY: 18,
      }));
    const next = unmined.createMarkersLayer(markers);
    next.setZIndex(20000);
    unmined.olMap.addLayer(next);
    if (layer) unmined.olMap.removeLayer(layer);
    layer = next;
  }

  async function tick() {
    try {
      const tok = await token();
      if (!tok) { if (layer) draw([]); return; } // signed out: ask again when the tab is next shown
      const r = await fetch('/rest/server_players', { headers: { authorization: 'Bearer ' + tok } });
      if (r.ok) draw(await r.json()); else held = null;
      timer = setTimeout(tick, r.ok ? EVERY : IDLE);
    } catch { timer = setTimeout(tick, IDLE); }
  }

  document.addEventListener('visibilitychange', () => {   // no polling in a background tab
    clearTimeout(timer);
    if (!document.hidden) tick();
  });
  tick();
})();
