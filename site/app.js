// Hospital Cards. Plain ES module, no build step. Reads the JSON written by export/site_data.py.

const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "html") n.innerHTML = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) n.append(kid);
  return n;
};

const TYPE = {
  STH: "General acute hospital", CAH: "Critical access hospital", PH: "Psychiatric hospital",
  RH: "Rehabilitation hospital", LTCH: "Long-term care hospital", CH: "Children's hospital",
  RNMHC: "Religious nonmedical institution", ORD: "Other hospital", TC: "Transplant center",
};
const EXIT = {
  closure_or_merger: "closed or merged (CMS records both under one code)",
  merger: "merged into another hospital",
  status_change: "changed its provider status",
  involuntary: "was terminated by Medicare",
  voluntary_withdrawal: "withdrew voluntarily",
};
const RADAR = ["patient_services_margin", "occupancy", "outpatient_revenue_share", "salary_share",
  "supply_share", "drug_share", "linen_cost_per_adjusted_day", "equipment_reinvestment_rate"];

const store = { index: null, metrics: null, meta: null, peers: null, states: new Map() };
const view = { ccn: null, card: null, yi: 0, overlay: null, radar: null, history: null };

const getJSON = (path) => fetch(path).then((r) => {
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
});
const loadState = (st) => {
  if (!store.states.has(st)) store.states.set(st, getJSON(`data/state/${st}.json`));
  return store.states.get(st);
};

// Names are filed in capitals. Title-case them for reading, keeping short all-caps words that are usually initials.
const SMALL = new Set(["of", "the", "and", "at", "for", "in", "de", "la"]);
function titleCase(s) {
  if (!s) return "";
  return s.toLowerCase().split(/(\s+|-)/).map((w, i) => {
    if (/^\s+$|^-$/.test(w)) return w;
    if (i > 0 && SMALL.has(w)) return w;
    if (/^(st|mt|dr)\.?$/.test(w)) return w[0].toUpperCase() + w.slice(1);
    if (/^[a-z]{2,4}$/.test(w) && !/[aeiouy]/.test(w)) return w.toUpperCase();
    return w.charAt(0).toUpperCase() + w.slice(1);
  }).join("");
}

function fmt(m, v) {
  if (v === null || v === undefined) return "not reported";
  if (m.unit === "percent") return (v * 100).toFixed(Math.abs(v) < 0.1 ? 1 : 0) + "%";
  if (m.unit === "dollars") return "$" + v.toFixed(2);
  if (m.unit === "years") return v.toFixed(1) + " yr";
  return String(v);
}
const ordinal = (p) => {
  const n = Math.round(p), t = n % 100;
  const suf = t >= 11 && t <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th";
  return n + suf;
};
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

// ---------------------------------------------------------------- search
function setupSearch() {
  const input = $("#q"), list = $("#results");
  let hits = [], active = 0;
  const close = () => { list.hidden = true; };
  const go = (h) => { input.value = ""; close(); location.hash = `#/${h.c}`; };
  const paint = () => {
    list.replaceChildren(...hits.map((h, i) => el("li", {},
      el("button", { class: i === active ? "active" : null, type: "button", onclick: () => go(h) },
        titleCase(h.n),
        el("small", {}, `${titleCase(h.ci || "")}, ${h.s} · ${TYPE[h.t] || h.t}${h.x ? " · left Medicare" : ""}`)))));
    list.hidden = hits.length === 0;
  };
  input.addEventListener("input", () => {
    const terms = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) { hits = []; return paint(); }
    hits = store.index.filter((h) => {
      const hay = `${h.n} ${h.ci} ${h.s} ${h.c}`.toLowerCase();
      return terms.every((t) => hay.includes(t));
    }).sort((a, b) => (a.x ? 1 : 0) - (b.x ? 1 : 0) || (b.b || 0) - (a.b || 0)).slice(0, 12);
    active = 0;
    paint();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { active = Math.min(active + 1, hits.length - 1); paint(); e.preventDefault(); }
    if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); paint(); e.preventDefault(); }
    if (e.key === "Enter" && hits[active]) go(hits[active]);
    if (e.key === "Escape") close();
  });
  document.addEventListener("click", (e) => { if (!e.target.closest(".search")) close(); });
}

// ------------------------------------------------------------------ home
function renderHome() {
  const withTwins = store.index.filter((h) => !h.x && (h.t === "STH" || h.t === "CAH") && h.y >= 2022);
  const random = () => { location.hash = `#/${withTwins[Math.floor(Math.random() * withTwins.length)].c}`; };
  const m = store.meta;
  $("#app").replaceChildren(el("section", { class: "intro" },
    el("h1", {}, "How a hospital runs, and who runs like it"),
    el("p", { class: "lede" },
      "US hospitals that take Medicare file a cost report each year. This site turns those filings into a card for each hospital: ",
      "what it spends on supplies, drugs, linen, staff and equipment, how full it is, and where each of those sits among hospitals of the same type."),
    el("p", { class: "lede" },
      "Each card also lists the hospitals that run most like it, today and in earlier years."),
    el("div", { class: "try" },
      el("button", { class: "pill", type: "button", onclick: random }, "Show a random hospital"),
      el("a", { class: "pill", href: "#/080001" }, "ChristianaCare"),
      el("a", { class: "pill", href: "#/390290" }, "Hahnemann University Hospital")),
    el("h2", {}, "What to keep in mind"),
    el("p", {}, "Numbers are as each hospital filed them. A value outside a plausible range is shown, marked and left out of comparisons."),
    el("p", {}, "Percentiles compare a hospital with others of its type in the same year. They rank position and carry no verdict on performance."),
    el("p", {}, "Supply and drug costs move with what a hospital does. A hospital with a large surgical or cancer program will sit high on both. The figures are not adjusted for case mix."),
    el("p", { class: "muted small" },
      `${m.hospitals.toLocaleString()} hospitals, cost report years ${m.years[0]} to ${m.years[1]}. Built ${m.built}.`)));
}

// ------------------------------------------------------------------ card
function sparkline(card, name, yi) {
  const s = card.m[name], pts = [];
  s.v.forEach((v, i) => { if (v !== null && !s.f[i] && !card.partial[i]) pts.push([i, v]); });
  if (pts.length < 2) return el("span", { class: "spark" });
  const xs = card.years.length - 1 || 1;
  const lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
  const x = (i) => 2 + 60 * (i / xs), y = (v) => 18 - 16 * ((v - lo) / (hi - lo || 1));
  const d = pts.map((p, k) => `${k ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join("");
  const here = pts.find((p) => p[0] === yi);
  const svg = `<svg class="spark" viewBox="0 0 64 20" aria-hidden="true"><path d="${d}"/>` +
    (here ? `<circle cx="${x(here[0]).toFixed(1)}" cy="${y(here[1]).toFixed(1)}" r="2.4"/>` : "") + "</svg>";
  return el("span", { html: svg });
}

function metricRow(m, card, yi) {
  const s = card.m[m.name], v = s.v[yi], p = s.p[yi], flagged = s.f[yi];
  const strip = el("div", { class: "strip", title: p === null ? "" : `${ordinal(p)} percentile among peers` },
    el("div", { class: "track" }), el("div", { class: "mid" }));
  if (p === null) {
    strip.append(el("span", { class: "none" }, flagged ? "outside plausible range, not compared" : v === null ? "" : "too few peers to compare"));
  } else {
    strip.append(el("div", { class: "dot", style: `left:${p}%`, "data-metric": m.name }));
  }
  if (view.overlay) {
    const o = view.overlay, op = o.card.m[m.name].p[o.yi];
    if (op !== null && op !== undefined) strip.append(el("div", { class: "dot twin", style: `left:${op}%` }));
  }
  return el("div", { class: "row" },
    el("div", {},
      el("button", { class: "name", type: "button", onclick: () => openDrawer(m.name) }, m.label,
        m.twin_axis ? el("span", { class: "axis-mark", title: "Used to find hospitals that run like this one" }, "◆") : null),
      m.basis ? el("div", { class: "basis" }, m.basis) : null),
    el("div", { class: `val${flagged ? " flagged" : ""}${v === null ? " none" : ""}`, title: flagged ? "As filed. Outside the plausible range." : "" },
      v === null ? "n/a" : fmt(m, v), flagged ? " *" : ""),
    strip,
    sparkline(card, m.name, yi));
}

function drawRadar() {
  const { card, yi, overlay } = view;
  const defs = RADAR.map((n) => store.metrics.metrics.find((m) => m.name === n))
    .filter((m) => card.m[m.name].p[yi] !== null);
  const node = $("#radar");
  if (!node) return;
  if (defs.length < 3) { node.replaceChildren(el("p", { class: "muted small" }, "Too few comparable measures this year to draw a shape.")); return; }
  if (!view.radar || view.radar.getDom() !== node) view.radar = echarts.init(node);
  const series = [{
    name: titleCase(card.name), value: defs.map((m) => card.m[m.name].p[yi]),
    areaStyle: { color: css("--accent"), opacity: 0.22 }, lineStyle: { color: css("--accent"), width: 2.5 },
    itemStyle: { color: css("--accent") }, symbolSize: 5,
  }];
  if (overlay) series.push({
    name: `${titleCase(overlay.card.name)} ${overlay.card.years[overlay.yi]}`,
    value: defs.map((m) => overlay.card.m[m.name].p[overlay.yi] ?? 0),
    areaStyle: { opacity: 0 }, lineStyle: { color: css("--twin"), width: 2, type: "dashed" },
    itemStyle: { color: css("--twin") }, symbolSize: 4,
  });
  view.radar.setOption({
    animationDurationUpdate: 500,
    tooltip: { trigger: "item" },
    radar: {
      radius: "58%", splitNumber: 4,
      indicator: defs.map((m) => ({ name: m.short || m.label, max: 100, min: 0 })),
      axisName: { color: css("--muted"), fontSize: 12, fontFamily: "IBM Plex Sans, sans-serif", width: 96, overflow: "break", lineHeight: 15 },
      splitLine: { lineStyle: { color: css("--line") } },
      splitArea: { show: false },
      axisLine: { lineStyle: { color: css("--line") } },
    },
    series: [{ type: "radar", data: series }],
  }, true);
}

function twinList(title, note, list, card) {
  const box = el("div", {}, el("h3", {}, title), el("p", { class: "muted small" }, note));
  if (!list.length) box.append(el("p", { class: "muted" }, "None found."));
  for (const t of list) {
    const pressed = view.overlay && view.overlay.key === `${t.ccn}/${t.year}`;
    const status = t.exit === "active" ? "still in Medicare" : `left Medicare ${t.exit_date ? t.exit_date.slice(0, 4) : ""}`;
    box.append(el("div", { class: "twin" },
      el("div", { class: "grow" },
        el("a", { href: `#/${t.ccn}/${t.year}` }, titleCase(t.name)),
        t.same_system ? el("span", { class: "tag" }, "same system") : null,
        el("div", { class: "meta" }, `${t.state} · ${t.year} report · ${Math.round(t.beds)} beds · ${status}`)),
      el("button", { type: "button", "aria-pressed": pressed ? "true" : "false", onclick: () => toggleOverlay(t) },
        pressed ? "Comparing" : "Compare")));
  }
  return box;
}

async function toggleOverlay(t) {
  const key = `${t.ccn}/${t.year}`;
  if (view.overlay && view.overlay.key === key) view.overlay = null;
  else {
    const cards = await loadState(t.state);
    const c = cards[t.ccn];
    view.overlay = { key, card: c, yi: Math.max(0, c.years.indexOf(t.year)) };
  }
  paintCard();
}

function paintCard() {
  const { card, yi } = view;
  const groups = store.metrics.groups.map((g) => {
    const ms = store.metrics.metrics.filter((m) => m.group === g);
    return [el("h3", {}, g), ...ms.map((m) => metricRow(m, card, yi))];
  });
  const latest = yi === card.years.length - 1;
  const head = [
    el("h1", {}, titleCase(card.name)),
    el("p", { class: "facts" },
      `${titleCase(card.city || "")}, ${card.state} · ${TYPE[card.type] || card.type} · ${card.beds ? Math.round(card.beds) + " beds" : "beds not reported"}`,
      card.system ? ` · Home office as filed: ${titleCase(card.system)}` : ""),
  ];
  if (card.exit.type !== "active" && card.exit.type !== "unknown") {
    head.push(el("p", { class: "notice" },
      `This hospital left Medicare on ${card.exit.date}. It ${EXIT[card.exit.type] || "left"}.`,
      card.exit.merged_into ? ` CMS records show it sold into provider ${card.exit.merged_into}.` : ""));
  }
  const yearbar = el("div", { class: "yearbar" },
    el("label", { for: "year" }, "Cost report year"),
    el("input", {
      id: "year", type: "range", min: 0, max: card.years.length - 1, value: yi, step: 1,
      oninput: (e) => { view.yi = +e.target.value; paintCard(); },
    }),
    el("output", {}, String(card.years[yi])),
    el("span", { class: "muted small" },
      `Fiscal year ending ${card.fy_end[yi]}${card.partial[yi] ? ". Short reporting period, so ratios may be distorted." : ""}`));

  const sections = [];
  if (card.twins) {
    sections.push(el("h2", {}, "Hospitals that run like it"),
      el("p", { class: "context" },
        `Nearest hospitals of the same type on the measures marked ◆, plus bed count, using the ${card.twins.year} report. `,
        "Closeness reflects spending and operations only, with no bearing on quality or prospects."),
      el("div", { class: "twins" },
        twinList("Today", "Other hospitals' latest reports.", card.twins.now, card),
        twinList("In earlier years", `Reports from ${card.twins.year - 4} or before, with where each hospital is now.`, card.twins.then, card)));
  } else if (card.no_twins) {
    const why = [];
    if (card.no_twins.missing.length) why.push(`not reported: ${card.no_twins.missing.join(", ").toLowerCase()}`);
    if (card.no_twins.flagged.length) why.push(`outside the plausible range: ${card.no_twins.flagged.join(", ").toLowerCase()}`);
    sections.push(el("h2", {}, "Hospitals that run like it"),
      el("p", { class: "context muted" }, `No list for this hospital. Its latest report cannot be placed on every measure the search uses (${why.join("; ")}).`));
  } else if (card.type === "STH" || card.type === "CAH") {
    sections.push(el("h2", {}, "Hospitals that run like it"),
      el("p", { class: "context muted" }, "No list for this hospital. The search uses full-year reports from 2022 or later, and this hospital has none."));
  }
  if (card.fate) {
    const f = card.fate;
    sections.push(el("h2", {}, "How similar hospitals fared"),
      el("p", { class: "context" },
        `Of the ${f.k} earlier reports most like this hospital's ${f.year} report on finances, payer mix, occupancy and size, `,
        `${f.left === 0 ? "none" : f.left} came from ${f.left === 1 ? "a hospital" : "hospitals"} that left Medicare within three years. `,
        `Across all earlier reports the share was ${(f.base_rate * 100).toFixed(1)}%.`),
      el("p", { class: "context muted small" },
        "This records what happened to similar hospitals in the past. In testing on earlier years, more than nine in ten of the hospitals this measure ranked highest stayed in Medicare, so it cannot serve as a forecast for any one hospital. ",
        "Leaving Medicare includes mergers as well as closures."));
  }

  $("#app").replaceChildren(
    ...head, yearbar,
    el("div", { class: "layout" },
      el("div", { class: "panel" },
        el("div", { id: "radar", role: "img", "aria-label": "Shape of this hospital's percentiles across eight measures" }),
        el("p", { class: "muted small shape-note" },
          "Each spoke is a percentile among hospitals of the same type that year. The shape is for spotting likeness at a glance. Read values from the rows."),
        view.overlay ? el("div", { class: "legend small" },
          el("span", {}, el("i", {}), titleCase(card.name)),
          el("span", {}, el("i", { class: "t" }), `${titleCase(view.overlay.card.name)} ${view.overlay.card.years[view.overlay.yi]}`)) : null),
      el("div", { class: "panel rows" }, ...groups.flat(),
        el("p", { class: "muted small" },
          "Dot: percentile among peers, with the median marked. Line: the hospital's own history. Select a measure name to see how it is made.",
          latest ? "" : ""))),
    ...sections);
  drawRadar();
}

async function renderCard(ccn, year) {
  const entry = store.index.find((h) => h.c === ccn);
  if (!entry) { $("#app").replaceChildren(el("p", {}, "No hospital with that number.")); return; }
  if (view.ccn !== ccn) { view.overlay = null; view.radar = null; }
  const cards = await loadState(entry.s || "XX");
  view.ccn = ccn;
  view.card = cards[ccn];
  const yi = year ? view.card.years.indexOf(+year) : -1;
  view.yi = yi >= 0 ? yi : view.card.years.length - 1;
  paintCard();
  window.scrollTo({ top: 0 });
}

// ---------------------------------------------------------------- drawer
function openDrawer(name) {
  const m = store.metrics.metrics.find((x) => x.name === name);
  const { card, yi } = view;
  const s = card.m[name];
  const body = $("#drawer-body");
  body.replaceChildren(
    el("h2", {}, m.label),
    el("p", {}, m.description),
    el("p", { class: "muted" }, m.caveat),
    el("h3", {}, `${titleCase(card.name)}, ${card.years[yi]}`),
    el("p", {}, `${fmt(m, s.v[yi])}${s.f[yi] ? " as filed, outside the plausible range" : ""}`,
      s.p[yi] !== null ? `, ${ordinal(s.p[yi])} percentile among ${(TYPE[card.type] || "hospital").toLowerCase()}s that year.` : "."),
    el("div", { id: "history" }),
    el("h3", {}, "Formula"),
    el("pre", {}, m.sql),
    el("h3", {}, "Inputs"),
    el("dl", {}, ...m.inputs.flatMap((i) => [
      el("dt", {}, el("code", {}, i.name)),
      el("dd", {}, i.description || "From the CMS cost report summary file.", i.sql !== i.name ? el("div", {}, el("code", {}, i.sql)) : null)])),
    el("h3", {}, "Plausible range"),
    el("p", {}, `${fmt(m, m.lo)} to ${fmt(m, m.hi)}. A filed value outside this range is shown, marked, and left out of percentiles and comparisons.`),
    el("h3", {}, "Where the definition lives"),
    el("p", { class: "muted small" },
      `Defined once in an Apache Ossie file (spec ${store.metrics.ossie_version}) and compiled into the data model. The same definition produced every number on this page.`));
  const d = $("#drawer");
  d.hidden = false;
  void d.offsetWidth;            // flush layout so the slide-in transition runs
  d.classList.add("open");
  const chart = echarts.init($("#history"));
  const ok = (i) => s.v[i] !== null && !s.f[i] && !card.partial[i];
  const scale = m.unit === "percent" ? 100 : 1;
  const num = (v) => (v === null || v === undefined ? null : +(v * scale).toFixed(2));
  // The distribution the percentile is measured against: peers of the same type, year by year.
  const peer = ((store.peers[card.type] || {})[name]) || {};
  const q = (k) => card.years.map((y) => (peer[y] ? num(peer[y][k]) : null));
  const p25 = q(0), p50 = q(1), p75 = q(2);
  const hasPeers = p50.some((v) => v !== null);
  const peerName = `${(TYPE[card.type] || "hospital").toLowerCase()}s`;
  const quiet = { symbol: "none", silent: true, tooltip: { show: false } };
  chart.setOption({
    grid: { left: 46, right: 12, top: 30, bottom: 24 },
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 },
      data: hasPeers ? ["This hospital", "Peer median", "Middle half of peers"] : ["This hospital"] },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: card.years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", scale: true, axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [
      // Band from the 25th to the 75th percentile, drawn as a transparent base plus a filled difference.
      { ...quiet, type: "line", stack: "band", data: p25, lineStyle: { opacity: 0 }, name: "band-base" },
      { ...quiet, type: "line", stack: "band", name: "Middle half of peers",
        data: p75.map((v, i) => (v === null || p25[i] === null ? null : +(v - p25[i]).toFixed(2))),
        lineStyle: { opacity: 0 }, areaStyle: { color: css("--muted"), opacity: 0.16 }, itemStyle: { color: css("--muted"), opacity: 0.35 } },
      { type: "line", name: "Peer median", data: p50, symbol: "none",
        lineStyle: { color: css("--muted"), width: 1.5, type: "dashed" }, itemStyle: { color: css("--muted") } },
      { type: "line", name: "This hospital", smooth: false, symbolSize: 6, z: 5,
        data: card.years.map((_, i) => (ok(i) ? num(s.v[i]) : null)),
        lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") },
        markLine: { symbol: "none", silent: true, lineStyle: { color: css("--ink"), type: "dotted", opacity: 0.5 }, label: { show: false },
          data: [{ xAxis: yi }] } },
    ],
  });
  if (hasPeers) $("#history").after(el("p", { class: "muted small" },
    `Dashed line: the median among ${peerName} each year. Shaded band: the middle half of them. The percentile above is this hospital's position in that year's distribution.`));
  view.history = chart;
}
function closeDrawer() {
  const d = $("#drawer");
  if (d.hidden) return;
  d.classList.remove("open");
  setTimeout(() => { if (!d.classList.contains("open")) d.hidden = true; }, 280);
}

// ---------------------------------------------------------------- footer
function renderFooter() {
  const m = store.meta;
  const cr = m.sources["hcris_hosp10/2024"] || {};
  const pf = m.sources["provider/pos_hospital.csv"] || {};
  $("#footer").replaceChildren(
    el("p", {}, "Sources: Medicare hospital cost reports (CMS form 2552-10), the CMS Provider of Services file and the CMS Hospital Change of Ownership file. All are public."),
    el("p", {}, `Cost report data retrieved ${cr.retrieved || "n/a"}; provider file retrieved ${pf.retrieved || "n/a"}. Site built ${m.built}.`),
    el("p", {}, "Values are as filed by each hospital and have not been audited or corrected here."));
}

// ----------------------------------------------------------------- start
function route() {
  closeDrawer();
  const [, ccn, year] = location.hash.split("/");
  if (ccn) renderCard(ccn, year); else { view.ccn = null; renderHome(); }
}

async function start() {
  [store.index, store.metrics, store.meta, store.peers] = await Promise.all(
    ["index", "metrics", "meta", "peers"].map((n) => getJSON(`data/${n}.json`)));
  setupSearch();
  renderFooter();
  $("#drawer-close").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", () => { view.radar && view.radar.resize(); view.history && view.history.resize(); });
  route();
}

start().catch((err) => {
  $("#app").replaceChildren(el("p", {}, "The data files could not be loaded. ", String(err.message || err)));
});
