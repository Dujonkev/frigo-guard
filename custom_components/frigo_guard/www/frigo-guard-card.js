/* Frigo Guard : carte Lovelace (licence MIT). */
(() => {
/* Socle commun des cartes Django (Dujonkev) : rendu, entités, thème et langue. */
const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const icon = (name) => `<ha-icon icon="mdi:${name}"></ha-icon>`;
const BAD = new Set(["unknown", "unavailable", "", undefined, null]);

class DjCard extends HTMLElement {
  /* À définir : static platform, anchor (translation_key repère), hero, texts ; body(). */
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._ids = {};
    this._sig = "";
    this.shadowRoot.addEventListener("click", (ev) => this._click(ev));
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { integration: this.platform } } },
      ],
    };
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._sig = "";
    if (this._hass) this._refresh();
  }

  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }

  set hass(hass) {
    const first = !this._hass || this._hass.entities !== hass.entities;
    this._hass = hass;
    if (first) this._map();
    this._refresh();
  }

  connectedCallback() {
    this._timer = setInterval(() => this._refresh(true), 30000);
  }
  disconnectedCallback() { clearInterval(this._timer); }

  get fr() { return (this._hass?.language || "fr").toLowerCase().startsWith("fr"); }
  t(key) { const x = this.constructor.texts[key]; return x ? x[this.fr ? 0 : 1] : key; }

  /* Entités retrouvées par leur rôle (translation_key) : renommer une entité ne casse rien. */
  _map() {
    const { platform, anchor, wide } = this.constructor;
    const all = Object.values(this._hass.entities || {}).filter((e) => e.platform === platform);
    const device = this._config.device || all.find((e) => e.translation_key === anchor)?.device_id;
    this._device = device;
    this._ids = {};
    this._all = wide ? all : all.filter((e) => e.device_id === device);
    for (const e of this._all) {
      const key = `${e.entity_id.split(".")[0]}.${e.translation_key}`;
      if (!(key in this._ids)) this._ids[key] = e.entity_id;
    }
  }

  id(key) { return this._ids[key]; }
  st(key) { return this._hass.states[this._ids[key]]; }
  ok(key) { const s = this.st(key); return s && !BAD.has(s.state) ? s : null; }
  val(key) { return this.ok(key)?.state ?? null; }
  num(key) { const v = parseFloat(this.val(key)); return Number.isFinite(v) ? v : null; }
  on(key) { return this.val(key) === "on"; }
  attr(key, name) { return this.st(key)?.attributes?.[name]; }
  /* État affiché comme dans Home Assistant : traduit, avec unité. */
  show(key) {
    const s = this.ok(key);
    if (!s) return "—";
    return this._hass.formatEntityState ? this._hass.formatEntityState(s) : `${s.state} ${s.attributes.unit_of_measurement || ""}`.trim();
  }
  fmt(n, digits = 0) {
    return n == null ? "—" : Number(n).toLocaleString(this.fr ? "fr-FR" : "en-GB", { maximumFractionDigits: digits });
  }
  minutes(m) {
    if (m == null) return "—";
    m = Math.round(m);
    return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`;
  }
  ago(iso) {
    const ms = Date.now() - Date.parse(iso);
    if (!Number.isFinite(ms)) return "—";
    const m = Math.max(0, Math.round(ms / 60000));
    const txt = m < 1 ? null : m < 60 ? `${m} min` : m < 1440 ? `${Math.floor(m / 60)} h` : `${Math.floor(m / 1440)} ${this.fr ? "j" : "d"}`;
    if (!txt) return this.fr ? "à l'instant" : "just now";
    return this.fr ? `il y a ${txt}` : `${txt} ago`;
  }
  time(iso) { return new Date(iso).toLocaleTimeString(this.fr ? "fr-FR" : "en-GB", { hour: "2-digit", minute: "2-digit" }); }
  day(iso) {
    const d = new Date(iso), days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(iso).setHours(0, 0, 0, 0)) / 864e5);
    if (days === 0) return this.fr ? "Aujourd'hui" : "Today";
    if (days === 1) return this.fr ? "Hier" : "Yesterday";
    return d.toLocaleDateString(this.fr ? "fr-FR" : "en-GB", { weekday: "short", day: "numeric", month: "short" });
  }

  call(domain, service, data, target) {
    return this._hass.callService(domain, service, data || {}, target).catch((err) => this.toast(err?.message || String(err)));
  }
  toast(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message } }));
  }
  more(entityId) {
    if (entityId) this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
  }

  _click(ev) {
    const el = ev.composedPath().find((n) => n.dataset && (n.dataset.act || n.dataset.more));
    if (!el || el.disabled) return;
    if (el.dataset.more) return this.more(el.dataset.more);
    this.act(el.dataset.act, el.dataset.arg, el);
  }
  act() {}

  /* Confirmation en deux appuis pour les gestes sensibles. */
  confirm(key) {
    if (this._confirm === key) { this._confirm = null; clearTimeout(this._confirmTimer); return true; }
    this._confirm = key;
    clearTimeout(this._confirmTimer);
    this._confirmTimer = setTimeout(() => { this._confirm = null; this._refresh(true); }, 4000);
    this._refresh(true);
    return false;
  }

  _refresh(force) {
    if (!this._hass) return;
    const sig = this._all?.map((e) => { const s = this._hass.states[e.entity_id]; return s ? s.state + s.last_updated : ""; }).join("|") + this._hass.language;
    if (!force && sig === this._sig) return;
    this._sig = sig;
    // Une saisie en cours survit au nouveau rendu.
    const active = this.shadowRoot.activeElement;
    const inputs = [...this.shadowRoot.querySelectorAll("input[id]")].map((i) => [i.id, i.value, i === active, i.selectionStart]);
    const missing = !this._all?.length;
    const [a, b] = this.constructor.hero;
    this.shadowRoot.innerHTML = `<style>${BASE_CSS}${this.constructor.css || ""}</style>
      <ha-card style="--a:${a};--b:${b}">${missing ? `<div class="empty">${esc(this.t("missing"))}</div>` : this.body()}</ha-card>`;
    for (const [id, value, focus, pos] of inputs) {
      const el = this.shadowRoot.getElementById(id);
      if (!el) continue;
      el.value = value;
      if (focus) { el.focus(); try { el.setSelectionRange(pos, pos); } catch { /* champ sans sélection */ } }
    }
    this.after?.();
  }

  /* Morceaux réutilisés. */
  tile(ic, value, label, key, tone = "") {
    const id = key && this.id(key);
    return `<${id ? `button data-more="${esc(id)}"` : "div"} class="tile ${tone}">${icon(ic)}<b>${esc(value)}</b><small>${esc(label)}</small></${id ? "button" : "div"}>`;
  }
  btn(act, ic, label, cls = "", arg = "") {
    return `<button class="btn ${cls}" data-act="${act}" data-arg="${esc(arg)}">${ic ? icon(ic) : ""}<span>${esc(label)}</span></button>`;
  }
  bar(pct, tone = "") {
    return `<div class="bar ${tone}"><i style="width:${Math.max(0, Math.min(100, pct || 0))}%"></i></div>`;
  }
}

const BASE_CSS = `
:host{display:block}*{box-sizing:border-box}
ha-card{container-type:inline-size;--ic:color-mix(in srgb,var(--a) 72%,var(--primary-text-color));overflow:hidden;padding:0;color:var(--primary-text-color)}
button{font:inherit;color:inherit;border:0;background:none;padding:0;margin:0;cursor:pointer;text-align:inherit}
button:focus-visible,input:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
button:disabled{opacity:.45;cursor:default}
ha-icon{--mdc-icon-size:20px;display:inline-flex;flex:none}
.hero{padding:18px;color:#fff;background:linear-gradient(135deg,var(--a),var(--b));display:flex;flex-direction:column;gap:14px}
.top{display:flex;align-items:center;gap:12px}.grow{flex:1;min-width:0}
.name{font-size:20px;font-weight:700;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.sub{font-size:13.5px;opacity:.9;margin-top:2px}
.big{font-size:44px;font-weight:750;line-height:1;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.pill{display:inline-flex;align-items:center;gap:6px;padding:6px 11px;border-radius:99px;background:rgba(255,255,255,.2);font-size:13px;font-weight:600;white-space:nowrap}
.pill ha-icon{--mdc-icon-size:16px}
.row{display:flex;gap:10px;align-items:center}
.in{padding:16px;display:flex;flex-direction:column;gap:12px}
.h{display:flex;justify-content:space-between;align-items:center;font-size:15px;font-weight:700;margin-top:4px}
.h small{font-weight:500;font-size:13px;color:var(--secondary-text-color)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:8px}
.tile{display:flex;flex-direction:column;gap:3px;padding:12px;border-radius:16px;background:var(--secondary-background-color,rgba(127,127,127,.1));min-width:0}
.tile ha-icon{color:var(--ic);margin-bottom:4px}.tile b{font-size:17px;font-weight:700;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.tile small{font-size:12.5px;color:var(--secondary-text-color);line-height:1.25}
.tile.warn ha-icon{color:var(--warning-color,#c77700)}.tile.bad ha-icon{color:var(--error-color,#d33)}.tile.good ha-icon{color:var(--success-color,#2e9d57)}
.btns{display:flex;gap:8px;flex-wrap:wrap}
.btn{flex:1 1 0;min-width:88px;min-height:46px;display:flex;align-items:center;justify-content:center;gap:8px;padding:8px 12px;border-radius:14px;font-size:14.5px;font-weight:650;background:var(--secondary-background-color,rgba(127,127,127,.12));transition:transform .1s}
.btn:active{transform:scale(.97)}
.btn.main{background:var(--a);color:#fff}.btn.hot{background:var(--error-color,#d33);color:#fff}
.hero .btn{background:rgba(255,255,255,.2);color:#fff}.hero .btn.main{background:#fff;color:var(--b)}.hero .btn.on{background:#fff;color:var(--b)}
.bar{height:9px;border-radius:9px;background:var(--divider-color,rgba(127,127,127,.25));overflow:hidden}
.bar i{display:block;height:100%;border-radius:9px;background:var(--a);transition:width .4s}.bar.good i{background:var(--success-color,#2e9d57)}.bar.warn i{background:var(--warning-color,#c77700)}
.hero .bar{background:rgba(255,255,255,.28)}.hero .bar i{background:#fff}
.list{display:flex;flex-direction:column}
.item{display:flex;align-items:center;gap:12px;padding:10px 0;width:100%}.item+.item{border-top:1px solid var(--divider-color,rgba(127,127,127,.2))}
.item .ic{width:36px;height:36px;border-radius:12px;display:grid;place-items:center;background:var(--secondary-background-color,rgba(127,127,127,.12));color:var(--ic)}
.item b{display:block;font-size:14.5px;font-weight:650;overflow:hidden;text-overflow:ellipsis}.item small{display:block;font-size:13px;color:var(--secondary-text-color)}
.item .end{margin-left:auto;font-size:13.5px;font-weight:600;white-space:nowrap;font-variant-numeric:tabular-nums}
.note{display:flex;gap:10px;align-items:center;padding:11px 13px;border-radius:14px;font-size:14px;background:color-mix(in srgb,var(--warning-color,#c77700) 18%,transparent)}
.note.bad{background:color-mix(in srgb,var(--error-color,#d33) 16%,transparent)}
.empty{padding:28px 18px;text-align:center;color:var(--secondary-text-color);font-size:14.5px}
input[type=text]{flex:1;min-width:0;height:46px;padding:0 14px;border-radius:14px;border:1px solid var(--divider-color,rgba(127,127,127,.35));background:var(--card-background-color,#fff);color:var(--primary-text-color);font:inherit;font-size:16px}
@container (max-width:340px){.hero{padding:14px;gap:10px}.big{font-size:34px}.in{padding:12px;gap:10px}.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.btn{min-width:0;font-size:13.5px;padding:8px}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
`;

const register = (type, cls, name, description, repo) => {
  if (!customElements.get(type)) customElements.define(type, cls);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === type)) {
    window.customCards.push({ type, name, description, preview: true, documentationURL: `https://github.com/Dujonkev/${repo}` });
  }
};

class FrigoGuardCard extends DjCard {
  static platform = "frigo_guard";
  static anchor = "status";
  static hero = ["#0b7a8a", "#1c4e8a"];
  static looks = {
    ok: ["#0b7a8a", "#1c4e8a", "snowflake"], watch: ["#b56a00", "#8a3d00", "snowflake-alert"], warm: ["#d1420f", "#9b1c1c", "fridge-alert"],
    critical: ["#b3122a", "#5c0a1c", "food-off"], paused: ["#5b5f8a", "#34375e", "pause-circle"], no_data: ["#4a4f58", "#1f2226", "fridge-off-outline"],
  };
  static texts = {
    missing: ["Aucun frigo trouvé. Ajoute l'intégration Frigo Guard.", "No fridge found. Add the Frigo Guard integration."],
    curve: ["Dernières 24 heures", "Last 24 hours"], avg: ["moyenne", "average"], hum: ["humidité", "humidity"], bat: ["pile du capteur", "sensor battery"], batDoor: ["pile de la porte", "door battery"],
    trend: ["par heure", "per hour"], left: ["avant trop chaud", "until too warm"], over: ["au-dessus du seuil", "above threshold"], doors: ["ouvertures aujourd'hui", "openings today"],
    pause: ["Pause cuisine", "Cooking pause"], until: ["En pause jusqu'à", "Paused until"], resume: ["Fin de pause", "End pause"],
    colder: ["Pas assez froid en moyenne : baisse la température du thermostat.", "Not cold enough on average: turn the thermostat colder."],
    warmer: ["Trop froid en moyenne : tu peux remonter un peu le thermostat.", "Too cold on average: you can turn the thermostat up a little."],
    freeze: ["0 °C ou moins : les aliments risquent de geler.", "0 °C or below: food may freeze."], wet: ["Humidité haute depuis une heure : vérifie le joint et les plats chauds.", "High humidity for an hour: check the seal and hot dishes."],
    door: ["La porte est restée ouverte.", "The door was left open."], change: ["Pile faible : pense à la changer.", "Low battery: time to replace it."],
    power: ["puissance", "power"], energy: ["conso du jour", "today's energy"],
    lowEnergy: ["Consommation du jour trop basse : vérifie la prise ou le compresseur.", "Today's energy use is too low: check the plug or compressor."],
    last: ["Dernier réchauffement", "Last warm-up"], peak: ["pic à", "peak"], soon: ["La courbe apparaîtra dans quelques heures.", "The chart will appear in a few hours."],
  };
  static css = `.chart{display:block;width:100%;height:96px;overflow:visible}.chart text{font-size:10px;fill:var(--secondary-text-color)}.soft{font-size:14px;color:var(--secondary-text-color)}.hero .btn{flex:none}.big{white-space:nowrap}`;

  body() {
    const status = this.val("sensor.status") || "no_data", [a, b, ic] = this.constructor.looks[status] || this.constructor.looks.no_data;
    const at = (n) => this.attr("sensor.status", n), temp = at("temperature"), trend = this.num("sensor.trend");
    const device = this._hass.devices?.[this._device], paused = this.on("switch.pause"), until = this.attr("switch.pause", "until");
    const over = this.num("sensor.time_over"), left = this.num("sensor.time_to_danger"), advice = this.val("sensor.advice");
    const low = this.on("binary_sensor.battery_low"), lowEnergy = this.on("binary_sensor.low_daily_energy"), inc = this.ok("sensor.last_incident");
    const notes = [
      this.on("binary_sensor.door_left_open") && ["door-open", "door", "bad"], this.on("binary_sensor.freeze_risk") && ["snowflake-alert", "freeze", "bad"],
      lowEnergy && ["power-plug-off", "lowEnergy", "bad"],
      this.on("binary_sensor.humidity_high") && ["water-percent-alert", "wet", ""], low && ["battery-alert-variant-outline", "change", ""],
      advice === "too_warm" && ["thermostat", "colder", ""], advice === "too_cold" && ["thermostat", "warmer", ""],
    ].filter(Boolean);
    const battery = (k, l) => { const s = this.ok(k); return s ? this.tile(s.state === "low" || parseFloat(s.state) <= 20 ? "battery-alert-variant-outline" : "battery", this.show(k), this.t(l), k, s.state === "low" || parseFloat(s.state) <= 20 ? "warn" : "") : ""; };
    return `<div class="hero" style="background:linear-gradient(135deg,${a},${b})"><div class="top"><ha-icon icon="mdi:${ic}" style="--mdc-icon-size:40px"></ha-icon>
        <div class="grow"><div class="name">${esc(this._config.title || device?.name_by_user || device?.name || "Frigo")}</div><div class="sub">${esc(paused && until ? `${this.t("until")} ${this.time(until)}` : over > 0 ? `${this.minutes(over)} ${this.t("over")}` : "")}</div></div>
        <button class="pill" data-more="${esc(this.id("sensor.status"))}">${esc(this.show("sensor.status"))}</button></div>
        <div class="row"><span class="big grow">${temp == null ? "—" : `${this.fmt(temp, 1)} °C`}</span>${this.id("switch.pause") ? this.btn("pause", paused ? "bell-ring-outline" : "pause", this.t(paused ? "resume" : "pause"), paused ? "on" : "") : ""}</div></div>
      <div class="in">${notes.map(([i, k, c]) => `<div class="note ${c}">${icon(i)}<span>${esc(this.t(k))}</span></div>`).join("")}
        <div class="tiles">${trend != null ? this.tile(trend > 0.2 ? "thermometer-chevron-up" : trend < -0.2 ? "thermometer-chevron-down" : "thermometer-check", `${trend > 0 ? "+" : ""}${this.fmt(trend, 1)} °C`, this.t("trend"), "sensor.trend", trend > 0.2 && over > 0 ? "warn" : "") : ""}
          ${left != null ? this.tile("timer-sand", this.minutes(left), this.t("left"), "sensor.time_to_danger", "warn") : ""}
          ${this.ok("sensor.humidity") ? this.tile("water-percent", `${this.fmt(this.num("sensor.humidity"))} %`, this.t("hum"), "sensor.humidity") : ""}
          ${this.ok("sensor.power") ? this.tile("flash", `${this.fmt(this.num("sensor.power"), 1)} W`, this.t("power"), "sensor.power") : ""}
          ${this.ok("sensor.daily_energy") ? this.tile("meter-electric-outline", `${this.fmt(this.num("sensor.daily_energy"), 2)} kWh`, this.t("energy"), "sensor.daily_energy", lowEnergy ? "bad" : "") : ""}
          ${battery("sensor.battery", "bat")}${battery("sensor.door_battery", "batDoor")}
          ${this.ok("sensor.door_openings") ? this.tile("door", this.fmt(this.num("sensor.door_openings")), this.t("doors"), "sensor.door_openings") : ""}</div>
        <div class="h"><span>${esc(this.t("curve"))}</span>${this.num("sensor.average") != null ? `<small>${esc(this.t("avg"))} ${this.fmt(this.num("sensor.average"), 1)} °C</small>` : ""}</div>
        ${this._chart(at("history"), at("warn_temperature"), at("danger_temperature"))}
        ${inc ? `<div class="list"><button class="item" data-more="${esc(this.id("sensor.last_incident"))}"><span class="ic">${icon("history")}</span><span><b>${esc(this.t("last"))}</b><small>${esc(this.day(inc.state))}, ${esc(this.time(inc.state))} · ${esc(this.t("peak"))} ${this.fmt(inc.attributes.peak, 1)} °C</small></span><span class="end">${esc(this.minutes(inc.attributes.duration_minutes))}</span></button></div>` : ""}
      </div>`;
  }

  _chart(points, warn, danger) {
    if (!Array.isArray(points) || points.length < 3) return `<div class="soft">${esc(this.t("soon"))}</div>`;
    const W = 320, H = 96, end = Date.parse(points.at(-1)[0]), start = end - 23 * 36e5, ys = points.map((p) => p[1]);
    const lo = Math.min(...ys, warn) - 1, hi = Math.max(...ys, warn) + 1;
    const x = (iso) => 26 + ((Date.parse(iso) - start) / (end - start)) * (W - 30), y = (v) => 6 + ((hi - v) / (hi - lo)) * (H - 24);
    const line = points.map(([t, v], i) => `${i ? "L" : "M"}${x(t).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const limit = (v, c) => (v == null || v > hi || v < lo ? "" : `<line x1="26" x2="${W - 4}" y1="${y(v)}" y2="${y(v)}" stroke="${c}" stroke-dasharray="4 4" opacity=".8"/><text x="0" y="${y(v) + 3}">${this.fmt(v, 1)}°</text>`);
    const from = Math.max(x(points[0][0]), 26);
    return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(this.t("curve"))} : ${this.fmt(Math.min(...ys), 1)} à ${this.fmt(Math.max(...ys), 1)} °C">
      ${limit(warn, "var(--warning-color,#c77700)")}${limit(danger, "var(--error-color,#d33)")}
      <path d="${line}L${x(points.at(-1)[0]).toFixed(1)} ${H - 18}L${from.toFixed(1)} ${H - 18}Z" fill="var(--a)" opacity=".16"/><path d="${line}" fill="none" stroke="var(--a)" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
      <text x="${from}" y="${H - 4}">${esc(this.time(points[0][0]))}</text><text x="${W - 4}" y="${H - 4}" text-anchor="end">${esc(this.time(points.at(-1)[0]))}</text></svg>`;
  }

  act(what) {
    if (what === "pause") this.call("switch", "toggle", {}, { entity_id: this.id("switch.pause") });
  }
}
register("frigo-guard-card", FrigoGuardCard, "Frigo Guard", "Température, courbe des 24 heures, alertes, humidité, pile et énergie.", "frigo-guard");
})();
