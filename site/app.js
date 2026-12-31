"use strict";
// Everything here is drawn with textContent, so nothing in a headline or an answer can run as code.
const $ = (id) => document.getElementById(id);
const KEY = "aoc-key", PENDING = "aoc-pending";
let cfg, days = [], day = "", items = [], marks = {}, later = [], picks = [], photos = [], numbers = {}, stats = null, health = null, papers = [], view = "today", timer = 0, sending = false;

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
const year = (d) => d.slice(0, 4) === String(new Date().getFullYear()) ? {} : { year: "numeric" };      // only when it is another year
function nice(d) {
  return new Date(d + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", ...year(d), timeZone: "UTC" });
}
function short(d) {
  return new Date(d + "T12:00:00Z").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", ...year(d), timeZone: "UTC" });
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
  count(d, item, marks[id], -1);
  marks[id] = { status: null, note: null, ...marks[id], ...patch };
  count(d, item, marks[id], 1);
  pending[id] = marks[id];
  store.set(PENDING, JSON.stringify(pending));
  say("Saving…");
  clearTimeout(timer);
  timer = setTimeout(flush, "note" in patch ? 700 : 50);
  progress();
  if (view === "progress") { dashboard(); record(); }
}
async function flush(leaving = false) {
  if (!key) return say("Saved on this device");             // a visitor: nothing is sent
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

// ---- photos: a random few for each edition, the same ones whenever that edition is opened ----
function pickPhotos(seed) {
  let h = 2166136261;
  for (const c of seed) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  const rnd = () => { h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x9e3779b9 | 0; return ((h ^ (h >>> 13)) >>> 0) / 4294967296; };
  const pool = photos.map((p) => [rnd(), p]).sort((a, b) => a[0] - b[0]).map((x) => x[1]), out = [];
  while (pool.length) {                                 // no two of the same scene in a row
    const i = pool.findIndex((p) => p.scene !== out.at(-1)?.scene);
    out.push(...pool.splice(Math.max(i, 0), 1));
  }
  return out;
}
function shot(p, sizes, eager = false) {
  const box = el("div", { className: "shot" });
  if (!p) return box;
  const img = el("img", { alt: "", decoding: "async", loading: eager ? "eager" : "lazy", sizes });
  img.srcset = `photos/${p.name}-s.webp 800w, photos/${p.name}.webp 1600w`;
  img.src = `photos/${p.name}.webp`;
  img.style.objectPosition = `${Math.round(p.x * 100)}% 60%`;
  box.append(img);
  return box;
}
// ---- the cup: pictures of a 3D cup at seven levels (design/cup), so it costs a phone or laptop almost nothing ----
let beans = [], level = -1;
function fillCup(read, total) {
  const box = $("cup").firstElementChild, next = total ? (read === total ? 6 : Math.min(5, Math.ceil((6 * read) / total))) : 0;
  if (next !== level) {
    level = next;
    const img = el("img", { alt: "", decoding: "async", sizes: "(max-width:760px) 100vw, 700px" });
    img.srcset = `cup/${next}-s.webp 690w, cup/${next}.webp 1380w`;
    img.src = `cup/${next}.webp`;
    img.decode().catch(() => {}).then(() => {               // the old level stays until the new one can be shown
      if (level !== next) return;
      const old = [...box.querySelectorAll(".level")];
      img.className = "level";
      box.append(img);
      setTimeout(() => old.forEach((o) => o.remove()), 700);
    });
  }
  if (beans.length !== total) {
    for (const b of beans) b.remove();
    const floats = [...box.querySelectorAll(".float")];
    beans = Array.from({ length: total }, (_, i) => {       // evenly spread around the cup; the far ones go behind it
      const a = i * 2.39996, far = 2.5 + 0.6 * ((i * 0.618) % 1), y = 1.3 + 2.1 * ((i * 0.382) % 1), z = Math.sin(a) * far;
      const img = el("img", { src: `cup/bean${i % 3}.webp`, alt: "", className: "bean" });
      const left = 50 + (Math.cos(a) * far * 100) / 8.26, top = 50 - (((y - 0.95) * 0.8 - z * 0.6) * 100) / 7.18;
      Object.assign(img.style, { left: `${left}%`, top: `${top}%` });
      img.style.setProperty("--x", `${((50 - left) / 5) * 100}%`);          // the way into the cup, in bean widths (one is 5% of the stage)
      img.style.setProperty("--y", `${((36 - top) / 5.75) * 100}%`);
      floats[z < 0 ? 0 : 1 + (i % 2)].append(img);
      return img;
    });
  }
  beans.forEach((b, i) => b.classList.toggle("in", i < read));
}
function cover(p) {
  const c = el("div", { className: "shot", id: "cover" });
  if (p) c.append(el("img", { alt: "", src: `photos/${p.name}-b.webp` }));       // already soft and dark: nothing to compute while scrolling
  $("cover").replaceWith(c);
}

// ---- the dashboard: read only, counted from the marks and answers ----
function count(d, item, m, by) {                 // keeps the day's counts right without asking the server again
  const s = stats?.find((x) => x.day === d);
  if (!s || !m) return;
  if (item.startsWith("s_") && m.status === "read") s.read += by;
  if (item.startsWith("s_") && m.status === "postponed") s.postponed += by;
  if (item.startsWith("q_") && m.note) s.answered += by;
  if (item.startsWith("t_") && m.status === "done") s.done += by;
}
const active = (s) => s.read + s.postponed + s.answered + s.done > 0;
function streaks() {                             // papers in a row; today's still counts as open until tomorrow
  let run = 0, best = 0;
  for (const s of stats) { run = active(s) ? run + 1 : 0; best = Math.max(best, run); }
  if (stats.length > 1 && !active(stats.at(-1))) for (let i = stats.length - 2; i >= 0 && active(stats[i]); i--) run++;
  return [run, best];
}
function dashboard() {
  const box = $("dash");
  if (!box || !stats?.length) return;
  const sum = (k) => stats.reduce((n, s) => n + s[k], 0), days_ = stats.filter(active).length, [run, best] = streaks();
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
  const row = (name, n, of) => {
    const fill = el("i"), track = el("div", { className: "track" }, fill);
    fill.style.width = `${of ? (100 * n) / of : 0}%`;
    track.setAttribute("aria-hidden", "true");
    return el("div", { className: "row" }, el("span", { textContent: name }), el("b", { textContent: `${n} of ${of}` }), track);
  };
  // the calendar: whole weeks from Monday, at least five and at most twelve
  const by = Object.fromEntries(stats.map((s) => [s.day, s])), last = stats.at(-1).day;
  const monday = (d) => shift(d, -((new Date(d + "T12:00:00Z").getUTCDay() + 6) % 7));
  const end = shift(monday(last), 6), weeks = Math.min(12, Math.max(5, Math.round((Date.parse(end) - Date.parse(monday(stats[0].day))) / 6048e5 + 0.5)));
  const cells = [..."MTWTFSS"].map((c) => el("span", { className: "dow", textContent: c }));
  for (let i = weeks * 7 - 1; i >= 0; i--) {
    const d = shift(end, -i), s = by[d], c = el("span", { className: "cell", textContent: Number(d.slice(8)) });
    if (s) {
      c.classList.add("paper");
      if (active(s)) c.classList.add("on");
      c.style.setProperty("--full", `${Math.round((100 * s.read) / (s.stories || 1))}%`);
      c.title = `${numbers[d] ? numbers[d] + ", " : ""}${nice(d)}: ${s.read} of ${s.stories} read, ${s.postponed} postponed, ${plural(s.answered, "answer")}, ${s.done} ticked`;
    }
    if (d === last) c.classList.add("today");
    cells.push(c);
  }
  const cal = el("div", { className: "cal" }, ...cells);
  cal.setAttribute("role", "img");
  cal.setAttribute("aria-label", `Calendar: active on ${days_} of ${plural(stats.length, "paper")}`);
  box.replaceChildren(
    el("div", { className: "tile big" }, el("p", {}, el("b", { textContent: days_ }), ` of ${plural(stats.length, "day")} active`),
      el("p", { className: "from", textContent: "A day counts when you read, postpone, answer or tick something." }),
      el("div", { className: "runs" }, el("p", {}, el("b", { textContent: run }), run === 1 ? "day in a row" : "days in a row"), el("p", {}, el("b", { textContent: best }), "longest run"))),
    el("div", { className: "tile" }, el("h3", { textContent: "All your papers" }), row("Stories read", sum("read"), sum("stories")), row("Postponed", sum("postponed"), sum("stories")),
      row("Questions answered", sum("answered"), sum("questions")), row("To-dos ticked", sum("done"), sum("todos"))),
    el("div", { className: "tile" }, el("h3", { textContent: "Day by day" }), cal,
      el("p", { className: "from", textContent: "Each cup is a day's paper. It fills with the share of stories you read." })));
}

// ---- the record: every month and year since the first paper ----
function record() {
  const box = $("record");
  if (!box || !stats?.length) return;
  const add = (map, k, s) => {
    const t = map.get(k) || map.set(k, { days: 0, active: 0, stories: 0, read: 0, answered: 0, done: 0 }).get(k);
    t.days++;
    t.active += active(s);
    for (const f of ["stories", "read", "answered", "done"]) t[f] += s[f];
  };
  const years = new Map(), months = new Map();
  for (const s of stats) { add(years, s.day.slice(0, 4), s); add(months, s.day.slice(0, 7), s); }
  const line = (name, t, tag) => {
    const fill = el("i"), track = el("div", { className: "track" }, fill), share = t.stories ? Math.round((100 * t.read) / t.stories) : 0;
    fill.style.width = `${share}%`;
    track.setAttribute("aria-hidden", "true");
    return el(tag, { className: "month" }, el("b", { textContent: name }), track,
      el("span", { textContent: `${t.read} of ${t.stories} stories read (${share}%)` }), el("span", { textContent: `${t.active} of ${t.days} days active` }),
      el("span", { textContent: `${t.answered} answered, ${t.done} ticked` }));
  };
  box.replaceChildren(...[...years].reverse().map(([y, t]) => el("div", { className: "year" }, line(y, t, "div"),
    el("ol", {}, ...[...months].filter(([m]) => m.startsWith(y)).reverse().map(([m, v]) =>
      line(new Date(m + "-15T12:00:00Z").toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" }), v, "li"))))));
}

// ---- the years: a column of them, and the reading of the one that is picked ----
let timeline = null, picked = "";
async function years() {
  const box = $("years");
  if (!timeline) {
    box.textContent = "Opening the years…";
    const [list, own] = await Promise.all([fetch("timeline.json", { cache: "no-cache" }).then((r) => r.json()).catch(() => null), rpc("nb_moments", {}).catch(() => [])]);
    if (!list) { box.textContent = "The years could not be opened. Check your connection and reload."; return; }
    const known = new Set(list.map((e) => e.url));          // site/timeline.json, and then the biggest news of your own papers
    timeline = [...list, ...own.filter((e) => !known.has(e.url)).map((e) => ({ kind: "From your paper", ...e }))];
  }
  const all = [...new Set(timeline.map((e) => e.when.slice(0, 4)))].sort().reverse();          // the latest at the top
  if (!all.includes(picked)) picked = all[0];
  const list = el("div", { id: "year" });
  const open = () => {
    for (const b of menu.children) b.setAttribute("aria-current", b.textContent === picked);
    const mine = timeline.filter((e) => e.when.startsWith(picked)).sort((a, b) => b.when.localeCompare(a.when));
    list.replaceChildren(el("p", { className: "named" }, el("b", { textContent: picked }), `${mine.length} to read`), el("div", { className: "cards" }, ...mine.map((e) => {
      const [, m, d] = e.when.split("-");
      const when = m ? new Date(`${picked}-${m}-${d || 15}T12:00:00Z`).toLocaleDateString("en-GB", { month: "long", ...(d ? { day: "numeric" } : {}), timeZone: "UTC" }) : "";
      const link = (text) => el("a", { href: safe(e.url), target: "_blank", rel: "noopener noreferrer", textContent: text });
      return el("article", {}, el("p", { className: "from" }, el("em", { className: e.kind.toLowerCase().split(" ")[0], textContent: e.kind }), when),
        el("h3", {}, link(e.title)), el("p", { className: "by", textContent: e.by }), el("p", { textContent: e.why }),
        el("p", { className: "go" }, link(`Read on ${(e.url.split("/")[2] || "").replace(/^(www|en)\./, "")}`)));
    })));
  };
  const menu = el("div", { className: "column" }, ...all.map((y) => {
    const b = el("button", { type: "button", textContent: y });
    b.onclick = () => {
      picked = y;
      open();
      if (box.getBoundingClientRect().top < 0) box.scrollIntoView();         // the new year starts at its top
    };
    return b;
  }));
  menu.style.setProperty("--n", all.length);
  menu.setAttribute("role", "group");
  menu.setAttribute("aria-label", "Years");
  open();
  $("years").replaceChildren(menu, list);
}

// ---- health: what the checker found (scripts/watch.py runs it five times a day) ----
const STALE = 13 * 36e5;                         // the longest normal gap is nine hours, overnight
function healthState() {
  if (!health?.length) return null;
  const last = health[0], bad = last.report.checks.filter((c) => c.state === "bad").length;
  if (Date.now() - Date.parse(last.at) > STALE) return { cls: "old", text: "No recent check", last };
  return bad ? { cls: "bad", text: bad === 1 ? "1 problem found" : `${bad} problems found`, last } : { cls: "ok", text: "Healthy", last };
}
function pill() {
  const h = healthState(), p = $("pill");
  p.hidden = !h;
  if (!h) return;
  p.className = h.cls;
  p.textContent = h.text;
  p.onclick = (e) => { e.preventDefault(); show("progress"); $("part-health")?.scrollIntoView(); };
}
function healthTiles() {
  const h = healthState(), at = new Date(h.last.at), words = { ok: "Working", wait: "Waiting", bad: "Problem" };
  const when = at.toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const about = { ok: "Everything the checker looks at is working.", bad: "You also get an email about it, once a day.",
                  old: "The checker itself has not run lately. Its GitHub key may have expired." }[h.cls];
  const big = el("div", { className: `tile state ${h.cls}` }, el("h3", { textContent: h.text }), el("p", { textContent: about }),
    el("p", { className: "from", textContent: `Last check: ${when}. It runs five times a day by itself.` }));
  const list = el("ul", { className: "tile checks" }, ...h.last.report.checks.map((c) => {
    const text = el("div", {}, el("b", { textContent: c.name }), el("span", { textContent: c.detail }));
    if (/^https:\/\//.test(c.link || "")) text.append(el("a", { href: c.link, target: "_blank", rel: "noopener noreferrer", textContent: "See more" }));
    return el("li", { className: c.state }, el("em", { textContent: words[c.state] || c.state }), text);
  }));
  const byDay = {};                              // the last check of a day decides; an earlier problem makes it "fixed later"
  for (const r of health) {
    const d = new Date(r.at).toLocaleDateString("en-CA"), bad = r.report.checks.some((c) => c.state === "bad");
    if (!byDay[d]) byDay[d] = bad ? "bad" : "ok"; else if (bad && byDay[d] === "ok") byDay[d] = "late";
  }
  const today = new Date().toLocaleDateString("en-CA"), say = { ok: "healthy", bad: "problem", late: "problem, then fixed" };
  const strip = el("div", { className: "strip" }, ...Array.from({ length: 14 }, (_, i) => shift(today, i - 13)).map((d) =>
    el("span", { className: byDay[d] || "none", title: `${short(d)}: ${say[byDay[d]] || "no check"}`, textContent: Number(d.slice(8)) })));
  strip.setAttribute("role", "img");
  strip.setAttribute("aria-label", "Last 14 days: " + (Object.keys(byDay).sort().map((d) => `${short(d)} ${say[byDay[d]]}`).join(", ") || "no checks"));
  const key = el("p", { className: "strip key" }, ...[["ok", "Healthy"], ["late", "Fixed later"], ["bad", "Problem"]].map(([c, t]) => el("span", {}, el("i", { className: c }), t)));
  return [big, list, el("div", { className: "tile" }, el("h3", { textContent: "Last 14 days" }), strip, key)];
}

// ---- the papers themselves: every PDF, on any day ----
async function paper(d, read, button) {
  const words = button.textContent;
  read = read && navigator.pdfViewerEnabled !== false;         // a phone without a PDF viewer gets the file, to open in its own app
  const tab = read ? window.open("", "_blank") : null;         // opened during the click, or the browser blocks it
  if (tab) { tab.document.title = nice(d); tab.document.body.textContent = "Opening your paper…"; }
  button.disabled = true;
  button.textContent = "Opening…";
  try {
    const got = await rpc("nb_paper", { d });
    if (!got) throw new Error();
    const url = URL.createObjectURL(new Blob([Uint8Array.from(atob(got.pdf), (c) => c.charCodeAt(0))], { type: "application/pdf" }));
    if (tab) tab.location.replace(url);
    else el("a", { href: url, download: got.name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 6e5);
    say("");
  } catch {
    tab?.close();
    say("That paper could not be opened. Check your connection and try again.", true);
  } finally { button.disabled = false; button.textContent = words; }
}
function shelf() {                               // every paper, by month, the newest month open
  const months = {};
  for (const p of papers) (months[p.day.slice(0, 7)] ||= []).push(p);
  return Object.entries(months).map(([m, list], n) => {
    const name = new Date(m + "-15T12:00:00Z").toLocaleDateString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" });
    const box = el("details", {}, el("summary", {}, el("b", { textContent: name }), ` ${list.length} ${list.length === 1 ? "paper" : "papers"}`),
      el("ol"));
    const fill = () => box.lastChild.childElementCount || box.lastChild.append(...list.map((p) => {      // only when opened: years add up
        const here = el("button", { type: "button", textContent: p.day === day ? "Open now" : "Open this day", disabled: p.day === day });
        here.onclick = () => go(p.day);
        const pdf = el("button", { type: "button", textContent: "PDF", hidden: !p.kept });
        pdf.setAttribute("aria-label", `PDF of ${nice(p.day)}`);
        pdf.onclick = () => paper(p.day, true, pdf);
        return el("li", {}, el("p", { className: "from" }, el("b", { textContent: p.serial || "" }), ` ${short(p.day)}`),
          el("h3", { textContent: p.title || "A quiet day in AI" }), el("div", { className: "acts" }, here, pdf));
      }));
    box.ontoggle = () => box.open && fill();
    if (!n) { fill(); box.open = true; }
    return box;
  });
}

// ---- drawing ----
function safe(url) { return /^https?:\/\//.test(url || "") ? url : "#"; }

function story(it, d, photo) {
  const id = `${d} ${it.id}`;
  const read = el("button", { type: "button", textContent: "Read" });
  const post = el("button", { type: "button", textContent: "Postpone", className: "later" });
  const paint = () => {
    const s = marks[id]?.status;
    read.setAttribute("aria-pressed", s === "read");
    post.setAttribute("aria-pressed", s === "postponed");
    post.textContent = s === "postponed" ? "Postponed" : "Postpone";
    box.classList.toggle("read", s === "read");
    box.classList.toggle("postponed", s === "postponed");
  };
  const set = (s) => { change(d, it.id, { status: s }); paint(); };
  read.onclick = () => set(marks[id]?.status === "read" ? null : "read");
  post.onclick = () => set(marks[id]?.status === "postponed" ? null : "postponed");
  const link = el("a", { href: safe(it.url), target: "_blank", rel: "noopener noreferrer", textContent: it.title });
  link.onclick = () => { if (marks[id]?.status !== "read") set("read"); };
  const from = el("p", { className: "from" }, el("b", { textContent: it.source || "" }), it.when ? `  ·  ${it.when}` : "", it.topic ? `  ·  ${it.topic}` : "");
  const box = el("article", {}, from, el("h3", {}, link));
  if (photo) { box.classList.add("lead"); box.prepend(shot(photo, "(max-width:1160px) 100vw, 1112px")); }
  if (it.summary) box.append(el("p", { textContent: it.summary }));
  box.append(el("div", { className: "acts" }, read, post));
  paint();
  return box;
}
function question(it) {
  const id = `${day} ${it.id}`, d = day;
  const area = el("textarea", { value: marks[id]?.note || "", maxLength: 20000, placeholder: "Write what you think" });
  area.setAttribute("aria-label", it.title);
  area.oninput = () => change(d, it.id, { note: area.value });
  const box = el("article", { className: "ask" }, el("h3", { textContent: it.title }));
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
  const mark = (i) => marks[`${day} ${i.id}`] || {}, kind = (k) => items.filter((i) => i.kind === k);
  const st = kind("story"), qs = kind("question"), ts = kind("todo");
  const read = st.filter((i) => mark(i).status === "read").length, put = st.filter((i) => mark(i).status === "postponed").length;
  fillCup(read, st.length);
  if (!st.length) return $("progress").replaceChildren();
  const part = (n) => { const i = el("i"); i.style.width = `${(100 * n) / st.length}%`; return i; };
  const tally = (n, text) => el("span", {}, el("b", { textContent: n }), text);
  const bar = el("div", { className: "bar" }, part(read), part(put));
  bar.setAttribute("aria-hidden", "true");
  $("progress").replaceChildren(bar, el("p", { className: "tally" },
    tally(read, `of ${st.length} read`), tally(put, "postponed"),
    tally(qs.filter((i) => mark(i).note).length, `of ${qs.length} answered`),
    tally(ts.filter((i) => mark(i).status === "done").length, `of ${ts.length} ticked`)));
}
function draw() {
  const serial = numbers[day];
  $("serial").hidden = !serial;
  $("serial").textContent = serial || "";
  $("title").textContent = nice(day);
  document.title = `${nice(day)}: AI Over Coffee`;
  $("nav").hidden = $("parts").hidden = false;
  const near = days.slice(0, 60);                       // older ones are under Past papers
  if (!near.includes(day)) near.push(day);
  $("day").replaceChildren(...near.map((d) => el("option", { value: d, textContent: numbers[d] ? `${numbers[d]}, ${short(d)}` : short(d), selected: d === day })));
  $("older").disabled = days.indexOf(day) >= days.length - 1;
  $("newer").disabled = days.indexOf(day) <= 0;
  const main = $("main"), of = (k, w) => items.filter((i) => i.kind === k && (!w || i.where === w)), pics = pickPhotos(day);
  main.replaceChildren();
  cover(pics.shift());
  const band = (name, note, photo, sizes) => el("div", { className: "band" }, shot(photo, sizes), el("h2", { textContent: name }), el("p", { textContent: note }));
  const part = (cls, name, note, nodes, where = "today") => {
    if (!nodes.length) return;
    const head = band(name, note, pics.shift(), cls === "ten" ? "(max-width:760px) 100vw, 460px" : "(max-width:1160px) 100vw, 1112px");
    const body = cls === "ten" ? el("div", { className: "split" }, head, el("div", { className: "list" }, ...nodes))
                               : el("div", {}, head, el("div", { className: "grid" }, ...nodes));
    const section = el("section", { id: `part-${cls}`, className: cls }, el("div", { className: "wrap" }, body));
    section.dataset.view = where;
    section.dataset.name = name;
    main.append(section);
  };
  const front = of("story", "front"), leadPhoto = pics.shift();
  part("front", "Front page", "Opening a story marks it as read.", front.map((i, n) => story(i, day, n ? null : leadPhoto)));
  part("more", "More stories", "Also worth knowing.", of("story", "more").map((i) => story(i, day)));
  part("research", "Research radar", "New papers.", of("story", "research").map((i) => story(i, day)));
  part("think", "Think it over", "Your answers save as you type.", of("question").map(question));
  part("ten", "Today's ten", "Tick them off as you go.", of("todo").map(todo));
  part("years", "AI, year by year", "Pick a year: the breakthroughs, the new models and the big news, each with its link.", [el("div", { id: "years" })], "worth");
  part("older", "Picked for today", "Strong stories from recent weeks, and one landmark in AI. New picks each day.", of("older").map((i) => story(i, day)), "worth");
  part("before", "Earlier picks", "From the 30 days before.", picks.map(({ it, d }) => story(it, d)), "worth");
  part("later", "Postponed earlier", "From the 30 days before this edition.", later.map(({ it, d }) => story(it, d)));
  if (stats?.length) {
    part("mine", "Your dashboard", "It updates as you use this page.", [el("div")], "progress");
    $("part-mine").querySelector(".grid").id = "dash";
    part("record", "Month by month", "Kept for good, since your first paper.", [el("div", { id: "record" })], "progress");
  }
  if (papers.length) {
    part("shelf", "Past papers", "Go back to any day.", shelf(), "papers");
    $("part-shelf").querySelector(".grid").prepend(el("p", { className: "saved" }, el("b", { textContent: "Where they are saved: " }),
      "here in your notebook, and on your computer in the project's papers folder. Each file has the paper's number, date and main headline as its name."));
  }
  $("pdf").hidden = !papers.find((p) => p.day === day)?.kept;
  if (healthState()) part("health", "Health check", "Is your paper being sent?", healthTiles(), "progress");
  pill();
  progress();
  show(view);
}
const VIEWS = [["today", "Today"], ["worth", "Worth reading"], ["progress", "My progress"], ["papers", "Past papers"]];
function show(name) {                            // one part of the notebook at a time
  const has = (v) => !!document.querySelector(`main section[data-view=${v}]`);
  view = has(name) ? name : "today";
  for (const s of document.querySelectorAll("main section")) s.hidden = s.dataset.view !== view;
  if (view === "worth") years();
  if (view === "progress") { dashboard(); record(); }          // counted only when looked at
  const parts = [...document.querySelectorAll("main section:not([hidden])")];
  $("jump")?.remove();
  if (parts.length > 1) $("main").prepend(el("nav", { id: "jump", className: "wrap" }, ...parts.map((s) => {
    const b = el("button", { type: "button", textContent: s.dataset.name });
    b.onclick = () => s.scrollIntoView();
    return b;
  })));
  $("jump")?.setAttribute("aria-label", "On this page");
  const latest = day === days[0];
  $("parts").replaceChildren(...VIEWS.filter(([v]) => v === "today" || has(v)).map(([v, text]) => {
    const b = el("button", { type: "button", textContent: v === "today" && !latest ? short(day) : text });      // an older paper is not today's
    if (v === view) b.setAttribute("aria-current", "page");
    b.onclick = () => { show(v); $("main").scrollIntoView(); };
    return b;
  }));
}
function message(...lines) { $("main").replaceChildren(...lines.map((t) => el("p", { className: "note wrap", textContent: t }))); }

const month = (d) => rpc("nb_range", { d1: shift(d, -30), d2: d });
async function openDay(want, early = null) {
  say("");
  day = days.includes(want) ? want : days[0];
  const data = early?.editions.some((e) => e.day === day) ? early : await month(day);
  marks = {};
  for (const m of data.marks) marks[`${m.day} ${m.item}`] = { status: m.status, note: m.note };
  Object.assign(marks, pending);
  for (const e of data.editions) {                    // "No. 1": the paper's running number
    const n = e.items.find((i) => i.kind === "serial");
    if (n) numbers[e.day] = n.title;
  }
  items = data.editions.find((e) => e.day === day)?.items || [];
  later = data.editions.filter((e) => e.day !== day).reverse().flatMap((e) =>
    e.items.filter((it) => ["story", "older"].includes(it.kind) && marks[`${e.day} ${it.id}`]?.status === "postponed").map((it) => ({ it, d: e.day })));
  picks = data.editions.filter((e) => e.day !== day).reverse().flatMap((e) => e.items.filter((it) => it.kind === "older").map((it) => ({ it, d: e.day })));
  history.replaceState(null, "", `#${day}`);          // also takes the key out of the address bar
  draw();
  if (want && want !== day) say(`There is no edition for ${want}, so this is the latest one.`);
  scrollTo(0, 0);
}
function unsent(id, m) {          // work kept on this device that the server's counts do not know yet; what it replaces is unknown
  const [d, item] = id.split(" "), s = stats?.find((x) => x.day === d);
  if (s) count(d, item, m, 1);
}
async function start() {
  const [asked, given] = location.hash.slice(1).split("."), want = /^\d{4}-\d\d-\d\d$/.test(asked) ? asked : "";
  if (given) { key = given; store.set(KEY, key); history.replaceState(null, "", `#${want}`); }
  const guess = want || new Date(Date.now() + 6 * 36e5).toISOString().slice(0, 10);        // today in Dhaka
  const json = (url) => fetch(url).then((r) => r.json());
  try {
    const pics = photos.length ? photos : json("photos/photos.json").catch(() => []);       // no photos: a plain header
    cfg = cfg || await json("config.json");
    if (!cfg.api) return message("The notebook is not switched on yet.");
    const soft = (name, none) => rpc(name, {}).catch(() => none);       // without these only the dashboard, health or papers are missing
    let early;                                              // everything is asked for at once, so the page waits only one time
    [photos, days, stats, health, papers, early] = await Promise.all([pics, rpc("nb_days", {}), soft("nb_stats", null),
      soft("nb_health", null), soft("nb_papers", []), month(guess).catch(() => null)]);
    if (!days.length) return message("Your notebook is empty. It fills up with the next edition.");
    for (const p of papers) if (p.serial) numbers[p.day] = p.serial;
    for (const [id, m] of Object.entries(pending)) unsent(id, m);
    await openDay(want, early);
    $("guest").hidden = !!key;
    if (key && Object.keys(pending).length) flush();
  } catch (e) {
    if (e.body?.code === "28000" && key) { store.set(KEY, ""); key = ""; return start(); }      // an old key: carry on as a visitor
    message("The notebook could not be reached.", "Check your connection and reload. If it keeps happening, the storage may be paused.");
  }
}
const go = (d) => { view = "today"; return openDay(d).catch(() => say("Could not open that edition. Check your connection.", true)); };
$("day").onchange = () => go($("day").value);
$("older").onclick = () => go(days[days.indexOf(day) + 1]);
$("newer").onclick = () => go(days[days.indexOf(day) - 1]);
$("open").onclick = () => paper(day, true, $("open"));
$("save").onclick = () => paper(day, false, $("save"));
addEventListener("hashchange", start);
start();
