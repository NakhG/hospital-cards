// Health systems: how far each system's hospitals spread on supply and drug spend against peers,
// and what bringing each to the system's own best quartile is worth.
// Data: site/data/squeeze/{systems,hospitals,summary}.json from export/export_squeeze.py.
import { el, css, money, pct, signedPct, titleCase, orgName, chart, scenario, labelWidth } from "../lib.js";
import { loadSqueeze, sliders } from "./squeeze-ui.js";
import { verdict, VERDICTS, turnsNegative } from "./squeeze-math.js";

export default {
  path: "systems",
  nav: "Systems",
  async render(app, params) {
    const sq = await loadSqueeze();
    if (params[0]) return renderSystem(app, sq, decodeURIComponent(params[0]));
    return renderLanding(app, sq);
  },
};

const ownerOf = (rows) => {
  const c = {};
  for (const r of rows) if (r.own) c[r.own] = (c[r.own] || 0) + 1;
  const top = Object.entries(c).sort((p, q) => q[1] - p[1])[0];
  return top ? top[0] : null;
};
const turnNeg = (rows, a) => rows.filter((r) => turnsNegative(verdict(r, a).v)).length;

const SYS_SORTS = {
  per: ["Per benchmarked hospital", (s) => s.per_hospital],
  spread: ["Spread", (s) => s.spread],
  total: ["Total", (s) => s.standardization],
};
let sysSort = "per";

// What AHRQ's system definitions and ownership add (summary.ownership, export_squeeze.py).
function ownershipNote(o) {
  if (!o || !o.spread_all) return null;
  const L = o.level, T = o.spread_by_type, pts = (v) => Math.round(v * 100);
  const lv = (k) => (L[k] ? signedPct(L[k].median_gap) : "n/a");
  const sp = (k) => (T[k] ? `${pts(T[k].real)} against ${pts(T[k].random)}` : null);
  return el("p", { class: "lede" },
    `AHRQ's Compendium of U.S. Health Systems draws system lines independently of the cost report, and with its ${o.spread_all.systems} systems the result is the same: ${pts(o.spread_all.real)} points against ${pts(o.spread_all.random)} by chance. `,
    `Ownership changes how much hospitals spend. The median hospital in an investor-owned system sits ${lv("Investor-owned")} against its peers, in a Catholic system ${lv("Catholic nonprofit")}, in a secular nonprofit system ${lv("Nonprofit")} and in a public system ${lv("Public")}. `,
    `It barely changes how evenly: inside each type, sister hospitals spread almost as widely as random hospitals of that type (investor-owned ${sp("Investor-owned")}, secular nonprofit ${sp("Nonprofit")}, Catholic ${sp("Catholic nonprofit")}). `,
    `Of ${o.home_office_hospitals.toLocaleString()} hospitals grouped here by cost-report home office, ${o.home_office_agree.toLocaleString()} sit in the same AHRQ system as the rest of their group. AHRQ's ownership codes agree with the cost report's type of control for 99% of hospitals.`);
}

function renderLanding(app, sq) {
  const { summary, systems, byCcn } = sq;
  const S = summary.systems, T = summary.system_test;
  const pts = (v) => Math.round(v * 100);
  const body = el("tbody");
  const seg = el("div", { class: "seg", role: "group", "aria-label": "Sort systems" });
  const paintSeg = () => seg.replaceChildren(...Object.entries(SYS_SORTS).map(([k, [lbl]]) =>
    el("button", { type: "button", "aria-pressed": sysSort === k ? "true" : "false", onclick: () => { sysSort = k; paintSeg(); paint(); } }, lbl)));
  const paint = () => {
    const a = scenario.values;
    const key = SYS_SORTS[sysSort][1];
    body.replaceChildren(...[...systems].sort((p, q) => key(q) - key(p) || p.num.localeCompare(q.num)).map((s) => {
      const rows = s.hospitals.map((c) => byCcn.get(c)).filter(Boolean);
      return el("tr", {},
        el("td", {}, el("a", { href: `#/systems/${s.num}` }, orgName(s.name))),
        el("td", { class: "num" }, `${s.n_benchmarked} of ${s.n_hospitals}`),
        el("td", { class: "num" + (sysSort === "spread" ? " strong" : "") }, `${pts(s.spread)} pts`, el("div", { class: "meta" }, `${signedPct(s.q25)} to ${signedPct(s.q75)}`)),
        el("td", { class: "num" + (sysSort === "per" ? " strong" : "") }, money(s.per_hospital)),
        el("td", { class: "num" + (sysSort === "total" ? " strong" : "") }, money(s.standardization)),
        el("td", {}, ownerOf(rows) || el("span", { class: "muted" }, "n/a")),
        el("td", {}, el("a", { href: `#/${s.benchmark.ccn}` }, titleCase(s.benchmark.name))),
        el("td", {}, s.one_hospital
          ? [el("span", { class: "vtag short" }, "Mostly one hospital"), el("div", { class: "meta" }, `largest single hospital ${pts(s.top_share)}% of the dollars`)]
          : [el("span", { class: "vtag absorbs" }, "Across the system"), el("div", { class: "meta" }, `largest single hospital ${pts(s.top_share)}% of the dollars`)]),
        el("td", { class: "num" }, String(turnNeg(rows, a))));
    }));
  };
  paintSeg();
  paint();
  const nullChart = el("div", { class: "panel chart null" });
  const top = [...systems].filter((s) => !s.one_hospital).sort((p, q) => q.standardization - p.standardization).slice(0, 20);
  const stripChart = el("div", { class: "panel chart", style: `height:${top.length * 26 + 70}px` });
  requestAnimationFrame(() => { drawNull(nullChart, T); drawStrips(stripChart, top, byCcn); });
  app.replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Health systems"),
      el("h1", {}, "On total supply and drug spend, a health system's hospitals are barely more alike than random groups of hospitals"),
      el("p", { class: "use" }, el("strong", {}, "Use this to "), "see whether a system buys like one operation, and which of its own hospitals the others should copy."),
      el("p", { class: "deck" }, `Each hospital's supply and drug spend is measured against the 25 hospitals most like it. In ${T.systems} systems with five or more such hospitals, the middle half of a system's hospitals sits a median ${pts(T.combined.real)} percentage points apart. `,
        `Shuffle the same hospitals into random groups of the same sizes and the figure is ${pts(T.combined.random)}.`)),
    el("h2", {}, "Real systems against random groups of the same hospitals"),
    nullChart,
    el("p", { class: "muted small" }, `Each bar counts random regroupings, out of ${T.draws}, by the median spread they produce. Real systems are tighter than ${pct(1 - T.combined.share_random_as_tight)} of them: the difference is real, and small.`),
    el("details", { class: "benchwrap" }, el("summary", {}, "More on the test"),
      el("div", { class: "method" },
        el("p", {}, "Peers are the 25 hospitals most like each one in size, teaching, patient mix and case mix (for drugs, also in the same region with the same transplant and 340B status), with the same kind of specialty programs, such as cancer, cardiac surgery, burn and trauma care."),
        el("p", {}, `Line by line, systems do show a house style: supplies ${pts(T.supplies.real)} points against ${pts(T.supplies.random)} by chance, drugs ${pts(T.drugs.real)} against ${pts(T.drugs.random)}. A system's position on drugs says little about its position on supplies, so on total dollars most of that house style washes out.`),
        el("p", {}, "Among hospitals with close peers, no transplant program and no major teaching program (56 systems, 2024) the spread is 32 points against 37: systems pull their hospitals a little closer, and leave them far apart."),
        ownershipNote(summary.ownership))),
    el("h2", {}, `Inside the ${top.length} systems with the most dollars at stake`),
    stripChart,
    el("p", { class: "muted small" }, "Each dot is one hospital's supply and drug spend against its 25 closest peers; click one for its card. The blue tick is the system's leanest quarter, the level its own better hospitals already reach. Systems where one hospital carries half or more of the dollars are left off the chart."),
    el("p", { class: "lede" }, `Bringing every hospital to its own system's leanest quarter is worth ${money(S.standardization_total)} a year. `,
      "Each system already owns a hospital near that level, on the same contracts and in the same company, and because peers share specialty programs a flagship is compared with other flagships. These are places to look, not proof of waste."),
    el("h2", {}, "Every system"),
    el("div", { class: "screenbar" }, el("p", { class: "muted small" }, "Sort by dollars to leanest quarter per benchmarked hospital, by spread, or by total. Spreads in systems with few hospitals rest on few points; the count is in the second column. Where one hospital carries half or more of the dollars, the opportunity is that hospital, often a flagship with a specialty program, not the system."), seg),
    el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "System"), el("th", { class: "num" }, "Benchmarked"), el("th", { class: "num" }, "Spread, middle half"),
        el("th", { class: "num" }, "To leanest quarter, per hospital"), el("th", { class: "num" }, "To leanest quarter, total"),
        el("th", {}, "Owner (AHRQ)"), el("th", {}, "Hospital nearest leanest quarter"), el("th", {}, "Where the dollars come from"), el("th", { class: "num" }, "Go below zero if costs rise and Medicaid is cut (settings below)"))),
      body)),
    el("p", { class: "muted small" }, `Systems are grouped by the home office number on each hospital's ${summary.data_year} cost report. Hospitals whose supply or drug gap is outside the plausible range are left out. The last column counts hospitals above zero on patient care today that would go below it if supply and drug prices rise and Medicaid is cut by the amounts set below.`),
    sliders(summary, paint, { compact: true }));
}

// Histogram of the random regroupings' median spread, with the real systems' spread marked.
function drawNull(node, T) {
  const sims = T.combined.sims || [];
  if (!sims.length) return;
  const w = 0.25;   // bin width in points
  const pts = sims.map((x) => x * 100);
  const lo = Math.floor(Math.min(...pts, T.combined.real * 100) - 0.5), hi = Math.ceil(Math.max(...pts) + 0.5);
  const bins = [];
  for (let x = lo; x < hi + 1e-9; x += w) bins.push([+(x + w / 2).toFixed(3), 0]);
  for (const p of pts) bins[Math.min(bins.length - 1, Math.floor((p - lo) / w))][1]++;
  const real = T.combined.real * 100, rand = T.combined.random * 100;
  chart(node).setOption({
    grid: { left: 44, right: 24, top: 40, bottom: 44 },
    tooltip: { trigger: "item", formatter: (p) => `${p.value[1]} of ${sims.length} random regroupings: ${(p.value[0] - w / 2).toFixed(2)} to ${(p.value[0] + w / 2).toFixed(2)} points` },
    xAxis: { type: "value", min: lo, max: hi, interval: 2, name: "Median spread of the middle half, percentage points", nameLocation: "middle", nameGap: 28,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } }, splitLine: { show: false } },
    yAxis: { type: "value", axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "bar", barWidth: "92%", data: bins, itemStyle: { color: css("--track"), borderRadius: [3, 3, 0, 0] },
      emphasis: { itemStyle: { color: css("--muted") } },
      markLine: { symbol: "none", silent: true, data: [
        { xAxis: real, lineStyle: { color: css("--accent"), width: 2.5 }, label: { formatter: `Real systems: ${real.toFixed(0)} points`, color: css("--ink"), fontWeight: 600, position: "end" } },
        { xAxis: rand, lineStyle: { color: css("--muted"), width: 1.5, type: "dashed" }, label: { formatter: `Random: ${rand.toFixed(0)}`, color: css("--muted"), position: "end" } }] } }],
  });
}

// One row per system: every benchmarked hospital as a dot, the leanest quarter as a tick.
function drawStrips(node, top, byCcn) {
  const names = top.map((s) => orgName(s.name));
  const dots = [], ticks = [];
  top.forEach((s, i) => {
    for (const c of s.hospitals) {
      const r = byCcn.get(c);
      if (r && r.gap_pct != null) dots.push({ value: [Math.max(-50, Math.min(150, r.gap_pct * 100)), i], name: titleCase(r.name), ccn: r.ccn, sys: names[i] });
    }
    ticks.push({ value: [s.q25 * 100, i], sys: names[i], money: s.standardization });
  });
  const c = chart(node);
  c.setOption({
    grid: { left: labelWidth(node, 190), right: 16, top: 36, bottom: 40 },
    tooltip: { trigger: "item", formatter: (p) => p.seriesIndex === 0
      ? `${p.data.name}<br>${p.data.sys}: ${p.data.value[0] > 0 ? "+" : ""}${Math.round(p.data.value[0])}% against peers`
      : `${p.data.sys}: leanest quarter ${p.data.value[0] > 0 ? "+" : ""}${Math.round(p.data.value[0])}%; bringing the rest there is worth ${money(p.data.money)} a year` },
    xAxis: { type: "value", min: -50, max: 150, interval: 50, name: "Supply and drug spend against closest peers, %", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), formatter: (v) => (v < 0 ? `−${-v}%` : `${v > 0 ? "+" : ""}${v}%`) },
      splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: labelWidth(node, 190) - 14, overflow: "truncate" } },
    series: [
      { type: "scatter", name: "One hospital", data: dots, symbolSize: 8, itemStyle: { color: css("--muted"), opacity: 0.55, borderColor: css("--panel"), borderWidth: 1 } },
      { type: "scatter", name: "System's leanest quarter", data: ticks, symbol: "rect", symbolSize: [3, 18], itemStyle: { color: css("--accent") }, z: 3 },
    ],
    legend: { top: 4, right: 20, textStyle: { color: css("--muted") } },
  });
  c.on("click", (p) => { if (p.seriesIndex === 0) location.hash = `#/${p.data.ccn}`; });
}

function renderSystem(app, sq, num) {
  const { summary, systems, rows: all } = sq;
  const s = systems.find((x) => x.num === num);
  const members = all.filter((r) => r.sys === num);
  if (!members.length) { app.replaceChildren(el("p", {}, "No system with that home office number. ", el("a", { href: "#/systems" }, "All systems"))); return; }
  const name = orgName(members[0].sys_name || num);
  const ranked = [...members].sort((p, q) => (q.gap_pct ?? -9) - (p.gap_pct ?? -9));
  const body = el("tbody");
  const head = el("p", { class: "deck" });
  const paint = () => {
    const a = scenario.values;
    const vs = ranked.map((r) => verdict(r, a));
    const neg = vs.filter((x) => turnsNegative(x.v)).length;
    head.textContent = s
      ? `${s.n_benchmarked} of its ${s.n_hospitals} general acute hospitals are benchmarked. Against the 25 hospitals most like each one, its leanest quarter sits ${signedPct(s.q25)} and its costliest quarter ${signedPct(s.q75)}. If supply costs rise and Medicaid is cut as set below, ${neg} of its hospitals that make money on patient care would go below zero.`
      : `Fewer than five of its ${members.length} hospitals have a supply and drug benchmark, too few for an internal one. If supply costs rise and Medicaid is cut as set below, ${neg} of its hospitals that make money on patient care would go below zero.`;
    body.replaceChildren(...ranked.map((r, i) => {
      const x = vs[i];
      return el("tr", { class: s && r.ccn === s.benchmark.ccn ? "hl" : null },
        el("td", {}, el("a", { href: `#/${r.ccn}` }, titleCase(r.name)), el("div", { class: "meta" }, `${titleCase(r.city || "")}, ${r.state}`)),
        el("td", { class: "num" }, r.gap_pct == null ? "n/a" : signedPct(r.gap_pct)),
        el("td", { class: "num" }, r.gp == null ? "n/a" : money(r.gp)),
        el("td", { class: "num strong" }, r.gs == null ? "n/a" : money(r.gs)),
        el("td", { class: "num" }, x.v === "incomplete" ? "n/a" : `${pct(r.oi / r.npr, 1)} to ${pct(x.after / r.npr, 1)}`),
        el("td", {}, el("span", { class: "vtag " + x.v }, VERDICTS[x.v].label)));
    }));
  };
  const strip = el("div", { class: "panel chart" });
  app.replaceChildren(
    el("p", { class: "facts" }, el("a", { href: "#/systems" }, "Systems")),
    el("h1", {}, name),
    head,
    s ? el("p", { class: "lede" }, `Bringing each hospital to the level of the system's leanest quarter is worth ${money(s.standardization)} a year. The hospital nearest that position, its internal benchmark, is `,
      el("a", { href: `#/${s.benchmark.ccn}` }, titleCase(s.benchmark.name)), ` (${signedPct(s.benchmark.gap_pct)} against its peers, with the leanest quarter at ${signedPct(s.q25)}). In a small system the nearest hospital can sit some way from that point.`) : "",
    s ? strip : "",
    el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", { class: "num" }, "Supplies and drugs against peers"), el("th", { class: "num" }, "Above peers, a year"),
        el("th", { class: "num" }, "To system leanest quarter"), el("th", { class: "num" }, "Margin before to after"), el("th", {}, "Verdict"))),
      body)),
    el("p", { class: "muted small" }, "Peer and system figures overlap; do not add them. Gaps are where to look, not proof of waste. The benchmark hospital is highlighted."),
    sliders(summary, paint, { compact: true }));
  paint();
  if (s) {
    const pts = ranked.filter((r) => r.gap_pct != null);
    const c = chart(strip);
    c.setOption({
      grid: { left: 16, right: 16, top: 28, bottom: 28, containLabel: true },
      tooltip: { trigger: "item", formatter: (p) => `${titleCase(p.data.name)}<br>${signedPct(p.data.value[0])} against peers` },
      xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => signedPct(v) }, splitLine: { lineStyle: { color: css("--line") } } },
      yAxis: { type: "category", show: false, data: ["x"] },
      series: [{ type: "scatter", symbolSize: 13,
        data: pts.map((r) => ({ name: r.name, value: [r.gap_pct, "x"], itemStyle: { color: r.ccn === s.benchmark.ccn ? css("--good") : css("--accent"), opacity: 0.75 } })),
        markLine: { silent: true, symbol: "none", lineStyle: { type: "dashed", color: css("--muted") },
          label: { color: css("--muted"), formatter: (p) => p.name }, data: [{ xAxis: s.q25, name: "leanest quarter", label: { position: "end" } }, { xAxis: 0, name: "peers", label: { position: "insideStartTop" } }] } }],
    });
  }
}
