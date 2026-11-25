// Hospital Cards. Plain ES modules, no build step. Reads the JSON written by export/export_*.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, charts, chart, disposeCharts, scenario, orgName, setScenario } from "./lib.js";
import sections from "./sections/index.js";
import { loadSqueeze, sliders, PRESSURES } from "./sections/squeeze-ui.js";
import { headline, curve, verdict, VERDICTS } from "./sections/squeeze-math.js";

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
const view = { ccn: null, card: null, yi: 0, mode: "cmi" };

const loadState = (st) => {
  if (!store.states.has(st)) store.states.set(st, getJSON(`data/state/${st}.json`));
  return store.states.get(st);
};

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

// ------------------------------------------------------- benchmark summary
// The supply benchmark summary, shown under the squeeze on the home page.
function benchmarkBlock() {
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

  const node = el("section", { class: "bench" },
    el("p", { class: "eyebrow" }, "Medical inputs and equipment, by category"),
    el("h2", { class: "big" }, `Hospitals that outspend their closest peers on supplies, drugs, blood and linen did so by ${money(totalAbove)} in ${ins.year}`),
    el("p", { class: "lede" },
      "Every hospital that takes Medicare files a cost report. This site compares each hospital's supply spend with the 25 hospitals most like it in size, teaching, outpatient mix, payer mix, setting and case mix, ",
      "and puts the difference in dollars and in points of margin."),
    el("p", { class: "lede" },
      "Peers share the hospital's specialty programs (cancer, cardiac surgery, transplant, burn and trauma care), so a gap is spending above hospitals that do the same kind of work. Each card shows where to look, how big it is, whether it is getting better, and which comparable hospitals closed a gap like it."),
    el("div", { class: "try" },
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
    el("p", {}, "Drug spend includes outpatient infusion and oncology, which inpatient case mix does not capture. Hospitals with large programs of that kind will look high on drugs."));

  const draw = () => {
  const trendChart = chart($("#trend"));
  const years = Object.keys(c("supplies").trend_median_unit);
  const palette = [css("--accent"), css("--twin"), css("--good"), css("--muted")];
  trendChart.setOption({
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
  };
  return { node, draw };
}


// ------------------------------------------------------------------ home
// Linen: in-house laundry against outsourced, after overhead allocation.
function linenCard(L) {
  if (!L || !L.by_beds) return "";
  const big = L.by_beds.find((b) => b.beds === "150 beds or more"), small = L.by_beds.find((b) => b.beds === "under 150 beds");
  const m = L.metros;
  return el("section", { class: "panel case" },
    el("p", { class: "eyebrow" }, "Laundry and linen"),
    el("h3", {}, "Larger hospitals that run their own laundry spend less on linen than those that buy the service"),
    el("p", {},
      `Counting the plant's share of buildings, equipment and benefits, hospitals of 150 beds or more with their own laundry spent a median $${big.in_house.toFixed(2)} per adjusted patient day on linen in ${L.year}, against $${big.outsourced.toFixed(2)} for those with no laundry staff (${big.n_in_house} and ${big.n_outsourced} hospitals). `,
      `Under 150 beds the two come out about even ($${small.in_house.toFixed(2)} against $${small.outsourced.toFixed(2)}). `,
      `Hospitals in the same metro area are somewhat more alike on linen than hospitals picked at random, a spread of ${Math.round(m.real * 100)}% of the median against ${Math.round(m.random * 100)}%, but still far apart for a service bought from the same local market. `,
      "The cost report does not show which vendor a hospital uses, so whether pooling volume would lower the price is untested."),
    el("p", { class: "muted small" }, "In-house means laundry salaries are a quarter or more of direct linen cost (Worksheet A line 8); cost after overhead allocation is Worksheet B Part I line 8. General acute hospitals, full-year reports; metros are CBSAs with five or more hospitals."));
}

// Inventory: stock on hand against what comparable hospitals would spend.
function inventoryCard(inv) {
  if (!inv) return "";
  const q = inv.median_days_by_gap_quarter;
  const sth = inv.by_type.filter((r) => r.type === "STH"), cah = inv.by_type.filter((r) => r.type === "CAH");
  const last = (rows) => rows[rows.length - 1];
  return el("section", { class: "panel case" },
    el("p", { class: "eyebrow" }, "Inventory"),
    el("h3", {}, "Hospitals that spend most above their peers also keep the most stock on hand"),
    el("p", {}, `Inventory on the balance sheet, set against what comparable hospitals would spend on supplies and drugs in a day: hospitals in the quarter furthest above their peers hold a median ${q[3]} days, those in the leanest quarter ${q[0]}, and those within 5% of their peers ${inv.near_peers_median_days}. `,
      `Across ${inv.hospitals.toLocaleString()} general acute hospitals the rank correlation is ${inv.rank_corr.toFixed(2)}, so spending more and stocking more tend to go together, which ties up cash. `,
      sth.length && cah.length ? `Critical access hospitals, mostly small and rural, hold far more: a median ${last(cah).median_days} days of their own spend in ${last(cah).year}, against ${last(sth).median_days} for general acute hospitals. ` : "",
      "Some systems hold stock in a central warehouse instead of on each hospital's books, which this does not see."),
    el("p", { class: "muted small" }, "Worksheet G inventory over supplies and drugs spend per day of the report period. Full-year reports."));
}

// Equipment: purchases, leases and age, general acute hospitals.
function equipmentCard(eq) {
  if (!eq || eq.length < 2) return "";
  const a = eq[0], b = eq[eq.length - 1];
  return el("section", { class: "panel case" },
    el("p", { class: "eyebrow" }, "Equipment"),
    el("h3", {}, `Hospitals bought a record ${money(b.purchases)} of equipment in ${b.year}, and it is still getting older`),
    el("p", {}, `General acute hospitals reported ${money(a.purchases)} of movable equipment purchases in ${a.year} and ${money(b.purchases)} in ${b.year}, before inflation, `,
      `with purchases holding at a median ${pct(b.reinvestment, 1)} of the year's opening equipment balance. Leasing did not replace buying: the equipment lease line fell from ${pct(a.lease_share_opex, 2)} to ${pct(b.lease_share_opex, 2)} of operating expense. `,
      `Even so, accumulated depreciation now equals a median ${b.age_years.toFixed(1)} years of annual depreciation, up from ${a.age_years.toFixed(1)}, so the equipment base keeps ageing. `,
      "Per-scan and managed equipment service contracts may be booked as purchased services, which the cost report does not separate, so a shift to those would not show here."),
    el("div", { id: "eq-chart", class: "chart eq" }),
    el("p", { class: "muted small" }, `Worksheet A-7, full-year reports of general acute hospitals (${b.hospitals.toLocaleString()} in ${b.year}). Dollars of each year.`));
}

function drawEquipment(eq) {
  const node = $("#eq-chart");
  if (!node || !eq) return;
  chart(node).setOption({
    grid: { left: 56, right: 56, top: 30, bottom: 28 },
    legend: { top: 0, textStyle: { color: css("--muted") } },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: eq.map((r) => String(r.year)), axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: [
      { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `$${v / 1e9}B` }, splitLine: { lineStyle: { color: css("--line") } } },
      { type: "value", min: 8, axisLabel: { color: css("--muted"), formatter: (v) => `${v} yr` }, splitLine: { show: false } },
    ],
    series: [
      { type: "bar", name: "Equipment purchases", data: eq.map((r) => r.purchases), itemStyle: { color: css("--accent-soft"), borderColor: css("--accent"), borderRadius: 3 },
        tooltip: { valueFormatter: (v) => money(v) } },
      { type: "line", name: "Age (years of depreciation)", yAxisIndex: 1, data: eq.map((r) => r.age_years), symbolSize: 5,
        lineStyle: { width: 2.5, color: css("--twin") }, itemStyle: { color: css("--twin") }, tooltip: { valueFormatter: (v) => `${v} years` } },
    ],
  });
}

const VERDICT_ORDER = ["absorbs", "covers", "short", "lean", "nogap", "below_gap", "losing", "incomplete"];
const VERDICT_COLOR = { absorbs: "--good", covers: "--accent", short: "--twin", lean: "--muted", nogap: "--line",
  below_gap: "--bad", losing: "--flag", incomplete: "--track" };
const IMPLAUSIBLE_MARGIN = -0.5;   // total margins below this are usually a filing problem; left off named lists
let homeToken = 0;

async function renderHome() {
  disposeCharts();
  const token = ++homeToken;
  const sq = await loadSqueeze();
  if (token !== homeToken || location.hash.split("/")[1]) return;
  const { summary, rows, systems } = sq;

  // The scenario math in the browser must reproduce the export at the defaults, count for count.
  const check = headline(rows, summary.defaults);
  const same = (x, y) => JSON.stringify(Object.entries(x).sort()) === JSON.stringify(Object.entries(y).sort());
  window.__squeezeParity = same(check.counts, summary.headline.counts)
    && ["positive_before", "turn_negative", "covered_by_gap_close", "turn_negative_with_gap_measured"].every((k) => check[k] === summary.headline[k]);
  if (!window.__squeezeParity) console.error("Squeeze math differs from the export", check, summary.headline);

  const yr = summary.data_year, S = summary.systems, T = summary.system_test, H = summary.headline, d = summary.defaults;
  const pts = (v) => Math.round(v * 100);
  const hosp = (r) => [el("a", { href: `#/${r.ccn}` }, titleCase(r.name)), el("div", { class: "meta" }, `${titleCase(r.city || "")}, ${r.state}`)];

  // ---- named lists (as filed; scenario does not change them)
  const totalMargin = (r) => (r.oi + r.ot) / r.npr;
  const turnaround = rows.filter((r) => r.oi != null && r.ot != null && r.npr > 0 && r.oi < 0 && r.oi + r.ot < 0
    && totalMargin(r) >= IMPLAUSIBLE_MARGIN && r.gap_pct != null && r.gap_pct >= 0.15);
  const turnTop = [...turnaround].sort((p, q) => q.gp - p.gp).slice(0, 6);
  const drugs = rows.filter((r) => r.b340 && r.dp != null && r.dp >= 0.15 && !r.mixed);
  const owners = summary.contract_pharmacy_owners || [];
  const arrTotal = owners.reduce((t, o) => t + o.arrangements, 0);
  const pbm = owners.filter((o) => o.owner_type === "insurer or PBM owned");
  const pbmLine = arrTotal ? `Across all hospitals in 340B, ${pct(pbm.reduce((t, o) => t + o.arrangements, 0) / arrTotal)} of active contract pharmacy arrangements are with pharmacies owned by an insurer or its PBM (${pbm.slice(0, 3).map((o) => `${o.parent} ${pct(o.arrangements / arrTotal)}`).join(", ")}).` : "";
  const drugTop = [...drugs].sort((p, q) => q.dg - p.dg).slice(0, 6);
  const uneven = systems.filter((s) => !s.one_hospital && s.n_benchmarked >= 8).sort((p, q) => q.spread - p.spread);
  const unevenTop = uneven.slice(0, 6);

  const table = (head, body) => el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
    el("thead", {}, el("tr", {}, ...head.map(([t, num]) => el("th", { class: num ? "num" : null }, t)))), el("tbody", {}, ...body)));
  const listTurn = table([["Hospital"], ["Margin with other income", 1], ["Above peers, a year", 1], ["Supplies", 1], ["Drugs", 1]],
    turnTop.map((r) => el("tr", {}, el("td", {}, ...hosp(r)), el("td", { class: "num" }, pct(totalMargin(r), 1)),
      el("td", { class: "num strong" }, money(r.gp)), el("td", { class: "num" }, money(r.sg), el("div", { class: "meta" }, signedPct(r.sp))),
      el("td", { class: "num" }, money(r.dg), el("div", { class: "meta" }, signedPct(r.dp))))));
  const listDrug = table([["Hospital"], ["Drugs against peers", 1], ["Drug spend above peers, a year", 1], ["Contract pharmacies", 1], ["Owned by insurers or PBMs", 1], ["Margin on patient care", 1]],
    drugTop.map((r) => el("tr", {}, el("td", {}, ...hosp(r)), el("td", { class: "num" }, signedPct(r.dp)),
      el("td", { class: "num strong" }, money(r.dg)), el("td", { class: "num" }, r.cp == null ? "n/a" : String(r.cp)),
      el("td", { class: "num" }, r.cpp == null ? "n/a" : pct(r.cpp)),
      el("td", { class: "num" }, r.npr ? pct(r.oi / r.npr, 1) : "n/a"))));
  const listSys = table([["System"], ["Spread", 1], ["Nearest its leanest quarter"], ["Furthest above peers"], ["To leanest quarter, a year", 1]],
    unevenTop.map((s) => el("tr", {}, el("td", {}, el("a", { href: `#/systems/${s.num}` }, orgName(s.name)), el("div", { class: "meta" }, `${s.n_benchmarked} hospitals benchmarked`)),
      el("td", { class: "num" }, `${pts(s.spread)} pts`),
      el("td", {}, el("a", { href: `#/${s.benchmark.ccn}` }, titleCase(s.benchmark.name)), el("div", { class: "meta" }, `${signedPct(s.benchmark.gap_pct)} against peers`)),
      el("td", {}, el("a", { href: `#/${s.furthest.ccn}` }, titleCase(s.furthest.name)), el("div", { class: "meta" }, `${signedPct(s.furthest.gap_pct)}: supplies ${signedPct(s.furthest.sp)}, drugs ${signedPct(s.furthest.dp)}`)),
      el("td", { class: "num strong" }, money(s.standardization)))));

  // ---- squeeze
  const SCENARIOS = {
    base: ["Base case", {}],
    tariff: ["Tariff spike", { tariff_supply: 0.15 }],
    medicaid: ["Severe Medicaid cut", { medicaid_cut: 0.3 }],
  };
  const sqHead = el("h3", {});
  const sqLine = el("p", {});
  const vbar = el("div", { class: "panel chart vbar" });
  const curveBox = el("div", { class: "panel chart" });
  const curveNote = el("p", { class: "muted small" });
  const covers = el("ol", { class: "plain" });
  const sliderSlot = el("div", {});
  const scenSeg = el("div", { class: "seg", role: "group", "aria-label": "Scenario" });
  const sameScen = (patch) => Object.keys(d).every((k) => Math.abs(scenario.values[k] - (k in patch ? patch[k] : d[k])) < 1e-9);
  const paintSeg = () => scenSeg.replaceChildren(...Object.entries(SCENARIOS).map(([k, [lbl, patch]]) =>
    el("button", { type: "button", "aria-pressed": sameScen(patch) ? "true" : "false",
      onclick: () => { setScenario({ ...d, ...patch }); sliderSlot.replaceChildren(sliders(summary, onSlide)); paint(); } }, lbl)));
  const onSlide = () => paint();
  sliderSlot.append(sliders(summary, onSlide));
  const bench = benchmarkBlock();
  let benchDrawn = false;

  $("#app").replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, `What hospitals spend on medical inputs and equipment, ${yr} Medicare cost reports`),
      el("h1", {}, "Health systems do not run their hospitals like one company"),
      el("p", { class: "deck" },
        `Each hospital's spending on supplies and drugs is measured against the 25 hospitals most like it in size, teaching, patient mix, case mix and specialty programs such as cancer, cardiac surgery, transplant, burn and trauma care. `,
        `Inside ${T.systems} health systems, the middle half of a system's hospitals sits ${pts(T.combined.real)} percentage points apart on that measure; random groups of the same hospitals sit ${pts(T.combined.random)} apart. `,
        `Bringing each hospital down to the level of its own system's leanest quarter would be worth ${money(S.standardization_total)} a year. `,
        `That money matters more from 2026, when supply prices, tariffs and Medicaid cuts press on margins at once: closing half its excess would keep ${H.covered_by_gap_close} hospitals from going below zero on patient care, while ${H.counts.lean || 0} others have no excess to close.`)),
    el("h2", {}, "Losing money overall, and spending the most above comparable hospitals"),
    el("p", { class: "muted small" }, `${turnaround.length} hospitals lose money on patient care and still lose money after investment income, donations and other income, while spending 15% or more above comparable hospitals on supplies and drugs. Largest dollar gaps first. Total margins below -50%, usually a filing problem, are left off.`),
    listTurn,
    el("p", { class: "more" }, el("a", { href: "#/screen/below_gap_other" }, "See the full list")),
    el("h2", {}, "340B hospitals with the largest drug gaps against other 340B hospitals"),
    el("p", { class: "muted small" }, `${drugs.length} hospitals in the federal 340B drug discount program spend 15% or more on drugs above other 340B hospitals in the same region with the same transplant status. 340B hospitals with ten or more contract pharmacies run a median 12% above their peers on drugs, against 4% below for those with fewer, so a large network goes with a higher drug line. A gap here can also mean outpatient infusion and oncology volume or cost booked on the drug line; the cost report cannot tell these apart. Contract pharmacy counts are from HRSA. ${pbmLine} Hospitals whose supplies and drugs point in opposite directions are left off.`),
    listDrug,
    el("p", { class: "more" }, el("a", { href: "#/screen/drugs340" }, "See the full list")),
    el("h2", {}, "The most uneven systems"),
    el("p", { class: "muted small" }, `Systems with eight or more benchmarked hospitals, ranked by the spread of their middle half against peers. Systems where one hospital carries half or more of the dollars (${systems.filter((s) => s.one_hospital).length} of ${systems.length}) are left off; that is one hospital, not the system.`),
    listSys,
    el("p", { class: "more" }, el("a", { href: "#/systems" }, `All ${systems.length} systems`)),
    el("h2", { id: "squeeze" }, "What rising supply costs and Medicaid cuts would do, 2026 to 2028"),
    el("p", {}, "Supply and drug prices are rising faster than inflation, tariffs threaten imported supplies, and the 2025 reconciliation law limits Medicaid provider taxes and steps down state-directed payments from 2028. Pick a scenario, or set each assumption yourself."),
    el("div", { class: "screenbar" }, scenSeg),
    el("details", { class: "edit" }, el("summary", {}, "Edit assumptions"), sliderSlot),
    sqHead, sqLine, vbar,
    el("h3", {}, "As supply and drug prices rise"),
    curveBox, curveNote,
    el("h3", {}, "Where the supply gap covers the hit"),
    covers,
    el("section", { class: "panel case" },
      el("p", { class: "eyebrow" }, "Case study"),
      el("h3", {}, "The same kidney costs very different amounts depending on who procures it"),
      el("p", {}, "The cost a transplant hospital records for acquiring a kidney has risen about 70% since 2011, and the organ procurement organization serving a program explains part of the difference between programs. ",
        el("a", { href: "#/transplant" }, "Transplant programs."))),
    equipmentCard(summary.equipment),
    inventoryCard(summary.inventory),
    linenCard(summary.linen),
    el("details", { class: "benchwrap" }, el("summary", {}, "How this is calculated"),
      el("div", { class: "method" },
        el("p", {}, `Figures are as filed on each general acute hospital's latest full-year Medicare cost report (${yr} for ${summary.coverage.hospitals.toLocaleString()} hospitals). Nothing is audited or corrected.`),
        el("p", {}, "Peers are the 25 hospitals most like each one in beds, teaching, outpatient share, Medicaid share, rural or urban setting and estimated case mix, never in spending. The gap is the hospital's own spend minus the peers' median cost per adjusted discharge times its own volume, for supplies and implants and for drugs and pharmacy. Drug peers must also share the census region, transplant status and 340B status that year. Gaps beyond -60% or +150% of peers are left out as booking differences."),
        el("p", {}, `A system is the home office number on the cost report. Its leanest quarter is the 25th percentile of its hospitals on the combined gap. The spread test reshuffles the same ${T.systems} systems' hospitals into random groups of the same sizes ${T.draws} times.`),
        el("p", {}, "The squeeze is a stress test: revenue, volume and costs held as filed, then supply and drug prices, a tariff on supplies and a cut to net Medicaid revenue applied. It is not a forecast. Patient services margin leaves out other income (investments, donations, grants, cafeteria and parking), which is why about half of hospitals are below zero on it; with other income the median 2024 margin is about +6.5%."),
        el("p", {}, "Peers are also matched on specialty programs that raise spending: open heart surgery, burn and trauma units, transplant activity and implant-heavy surgery for supplies; chemotherapy, burn units, cancer discharges and radiation therapy for drugs (CMS Provider of Services file, Medicare discharges by DRG, cost report lines). After that matching, those programs explain about 1% of the differences that remain between hospitals (2024). Two things are left: hospitals with burn units still run about 23% above their peers on drugs, and outpatient infusion volume is not published per hospital, so a large infusion business can still lift the drug line. Gaps are where to look, not proof of waste. 340B participation and contract pharmacies come from HRSA's covered entity daily export, as of the export date. The Medicaid cut is one percentage for every state."),
        el("p", {}, "Sources: Medicare hospital cost reports (CMS form 2552-10), Medicare inpatient discharges by DRG, the CMS Provider of Services file, the HRSA 340B covered entity daily export; scenario defaults from Kaufman Hall, AHA and HFMA, cited under each slider."))),
    el("details", { class: "benchwrap", ontoggle: (e) => { if (e.target.open && !benchDrawn) { benchDrawn = true; bench.draw(); } } },
      el("summary", {}, "Medical inputs and equipment, by category: supplies, drugs, linen, blood and equipment"),
      bench.node));

  drawEquipment(summary.equipment);
  const vChart = chart(vbar), cChart = chart(curveBox);
  const axis = { axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } }, splitLine: { lineStyle: { color: css("--line") } } };

  function paint() {
    paintSeg();
    const a = scenario.values;
    const h = headline(rows, a);
    const share = pct(a.gap_close);
    const hp = headline(rows, { ...a, medicaid_cut: 0 });
    const hm = headline(rows, { ...a, supply_price: 0, drug_price: 0, tariff_supply: 0 });
    sqHead.textContent = `${h.turn_negative.toLocaleString()} of ${h.positive_before.toLocaleString()} hospitals above zero on patient care go below it; closing ${share} of the supply gap covers ${h.covered_by_gap_close.toLocaleString()}`;
    sqLine.textContent = `${h.counts.lean || 0} of them are already at or below their peers, with no supply gap to close. The gap does more against prices than against Medicaid: with these price increases alone it covers ${hp.covered_by_gap_close} of ${hp.turn_negative}; with this Medicaid cut alone, ${hm.covered_by_gap_close} of ${hm.turn_negative}.`;

    const counts = VERDICT_ORDER.map((k) => h.counts[k] || 0);
    vChart.setOption({
      grid: { left: 270, right: 60, top: 6, bottom: 6 },
      tooltip: { trigger: "item", formatter: (p) => `${VERDICTS[VERDICT_ORDER[p.dataIndex]].note}` },
      xAxis: { type: "value", show: false },
      yAxis: { type: "category", inverse: true, data: VERDICT_ORDER.map((k) => VERDICTS[k].label), axisTick: { show: false },
        axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 13 } },
      series: [{ type: "bar", barWidth: 16, data: counts.map((v, i) => ({ value: v, itemStyle: { color: css(VERDICT_COLOR[VERDICT_ORDER[i]]), borderRadius: 4 } })),
        label: { show: true, position: "right", color: css("--ink"), fontFamily: "IBM Plex Mono", formatter: (p) => p.value.toLocaleString() } }],
    }, true);

    const cv = curve(rows, a);
    const xs = cv.map((c) => `${Math.round(c.price * 100)}%`);
    const at = Math.min(20, Math.round(a.supply_price * 100));
    cChart.setOption({
      grid: { left: 48, right: 24, top: 48, bottom: 32 },
      legend: { top: 0, textStyle: { color: css("--muted") } },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: xs, ...axis, splitLine: { show: false } },
      yAxis: { type: "value", ...axis, name: "hospitals", nameTextStyle: { color: css("--muted") } },
      series: [
        { type: "line", name: "Go below zero", data: cv.map((c) => c.turn_negative), symbolSize: 4,
          lineStyle: { width: 2.5, color: css("--twin") }, itemStyle: { color: css("--twin") },
          markLine: { silent: true, symbol: "none", lineStyle: { color: css("--muted"), type: "dashed" },
            label: { formatter: "supply price now", position: "insideEndTop", color: css("--muted") }, data: [{ xAxis: at }] } },
        { type: "line", name: `Still below zero after closing ${share} of the gap`, data: cv.map((c) => c.turn_negative - c.covered), symbolSize: 4,
          lineStyle: { width: 2.5, color: css("--accent") }, itemStyle: { color: css("--accent") },
          areaStyle: { color: css("--accent-soft"), opacity: 0.5 } },
      ],
    }, true);
    curveNote.textContent = `Supply and drug prices rising together by the amount on the axis, tariffs at zero, Medicaid revenue down ${pct(a.medicaid_cut)}. The distance between the lines is what closing ${share} of the supply and drug gap is worth, counted in hospitals kept at zero or better.`;

    const list = rows.map((r) => ({ r, x: verdict(r, a) })).filter((o) => o.x.v === "covers")
      .sort((p, q) => q.r.gp - p.r.gp).slice(0, 8);
    covers.replaceChildren(...(list.length ? list.map(({ r, x }) => el("li", {},
      el("a", { href: `#/${r.ccn}` }, titleCase(r.name)), ` (${titleCase(r.city || "")}, ${r.state}${r.sys_name ? ", " + orgName(r.sys_name) : ""}): `,
      `${money(x.after)} on patient care after the shock; ${share} of its gap is ${money(x.offset)}.`))
      : [el("li", {}, "None under these assumptions.")]));
  }
  paint();
}

// Supplies and drugs separately, with the sister hospital's position beside them.
function gapTable(r) {
  if (r.sp == null) return null;
  const sis = r.sister && view.sqBy ? view.sqBy.get(r.sister.ccn) : null;
  const cell = (v) => el("td", { class: "num " + (v > 0.15 ? "bad" : v < -0.15 ? "good" : "") }, signedPct(v));
  const row = (label, p, d, sp) => el("tr", {}, el("td", {}, label), cell(p), el("td", { class: "num" }, money(d)),
    sis ? (sp == null ? el("td", { class: "num" }, "n/a") : cell(sp)) : null);
  return el("div", {},
    el("table", { class: "sq-table gaps" },
      el("thead", {}, el("tr", {}, el("th", {}, "Where the gap is"), el("th", { class: "num" }, "Against peers"), el("th", { class: "num" }, "Dollars a year"),
        sis ? el("th", { class: "num" }, `${titleCase(sis.name)}, against its peers`) : null)),
      el("tbody", {}, row("Supplies and implants", r.sp, r.sg, sis && sis.sp), row("Drugs and pharmacy", r.dp, r.dg, sis && sis.dp))),
    r.mixed ? el("p", { class: "notice small" }, "Supplies and drugs point in opposite directions by 15% or more. Hospitals often book the same cost on different lines, so read the combined figure before either one.") : null,
    view.transplant && view.transplant.length ? el("p", { class: "muted small" }, `This hospital runs transplant programs (${view.transplant.join(", ")}). Its peers are matched on transplant activity, so the comparison already allows for it.`) : null,
    el("p", { class: "muted small" }, "Where to look, not proof of waste. Peers are the 25 hospitals most like it in size, teaching, outpatient and payer mix, setting and case mix."));
}

// The squeeze verdict at the top of a general acute card.
function squeezePanel(r, summary) {
  const body = el("div", {});
  const share = () => pct(scenario.values.gap_close);
  const pts = (v) => `${(v * 100).toFixed(1)} points`;
  function paint() {
    const a = scenario.values;
    const x = verdict(r, a);
    const lines = [];
    if (x.v === "incomplete") {
      lines.push(el("p", {}, "This hospital's latest report is missing revenue, operating income, supply, drug or Medicaid figures, so the squeeze cannot be sized."));
    } else {
      const parts = [["supplies", r.s * (a.supply_price + a.tariff_supply)], ["drugs", r.d * a.drug_price], ["Medicaid revenue", r.m * a.medicaid_cut]];
      lines.push(el("p", { class: "verdict " + x.v }, el("strong", {}, VERDICTS[x.v].label), " ", el("span", { class: "muted" }, VERDICTS[x.v].note)));
      lines.push(el("dl", { class: "sq" },
        el("dt", {}, "Exposure"), el("dd", {}, `${money(x.shock)} a year, ${pts(x.shock / r.npr)} of margin (`,
          parts.map(([k, v]) => `${k} ${money(v)}`).join(", "), ")"),
        el("dt", {}, "Patient services margin"), el("dd", {}, `${pct(r.oi / r.npr, 1)} before, ${pct(x.after / r.npr, 1)} after (${money(r.oi)} to ${money(x.after)})`),
        el("dt", {}, "Gap against peers"), el("dd", {}, r.gp == null
          ? "Not measured: supply or drug spend could not be benchmarked, or sits outside the plausible range."
          : [r.gp === 0 ? `None overall: it spends at or below comparable hospitals (${signedPct(r.gap_pct)}).`
            : `${money(r.gp)} above comparable hospitals on supplies and drugs (${signedPct(r.gap_pct)}). Closing ${share()} of it is worth ${money(x.offset)} a year.`,
            gapTable(r)]),
        el("dt", {}, "Inside its system"), el("dd", {}, systemLine(r)),
        r.invd != null ? el("dt", {}, "Supplies and drugs on hand") : null,
        r.invd != null ? el("dd", {}, `${r.invd} days of what comparable hospitals spend in a day${view.sqSummary?.inventory ? ` (hospitals within 5% of their peers hold a median ${view.sqSummary.inventory.near_peers_median_days})` : ""}.`) : null,
        r.b340 ? el("dt", {}, "340B") : null,
        r.b340 ? el("dd", {}, `In the program as ${r.b340t}${r.b340y ? ` since ${r.b340y}` : ""}, with ${r.cp} active contract pharmacies${r.cpp != null && r.cp ? `, ${pct(r.cpp)} of them owned by an insurer or its PBM` : ""} (HRSA). Drug peers are other 340B hospitals.`) : null));
    }
    body.replaceChildren(...lines);
  }
  function systemLine(r) {
    if (!r.sys) return "Standalone in the cost report (no home office).";
    if (r.gs == null) return `${orgName(r.sys_name || "Its system")} has fewer than five benchmarked hospitals, too few for an internal benchmark.`;
    if (!r.sister) return [`This hospital is the internal benchmark for `, el("a", { href: `#/systems/${r.sys}` }, orgName(r.sys_name)), ": the one nearest the system's leanest quarter against peers."];
    const q25 = view.sqSys ? ` (${signedPct(view.sqSys.q25)} against peers)` : "";
    return [`Bringing it to the level of the leanest quarter of `, el("a", { href: `#/systems/${r.sys}` }, orgName(r.sys_name)), `${q25} is worth ${money(r.gs)} a year. `,
      `The sister hospital nearest that position is `, el("a", { href: `#/${r.sister.ccn}` }, titleCase(r.sister.name)), ` (${signedPct(r.sister.gap_pct)} against its peers).`];
  }
  paint();
  return el("section", { class: "panel squeeze" },
    el("p", { class: "eyebrow" }, `If supply costs rise and Medicaid is cut, 2026 to 2028`),
    el("p", { class: "muted small" }, `${PRESSURES} Applied to this hospital's ${r.year} cost report:`),
    body,
    sliders(summary, paint, { compact: true }),
    el("p", { class: "muted small" }, el("a", { href: "#/" }, "How this is calculated"), ". Gaps are where to look, not proof of waste."));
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
  if (view.transplant && view.transplant.length) {
    head.push(el("p", { class: "facts" }, "Transplant programs: ",
      ...view.transplant.flatMap((o, n) => [n ? " · " : "", el("a", { href: `#/transplant/${view.ccn}/${o}` }, o)])));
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
    el("h2", {}, "Medical inputs and equipment against peers"),
    summary(card, yi, mode),
    el("div", { class: "panel spend" },
      el("div", { class: "shead" }, el("span", {}, ""), el("span", {}, "This hospital"), el("span", { class: "c" }, "Less than peers · More than peers"), el("span", {}, "Gap"), el("span", {}, "")),
      ...cats.map((c) => spendRow(card, c, yi, mode))),
    el("p", { class: "muted small" }, "Select a line to see its history against the peer median. Green means the favorable side: spending less, or reinvesting more.")) :
    el("section", {}, el("h2", {}, "Medical inputs and equipment against peers"),
      el("p", { class: "context muted" }, card.type === "STH" || card.type === "CAH"
        ? "No benchmark for this year. Peers need a full-year report with beds, teaching, outpatient and payer mix filed."
        : "Benchmarks cover general acute and critical access hospitals only."));

  const groups = store.metrics.groups.map((g) => {
    const ms = store.metrics.metrics.filter((m) => m.group === g);
    return [el("h3", {}, g), ...ms.map((m) => contextRow(m, card, yi))];
  });

  const sq = view.sq && card.type === "STH" ? squeezePanel(view.sq, view.sqSummary) : null;
  $("#app").replaceChildren(...head, sq || "", controls, spendSection,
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
  const [cards, tx, sqd] = await Promise.all([loadState(entry.s || "XX"), getJSON("data/transplant/by_ccn.json").catch(() => ({})),
    loadSqueeze().catch(() => null)]);
  view.sq = sqd ? sqd.byCcn.get(ccn) || null : null;
  view.sqSummary = sqd ? sqd.summary : null;
  view.sqBy = sqd ? sqd.byCcn : null;
  view.sqSys = sqd && view.sq && view.sq.sys ? sqd.systems.find((x) => x.num === view.sq.sys) || null : null;
  view.ccn = ccn;
  view.card = cards[ccn];
  view.transplant = tx[ccn] || [];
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
  chart(node).setOption({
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
    el("p", {}, "Sources: Medicare hospital cost reports (CMS form 2552-10); organ procurement organization cost reports (CMS form 216-94); Medicare inpatient discharges by hospital and DRG; the CMS Provider of Services file; the HRSA 340B covered entity export; FDA recall and device data. All public."),
    el("p", {}, `Cost report data retrieved ${cr.retrieved || "n/a"}. Site built ${m.built}. Values are as filed and have not been audited or corrected here.`));
}

// ----------------------------------------------------------------- start
function route() {
  closeDrawer();
  disposeCharts();
  const [, first, ...rest] = location.hash.split("/");
  const section = sections.find((x) => x.path === first);
  if (section) { view.ccn = null; section.render($("#app"), rest); window.scrollTo({ top: 0 }); return; }
  if (first) renderCard(first, rest[0]); else { view.ccn = null; renderHome(); }
}

function renderNav() {
  const nav = $("#nav");
  if (!nav) return;
  nav.replaceChildren(el("a", { href: "#/" }, "Hospitals"), ...sections.map((x) => el("a", { href: `#/${x.path}` }, x.nav)));
}

async function start() {
  [store.index, store.metrics, store.meta, store.peers, store.insights] = await Promise.all(
    ["index", "metrics", "meta", "peers", "insights"].map((n) => getJSON(`data/${n}.json`)));
  setupSearch();
  renderNav();
  renderFooter();
  $("#drawer-close").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  window.addEventListener("hashchange", route);
  window.addEventListener("resize", () => charts.forEach((c) => c.resize()));
  route();
}

start().catch((err) => {
  $("#app").replaceChildren(el("p", {}, "The data files could not be loaded. ", String(err.message || err)));
});
