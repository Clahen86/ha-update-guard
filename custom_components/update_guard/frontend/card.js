// Update Guard card for a dashboard: how many updates are safe, to check or to wait with, the one that matters most,
// and one tap to install the safe ones tonight. Tap the card for the panel.  type: custom:update-guard-card
const T = {
  en: { title: "Updates", allGood: "Everything is up to date", sum: { wait: "wait", check: "check first", unclear: "unknown", safe: "safe" },
    tonight: "Install the safe ones tonight", planned: "Planned for tonight", done: "Planned ✓", none: "Update Guard isn't set up" },
  da: { title: "Opdateringer", allGood: "Alt er opdateret", sum: { wait: "vent", check: "tjek først", unclear: "ukendt", safe: "sikre" },
    tonight: "Installer de sikre i nat", planned: "Planlagt i nat", done: "Planlagt ✓", none: "Update Guard er ikke sat op" },
  de: { title: "Updates", allGood: "Alles ist aktuell", sum: { wait: "warten", check: "erst prüfen", unclear: "unklar", safe: "sicher" },
    tonight: "Die sicheren heute Nacht installieren", planned: "Für heute Nacht geplant", done: "Geplant ✓", none: "Update Guard ist nicht eingerichtet" },
  sv: { title: "Uppdateringar", allGood: "Allt är uppdaterat", sum: { wait: "vänta", check: "kolla först", unclear: "okänt", safe: "säkra" },
    tonight: "Installera de säkra i natt", planned: "Planerat i natt", done: "Planerat ✓", none: "Update Guard är inte inställt" },
  nb: { title: "Oppdateringer", allGood: "Alt er oppdatert", sum: { wait: "vent", check: "sjekk først", unclear: "ukjent", safe: "trygge" },
    tonight: "Installer de trygge i natt", planned: "Planlagt i natt", done: "Planlagt ✓", none: "Update Guard er ikke satt opp" },
  nl: { title: "Updates", allGood: "Alles is bijgewerkt", sum: { wait: "wachten", check: "eerst nakijken", unclear: "onbekend", safe: "veilig" },
    tonight: "Installeer de veilige vannacht", planned: "Gepland voor vannacht", done: "Gepland ✓", none: "Update Guard is niet ingesteld" },
};
const COLOR = { wait: "#e5484d", check: "#f5a524", unclear: "#8b8d98", safe: "#30a46c", none: "#30a46c" };
const ICON = { wait: "⏸", check: "!", unclear: "?", safe: "✓", none: "✓" };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

class UpdateGuardCard extends HTMLElement {
  static getStubConfig() { return {}; }
  setConfig(config) { this._config = config || {}; }
  getCardSize() { return 3; }
  getGridOptions() { return { columns: 6, min_columns: 4, rows: 3 }; }

  set hass(hass) {
    this._hass = hass;
    const s = this._sensor();
    const key = s ? s.last_updated + JSON.stringify(s.attributes.planned || []) + hass.language : "none";
    if (key !== this._key) { this._key = key; this._render(); }
  }

  get t() { return T[(this._hass?.language || "en").split("-")[0]] || T.en; }

  _sensor() {
    const h = this._hass;
    if (!h) return null;
    for (const e of Object.values(h.entities || {})) {
      if (e.platform !== "update_guard" || !e.entity_id.startsWith("sensor.")) continue;
      const s = h.states[e.entity_id];
      if (s && Array.isArray(s.attributes.updates)) return s;
    }
    return null;
  }

  _render() {
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const t = this.t, s = this._sensor();
    const updates = s ? s.attributes.updates || [] : [];
    const planned = s ? s.attributes.planned || [] : [];
    const level = s && COLOR[s.state] ? s.state : "none";
    const counts = {};
    for (const u of updates) counts[u.level] = (counts[u.level] || 0) + 1;
    const pills = ["wait", "check", "unclear", "safe"].filter((l) => counts[l])
      .map((l) => `<span class="pill" style="--c:${COLOR[l]}"><b>${counts[l]}</b> ${t.sum[l]}</span>`).join("");
    const top = updates.find((u) => u.level === "wait" || u.level === "check");
    const safe = updates.filter((u) => u.level === "safe" && u.entity_id);
    const open = safe.filter((u) => !planned.includes(u.entity_id));
    const button = safe.length ? (open.length
      ? `<button data-act="tonight">🌙 ${t.tonight} (${open.length})</button>`
      : `<button disabled>🌙 ${t.planned}</button>`) : "";
    this.shadowRoot.innerHTML = `<style>
      ha-card { padding:16px; cursor:pointer; }
      .head { display:flex; gap:12px; align-items:center; }
      .ring { width:40px; height:40px; border-radius:50%; display:grid; place-items:center; font-weight:700; color:#fff; background:var(--c); flex:none; }
      h2 { margin:0; font-size:16px; font-weight:600; }
      .pills { display:flex; gap:6px; flex-wrap:wrap; margin-top:4px; }
      .pill { font-size:12px; padding:2px 8px; border-radius:10px; background:color-mix(in srgb, var(--c) 15%, transparent); color:var(--primary-text-color); }
      .pill b { color:var(--c); }
      .top { margin-top:10px; font-size:13px; color:var(--secondary-text-color); border-left:3px solid var(--c); padding-left:8px; }
      button { margin-top:12px; width:100%; padding:8px; border-radius:10px; border:1px solid var(--divider-color); background:none;
        color:var(--primary-text-color); font:inherit; cursor:pointer; }
      button:disabled { opacity:.6; cursor:default; }
    </style>
    <ha-card>
      <div class="head" style="--c:${COLOR[level]}">
        <div class="ring">${ICON[level]}</div>
        <div><h2>🛡️ ${s ? (updates.length ? t.title : t.allGood) : t.none}</h2>${pills ? `<div class="pills">${pills}</div>` : ""}</div>
      </div>
      ${top ? `<div class="top" style="--c:${COLOR[top.level]}"><b>${esc(top.name)}</b> ${esc(top.latest || "")}: ${esc(top.verdict || "")}</div>` : ""}
      ${button}
    </ha-card>`;
    this.shadowRoot.querySelector("ha-card").addEventListener("click", () => {
      history.pushState(null, "", "/update-guard");
      window.dispatchEvent(new CustomEvent("location-changed"));
    });
    this.shadowRoot.querySelector('[data-act="tonight"]')?.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      ev.target.disabled = true;
      for (const u of open) {
        try {
          await this._hass.callService("update_guard", "safe_update", { entity_id: u.entity_id, when: "tonight" });
        } catch (e) { /* one refused (no longer safe) doesn't stop the rest */ }
      }
      ev.target.textContent = t.done;
    });
  }
}

if (!customElements.get("update-guard-card")) customElements.define("update-guard-card", UpdateGuardCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "update-guard-card")) {
  window.customCards.push({ type: "update-guard-card", name: "Update Guard", description: "Safe, check first and wait - and the safe ones tonight.", preview: true });
}
