"use strict";
// Everything here is drawn with textContent, so nothing in a headline or an answer can run as code.
const $ = (id) => document.getElementById(id);
const KEY = "aoc-key", PENDING = "aoc-pending";
let cfg, days = [], day = "", items = [], marks = {}, later = [], timer = 0, sending = false;

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private window: works until it is closed */ } },
};
let key = store.get(KEY) || "";
let pending = {};
try { pending = JSON.parse(store.get(PENDING)) || {}; } catch { /* start clean */ }

function el(tag, props = {}, ...kids) {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids);
  return n;
}
function say(text, bad = false) { $("state").textContent = text; $("state").className = bad ? "bad" : ""; }
function nice(d) {
  return new Date(d + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
}
function short(d) {
  return new Date(d + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
}
function shift(d, n) { return new Date(Date.parse(d + "T12:00:00Z") + n * 864e5).toISOString().slice(0, 10); }

async function rpc(name, args, keepalive = false) {
  const r = await fetch(`${cfg.api}/rest/v1/rpc/${name}`, {
    method: "POST", keepalive, headers: { "Content-Type": "application/json", apikey: cfg.key },
    body: JSON.stringify({ k: key, ...args }),
  });
  if (!r.ok) throw Object.assign(new Error(), { status: r.status, body: await r.json().catch(() => ({})) });
  const t = await r.text();
  return t ? JSON.parse(t) : null;
}

// ---- saving: kept on this device first, then sent; unsent work survives a closed page or no network ----
function change(d, item, patch) {
  const id = `${d} ${item}`;
  marks[id] = { status: null, note: null, ...marks[id], ...patch };
  pending[id] = marks[id];
  store.set(PENDING, JSON.stringify(pending));
  say("Saving…");
  clearTimeout(timer);
  timer = setTimeout(flush, "note" in patch ? 700 : 50);
  progress();
}
async function flush(leaving = false) {
  if (sending && !leaving) { clearTimeout(timer); timer = setTimeout(flush, 300); return; }
  sending = true;
  try {
    for (const [id, m] of Object.entries(pending)) {
      const [d, item] = id.split(" ");
      await rpc("nb_save", { d, item, status: m.status, note: m.note }, leaving === true);
      if (pending[id] === m) delete pending[id];
      store.set(PENDING, JSON.stringify(pending));
    }
    if (!Object.keys(pending).length) say("Saved");
  } catch (e) {
    say(e.status ? "Could not save. Your changes are kept on this device; reload to try again."
                 : "No connection. Your changes are kept on this device and will be sent later.", true);
    clearTimeout(timer);
    timer = setTimeout(flush, 15000);
  } finally { sending = false; }
}
addEventListener("online", () => Object.keys(pending).length && flush());
addEventListener("pagehide", () => Object.keys(pending).length && flush(true));

// ---- drawing ----
function safe(url) { return /^https?:\/\//.test(url || "") ? url : "#"; }

function story(it, d) {
  const id = `${d} ${it.id}`;
  const read = el("button", { type: "button", textContent: "Read" });
  const post = el("button", { type: "button", textContent: "Postpone", className: "later" });
  const paint = () => {
    const s = marks[id]?.status;
    read.setAttribute("aria-pressed", s === "read");
    post.setAttribute("aria-pressed", s === "postponed");
    post.textContent = s === "postponed" ? "Postponed" : "Postpone";
  };
  const set = (s) => { change(d, it.id, { status: s }); paint(); };
  read.onclick = () => set(marks[id]?.status === "read" ? null : "read");
  post.onclick = () => set(marks[id]?.status === "postponed" ? null : "postponed");
  const link = el("a", { href: safe(it.url), target: "_blank", rel: "noopener noreferrer", textContent: it.title });
  link.onclick = () => { if (marks[id]?.status !== "read") set("read"); };
  paint();
  const from = el("p", { className: "from" }, el("b", { textContent: it.source || "" }), it.topic ? `  ·  ${it.topic}` : "");
  const box = el("article", {}, from, el("h3", {}, link));
  if (it.summary) box.append(el("p", { textContent: it.summary }));
  box.append(el("div", { className: "acts" }, read, post));
  return box;
}
function question(it) {
  const id = `${day} ${it.id}`, d = day;
  const area = el("textarea", { value: marks[id]?.note || "", maxLength: 20000 });
  area.setAttribute("aria-label", it.title);
  area.oninput = () => change(d, it.id, { note: area.value });
  const box = el("article", {}, el("h3", { textContent: it.title }));
  if (it.about) box.append(el("p", { className: "from", textContent: it.about }));
  box.append(area);
  return box;
}
function todo(it) {
  const id = `${day} ${it.id}`, d = day;
  const tick = el("input", { type: "checkbox", checked: marks[id]?.status === "done" });
  tick.onchange = () => change(d, it.id, { status: tick.checked ? "done" : null });
  return el("label", { className: "todo" }, tick, el("span", { textContent: it.title }));
}
function progress() {
  const st = items.filter((i) => i.kind === "story"), of = (s) => st.filter((i) => marks[`${day} ${i.id}`]?.status === s).length;
  $("progress").textContent = st.length ? `${of("read")} of ${st.length} stories read, ${of("postponed")} postponed` : "";
}
function draw() {
  $("title").textContent = nice(day);
  document.title = `${nice(day)}: AI Over Coffee`;
  $("nav").hidden = false;
  $("day").replaceChildren(...days.map((d) => el("option", { value: d, textContent: short(d), selected: d === day })));
  $("older").disabled = days.indexOf(day) >= days.length - 1;
  $("newer").disabled = days.indexOf(day) <= 0;
  const main = $("main"), of = (k, w) => items.filter((i) => i.kind === k && (!w || i.where === w));
  main.replaceChildren();
  const part = (name, note, nodes) => nodes.length && main.append(el("h2", { textContent: name }), el("p", { className: "note", textContent: note }), ...nodes);
  part("Front page", "Opening a story marks it as read.", of("story", "front").map((i) => story(i, day)));
  part("More stories", "Also worth knowing.", of("story", "more").map((i) => story(i, day)));
  part("Research radar", "New papers.", of("story", "research").map((i) => story(i, day)));
  part("Think it over", "Your answers save as you type.", of("question").map(question));
  part("Today's ten", "Tick them off as you go.", of("todo").map(todo));
  part("Postponed earlier", "From the 30 days before this edition.", later.map(({ it, d }) => story(it, d)));
  progress();
}
function message(...lines) { $("main").replaceChildren(...lines.map((t) => el("p", { className: "note", textContent: t }))); }

async function open(want) {
  say("");
  day = days.includes(want) ? want : days[0];
  const data = await rpc("nb_range", { d1: shift(day, -30), d2: day });
  marks = {};
  for (const m of data.marks) marks[`${m.day} ${m.item}`] = { status: m.status, note: m.note };
  Object.assign(marks, pending);
  items = data.editions.find((e) => e.day === day)?.items || [];
  later = data.editions.filter((e) => e.day !== day).reverse().flatMap((e) =>
    e.items.filter((it) => it.kind === "story" && marks[`${e.day} ${it.id}`]?.status === "postponed").map((it) => ({ it, d: e.day })));
  history.replaceState(null, "", `#${day}`);          // also takes the key out of the address bar
  draw();
  if (want && want !== day) say(`There is no edition for ${want}, so this is the latest one.`);
  scrollTo(0, 0);
}
async function start() {
  const [want, given] = location.hash.slice(1).split(".");
  if (given) { key = given; store.set(KEY, key); }
  if (!key) return message("This notebook is private.", "Open it once from the button in your morning email. After that, links in the PDF work on this device too.");
  try {
    cfg = cfg || await (await fetch("config.json")).json();
    if (!cfg.api) return message("The notebook is not switched on yet.");
    days = await rpc("nb_days", {});
    if (!days.length) return message("Your notebook is empty. It fills up with the next edition.");
    await open(want);
    if (Object.keys(pending).length) flush();
  } catch (e) {
    if (e.body?.code === "28000") { store.set(KEY, ""); key = ""; return message("That link's key does not work any more.", "Open the button in your latest morning email."); }
    message("The notebook could not be reached.", "Check your connection and reload. If it keeps happening, the storage may be paused.");
  }
}
const go = (d) => open(d).catch(() => say("Could not open that edition. Check your connection.", true));
$("day").onchange = () => go($("day").value);
$("older").onclick = () => go(days[days.indexOf(day) + 1]);
$("newer").onclick = () => go(days[days.indexOf(day) - 1]);
addEventListener("hashchange", start);
start();
