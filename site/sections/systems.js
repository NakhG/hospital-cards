// Health systems: how far each system's hospitals spread on supply and drug spend against peers,
// and what bringing each to the system's own best quartile is worth.
// Data: site/data/squeeze/{systems,hospitals,summary}.json from export/export_squeeze.py.
import { el, css, money, pct, signedPct, titleCase, orgName, chart, scenario, labelWidth, minus } from "../lib.js";
import { loadSqueeze, sliders } from "./squeeze-ui.js";
import { verdict, VERDICTS, turnsNegative } from "./squeeze-math.js";

export default {
  path: "systems",
  nav: null,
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
    `Spending levels differ by ownership type, partly because systems acquire different kinds of hospitals. The median hospital in an investor-owned system sits ${lv("Investor-owned")} against its peers, in a Catholic system ${lv("Catholic nonprofit")}, in a secular nonprofit system ${lv("Nonprofit")} and in a public system ${lv("Public")}. `,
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
  const pairChart = el("div", { class: "panel chart pairs" });
  let seed = 7, typical = true;
  const redraw = () => {
    const rows = pairRows(systems, byCcn, seed, typical);
    pairChart.style.height = `${rows.length * 34 + 60}px`;
    drawPairs(pairChart, rows);
  };
  const again = el("button", { type: "button", class: "pill small", onclick: () => { seed = Math.floor(Math.random() * 1e9); typical = false; redraw(); } }, "Draw new random groups");
  const top = [...systems].filter((s) => !s.one_hospital).sort((p, q) => q.standardization - p.standardization).slice(0, 20);
  const stripChart = el("div", { class: "panel chart", style: `height:${top.length * 26 + 70}px` });
  requestAnimationFrame(() => { redraw(); drawStrips(stripChart, top, byCcn); });
  app.replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Health systems"),
      el("h1", {}, "Shared contracts do not make a system's hospitals spend alike: sister hospitals sit nearly as far apart on supply and drug cost as hospitals grouped at random, which leaves gaps a system can close from the inside"),
      el("p", { class: "use" }, el("strong", {}, "Use this to "), "see how far a system's hospitals line up on supply and drug cost, and which of them to ask about first."),
      el("p", { class: "deck" }, "Systems share contracts and purchasing, which mainly sets prices. Cost per case also depends on how much is used, which patients are treated and how each hospital books its costs. ",
        "To see how far a system's hospitals line up, each hospital is compared with the 25 hospitals most like it in size, teaching and patients. A hospital at +20% spends a fifth more on supplies and drugs than those look-alikes; one at \u221220% spends a fifth less.")),
    el("h2", {}, "Six of the largest systems, each beside a random group of the same size"),
    el("p", {}, "Each dot is a hospital. The shaded band holds the middle half of each group, and its width in percentage points is printed beside it."),
    pairChart,
    el("div", { class: "screenbar" }, el("p", { class: "muted small" }, "Each random group is drawn from the hospitals of all the systems tested. The first view shows a typical draw, the middle one of 101; draw again to see single draws, which vary."), again),
    el("p", { class: "lede" }, `The same holds across all ${T.systems} systems with five or more comparable hospitals: they are tighter than ${pct(1 - T.combined.share_random_as_tight)} of ${T.draws} random reshuffles, so systems pull their hospitals a little closer and still leave them far apart. `,
      "Part of that spread is bookkeeping: hospitals record supplies on different lines of the cost report, sometimes inside the operating room or cath lab rather than on the supply lines, and this comparison cannot fully remove that."),
    el("details", { class: "benchwrap" }, el("summary", {}, "More on the test"),
      el("div", { class: "method" },
        el("p", {}, "The 25 comparison hospitals for each one match it on size, teaching, patient mix and case mix (for drugs, also region, transplant and 340B status), and have the same kind of specialty programs, such as cancer, cardiac surgery, burn and trauma care."),
        el("p", {}, "\u201cPoints\u201d are percentage points: a band from \u221210% to +27% spans 37 points."),
        el("p", {}, "A second test avoids the bookkeeping problem: all non-salary clinical cost per adjusted discharge, which is the same wherever a hospital books supplies, set against what hospitals with the same Medicare service mix, size, teaching, programs, 340B status and state spend. On that measure a hospital's system accounts for about a fifth of the variation in cost beyond what nearby hospitals in other systems share. Systems do pull their hospitals together, modestly, and the measure also carries purchased services and contracted staff, so it is not only supplies (probes/normalization_probe.py)."),
        el("p", {}, `Across all ${T.systems} systems the middle half spans a median of ${pts(T.combined.real)} points, against ${pts(T.combined.random)} for random groups of the same sizes. That runs lower than in the chart because most systems are small, and a small group's middle half is narrower by chance; it is why each system is compared with random groups of its own size.`),
        el("p", {}, `Line by line, systems do show a house style: supplies ${pts(T.supplies.real)} points against ${pts(T.supplies.random)} by chance, drugs ${pts(T.drugs.real)} against ${pts(T.drugs.random)}. A system's position on drugs says little about its position on supplies, so on total dollars most of that house style washes out.`),
        el("p", {}, "Among hospitals with close peers, no transplant program and no major teaching program (56 systems, 2024) the spread is 32 points against 37: systems pull their hospitals a little closer, and leave them far apart."),
        ownershipNote(summary.ownership))),
    el("h2", {}, "Hospitals in nonprofit systems that span five or more states report lower cost per case"),
    el("p", {},
      "Hospitals in the 11 nonprofit systems with hospitals in five or more states report about 9% lower operating cost per adjusted discharge than hospitals in single-state nonprofit systems (95% interval 4% to 14%, 2024), and about 13% lower non-salary clinical cost, which covers supplies, drugs and purchased clinical services (about $680 per adjusted discharge). ",
      "Both are measured after adjusting for Medicare case mix, surgical, device and outpatient mix, size, teaching, specialty programs, 340B status and region. The gap shows in supplies (about 11% lower) and drugs (about 15%), in rural and urban hospitals, and at every size. Ten of the 11 systems sit below their single-state peers; the one above is an academic system whose referral care the adjustment likely misses. 2023 gives the same answer, about a point smaller."),
    el("p", {},
      "This is an association. It may reflect purchasing at scale, or which hospitals these systems own: the adjustment uses what Medicare claims show, and cannot see everything about a hospital's patients. It is not a shift of cost onto administrative or home-office lines, which are no higher at these systems. Earlier work (Burns and colleagues, 2015) found higher operating costs at national systems, with different years and methods. ",
      "For-profit chains cannot be compared this way: almost every for-profit hospital belongs to a multi-state chain, and chains' corporate costs do not appear on hospital cost reports. Systems are grouped here by AHRQ's Compendium of U.S. Health Systems. Probe: probes/system_reach_probe.py."),
    el("h2", {}, `Where each system's hospitals sit: the ${top.length} with the most dollars at stake`),
    stripChart,
    el("p", { class: "muted small" }, "Each dot is a hospital; click one for its page. The blue tick marks the system's leanest quarter: a quarter of its own hospitals already spend at or below that level against their peers. Systems where one hospital carries half or more of the dollars are left off."),
    el("h2", {}, "Every system"),
    el("div", { class: "screenbar" }, el("p", { class: "muted small" }, "Sort by dollars to leanest quarter per benchmarked hospital, by spread, or by total. Spreads in systems with few hospitals rest on few points; the count is in the second column. Where one hospital carries half or more of the dollars, the question is about that hospital, often a flagship with a specialty program, not the system."), seg),
    el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "System"), el("th", { class: "num" }, "Benchmarked"), el("th", { class: "num" }, "Spread, middle half"),
        el("th", { class: "num" }, "To leanest quarter, per hospital (upper bound)"), el("th", { class: "num" }, "To leanest quarter, total (upper bound)"),
        el("th", {}, "Owner (AHRQ)"), el("th", {}, "Hospital nearest leanest quarter"), el("th", {}, "Where the dollars come from"), el("th", { class: "num" }, "Go below zero on total margin under the settings below"))),
      body)),
    el("p", { class: "muted small" }, `Systems are grouped by the home office number on each hospital's ${summary.data_year} cost report. Hospitals whose supply or drug gap is outside the plausible range are left out. The last column counts hospitals above zero today that would go below it under the settings below, on total margin unless switched to patient care.`),
    sliders(summary, paint, { compact: true }));
}

// Real systems beside random groups of the same size, drawn from the same pool the test uses
// (hospitals in systems with 5+ benchmarked hospitals). Seeded so the first view is stable;
// "Draw again" reshuffles.
const mulberry = (a) => () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const quant = (v, q) => { const s = [...v].sort((a, b) => a - b), i = (s.length - 1) * q, lo = Math.floor(i); return s[lo] + (s[Math.min(lo + 1, s.length - 1)] - s[lo]) * (i - lo); };

const SHORT = { "CHS/COMMUNITY HEALTH SYSTEMS  INC.": "Community Health", "TENET HEALTHCARE CORPORATION": "Tenet", "LIFEPOINT HEALTH": "LifePoint",
  "PRIME HEALTHCARE MGMT SRVS": "Prime", "KAISER FOUNDATION HOSPITALS": "Kaiser", "ADVENTHEALTH": "AdventHealth" };

// typical: per system, of 101 random draws keep the one with the median spread, so the first view
// shows an ordinary random group rather than whatever one draw happens to give.
export function pairRows(systems, byCcn, seed, typical) {
  const members = (s) => s.hospitals.map((c) => byCcn.get(c)).filter((r) => r && r.gap_pct != null);
  const pool = systems.flatMap((s) => { const m = members(s); return m.length >= 5 ? m : []; });
  const rnd = mulberry(seed);
  const spanOf = (hs) => quant(hs.map((r) => r.gap_pct), 0.75) - quant(hs.map((r) => r.gap_pct), 0.25);
  const draw = (n) => {
    const p = [...pool];
    for (let i = 0; i < n; i++) { const j = i + Math.floor(rnd() * (p.length - i)); [p[i], p[j]] = [p[j], p[i]]; }
    return p.slice(0, n);
  };
  const pick = [...systems].filter((s) => !s.one_hospital).sort((p, q) => q.n_benchmarked - p.n_benchmarked).slice(0, 6);
  return pick.flatMap((s) => {
    const real = members(s);
    let fake = draw(real.length);
    if (typical) {
      const many = Array.from({ length: 101 }, () => draw(real.length)).map((g) => [spanOf(g), g]).sort((a, b) => a[0] - b[0]);
      fake = many[50][1];
    }
    const row = (label, hs, isReal) => ({ label, isReal, hs, q25: quant(hs.map((r) => r.gap_pct), 0.25), q75: quant(hs.map((r) => r.gap_pct), 0.75) });
    return [row(SHORT[s.name] || orgName(s.name), real, true), row(`Random ${real.length}`, fake, false)];
  });
}

export function drawPairs(node, rows) {
  const X0 = -50, X1 = 125, clip = (v) => Math.max(X0, Math.min(X1, v * 100));
  const narrow = node.clientWidth < 520;   // phones: the span moves into the row label
  const lw = narrow ? Math.round(node.clientWidth * 0.36) : labelWidth(node, 170);
  const span = (r) => `${Math.round((r.q75 - r.q25) * 100)} pts`;
  const col = (r) => (r.isReal ? css("--accent") : css("--muted"));
  const bands = rows.map((r, i) => ({ value: [r.q25 * 100, r.q75 * 100, i], r }));
  const dots = rows.flatMap((r, i) => r.hs.map((h) => ({ value: [clip(h.gap_pct), i], raw: h.gap_pct, name: titleCase(h.name), ccn: h.ccn, sys: h.sys_name ? orgName(h.sys_name) : "", real: r.isReal,
    itemStyle: { color: col(r), opacity: r.isReal ? 0.75 : 0.5 } })));
  const c = chart(node);
  c.setOption({
    grid: { left: lw, right: narrow ? 14 : 64, top: 12, bottom: 44, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => p.seriesIndex === 1
      ? `${p.data.name}<br>${p.data.real ? p.data.sys : `drawn at random (really in ${p.data.sys})`}<br>${minus(signedPct(p.data.raw))} against its closest peers`
      : `${p.data.r.label}: the middle half runs from ${minus(signedPct(p.data.r.q25))} to ${minus(signedPct(p.data.r.q75))}, a span of ${Math.round((p.data.r.q75 - p.data.r.q25) * 100)} points` },
    xAxis: { type: "value", min: X0, max: X1, interval: 25, name: narrow ? "Spending against look-alikes" : "Supply and drug spending against the 25 most similar hospitals", nameLocation: "middle", nameGap: 28,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), formatter: (v) => ((narrow ? ![-50, 0, 100].includes(v) : v % 50) ? "" : v === 0 ? "same" : minus(`${v > 0 ? "+" : "-"}${Math.abs(v)}%`)) },
      splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: rows.map((r) => r.label), axisTick: { show: false }, axisLine: { show: false },
      splitArea: { show: true, interval: 1, areaStyle: { color: ["rgba(0,0,0,0)", css("--track")], opacity: 0.45 } },
      axisLabel: { width: lw - 14, overflow: "truncate", formatter: (v, i) => { const s = narrow ? `\n{s|${span(rows[i])}}` : ""; return rows[i].isReal ? `{r|${v}}${s}` : `{f|${v}}${s}`; },
        rich: { r: { color: css("--ink"), fontWeight: 600, fontSize: 12, align: "right" }, f: { color: css("--muted"), fontSize: 12, align: "right" },
          s: { color: css("--muted"), fontSize: 11, align: "right", lineHeight: 14 } } } },
    series: [
      { type: "custom", data: bands, z: 1, renderItem: (params, api) => {
        const a = api.coord([api.value(0), api.value(2)]), b = api.coord([api.value(1), api.value(2)]), h = api.size([0, 1])[1] * 0.62;
        const r = rows[api.value(2)];
        return { type: "group", children: [
          { type: "rect", shape: { x: a[0], y: a[1] - h / 2, width: b[0] - a[0], height: h, r: 4 }, style: { fill: col(r), opacity: 0.16 } },
          narrow ? null : { type: "text", x: params.coordSys.x + params.coordSys.width + 8, y: a[1], style: { text: span(r), fill: r.isReal ? css("--ink") : css("--muted"),
            font: `${r.isReal ? 600 : 400} 12px "IBM Plex Sans", system-ui, sans-serif`, verticalAlign: "middle" } }].filter(Boolean) };
      } },
      { type: "scatter", data: dots, symbolSize: 7, z: 3 },
    ],
  });
  c.on("click", (p) => { if (p.seriesIndex === 1) location.hash = `#/${p.data.ccn}`; });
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
    grid: { left: labelWidth(node, 190), right: 16, top: node.clientWidth < 520 ? 44 : 36, bottom: 40, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => p.seriesIndex === 0
      ? `${p.data.name}<br>${p.data.sys}: ${p.data.value[0] > 0 ? "+" : ""}${Math.round(p.data.value[0])}% against peers`
      : `${p.data.sys}: leanest quarter ${p.data.value[0] > 0 ? "+" : ""}${Math.round(p.data.value[0])}%; bringing the rest there is worth ${money(p.data.money)} a year` },
    xAxis: { type: "value", min: -50, max: 150, interval: 50, name: node.clientWidth < 520 ? "Spend against closest peers" : "Supply and drug spend against closest peers, %", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), hideOverlap: false, formatter: (v) => (node.clientWidth < 520 && v === 150 ? "" : v < 0 ? `−${-v}%` : `${v > 0 ? "+" : ""}${v}%`) },
      splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: labelWidth(node, 190) - 14, overflow: "truncate" } },
    series: [
      { type: "scatter", name: "One hospital", data: dots, symbolSize: 8, itemStyle: { color: css("--muted"), opacity: 0.55, borderColor: css("--panel"), borderWidth: 1 } },
      { type: "scatter", name: "System's leanest quarter", data: ticks, symbol: "rect", symbolSize: [3, 18], itemStyle: { color: css("--accent") }, z: 3 },
    ],
    legend: { top: 4, left: "center", itemGap: 12, textStyle: { color: css("--muted") } },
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
