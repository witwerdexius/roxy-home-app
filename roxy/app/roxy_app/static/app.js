import { Chart, F, SERIES } from "./chart.js";

// In Home Assistant hält der Rahmen schon Abstand zu Uhr und Home-Balken.
if (window.self !== window.top) document.documentElement.classList.add("embedded");

const main = document.getElementById("main");
const LIVE_SPAN = 30; // s, so breit ist die Zeitachse beim laufenden Bezug mindestens

const state = { status: "offline", live: {}, recipe: null, shot: null, loaded: false };
let view = null; // { onState?, onShot?, onSaved?, destroy? } der offenen Seite
let renders = 0;

// iOS zieht sonst die ganze Seite samt Leisten mit, auch wenn es nichts zu scrollen gibt.
document.addEventListener("touchmove", (event) => {
  if (event.touches.length > 1 || event.target.closest("pre, .scroll, textarea")) return;
  const scrolls = main.contains(event.target) && main.scrollHeight > main.clientHeight;
  if (!scrolls && event.cancelable) event.preventDefault();
}, { passive: false });

// Hilfen

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "style") el.style.cssText = value;
    else if (key in el && key !== "list") el[key] = value;
    else if (value !== null && value !== undefined) el.setAttribute(key, value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const num = (value, digits = 1) => value === null || value === undefined ? "–"
  : value.toFixed(digits).replace(".", ",");
const plain = (value) => value === null || value === undefined ? "" : String(value).replace(".", ",");
// Selbst formatiert: Altes Safari kennt die Optionen von toLocaleString nicht.
function when(seconds) {
  const d = new Date(seconds * 1000);
  const two = (n) => String(n % 100).padStart(2, "0");
  const day = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"][d.getDay()];
  return `${day}., ${two(d.getDate())}.${two(d.getMonth() + 1)}.${two(d.getFullYear())}, ${two(d.getHours())}:${two(d.getMinutes())}`;
}
const stars = (rating) => rating ? "★".repeat(rating) : "";

/** Kleine Vorlieben dieses Geräts. Ohne Speicher (privater Modus) gelten die Vorgaben. */
function remembered(key) {
  try { return localStorage.getItem(`roxy.${key}`) === "1"; } catch { return false; }
}
function remember(key, on) {
  try { localStorage.setItem(`roxy.${key}`, on ? "1" : "0"); } catch { /* dann eben nicht */ }
}

async function api(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(`api/${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("Der Raspberry Pi ist nicht erreichbar.");
  }
  const text = await response.text();
  let data = text;
  try { data = JSON.parse(text); } catch { /* reiner Text */ }
  if (!response.ok) throw new Error(data.error ?? `Fehler ${response.status}: ${text.slice(0, 200)}`);
  return data;
}

/** Aktion ausführen, den Knopf so lange sperren und Fehler daneben zeigen. */
function action(label, run, props = {}) {
  const error = h("span", { className: "error", role: "alert" });
  const button = h("button", {
    type: "button", ...props,
    onclick: async () => {
      button.disabled = true;
      error.textContent = "";
      try { await run(button); } catch (err) { error.textContent = err.message; }
      button.disabled = false;
    },
  }, label);
  return [button, error];
}

/** Löschen braucht einen zweiten Tipp. */
function deletion(label, run) {
  let armed = false;
  return action(label, async (button) => {
    if (armed) return run();
    armed = true;
    button.textContent = "Wirklich löschen?";
    setTimeout(() => { armed = false; button.textContent = label; }, 4000);
  }, { className: "bad" });
}

// Verbindung zum Raspberry Pi

let socket = null;
let retry = null;

function connect() {
  clearTimeout(retry);
  const url = new URL("api/ws", location.href.split("#")[0]);
  url.protocol = url.protocol.replace("http", "ws");
  const ws = socket = new WebSocket(url);
  ws.onmessage = (event) => { if (ws === socket) receive(JSON.parse(event.data)); };
  ws.onclose = () => {
    if (ws !== socket) return;
    socket = null;
    Object.assign(state, { status: "offline", live: {} });
    changed();
    retry = setTimeout(connect, 2000);
  };
}

// iOS trennt Seiten im Hintergrund. Beim Zurückkehren sofort neu verbinden.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible") return;
  const old = socket;
  socket = null;
  old?.close();
  connect();
});

function receive(message) {
  const { type } = message;
  if (type === "state" || type === "snapshot") {
    const { shot, type: _, ...rest } = message;
    Object.assign(state, rest);
    if (type === "snapshot") {
      state.shot = shot;
      state.loaded = true;
      if (shot?.running) openRunning();
      view?.onShot?.();
    }
  } else if (type === "start") {
    state.shot = { running: true, samples: [], recipe: message.recipe };
    openRunning();
    view?.onShot?.();
  } else if (type === "sample") {
    state.live = message.live;
    state.shot ??= { running: true, samples: [] };
    state.shot.samples.push(message.sample);
    state.shot.running = message.live.brewing;
    view?.onShot?.();
  } else if (type === "grind") { // die Mühle antwortet erst nach dem Bezug
    if (state.shot?.id === message.shot.id) state.shot = message.shot;
    view?.onGrind?.(message.shot);
  } else if (message.shot) { // end, final
    state.shot = message.shot;
    view?.onShot?.();
    view?.onSaved?.();
  }
  changed();
}

/** Ein neuer Bezug öffnet sich von selbst, aus der Liste und aus einem alten Bezug ohne offene Eingaben. */
function openRunning() {
  const { hash } = location;
  if (hash === RUNNING || view?.unsaved?.()) return;
  if (["", "#live", "#bezuege"].includes(hash) || hash.startsWith("#bezug/")) location.hash = RUNNING;
}

const STATUS = {
  offline: ["Keine Verbindung zum Pi", "#ff6b5e"],
  searching: ["Sucht Roxy", "#f0b429"],
  connecting: ["Verbindet", "#f0b429"],
  connected: ["Verbunden", "#4cc35a"],
  silent: ["Keine Daten", "#f0b429"],
  released: ["Freigegeben", "#888"],
  error: ["Fehler", "#ff6b5e"],
};

// Der Punkt ist ein eigenes Element: Altes Safari färbt ihn über eine CSS-Variable nicht um.
const statusDot = h("i"), statusText = h("span");
document.getElementById("status").append(statusDot, statusText);

function changed() {
  const [text, color] = STATUS[state.status] ?? [state.status, "#888"];
  const el = document.getElementById("status");
  const running = state.shot?.running && location.hash !== RUNNING;
  const label = running ? "Bezug läuft ›" : state.demo ? `Demo: ${text}` : text;
  if (statusText.textContent !== label) statusText.textContent = label;
  statusDot.style.backgroundColor = color;
  el.href = running ? RUNNING : "#einstellungen";
  const { temp, temp_target: target } = state.live;
  document.getElementById("temp").textContent = temp === undefined ? "" : `${num(temp)} / ${num(target, 0)} °C`;
  view?.onState?.();
}

// Bausteine

function tiles() {
  const make = (name, color) => {
    const value = h("b"), target = h("small");
    const el = h("div", { className: "tile", style: color ? `--c:${color}` : "" }, h("span", {}, name), value, target);
    return { el, set: (v, t, digits = 1) => { value.textContent = num(v); target.textContent = t === null || t === undefined ? "" : num(t, digits); } };
  };
  const color = (key) => SERIES.find((s) => s.key === key).color;
  const t = [make("Druck", color(F.p)), make("Flow", color(F.f)), make("Temp", color(F.temp)), make("Gewicht", color(F.w)), make("Zeit")];
  return {
    el: h("div", { className: "tiles" }, t.map((x) => x.el)),
    show(s, weightTarget, timeTarget) {
      t[0].set(s?.[F.p], s?.[F.pt]);
      t[1].set(s?.[F.f], s?.[F.ft]);
      t[2].set(s?.[F.temp], s?.[F.tt], 0);
      t[3].set(s?.[F.w], weightTarget);
      t[4].set(s?.[F.t], timeTarget);
    },
  };
}

const legend = () => h("div", { className: "legend" },
  SERIES.map((s) => h("span", {}, h("i", { style: `background:${s.color}` }), s.name)));

/** Kacheln, Kurve und Legende. Ein Finger auf der Kurve zeigt die Werte an dieser Stelle. */
function plot(resting) {
  const top = tiles();
  const box = h("div", { className: "chart" });
  const show = () => {
    const r = resting();
    top.show(chart?.cursor ?? r.sample, r.weight, r.time);
  };
  let chart = null;
  chart = new Chart(box, show);
  return { parts: [top.el, box, legend()], chart, show };
}

const releaseButton = (released, label, props) =>
  action(label, () => api("link", "PUT", { released }), props);

// Laufender Bezug. Beim Pumpenstopp wird daraus die Seite des gespeicherten Bezugs.

const RUNNING = "#bezug/aktuell";

function runningView() {
  const notice = h("div");
  const p = plot(() => ({
    sample: state.shot?.samples.at(-1) ?? null,
    weight: state.live.weight_target,
    time: (state.shot?.recipe ?? state.recipe)?.duration,
  }));
  main.classList.add("fit");
  main.replaceChildren(h("div", { className: "first" }, notice, p.parts,
    h("p", { className: "foot muted" }, state.recipe ? `Bezug läuft. Rezept: ${state.recipe.name}` : "Bezug läuft.")));
  const onShot = () => {
    const { shot, loaded } = state;
    if (shot?.id && !shot.running) location.replace(`#bezug/${shot.id}`);
    else if (shot) p.chart.set(shot.samples, LIVE_SPAN); // auch kurz nach dem Ende, bis er gespeichert ist
    else if (loaded) location.replace("#bezuege");
  };
  const onState = watchNotice(notice);
  onShot();
  return { onShot, onState, destroy: () => p.chart.destroy() };
}

/** Hinweis nur neu aufbauen, wenn sich der Zustand ändert, sonst verliert der Knopf den Fokus. */
function watchNotice(box) {
  let shown;
  const update = () => {
    const key = JSON.stringify([state.status, state.detail]);
    if (key === shown) return;
    shown = key;
    box.replaceChildren(...statusNotice());
  };
  update();
  return update;
}

function statusNotice() {
  const box = (...content) => [h("div", { className: "note warn" }, content)];
  const { status, detail } = state;
  if (status === "released") {
    return box(h("p", {}, "Die Verbindung ist für die Roxy-App freigegeben. Bezüge werden nicht aufgezeichnet."),
      h("div", { className: "row" }, releaseButton(false, "Wieder verbinden", { className: "main" })));
  }
  if (status === "offline") return box(h("p", {}, "Diese Seite erreicht den Raspberry Pi nicht. Sie versucht es weiter."));
  if (status === "silent") return box(h("p", {}, "Verbunden, aber es kommen keine Daten. Schalte die Maschine aus und wieder ein."));
  if (status === "error" || (status === "searching" && detail)) return box(h("p", {}, detail), h("p", { className: "muted" }, "Die App versucht es weiter."));
  if (status === "searching") {
    return box(h("p", {}, "Die Roxy ist nicht zu finden. Ist sie eingeschaltet und die Roxy-App auf allen Geräten geschlossen? Die Maschine lässt nur eine Verbindung zu."));
  }
  return [];
}

// Bezüge

async function shotsView(current) {
  const list = h("ul", { className: "list" });
  const empty = h("p", { className: "muted" });
  const error = h("p", { className: "error", role: "alert" });
  const more = h("div", { className: "row" });
  const flushes = h("input", { type: "checkbox", checked: remembered("hideFlushes"), onchange: () => {
    remember("hideFlushes", flushes.checked);
    load(true);
  } });
  let oldest = null;
  const PAGE = 50;
  const load = async (reset) => {
    error.textContent = "";
    if (reset) oldest = null;
    try {
      const shots = await api(`shots?limit=${PAGE}&flushes=${flushes.checked ? 0 : 1}${oldest ? `&before=${oldest}` : ""}`);
      if (reset) list.replaceChildren();
      list.append(...shots.map(shotItem));
      oldest = shots.at(-1)?.started_at ?? oldest;
      empty.textContent = list.children.length ? ""
        : flushes.checked ? "Keine Bezüge. Spülen und Heißwasser sind ausgeblendet." : "Noch keine Bezüge. Starte einen wie gewohnt an der Maschine, er öffnet sich von selbst.";
      more.replaceChildren(...(shots.length === PAGE ? action("Ältere laden", () => load(false)) : []));
    } catch (err) { error.textContent = err.message; }
  };
  await load(true);
  if (!current()) return null;
  const notice = h("div");
  const onState = watchNotice(notice);
  main.replaceChildren(notice, list, empty, error, more,
    h("label", { className: "check" }, flushes, "Spülen und Heißwasser ausblenden"));
  return { onState, onSaved: () => load(true) };
}

function shotItem(shot) {
  const details = [shot.recipe?.name ?? "Ohne Rezept", shot.kind === "spuelen" && "Spülen oder Heißwasser", !shot.complete && "unvollständig"];
  return h("li", {}, h("a", { href: `#bezug/${shot.id}` },
    h("span", {}, when(shot.started_at)),
    h("span", { className: "end" }, `${num(shot.weight)} g in ${num(shot.duration)} s`),
    h("small", {}, details.filter(Boolean).join(" · ")),
    h("small", { className: "end" }, stars(shot.rating))));
}

async function shotView(current, id) {
  if (id === "aktuell") return runningView();
  const [loaded, recipes] = await Promise.all([api(`shots/${id}`), api("recipes")]);
  if (!current()) return null;
  let shot = loaded;
  const facts = h("dl", { className: "facts" });
  const p = plot(() => ({
    sample: shot.samples.findLast((s) => s[F.t] <= shot.duration) ?? null,
    weight: shot.weight_target, time: shot.recipe?.duration,
  }));
  p.chart.set(shot.samples, 10);

  const fact = (name, value, hint) => h("div", {}, h("dt", {}, name), h("dd", {}, value, hint ? h("small", {}, ` ${hint}`) : ""));
  const goal = (value, unit) => value ? `Ziel ${num(value)} ${unit}` : "";
  const showFacts = () => {
    const r = shot.recipe;
    facts.replaceChildren(
      fact("Bezugszeit", `${num(shot.duration)} s`, goal(r?.duration, "s")),
      fact("Gewicht", `${num(shot.weight)} g`, goal(r?.weight ?? shot.weight_target, "g")),
      fact("Verhältnis", shot.dose ? `1 : ${num(shot.weight / shot.dose)}` : "–", shot.dose ? "" : "Dosis fehlt"),
      fact("Erster Tropfen", shot.first_drip === null ? "–" : `${num(shot.first_drip)} s`),
      fact("Höchster Druck", `${num(shot.max_pressure)} bar`),
      fact("Temperatur im Mittel", shot.avg_temp === null ? "–" : `${num(shot.avg_temp)} °C`, goal(r?.temp, "°C")));
  };
  showFacts();

  const save = async (data) => {
    shot = { ...shot, ...await api(`shots/${id}`, "PATCH", data) };
    if (state.shot?.id === shot.id) state.shot = shot;
    showFacts();
  };
  const rating = h("div", { className: "stars", role: "group", "aria-label": "Bewertung" });
  const showStars = () => [...rating.children].forEach((b, i) => b.setAttribute("aria-pressed", i < (shot.rating ?? 0)));
  const problem = h("p", { className: "error", role: "alert" });
  const attempt = async (run) => {
    problem.textContent = "";
    try { await run(); } catch (err) { problem.textContent = err.message; }
  };
  for (let i = 1; i <= 5; i++) {
    rating.append(h("button", { type: "button", "aria-label": `${i} von 5`, onclick: () => attempt(async () => {
      await save({ rating: shot.rating === i ? null : i });
      showStars();
    }) }, "★"));
  }
  showStars();

  const taste = h("div", { className: "row choice", role: "group", "aria-label": "Geschmack" });
  const showTaste = () => [...taste.children].forEach((b) => b.setAttribute("aria-pressed", b.value === shot.taste));
  for (const [value, name] of TASTES) {
    taste.append(h("button", { type: "button", value, onclick: () => attempt(async () => {
      await save({ taste: shot.taste === value ? null : value });
      showTaste();
      showAdvice();
    }) }, name));
  }
  showTaste();
  const uneven = h("input", { type: "checkbox", checked: shot.uneven, onchange: () => attempt(async () => {
    try { await save({ uneven: uneven.checked }); } finally { uneven.checked = shot.uneven; }
    showAdvice();
  }) });
  const advice = h("div", { "aria-live": "polite" });
  const showAdvice = () => {
    advice.replaceChildren(...adviceNote(shot));
    tip.show();
  };
  const tip = tipBox(() => shot, async () => { shot = { ...shot, ...await api(`shots/${id}/tip`, "POST", {}) }; });

  const own = form([
    { key: "dose", label: "Dosis (g)", number: true },
    { key: "grind", label: "Mahlgrad" },
    { key: "notes", label: "Notiz", area: true },
  ], shot);
  let typed = false;
  own.el.addEventListener("input", () => { typed = true; });
  const grinder = h("div");
  let hasGrinder;
  const showGrinder = () => {
    hasGrinder = state.grinder;
    const g = shot.grinder;
    grinder.replaceChildren(...(g ? [h("p", { className: "muted" }, `Aus der Mühle: ${num(g.um, 0)} µm, ${num(g.g)} g, gemahlen ${when(g.at)}`)]
      : state.grinder && shot.kind === "espresso" ? [h("div", { className: "row" }, action("Aus der Mühle holen", async () => {
        shot = { ...shot, ...await api(`shots/${id}/grind`, "POST", {}) };
        own.fill({ dose: shot.dose, grind: shot.grind });
        showFacts();
        showGrinder();
        showAdvice();
      }))] : []));
  };
  showGrinder();
  const recipe = h("select", { onchange: () => attempt(async () => {
    await save({ recipe_id: recipe.value ? Number(recipe.value) : null });
    own.fill({ dose: shot.dose, grind: shot.grind });
    showAdvice();
  }) }, h("option", { value: "" }, "Ohne Rezept"), recipes.map((r) => h("option", { value: r.id }, r.name)));
  recipe.value = shot.recipe_id ?? "";
  const kind = h("input", { type: "checkbox", checked: shot.kind === "spuelen",
    onchange: () => attempt(async () => {
      await save({ kind: kind.checked ? "spuelen" : "espresso" });
      showAdvice();
    }) });
  showAdvice();

  // Erster Bildschirm: Kurve und Sterne. Der Rest klappt auf.
  const more = h("div", { hidden: true },
    h("h2", {}, "Wie hat er geschmeckt?"), taste,
    h("label", { className: "check" }, uneven, "Er spritzte oder lief einseitig"),
    h("h2", {}, "Nächste Änderung"), advice,
    h("h2", {}, "KI-Tipp"), tip.el,
    h("h2", {}, "Details"),
    h("p", {}, when(shot.started_at), shot.recipe && !shot.recipe_id ? ` · Rezept „${shot.recipe.name}“ (gelöscht)` : ""),
    shot.complete ? "" : h("div", { className: "note warn" }, "Die Aufzeichnung ist unvollständig, weil die Verbindung zeitweise fehlte."),
    facts,
    h("div", { className: "fields" }, h("label", { className: "wide" }, "Rezept", recipe)),
    h("div", { style: "height:12px" }), own.el, grinder,
    h("div", { className: "row" }, action("Speichern", async (button) => {
      await save(own.read());
      typed = false;
      showAdvice();
      button.textContent = "Gespeichert";
      setTimeout(() => { button.textContent = "Speichern"; }, 1500);
    }, { className: "main" })),
    h("label", { className: "check" }, kind, "Kein Espresso (Spülen oder Heißwasser)"),
    table(() => shot.samples),
    h("div", { className: "row" },
      h("a", { className: "button", href: `#rezept/aus-${shot.id}` }, "Als Rezept übernehmen"),
      deletion("Bezug löschen", async () => {
        await api(`shots/${id}`, "DELETE");
        if (state.shot?.id === shot.id) state.shot = null;
        location.hash = "#bezuege";
      })));
  const details = h("button", { type: "button", "aria-expanded": false, onclick: () => {
    more.hidden = !more.hidden;
    details.setAttribute("aria-expanded", !more.hidden);
    main.scrollTo({ top: more.hidden ? 0 : more.offsetTop - main.offsetTop, behavior: "smooth" });
  } }, "Tipp & Details");
  main.classList.add("fit");
  main.replaceChildren(
    h("div", { className: "first" }, p.parts, h("div", { className: "foot" }, rating, details), problem), more);
  return {
    onState: () => { tip.onState(); if (state.grinder !== hasGrinder) showGrinder(); },
    unsaved: () => typed,
    onGrind: (fresh) => {
      if (fresh.id !== shot.id) return;
      shot = { ...shot, grinder: fresh.grinder, dose: fresh.dose, grind: fresh.grind, tip: fresh.tip, advice: fresh.advice };
      showAdvice();
      if (!typed) own.fill({ dose: shot.dose, grind: shot.grind });
      showFacts();
      showGrinder();
    },
    // Direkt nach dem Bezug kommen noch Nachlauf und Endgewicht.
    onShot: () => {
      if (state.shot?.id !== shot.id) return;
      shot = { ...shot, ...state.shot };
      p.chart.set(shot.samples, 10);
      showFacts();
      showAdvice();
    },
    destroy: () => p.chart.destroy(),
  };
}

const TASTES = [["sauer", "Sauer"], ["ausgewogen", "Ausgewogen"], ["bitter", "Bitter"], ["sauer und bitter", "Sauer und bitter"],
  ["trocken", "Trocken, pelzig"], ["wässrig", "Wässrig"], ["zu intensiv", "Zu intensiv"]];

/** Was der Entscheidungsbaum rät. Er rechnet auf dem Pi und braucht kein Internet. */
function adviceNote({ advice, kind }) {
  if (kind === "spuelen") return [h("p", { className: "muted" }, "Für Spülen und Heißwasser gibt es keinen Rat.")];
  if (!advice) return [h("p", { className: "muted" }, "Tippe oben den Geschmack an, dann steht hier, was du als Nächstes änderst.")];
  const [first, ...rest] = advice.steps;
  return [
    h("div", { className: "note" },
      h("p", { className: "next" }, first ? first.title : "Nichts ändern"),
      h("p", {}, first ? first.text : "So passt es. Über „Als Rezept übernehmen“ ganz unten hältst du die Werte fest."),
      h("p", { className: "muted" }, advice.why),
      advice.hint && h("p", { className: "muted" }, advice.hint)),
    rest.length > 0 && h("details", {}, h("summary", {}, "Falls das nicht reicht"),
      h("ol", { className: "steps" }, rest.map((s) => h("li", {}, h("b", {}, s.title), h("span", {}, s.text))))),
  ].filter(Boolean);
}

/** Gespeicherter Tipp und der Knopf für einen neuen. Gefragt wird die KI nur auf Knopfdruck. */
function tipBox(current, fetchTip) {
  const box = h("div");
  let ready;
  const key = () => JSON.stringify([state.ai, state.can_send, state.sending]);
  const show = () => {
    ready = key();
    const { tip, kind, advice } = current();
    const content = [];
    // Nach geänderten Angaben, oder aus einer Version ohne Baum, kann der Tipp ihm widersprechen.
    const old = tip && advice && JSON.stringify(tip.steps) !== JSON.stringify(advice.steps.map((s) => s.id));
    if (old) {
      content.push(h("p", { className: "muted" }, "Der gespeicherte Tipp passt nicht mehr zu deinen Angaben."));
      if (state.sending?.shot === current().id) content.push(...sending(current())); // sonst fehlte „Abbrechen“
    } else if (tip) {
      content.push(h("div", { className: "note" },
        tip.grind && h("p", { className: "grind" }, h("small", {}, "An der Mühle einstellen"), `${tip.grind.from} → ${tip.grind.to} µm`),
        h("p", {}, h("b", {}, tip.text)),
        tip.why && h("p", {}, tip.why), h("p", { className: "muted" }, `${tip.model}, ${when(tip.at)}`)));
      if (tip.grind && state.can_send) content.push(...sending(current()));
    }
    if (state.ai === undefined) {
      // noch keine Verbindung zum Pi
    } else if (!state.ai) {
      content.push(h("p", { className: "muted" }, "Dafür fehlt noch der API-Schlüssel von OpenRouter. ",
        h("a", { href: "#einstellungen" }, "So richtest du ihn ein")));
    } else if (kind === "spuelen") {
      content.push(h("p", { className: "muted" }, "Für Spülen und Heißwasser gibt es keinen Tipp."));
    } else {
      const label = tip ? "Neuen Tipp holen" : "Tipp holen";
      content.push(h("div", { className: "row" }, action(label, async (button) => {
        button.textContent = "Denkt nach …";
        try { await fetchTip(); show(); } finally { button.textContent = label; }
      }, { className: "main" })));
      if (current().recipe_id) {
        content.push(h("p", { className: "muted" }, "Passen Mahlgrad und Dosis schon? ",
          h("a", { href: `#profil/${current().recipe_id}` }, "Profil verbessern")));
      }
      if (!tip) content.push(h("p", { className: "muted" }, "Die KI erklärt die nächste Änderung an deinen Messwerten. Ohne Geschmack rät sie nur."));
    }
    box.replaceChildren(...content);
  };
  show();
  // Ob ein Schlüssel da ist, weiß die Seite erst nach der ersten Nachricht vom Pi.
  return { el: box, show, onState: () => { if (key() !== ready) show(); } };
}

/** Vorgeschlagenen Mahlgrad an die Mühle geben. Sie übernimmt ihn erst beim Druck auf ihren Knopf. */
function sending({ id, tip }) {
  const { from, to } = tip.grind;
  const job = state.sending?.shot === id ? state.sending : null;
  if (job?.phase === "armed") {
    return [h("div", { className: "note warn" }, h("p", {}, h("b", {}, "Drück jetzt den Drehknopf an der Mühle.")),
      h("p", {}, "An der Roxy passiert dabei nichts.")),
    h("div", { className: "row" }, action("Abbrechen", () => api("grinder/cancel", "POST", {})))];
  }
  if (job) {
    return [h("div", { className: "note" }, h("p", {}, h("b", {}, "Die Mühle rechnet …")),
      h("p", {}, "Das dauert so lange wie ein Bezug, ihr Display zeigt solange einen an."))];
  }
  if (tip.sent) {
    const got = tip.sent.got === null ? null : Math.round(tip.sent.got);
    const text = got === null ? "Gesendet, aber die Mühle ließ sich danach nicht lesen. Prüfe den Mahlgrad an ihrem Display."
      : got === to ? `Die Mühle steht jetzt auf ${to} µm.`
        : got === Math.round(tip.sent.from) ? `Die Mühle hat nichts geändert und steht weiter auf ${got} µm. Stell ${to} µm von Hand ein.`
          : `Die Mühle steht jetzt auf ${got} statt ${to} µm. Stell den Rest von Hand ein.`;
    return [h("div", { className: `note${got === to ? "" : " warn"}` }, h("p", {}, text))];
  }
  const label = `${from} → ${to} µm an Mühle senden`;
  return [h("div", { className: "row" }, action(label, async (button) => {
    button.textContent = "Prüft die Mühle …";
    try { await api(`shots/${id}/send`, "POST", {}); } finally { button.textContent = label; }
  }, { className: "main" }))];
}

function table(samples) {
  const rows = h("tbody");
  const columns = [["Zeit", F.t], ["Druck", F.p], ["Soll", F.pt], ["Flow", F.f], ["Soll", F.ft], ["Temp", F.temp], ["Soll", F.tt], ["Gewicht", F.w]];
  return h("details", {}, h("summary", {
    onclick: () => rows.replaceChildren(...samples().map((s) => h("tr", {}, columns.map(([, key]) => h("td", {}, num(s[key])))))),
  }, "Messwerte als Tabelle"), h("div", { className: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, columns.map(([name]) => h("th", {}, name)))), rows)));
}

// Formulare

function form(fields, values) {
  const inputs = fields.map((field) => {
    const input = field.options ? h("select", {}, field.options.map(([value, name]) => h("option", { value }, name)))
      : h(field.area ? "textarea" : "input", field.number ? { inputMode: "decimal" } : {});
    input.autocomplete = "off";
    return { ...field, input };
  });
  const fill = (data) => inputs.forEach(({ key, input }) => { if (key in data) input.value = plain(data[key]); });
  fill(values);
  return {
    el: h("div", { className: "fields" }, inputs.map(({ label, input, area, wide }) =>
      h("label", { className: area || wide ? "wide" : "" }, label, input))),
    fill,
    inputs: Object.fromEntries(inputs.map(({ key, input }) => [key, input])),
    read() {
      const data = {};
      for (const { key, label, number, input } of inputs) {
        const text = input.value.trim();
        const value = Number(text.replace(",", "."));
        const bad = number && text !== "" && !Number.isFinite(value);
        input.setAttribute("aria-invalid", bad);
        if (bad) throw new Error(`${label}: bitte eine Zahl eingeben`);
        data[key] = !number ? text : text === "" ? null : value;
      }
      return data;
    },
  };
}

// Rezepte

const recipeFields = (starts) => [
  { key: "name", label: "Name", wide: true },
  { key: "bean", label: "Bohne", wide: true },
  { key: "roast", label: "Röstung", wide: true, options: [["", "Keine Angabe"], ...Object.entries(starts).map(([key, s]) => [key, s.name])] },
  { key: "grind", label: "Mahlgrad" },
  { key: "dose", label: "Dosis (g)", number: true },
  { key: "weight", label: "Zielgewicht (g)", number: true },
  { key: "duration", label: "Bezugszeit (s)", number: true },
  { key: "temp", label: "Temperatur (°C)", number: true },
  { key: "profile", label: "Profil an der Maschine" },
  { key: "notes", label: "Notiz", area: true },
];

async function recipesView(current) {
  const recipes = await api("recipes");
  if (!current()) return null;
  const error = h("p", { className: "error", role: "alert" });
  const active = h("select", { onchange: async () => {
    error.textContent = "";
    try { await api("active-recipe", "PUT", { id: active.value ? Number(active.value) : null }); }
    catch (err) { error.textContent = err.message; active.value = state.recipe?.id ?? ""; }
  } }, h("option", { value: "" }, "Keines"), recipes.map((r) => h("option", { value: r.id }, r.name)));
  active.value = state.recipe?.id ?? "";
  main.replaceChildren(
    recipes.length ? h("label", {}, "Neue Bezüge diesem Rezept zuordnen", active) : h("p", { className: "muted" }, "Noch keine Rezepte. Lege eines an oder übernimm es aus einem gelungenen Bezug."),
    error,
    h("ul", { className: "list" }, recipes.map((r) => h("li", {}, h("a", { href: `#rezept/${r.id}` },
      h("span", {}, r.name),
      h("span", { className: "end" }, [r.dose && `${num(r.dose)} g`, r.weight && `${num(r.weight)} g`].filter(Boolean).join(" → ")),
      h("small", {}, [r.bean, r.grind && `Mahlgrad ${r.grind}`].filter(Boolean).join(" · ")),
      h("small", { className: "end" }, [r.duration && `${num(r.duration, 0)} s`, r.temp && `${num(r.temp, 0)} °C`].filter(Boolean).join(" · ")))))),
    h("div", { className: "row" }, h("a", { className: "button main", href: "#rezept/neu" }, "Neues Rezept")),
    h("p", { className: "muted" }, "Rezepte sind dein Notizbuch. Die App überträgt nichts an die Maschine."));
  return { onState: () => { if (document.activeElement !== active) active.value = state.recipe?.id ?? ""; } };
}

async function recipeView(current, id) {
  const starts = await api("starts");
  let values = {};
  const fromShot = id.match(/^aus-(\d+)$/)?.[1];
  const existing = /^\d+$/.test(id);
  if (fromShot) {
    const s = await api(`shots/${fromShot}`);
    const temp = s.samples[0]?.[F.tt] ?? null;
    values = { ...s.recipe, name: "", dose: s.dose, grind: s.grind, weight: s.weight, duration: s.duration, temp, notes: "" };
  } else if (existing) {
    values = (await api("recipes")).find((r) => r.id === Number(id));
    if (!values) throw new Error("Das Rezept gibt es nicht mehr.");
  }
  if (!current()) return null;
  const f = form(recipeFields(starts), values);
  const start = h("div", { "aria-live": "polite" });
  const showStart = () => {
    const s = starts[f.inputs.roast.value];
    start.replaceChildren(...(s ? [h("div", { className: "note" }, h("p", {}, h("b", {}, "Zum Anfangen")),
      h("p", {}, `${s.temp.join("–")} °C, Verhältnis ${s.ratio}`), h("p", {}, `Profil: ${s.profile}`))] : []));
  };
  f.inputs.roast.addEventListener("change", showStart);
  showStart();
  const stages = stageEditor(values.stages ?? []);
  main.replaceChildren(f.el, start,
    h("h2", {}, "Profil-Stufen"),
    h("p", { className: "muted" }, "Übertrage sie aus der Roxy-App, dann kann die KI dein Profil verbessern. An die Maschine geht nichts."),
    stages.el,
    h("div", { className: "row" },
    action("Speichern", async () => {
      await api(existing ? `recipes/${id}` : "recipes", existing ? "PATCH" : "POST", { ...f.read(), stages: stages.read() });
      location.hash = "#rezepte";
    }, { className: "main" }),
    h("a", { className: "button", href: "#rezepte" }, "Abbrechen"),
    existing && values.stages.length ? h("a", { className: "button", href: `#profil/${id}` }, "Profil verbessern") : null,
    existing ? deletion("Rezept löschen", async () => {
      await api(`recipes/${id}`, "DELETE");
      location.hash = "#rezepte";
    }) : null));
  return {};
}

// Profil eines Rezepts

const STAGE_FIELDS = [
  { key: "temp", label: "Temperatur (°C)", number: true },
  { key: "start", label: "Sollwert am Anfang", number: true },
  { key: "end", label: "Sollwert am Ende", number: true },
  { key: "time", label: "Zeit (s)", number: true },
  { key: "advance", label: "Weiterschaltdruck (bar)", number: true },
];

/** Stufen eingeben wie in der Roxy-App. */
function stageEditor(stages) {
  const list = h("div");
  let items = [];
  const number = () => items.forEach((item, i) => { item.title.textContent = `Stufe ${i + 1}`; });
  const add = (values) => {
    const title = h("b");
    const mode = h("select", { "aria-label": "Regelung" },
      h("option", { value: "flow" }, "Flow (ml/s)"), h("option", { value: "druck" }, "Druck (bar)"));
    mode.value = values.mode ?? "flow";
    const f = form(STAGE_FIELDS, values);
    f.el.insertBefore(h("label", {}, "Regelung", mode), f.el.firstChild);
    const item = { title, read: () => ({ mode: mode.value, ...f.read() }) };
    const el = h("div", { className: "note" }, title, f.el, h("div", { className: "row" },
      h("button", { type: "button", className: "bad", onclick: () => {
        list.removeChild(el);
        items = items.filter((other) => other !== item);
        number();
      } }, "Stufe entfernen")));
    items.push(item);
    list.append(el);
    number();
  };
  stages.forEach(add);
  return {
    el: h("div", {}, list,
      h("button", { type: "button", onclick: () => add({}) }, "Stufe hinzufügen"),
      h("p", { className: "muted" }, "Weiterschaltdruck leer lassen heißt „Aus“. Ist in der letzten Stufe keine Zeit eingetragen, läuft sie bis zum Zielgewicht.")),
    read: () => items.map((item) => item.read()),
  };
}

/** Stufen als Tabelle. Mit `old` sind geänderte Werte hervorgehoben, der alte steht daneben. */
function stageTable(stages, old) {
  const target = (s) => `${plain(s.start)}${s.end === s.start ? "" : ` → ${plain(s.end)}`} ${s.mode === "flow" ? "ml/s" : "bar"}`;
  const columns = [
    ["Soll", target],
    ["Temp", (s) => `${plain(s.temp)} °C`],
    ["Zeit", (s) => s.time === null ? "–" : `${plain(s.time)} s`],
    ["Weiter bei", (s) => s.advance === null ? "aus" : `${plain(s.advance)} bar`],
  ];
  const cell = (s, before, text) => {
    const now = text(s);
    if (!old || (before && text(before) === now)) return h("td", {}, now);
    return h("td", { className: "new" }, h("b", {}, now), before ? h("small", {}, `statt ${text(before)}`) : h("small", {}, "neu"));
  };
  return h("div", { className: "scroll" }, h("table", { className: "stages" },
    h("thead", {}, h("tr", {}, h("th", {}, "Stufe"), columns.map(([name]) => h("th", {}, name)))),
    h("tbody", {}, stages.map((s, i) => h("tr", {}, h("td", {}, String(i + 1)), columns.map(([, text]) => cell(s, old?.[i], text)))))));
}

async function profileView(current, id) {
  let recipe = (await api("recipes")).find((r) => r.id === Number(id));
  if (!recipe) throw new Error("Das Rezept gibt es nicht mehr.");
  if (!current()) return null;
  const box = h("div");
  let ready;
  const show = () => {
    ready = state.ai;
    const { stages, profile_tip: tip } = recipe;
    const same = tip && JSON.stringify(tip.stages) === JSON.stringify(stages);
    const label = tip ? "Neuen Vorschlag holen" : "Vorschlag holen";
    box.replaceChildren(
      h("h2", {}, `Profil von „${recipe.name}“`),
      stages.length ? stageTable(stages) : h("p", { className: "muted" }, "Noch keine Stufen eingetragen."),
      h("h2", {}, "Vorschlag der KI"),
      ...(tip ? [
        h("div", { className: "note" }, h("p", {}, h("b", {}, tip.text)), tip.why ? h("p", {}, tip.why) : "",
          h("p", { className: "muted" }, `${tip.model}, ${when(tip.at)}`)),
        ...(same ? [h("p", { className: "muted" }, "Das Profil bleibt, wie es ist.")] : [
          stageTable(tip.stages, stages),
          tip.stages.length < stages.length ? h("p", { className: "muted" }, "Die übrigen Stufen fallen weg.") : "",
          h("p", { className: "muted" }, "Stell die Werte selbst in der Roxy-App ein. Übernimm sie danach hier, damit die KI die Wirkung vergleichen kann."),
          h("div", { className: "row" }, action("Ins Rezept übernehmen", async () => {
            recipe = await api(`recipes/${id}`, "PATCH", { stages: tip.stages });
            show();
          })),
        ]),
      ] : [h("p", { className: "muted" }, "Die KI vergleicht die letzten fünf Bezüge mit Kaffee und diesem Rezept. Gib bei ihnen Geschmack und Sterne an. Mahlgrad und Dosis sollten schon ungefähr passen.")]),
      state.ai === false
        ? h("p", { className: "muted" }, "Dafür fehlt noch der API-Schlüssel von OpenRouter. ", h("a", { href: "#einstellungen" }, "So richtest du ihn ein"))
        : h("div", { className: "row" }, action(label, async (button) => {
          button.textContent = "Denkt nach …";
          try { recipe = await api(`recipes/${id}/profile-tip`, "POST", {}); show(); } finally { button.textContent = label; }
        }, { className: "main" })),
      h("div", { className: "row" }, h("a", { className: "button", href: `#rezept/${id}` }, "Rezept bearbeiten")));
  };
  show();
  main.replaceChildren(box);
  return { onState: () => { if (state.ai !== ready) show(); } };
}

// Einstellungen

function aiSettings() {
  const box = h("div", {}, h("p", { className: "muted" }, "Lädt die Modelle …"));
  const error = h("p", { className: "error", role: "alert" });
  api("ai").then(({ ready, model, models }) => {
    let saved = model;
    const select = h("select", { onchange: async () => {
      error.textContent = "";
      try { saved = (await api("ai", "PUT", { model: select.value })).model; }
      catch (err) { error.textContent = err.message; select.value = saved; }
    } }, models.map((m) => h("option", { value: m.id }, m.name)));
    select.value = saved;
    box.replaceChildren(
      ready ? "" : h("div", { className: "note warn" },
        h("p", {}, "Es fehlt noch der API-Schlüssel von OpenRouter:"),
        h("p", {}, "1. Lege ihn auf ", h("a", { href: "https://openrouter.ai/keys", target: "_blank", rel: "noopener" }, "openrouter.ai/keys"), " an. Guthaben brauchst du nicht."),
        h("p", {}, "2. Öffne in Home Assistant Einstellungen → Apps → Roxy Home App → Konfiguration. Fehlt das Feld für den Schlüssel, blende dort die nicht verwendeten optionalen Optionen ein."),
        h("p", {}, "3. Füge den Schlüssel ein, speichere und starte die App im Reiter „Info“ neu.")),
      h("label", {}, "Modell", select), error,
      h("p", { className: "muted" }, "Zur Wahl stehen nur kostenlose Modelle. Fällt eines aus, springt ein anderes kostenloses ein. Für einen Tipp gehen Messwerte, Rezept, Bewertung und Notizen dieses Bezugs und Eckdaten früherer an OpenRouter und den Anbieter des Modells. Er kann sie speichern oder zum Training nutzen."));
  }, (err) => box.replaceChildren(h("p", { className: "error" }, err.message)));
  return box;
}

function grinderSettings() {
  const box = h("div");
  const show = ({ ready, last, error, untrusted, polling }) => {
    if (!ready) {
      box.replaceChildren(h("p", { className: "muted" }, "Mit einer Mahlkönig E64 WS holt die App Mahlgrad und Dosis nach jedem Bezug selbst. Öffne dafür in Home Assistant Einstellungen → Apps → Roxy Home App → Konfiguration und trage Adresse und Besitzer-Passwort der Mühle ein. Fehlen die Felder, blende dort die nicht verwendeten optionalen Optionen ein. Speichere und starte die App im Reiter „Info“ neu."));
      return;
    }
    const check = (trust) => async (button) => {
      button.textContent = "Liest die Mühle …";
      try { show(await api("grinder/check", "POST", { trust })); } catch (err) { show({ ...await api("grinder"), error: err.message }); }
    };
    box.replaceChildren(
      error ? h("p", { className: "error", role: "alert" }, error) : "",
      last ? h("p", {}, `Letzte Mahlung: ${num(last.um, 0)} µm, ${num(last.g)} g, ${when(last.at)}`) : "",
      h("div", { className: "row" }, untrusted
        ? action("Neuem Zertifikat vertrauen", check(true)) : action("Mühle jetzt lesen", check(false))),
      h("p", { className: "muted" }, polling === null ? "Die App liest nur und verstellt an der Mühle nichts."
        : polling ? "„An Mühle senden“ ist bereit: Die Mühle fragt die App ab."
          : "„An Mühle senden“ ist an, aber die Mühle fragt die App noch nicht ab. Prüfe an der Mühle unter Connectivity → Machine To Machine, ob „Enable Xenia“ an ist und unter Configuration → Edit Host die IP-Adresse des Raspberry Pi steht. Alle Schritte stehen in Home Assistant unter Einstellungen → Apps → Roxy Home App → Dokumentation."));
  };
  api("grinder").then(show, (err) => box.replaceChildren(h("p", { className: "error" }, err.message)));
  return box;
}

function settingsView() {
  const error = h("p", { className: "error", role: "alert" });
  const release = h("input", { type: "checkbox", onchange: async () => {
    error.textContent = "";
    try { await api("link", "PUT", { released: release.checked }); }
    catch (err) { error.textContent = err.message; release.checked = state.released; }
  } });
  const output = h("pre", { hidden: true });
  const show = async (path, empty) => {
    output.textContent = await api(path) || empty;
    output.hidden = false;
    output.scrollTop = output.scrollHeight; // das Neueste steht unten
  };
  const onState = () => { release.checked = Boolean(state.released); };
  onState();
  main.replaceChildren(
    h("h2", {}, "Verbindung"),
    h("label", { className: "check" }, release, "Für die Roxy-App freigeben"),
    h("p", { className: "muted" }, "Die Maschine lässt nur eine Verbindung zu. Solange sie freigegeben ist, zeichnet diese App keine Bezüge auf."),
    error,
    h("h2", {}, "KI-Tipps"), aiSettings(),
    h("h2", {}, "Mühle"), grinderSettings(),
    h("h2", {}, "Diagnose"),
    h("p", { className: "muted" }, "Das Protokoll zeigt Verbindungen und Fehler, die Rohdaten sind die letzten Nachrichten der Maschine im Original."),
    h("div", { className: "row" },
      action("Protokoll zeigen", () => show("log", "Noch keine Einträge.")),
      action("Rohdaten zeigen", () => show("raw", "Noch keine Nachrichten."))),
    output);
  return { onState };
}

// Seiten

const PAGES = {
  bezuege: ["Bezüge", shotsView, "bezuege"],
  bezug: ["Bezug", shotView, "bezuege"],
  rezepte: ["Rezepte", recipesView, "rezepte"],
  rezept: ["Rezept", recipeView, "rezepte"],
  profil: ["Profil", profileView, "rezepte"],
  einstellungen: ["Einstellungen", settingsView, "einstellungen"],
};

async function render() {
  const [name, id] = location.hash.slice(1).split("/");
  const [title, open, tab] = PAGES[name] ?? PAGES.bezuege;
  const run = ++renders;
  const current = () => run === renders;
  view?.destroy?.();
  view = null;
  const back = ["bezug", "rezept", "profil"].includes(name);
  document.getElementById("title").replaceChildren(
    back ? h("a", { href: `#${tab}`, "aria-label": `Zurück zu ${PAGES[tab][0]}` }, `‹ ${title}`) : title);
  changed();
  for (const a of document.querySelectorAll("#tabs a")) {
    if (a.hash === `#${tab}`) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  main.classList.remove("fit");
  main.replaceChildren();
  main.scrollTop = 0;
  try {
    const opened = await (open.length ? open(current, id ?? "") : open());
    if (current()) view = opened;
  } catch (err) {
    if (current()) main.replaceChildren(h("div", { className: "note warn" }, h("p", {}, err.message)),
      h("div", { className: "row" }, h("button", { onclick: render }, "Nochmal versuchen")));
  }
}

addEventListener("hashchange", render);
render();
connect();
