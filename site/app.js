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
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid);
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

const store = { index: null, metrics: null, meta: null, peers: null, insights: null, states: new Map() };
const view = { ccn: null, card: null, yi: 0, mode: "cmi", charts: [] };

const getJSON = (path) => fetch(path).then((r) => {
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
});
const loadState = (st) => {
  if (!store.states.has(st)) store.states.set(st, getJSON(`data/state/${st}.json`));
  return store.states.get(st);
};

// Names are filed in capitals. Title-case them for reading.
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

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const money = (v, digits) => {
  if (v === null || v === undefined || !isFinite(v)) return "n/a";
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (a >= 1e9) return `${s}$${(a / 1e9).toFixed(digits ?? 1)}B`;
  if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(digits ?? 1)}M`;
  if (a >= 1e3) return `${s}$${Math.round(a / 1e3).toLocaleString()}K`;
  return `${s}$${Math.round(a).toLocaleString()}`;
};
const unitMoney = (v) => (v === null || !isFinite(v) ? "n/a" : v >= 100 ? `$${Math.round(v).toLocaleString()}` : `$${v.toFixed(2)}`);
const pct = (v, d = 0) => (v === null || !isFinite(v) ? "n/a" : `${(v * 100).toFixed(d)}%`);
const signedPct = (v) => (v === null || !isFinite(v) ? "n/a" : `${v > 0 ? "+" : ""}${Math.round(v * 100)}%`);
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
const disposeCharts = () => { view.charts.forEach((c) => c.dispose()); view.charts = []; };

// ------------------------------------------------------------- spend math
// For card year index i, category k: unit cost, peer median, dollar gap, and gap as a share of peer median.
// "bad" is the dollar amount on the unfavorable side: spend above peers, or reinvestment below them.
function spendAt(card, k, i, mode) {
  const cat = store.metrics.spend_categories.find((c) => c.key === k);
  const s = card.spend, c = s[k];
  const denom = s[cat.denom][i], cost = c.cost[i], peer = c.peer[mode][i];
  if (!c.ok[i] || !denom || cost === null || peer === null) return null;
  const unit = cost / denom;
  const gap = (unit - peer) * denom;
  const gapPct = unit / peer - 1;
  const sign = cat.direction === "higher" ? -1 : 1;
  const m = store.metrics.method;
  const extreme = gapPct < m.extreme_low || gapPct > m.extreme_high;
  return { cat, unit, peer, gap, gapPct, bad: sign * gap, badPct: sign * gapPct, denom, npr: s.net_patient_revenue[i], extreme };
}
function trendAt(card, k, i, mode) {
  const now = spendAt(card, k, i, mode);
  const j = card.years.indexOf(card.years[i] - 3);
  if (!now || j < 0) return null;
  const then = spendAt(card, k, j, mode);
  if (!then) return null;
  return { then, now, change: now.badPct - then.badPct, fromYear: card.years[j] };
}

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
  disposeCharts();
  const ins = store.insights, cats = store.metrics.spend_categories;
  const c = (k) => ins.categories[k];
  const label = (k) => cats.find((x) => x.key === k).label;
  const spendKeys = ["supplies", "drugs", "blood", "linen"];
  const totalAbove = spendKeys.reduce((a, k) => a + (c(k).gap_dollars || 0), 0);

  const findings = spendKeys.map((k) => {
    const x = c(k);
    return el("div", { class: "finding" },
      el("h3", {}, label(k)),
      el("p", {},
        `${x.above_15.toLocaleString()} of ${x.hospitals.toLocaleString()} general acute hospitals spent at least 15% more than their closest peers in ${ins.year}, `,
        `${money(x.gap_dollars)} above the peer medians in total. `,
        x.closed_share !== null ? `Of hospitals that were that far above peers, ${pct(x.closed_share)} were back within 5% of them three years later.` : ""),
      x.recent_turnarounds.length ? el("ul", { class: "turns" }, ...x.recent_turnarounds.slice(0, 3).map((t) =>
        el("li", {}, el("a", { href: `#/${t.ccn}/${t.to_year}` }, titleCase(t.name)), ` (${t.state}): `,
          `${signedPct(t.gap_from)} against peers in ${t.from_year}, ${signedPct(t.gap_to)} by ${t.to_year}, `,
          `about ${money(t.dollars_saved)} a year at current volume.`))) : null);
  });
  const eq = c("equipment");

  const random = () => {
    const pool = store.index.filter((h) => !h.x && h.t === "STH" && h.y >= 2022);
    location.hash = `#/${pool[Math.floor(Math.random() * pool.length)].c}`;
  };

  $("#app").replaceChildren(el("section", { class: "intro" },
    el("p", { class: "eyebrow" }, "Hospital supply spend, benchmarked"),
    el("h1", {}, `Hospitals that outspend their closest peers on supplies, drugs, blood and linen did so by ${money(totalAbove)} in ${ins.year}`),
    el("p", { class: "lede" },
      "Every hospital that takes Medicare files a cost report. This site compares each hospital's supply spend with the 25 hospitals most like it in size, teaching, outpatient mix, payer mix, setting and case mix, ",
      "and puts the difference in dollars and in points of margin."),
    el("p", { class: "lede" },
      "Some of that gap is waste and some is mission: a transplant or cancer program spends more for reasons a cost report cannot see. Each card shows where to look, how big it is, whether it is getting better, and which comparable hospitals closed a gap like it."),
    el("div", { class: "try" },
      el("button", { class: "pill", type: "button", onclick: random }, "Show a random hospital"),
      el("a", { class: "pill", href: "#/080001" }, "ChristianaCare"),
      el("a", { class: "pill", href: "#/340047" }, "North Carolina Baptist")),
    el("h2", {}, "Supply cost per hospital stay, 2011 onward"),
    el("div", { id: "trend", class: "panel chart" }),
    el("p", { class: "muted small" }, "Median spend per adjusted discharge across general acute hospitals, in dollars of each year. Not adjusted for inflation."),
    el("h2", {}, "Where the gaps are, and who closed them"),
    el("div", { class: "findings" }, ...findings),
    el("h2", {}, "Equipment"),
    el("p", {},
      `Median equipment purchases fell from ${pct(eq.trend_median_unit["2011"], 1)} of the opening equipment balance in 2011 to ${pct(eq.trend_median_unit[String(ins.year)], 1)} in ${ins.year}. `,
      `${eq.above_15.toLocaleString()} general acute hospitals reinvested at least 15% less than their peers, ${money(eq.gap_dollars)} of purchases below the peer medians in total.`),
    el("h2", {}, "How to read the numbers"),
    el("p", {}, "Figures are as each hospital filed them on its Medicare cost report, in nominal dollars. A gap is a starting point for a question, not proof of waste."),
    el("p", {}, "Drug spend includes outpatient infusion and oncology, which inpatient case mix does not capture. Hospitals with large programs of that kind will look high on drugs.")));

  const chart = echarts.init($("#trend"));
  view.charts.push(chart);
  const years = Object.keys(c("supplies").trend_median_unit);
  const palette = [css("--accent"), css("--twin"), css("--good"), css("--muted")];
  chart.setOption({
    grid: { left: 54, right: 160, top: 16, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: (v) => unitMoney(v) },
    xAxis: { type: "category", data: years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `$${v}` }, splitLine: { lineStyle: { color: css("--line") } } },
    series: ["supplies", "drugs", "blood"].map((k, i) => ({
      type: "line", name: label(k), symbolSize: 5,
      data: years.map((y) => c(k).trend_median_unit[y] ?? null),
      lineStyle: { width: 2.5, color: palette[i] }, itemStyle: { color: palette[i] },
      endLabel: { show: true, formatter: label(k), color: palette[i], fontWeight: 600 },
    })),
  });
}

// ------------------------------------------------------------------ card
function spendRow(card, cat, i, mode) {
  const s = spendAt(card, cat.key, i, mode);
  const tr = trendAt(card, cat.key, i, mode);
  const row = el("button", { class: "srow", type: "button", onclick: () => openSpendDrawer(cat.key) });
  if (!s) {
    row.append(el("div", { class: "slabel" }, cat.label, el("div", { class: "basis" }, cat.unit)),
      el("div", { class: "muted small sna" }, cat.key === "blood" ? "Not reported on its own line." : "Not reported, or outside the plausible range this year."));
    return row;
  }
  const isRate = cat.rate;
  if (s.extreme) {
    row.append(el("div", { class: "slabel" }, cat.label, el("div", { class: "basis" }, cat.unit)),
      el("div", { class: "sval" }, isRate ? pct(s.unit, 1) : unitMoney(s.unit),
        el("div", { class: "basis" }, "peers ", isRate ? pct(s.peer, 1) : unitMoney(s.peer))),
      el("div", { class: "muted small sna2" },
        `${signedPct(s.gapPct)} against peers. A gap this large usually means the cost is booked on another line or in a related entity, so it is left out of the totals.`));
    return row;
  }
  const good = s.bad <= 0;
  const width = Math.min(Math.abs(s.gapPct), 1) * 50;
  const bar = el("div", { class: "gapbar" },
    el("div", { class: "axis" }),
    el("div", { class: `fill ${good ? "good" : "bad"}`,
      style: s.gapPct >= 0 ? `left:50%;width:${width}%` : `left:${50 - width}%;width:${width}%` }));
  let badge = null;
  if (tr) {
    const dir = tr.change < -0.05 ? "better" : tr.change > 0.05 ? "worse" : "flat";
    const word = { better: "improving", worse: "slipping", flat: "holding" }[dir];
    badge = el("span", { class: `badge ${dir}`, title: `Gap against peers in ${tr.fromYear}: ${signedPct(tr.then.gapPct)}` },
      `${word} since ${tr.fromYear}`);
  }
  row.append(
    el("div", { class: "slabel" }, cat.label, el("div", { class: "basis" }, cat.unit)),
    el("div", { class: "sval" }, isRate ? pct(s.unit, 1) : unitMoney(s.unit),
      el("div", { class: "basis" }, "peers ", isRate ? pct(s.peer, 1) : unitMoney(s.peer))),
    bar,
    el("div", { class: `sgap ${good ? "good" : "bad"}` }, signedPct(s.gapPct),
      el("div", { class: "basis" }, isRate ? `${money(Math.abs(s.gap))} ${s.gap < 0 ? "less" : "more"} bought` : `${money(Math.abs(s.gap))} ${s.gap > 0 ? "more" : "less"} a year`)),
    el("div", { class: "strend" }, badge));
  return row;
}

function summary(card, i, mode) {
  const cats = store.metrics.spend_categories.filter((c) => c.direction === "lower");
  const rows = cats.map((c) => spendAt(card, c.key, i, mode)).filter((r) => r && !r.extreme);
  if (!rows.length) return null;
  const over = rows.filter((r) => r.gap > 0);
  const totalOver = over.reduce((a, r) => a + r.gap, 0);
  const npr = rows[0].npr;
  const eqRaw = spendAt(card, "equipment", i, mode);
  const eq = eqRaw && !eqRaw.extreme ? eqRaw : null;
  const worst = [...rows].sort((a, b) => b.gap - a.gap)[0];
  const parts = [];
  if (totalOver > 0) {
    parts.push(el("p", { class: "headline" },
      `Spends ${money(totalOver)} a year more than its peers would on ${over.map((r) => r.cat.label.toLowerCase()).join(", ")}.`));
    if (npr > 0) parts.push(el("p", {},
      `Matching the peer median on those lines would be worth about ${(100 * totalOver / npr).toFixed(1)} points of margin on ${money(npr)} of net patient revenue. `,
      `The largest is ${worst.cat.label.toLowerCase()}, ${signedPct(worst.gapPct)} against peers.`));
  } else {
    parts.push(el("p", { class: "headline" }, "Spends at or below its peers on every supply line it reports."));
  }
  if (eq && eq.bad > 0) parts.push(el("p", {},
    `It also bought ${money(-eq.gap)} less equipment than its peers would have, relative to its opening equipment balance.`));
  return el("div", { class: "summary" }, ...parts);
}

function turnaroundPanel(card, i, mode) {
  if (!card.turnaround || mode !== card.peers?.mode || card.years[i] !== card.turnaround[Object.keys(card.turnaround)[0]].year) return null;
  const items = Object.entries(card.turnaround)
    .map(([k, t]) => ({ k, t, s: spendAt(card, k, i, mode) }))
    .filter(({ s }) => s && !s.extreme && s.badPct >= store.metrics.method.above)
    .sort((a, b) => b.s.bad - a.s.bad);
  if (!items.length) return null;
  const { k, t, s } = items[0];
  const cat = s.cat;
  return el("section", {},
    el("h2", {}, `Who closed a gap like this on ${cat.label.toLowerCase()}`),
    el("p", { class: "context" },
      `Among the ${t.n} hospitals most like this one that were once ${pct(store.metrics.method.above)} or more above their own peers on ${cat.label.toLowerCase()}, `,
      `${t.closed} were back within ${pct(store.metrics.method.closed)} of peers three years later.`),
    t.examples.length ? el("div", { class: "panel" }, ...t.examples.map((e) => el("div", { class: "twin" },
      el("div", { class: "grow" },
        el("a", { href: `#/${e.ccn}/${e.to_year}` }, titleCase(e.name)),
        el("div", { class: "meta" },
          `${e.state} · ${unitMoney(e.unit_from)} ${cat.unit} in ${e.from_year} (${signedPct(e.gap_from)} against peers), `,
          `${unitMoney(e.unit_to)} in ${e.to_year} (${signedPct(e.gap_to)})`))))) : null,
    el("p", { class: "muted small" },
      "These are hospitals to call or study, not proof of what they did. A cost report shows the result, not the method."));
}

function peersPanel(card, i) {
  if (!card.peers || card.peers.year !== card.years[i]) return null;
  const list = card.peers.list;
  const shown = el("div", {}, ...list.slice(0, 8).map(peerLine));
  const more = list.length > 8 ? el("button", { class: "pill small", type: "button", onclick: (e) => {
    shown.append(...list.slice(8).map(peerLine)); e.target.remove();
  } }, `Show all ${list.length}`) : null;
  return el("section", {},
    el("h2", {}, "The peers"),
    el("p", { class: "context" },
      `The ${list.length} hospitals of the same type most like this one in ${card.peers.year} on ${store.metrics.method.structure.join(", ")}`,
      card.peers.mode === "cmi" ? ", and case mix." : ".",
      " They are matched on what a hospital cannot easily change, never on the spending being compared."),
    el("div", { class: "panel" }, shown, more));
}
function peerLine(p) {
  return el("div", { class: "twin" }, el("div", { class: "grow" },
    el("a", { href: `#/${p.ccn}` }, titleCase(p.name)),
    el("div", { class: "meta" }, `${p.state} · ${Math.round(p.beds)} beds${p.cmi ? ` · case mix ${p.cmi.toFixed(2)}` : ""}`)));
}

function contextRow(m, card, yi) {
  const s = card.m[m.name], v = s.v[yi], p = s.p[yi], flagged = s.f[yi];
  const strip = el("div", { class: "strip", title: p === null ? "" : `${ordinal(p)} percentile among peers` },
    el("div", { class: "track" }), el("div", { class: "mid" }));
  if (p === null) strip.append(el("span", { class: "none" }, flagged ? "outside plausible range" : v === null ? "" : "too few peers"));
  else strip.append(el("div", { class: "dot", style: `left:${p}%` }));
  return el("div", { class: "row" },
    el("div", {},
      el("button", { class: "name", type: "button", onclick: () => openDrawer(m.name) }, m.label),
      m.basis ? el("div", { class: "basis" }, m.basis) : null),
    el("div", { class: `val${flagged ? " flagged" : ""}${v === null ? " none" : ""}` }, v === null ? "n/a" : fmt(m, v), flagged ? " *" : ""),
    strip);
}

function paintCard() {
  disposeCharts();
  const { card, yi } = view;
  const mode = card.type === "STH" ? view.mode : "basic";
  const head = [
    el("h1", {}, titleCase(card.name)),
    el("p", { class: "facts" },
      `${titleCase(card.city || "")}, ${card.state} · ${TYPE[card.type] || card.type} · ${card.beds ? Math.round(card.beds) + " beds" : "beds not reported"}`,
      card.spend.cmi_index[yi] ? ` · case mix ${card.spend.cmi_index[yi].toFixed(2)}` : "",
      card.system ? ` · ${titleCase(card.system)}` : ""),
  ];
  if (card.exit.type !== "active" && card.exit.type !== "unknown") {
    head.push(el("p", { class: "notice" }, `This hospital left Medicare on ${card.exit.date}. It ${EXIT[card.exit.type] || "left"}.`));
  }
  const controls = el("div", { class: "yearbar" },
    el("label", { for: "year" }, "Year"),
    el("input", { id: "year", type: "range", min: 0, max: card.years.length - 1, value: yi, step: 1,
      oninput: (e) => { view.yi = +e.target.value; paintCard(); } }),
    el("output", {}, String(card.years[yi])),
    card.type === "STH" ? el("div", { class: "seg", role: "group", "aria-label": "Peer matching" },
      ...[["cmi", "Peers matched on case mix"], ["basic", "Size and setting only"]].map(([m, lbl]) =>
        el("button", { type: "button", "aria-pressed": view.mode === m ? "true" : "false", onclick: () => { view.mode = m; paintCard(); } }, lbl))) : null,
    el("span", { class: "muted small" }, `Fiscal year ending ${card.fy_end[yi]}${card.partial[yi] ? ". Short reporting period." : ""}`));

  const cats = store.metrics.spend_categories;
  const anySpend = cats.some((c) => spendAt(card, c.key, yi, mode));
  const spendSection = anySpend ? el("section", {},
    el("h2", {}, "Supply spend against peers"),
    summary(card, yi, mode),
    el("div", { class: "panel spend" },
      el("div", { class: "shead" }, el("span", {}, ""), el("span", {}, "This hospital"), el("span", { class: "c" }, "Less than peers · More than peers"), el("span", {}, "Gap"), el("span", {}, "")),
      ...cats.map((c) => spendRow(card, c, yi, mode))),
    el("p", { class: "muted small" }, "Select a line to see its history against the peer median. Green means the favorable side: spending less, or reinvesting more.")) :
    el("section", {}, el("h2", {}, "Supply spend against peers"),
      el("p", { class: "context muted" }, card.type === "STH" || card.type === "CAH"
        ? "No benchmark for this year. Peers need a full-year report with beds, teaching, outpatient and payer mix filed."
        : "Benchmarks cover general acute and critical access hospitals only."));

  const groups = store.metrics.groups.map((g) => {
    const ms = store.metrics.metrics.filter((m) => m.group === g);
    return [el("h3", {}, g), ...ms.map((m) => contextRow(m, card, yi))];
  });

  $("#app").replaceChildren(...head, controls, spendSection,
    turnaroundPanel(card, yi, mode) || "",
    peersPanel(card, yi) || "",
    el("section", {},
      el("h2", {}, "Context"),
      el("p", { class: "context muted" }, "Where this hospital sits among all hospitals of its type that year. These explain a gap; they are not scored."),
      el("details", { class: "panel rows" }, el("summary", {}, "Show all measures"), ...groups.flat())));
}

async function renderCard(ccn, year) {
  const entry = store.index.find((h) => h.c === ccn);
  if (!entry) { $("#app").replaceChildren(el("p", {}, "No hospital with that number.")); return; }
  const cards = await loadState(entry.s || "XX");
  view.ccn = ccn;
  view.card = cards[ccn];
  const yi = year ? view.card.years.indexOf(+year) : -1;
  view.yi = yi >= 0 ? yi : view.card.years.length - 1;
  paintCard();
  window.scrollTo({ top: 0 });
}

// ---------------------------------------------------------------- drawers
function showDrawer(children, chartFn) {
  const body = $("#drawer-body");
  body.replaceChildren(...children);
  const d = $("#drawer");
  d.hidden = false;
  void d.offsetWidth;
  d.classList.add("open");
  chartFn();
}

function lineChart(node, years, series, yi, fmtY) {
  const chart = echarts.init(node);
  view.charts.push(chart);
  chart.setOption({
    grid: { left: 54, right: 12, top: 30, bottom: 24 },
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 } },
    tooltip: { trigger: "axis", valueFormatter: fmtY },
    xAxis: { type: "category", data: years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", scale: true, axisLabel: { color: css("--muted"), formatter: fmtY }, splitLine: { lineStyle: { color: css("--line") } } },
    series: series.map((s, n) => n === 0 ? { ...s, markLine: { symbol: "none", silent: true, label: { show: false },
      lineStyle: { color: css("--ink"), type: "dotted", opacity: 0.5 }, data: [{ xAxis: yi }] } } : s),
  });
}

function openSpendDrawer(k) {
  const { card, yi } = view;
  const mode = card.type === "STH" ? view.mode : "basic";
  const cat = store.metrics.spend_categories.find((c) => c.key === k);
  const s = spendAt(card, k, yi, mode);
  const units = card.years.map((_, i) => { const x = spendAt(card, k, i, mode); return x ? +x.unit.toFixed(4) : null; });
  const peers = card.years.map((_, i) => { const x = spendAt(card, k, i, mode); return x ? +x.peer.toFixed(4) : null; });
  const fmtY = cat.rate ? (v) => pct(v, 1) : (v) => unitMoney(v);
  showDrawer([
    el("h2", {}, cat.label),
    el("p", {}, `Spend ${cat.unit}, against the median of the hospital's peers each year.`),
    s ? el("p", {}, `${card.years[yi]}: ${cat.rate ? pct(s.unit, 1) : unitMoney(s.unit)} against ${cat.rate ? pct(s.peer, 1) : unitMoney(s.peer)} for peers, ${signedPct(s.gapPct)}.`) : null,
    el("div", { id: "history" }),
    el("h3", {}, "Source"),
    el("p", { class: "muted" }, cat.note),
    el("h3", {}, "Method"),
    el("p", { class: "muted small" },
      `Peers are the ${store.metrics.method.k_peers} hospitals of the same type and year most like this one on ${store.metrics.method.structure.join(", ")}`,
      mode === "cmi" ? ", and an estimated case mix index built from Medicare inpatient discharges by DRG." : ".",
      " The gap is the difference between this hospital's unit cost and the peers' median, times this hospital's volume. Values outside each year's 1st to 99th percentile are left out."),
  ], () => lineChart($("#history"), card.years, [
    { type: "line", name: "This hospital", data: units, symbolSize: 6, z: 5, lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") } },
    { type: "line", name: "Peer median", data: peers, symbolSize: 4, lineStyle: { color: css("--twin"), width: 2, type: "dashed" }, itemStyle: { color: css("--twin") } },
  ], yi, fmtY));
}

function openDrawer(name) {
  const m = store.metrics.metrics.find((x) => x.name === name);
  const { card, yi } = view;
  const s = card.m[name];
  const scale = m.unit === "percent" ? 100 : 1;
  const num = (v) => (v === null || v === undefined ? null : +(v * scale).toFixed(2));
  const peer = ((store.peers[card.type] || {})[name]) || {};
  const q = (k) => card.years.map((y) => (peer[y] ? num(peer[y][k]) : null));
  const p25 = q(0), p50 = q(1), p75 = q(2);
  const ok = (i) => s.v[i] !== null && !s.f[i] && !card.partial[i];
  const quiet = { symbol: "none", silent: true, tooltip: { show: false } };
  showDrawer([
    el("h2", {}, m.label),
    el("p", {}, m.description),
    el("p", { class: "muted" }, m.caveat),
    el("p", {}, `${card.years[yi]}: ${fmt(m, s.v[yi])}${s.p[yi] !== null ? `, ${ordinal(s.p[yi])} percentile among ${(TYPE[card.type] || "hospital").toLowerCase()}s.` : "."}`),
    el("div", { id: "history" }),
    el("p", { class: "muted small" }, "Dashed line: the median for hospitals of this type each year. Shaded band: the middle half of them."),
    el("h3", {}, "Formula"),
    el("pre", {}, m.sql),
    el("h3", {}, "Inputs"),
    el("dl", {}, ...m.inputs.flatMap((i) => [el("dt", {}, el("code", {}, i.name)), el("dd", {}, i.description || "From the CMS cost report summary file.")])),
    el("p", { class: "muted small" }, `Defined once in an Apache Ossie file (spec ${store.metrics.ossie_version}) and compiled into the data model.`),
  ], () => lineChart($("#history"), card.years, [
    { type: "line", name: "This hospital", data: card.years.map((_, i) => (ok(i) ? num(s.v[i]) : null)), symbolSize: 6, z: 5,
      lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") } },
    { ...quiet, type: "line", stack: "band", data: p25, lineStyle: { opacity: 0 }, name: "band-base" },
    { ...quiet, type: "line", stack: "band", name: "Middle half",
      data: p75.map((v, i) => (v === null || p25[i] === null ? null : +(v - p25[i]).toFixed(2))),
      lineStyle: { opacity: 0 }, areaStyle: { color: css("--muted"), opacity: 0.16 }, itemStyle: { color: css("--muted"), opacity: 0.35 } },
    { type: "line", name: "Median", data: p50, symbol: "none", lineStyle: { color: css("--muted"), width: 1.5, type: "dashed" }, itemStyle: { color: css("--muted") } },
  ], yi, (v) => (m.unit === "percent" ? `${v}%` : m.unit === "dollars" ? `$${v}` : `${v}`)));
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
  $("#footer").replaceChildren(
    el("p", {}, "Sources: Medicare hospital cost reports (CMS form 2552-10); Medicare inpatient discharges by hospital and DRG; the CMS Provider of Services file. All public."),
    el("p", {}, `Cost report data retrieved ${cr.retrieved || "n/a"}. Site built ${m.built}. Values are as filed and have not been audited or corrected here.`));
}

// ----------------------------------------------------------------- start
function route() {
  closeDrawer();
  const [, ccn, year] = location.hash.split("/");
  if (ccn) renderCard(ccn, year); else { view.ccn = null; renderHome(); }
}

async function start() {
  [store.index, store.metrics, store.meta, store.peers, store.insights] = await Promise.all(
    ["index", "metrics", "meta", "peers", "insights"].map((n) => getJSON(`data/${n}.json`)));
  setupSearch();
  renderFooter();
  $("#drawer-close").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", () => view.charts.forEach((c) => c.resize()));
  route();
}

start().catch((err) => {
  $("#app").replaceChildren(el("p", {}, "The data files could not be loaded. ", String(err.message || err)));
});
