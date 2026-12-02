// Hospital Supply Spending. Plain ES modules, no build step. Reads the JSON written by export/export_*.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, charts, chart, disposeCharts, scenario, orgName, setScenario, minus, labelWidth } from "./lib.js";
import sections from "./sections/index.js";
import { loadSqueeze, sliders, PRESSURES } from "./sections/squeeze-ui.js";
import { verdict, VERDICTS } from "./sections/squeeze-math.js";
import { pairRows, drawPairs } from "./sections/systems.js";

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

let homeToken = 0;

// The front page: one line per finding, each linking to the page that holds the evidence.
async function renderHome() {
  disposeCharts();
  const token = ++homeToken;
  const [sq, ins, buyers, sales, tx, dev] = await Promise.all([loadSqueeze(), getJSON("data/insights.json"),
    getJSON("data/buyers/summary.json"), getJSON("data/buyers/sales.json"),
    getJSON("data/transplant/insights.json").catch(() => null), getJSON("data/devices/insights.json").catch(() => null)]);
  if (token !== homeToken || location.hash.split("/")[1]) return;
  const { summary } = sq;
  const S = summary.systems, T = summary.system_test, H = summary.headline, C = summary.inventory?.cash;
  const pts = (v) => Math.round(v * 100);
  const above = ["supplies", "drugs", "blood", "linen"].reduce((a, k) => a + (ins.categories[k].gap_dollars || 0), 0);
  const after = sales.filter((s) => s.after), warn = after.filter((s) => s.warning);
  const u = buyers.unsold;
  const unsold = (u.losing_before.share * u.losing_before.pairs + u.positive_before.share * u.positive_before.pairs) / (u.losing_before.pairs + u.positive_before.pairs);
  const po = tx && tx.passed_on && tx.passed_on.all_organs;
  const poY = po ? Object.keys(po).sort().pop() : null;

  // Each row: the finding in a sentence, and a small chart of it. Charts are silent so a click opens the page.
  const minis = [];
  const row = (href, page, text, draw, q) => {
    const box = draw ? el("div", { class: "mini" }) : null;
    if (box) minis.push([box, draw]);
    return el("a", { class: "finding homerow", href }, el("p", { class: "eyebrow" }, page), q ? el("p", { class: "q" }, q) : null, el("p", {}, text), box);
  };
  const ax = { show: false };
  const base = (o) => ({ animation: false, grid: { left: 4, right: 4, top: 6, bottom: 18 }, xAxis: ax, yAxis: ax, ...o });
  const cats = ["supplies", "drugs", "blood", "linen"];
  const miniInputs = (n) => chart(n).setOption(base({ grid: { left: 4, right: 4, top: 16, bottom: 18 },
    xAxis: { type: "category", data: ["Supplies", "Drugs", "Blood", "Linen"], axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 10, interval: 0 } },
    yAxis: ax, series: [{ type: "bar", silent: true, barWidth: "46%", data: cats.map((k) => ins.categories[k].gap_dollars || 0), itemStyle: { color: css("--accent"), borderRadius: [3, 3, 0, 0] },
      label: { show: true, position: "top", color: css("--ink"), fontSize: 10, formatter: (p) => money(p.value, 1) } }] }));
  // Lines: only the first and last points are marked and labelled.
  const ends = (n, txt) => ({ symbolSize: (v, p) => (p.dataIndex === 0 || p.dataIndex === n - 1 ? 5 : 0),
    label: { show: true, position: "top", fontSize: 10, color: css("--ink"), formatter: (p) => (p.dataIndex === 0 || p.dataIndex === n - 1 ? txt(p.value) : "") } });
  const miniCurve = (n) => chart(n).setOption(base({
    xAxis: { type: "category", data: summary.curve.map((c) => `${Math.round(c.price * 100)}%`), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 10, interval: 9 } },
    grid: { left: 36, right: 40, top: 20, bottom: 18 },
    yAxis: { ...ax, type: "value", min: 0 }, series: [{ type: "line", silent: true, data: summary.curve.map((c) => c.turn_negative), lineStyle: { color: css("--twin"), width: 2 },
      itemStyle: { color: css("--twin") }, areaStyle: { color: css("--twin-soft") }, ...ends(summary.curve.length, (v) => `${v} hospitals`) }] }));
  const miniBuyers = (n) => chart(n).setOption(base({ grid: { left: 70, right: 40, top: 4, bottom: 4 },
    yAxis: { type: "category", inverse: true, data: ["Sold", "Never sold"], axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 11 } },
    xAxis: { ...ax, type: "value", max: (v) => v.max * 1.25 },
    series: [{ type: "bar", silent: true, barWidth: 12, data: [{ value: warn.length / after.length, itemStyle: { color: css("--twin") } }, { value: unsold, itemStyle: { color: css("--muted") } }],
      itemStyle: { borderRadius: [0, 3, 3, 0] }, label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => pct(p.value, 1) } }] }));
  const miniOrgans = (n) => {
    const ys = Object.keys(po).sort().filter((y) => po[y].acquired && po[y].passed_on / po[y].acquired < 1);
    chart(n).setOption(base({ grid: { left: 20, right: 20, top: 20, bottom: 18 }, xAxis: { type: "category", data: ys, axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 10, interval: ys.length - 2 } },
      yAxis: { ...ax, type: "value", min: 0 },
      series: [{ type: "line", silent: true, data: ys.map((y) => po[y].passed_on / po[y].acquired), lineStyle: { color: css("--accent"), width: 2 }, itemStyle: { color: css("--accent") },
        ...ends(ys.length, (v) => pct(v)) }] }));
  };
  const miniMakers = (n) => {
    const yr = (dev.industry || []).filter((r) => r.events);
    chart(n).setOption(base({ grid: { left: 36, right: 40, top: 20, bottom: 18 }, xAxis: { type: "category", data: yr.map((r) => r.year), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 10, interval: yr.length - 2 } },
      yAxis: { ...ax, type: "value", min: 0 },
      series: [{ type: "line", silent: true, data: yr.map((r) => r.class1 / r.events), lineStyle: { color: css("--accent"), width: 2 }, itemStyle: { color: css("--accent") },
        ...ends(yr.length, (v) => `${pct(v)} class I`) }] }));
  };
  const heroBox = el("div", { class: "panel chart pairs hero" });
  minis.push([heroBox, (n) => { const rows = pairRows(sq.systems, sq.byCcn, 7, true).slice(0, 6); n.style.height = `${rows.length * 34 + 60}px`; drawPairs(n, rows); }]);
  $("#app").replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Hospital spending on supplies, drugs and equipment, from public Medicare data"),
      el("h1", {}, "Supply and drug spending varies almost as much within a health system as between unrelated hospitals"),
      el("p", { class: "deck" },
        "A health system signs one set of supplier contracts for all its hospitals, so you would expect them to spend alike. They barely do."),
      el("p", {}, "Every hospital that takes Medicare files a public cost report. Here each one's supply and drug spending is set beside the 25 hospitals most like it in size, teaching role and patients. ",
        "Below, the three largest systems' hospitals (blue) sit beside random groups of the same size (gray). The shaded band holds the middle half of each group, and its width is printed beside the name.")),
    heroBox,
    el("p", { class: "lede" }, `If every hospital matched the leaner quarter of its own system, systems would spend ${money(S.standardization_total)} a year less. `,
      "Each system already owns a hospital that does it, on the same contracts. ", el("a", { href: "#/systems" }, "See every system and its benchmark hospital"), "."),
    el("h2", {}, "The questions that follow"),
    el("div", { class: "findings home" },
      row("#/inputs", "Inputs", `Hospitals that outspent their closest peers on supplies, drugs, blood and linen did so by ${money(above)} in ${ins.year}. ${C ? `Counted in days of their own spend, ${C.hospitals.toLocaleString()} benchmarked hospitals hold ${money(C.all.dollars)} of stock beyond the median ${C.reference_days} days.` : ""}`, miniInputs, "Where is the money?"),
      row("#/hospitals", "Hospitals", `If 2026 to 2028 go as industry and CMS estimates suggest, with rising supply and drug prices, tariffs, Medicaid cuts and Medicare's 2027 outpatient rule, ${H.turn_negative} hospitals that now make money on patient care would start losing it. For ${H.covered_by_gap_close} of them, closing half the distance to their look-alikes' spending would cover the hit. The chart: how that count grows as prices rise from 0% to 20%.`, miniCurve, "Which hospitals can't absorb 2026 to 2028?"),
      row("#/buyers", "Buyers", `Sold hospitals show financial warning signs about ${Math.round(warn.length / after.length / unsold)} times as often as hospitals that stay with their owner (${pct(warn.length / after.length, 1)} against ${pct(unsold, 1)}).`, miniBuyers, "What happens after a hospital is sold?"),
      po && poY ? row("#/transplant", "Organs", `Transplant centers passed on ${pct(po[poY].passed_on / po[poY].acquired)} of the organs they acquired in ${poY}, and the organ procurement organization serving a program explains part of what it pays for each organ.`, miniOrgans, "What do transplant programs pay for organs?") : "",
      dev ? row("#/makers", "Suppliers", `FDA recall records for ${dev.makers} device makers, grouped under their current parent companies, with each maker's record against the industry.`, miniMakers, "How do device makers' recall records compare?") : "",
      row("#/build", "How it's built", "One pipeline from 70 federal files to every number here, with a probe behind each claim, and a design for running the same architecture on a health system's own supply chain data.", null, "Can the numbers be trusted?")),
    el("p", { class: "muted small" }, "Every figure is as hospitals filed it. Gaps are where to look, not proof of waste."));
  requestAnimationFrame(() => minis.forEach(([box, draw]) => draw(box)));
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

// Stock beyond the median days of own spend, in dollars (summary.inventory.cash, export_squeeze.py).
function stockAbove(r, summary) {
  const C = summary && summary.inventory && summary.inventory.cash;
  if (!C || !r.inv || r.invd == null || r.gap_pct == null) return "";
  const days = r.invd / (1 + r.gap_pct);
  if (days > C.max_days) return "";
  const independent = !r.sys && !r.own;
  const parts = [` That is ${Math.round(days)} days of its own spend, against a median of ${C.reference_days}`];
  if (days > C.reference_days) parts.push(`; at the median it would hold about ${money(r.inv * (1 - C.reference_days / days))} less${independent ? "" : ", though a system may keep stock for sister hospitals here"}`);
  if (independent && r.apd != null) parts.push(`. It pays its bills in ${r.apd} days of expenses`);
  return parts.join("") + ".";
}

// Housekeeping, dietary, maintenance, plant and linen against general acute hospitals of the same size
// (data/squeeze/services.json: [cost per adjusted patient day, size-band median, dollars above, mode]).
function servicesLine(svc, summary) {
  const names = Object.fromEntries(((summary && summary.services && summary.services.services) || []).map((s) => [s.line, s.name.toLowerCase()]));
  const above = Object.entries(svc).filter(([, v]) => v[2] > 0).sort((p, q) => q[1][2] - p[1][2]);
  if (!above.length) return "At or below the median for hospitals its size, at its local wages, on housekeeping, dietary, maintenance and linen.";
  const total = above.reduce((s, [, v]) => s + v[2], 0);
  return [`${money(total)} a year above the median for hospitals its size at its local wages, after overhead allocation: `,
    above.slice(0, 3).map(([k, v]) => `${names[k] || k} ${money(v[2])} (${unitMoney(v[0])} against ${unitMoney(v[1])} per adjusted patient day, ${{ "in-house": "run in-house", contracted: "contracted", mixed: "partly contracted" }[v[3]]})`).join("; "),
    ". Compared by size and the CMS wage index, not matched peers; plant operations is left out because it carries building costs. ", el("a", { href: "#/inputs" }, "In-house against contracted"), "."];
}

// The squeeze verdict at the top of a general acute card.
function squeezePanel(r, summary) {
  const body = el("div", {}), spendBody = el("div", {});
  const steps = el("div", { class: "chart steps" });
  const strip = el("div", { class: "chart strip2" });
  const share = () => pct(scenario.values.gap_close);
  const pts = (v) => `${(v * 100).toFixed(1)} points`;
  function paint() {
    const a = scenario.values;
    const x = verdict(r, a);
    const lines = [];
    spendBody.replaceChildren(el("dl", { class: "sq" },
      el("dt", {}, "Against hospitals like it"), el("dd", {}, r.gp == null
        ? "Not measured: supply or drug spend could not be benchmarked, or sits outside the plausible range."
        : [r.gp === 0 ? `It spends at or below its 25 closest look-alikes on supplies and drugs (${signedPct(r.gap_pct)}).`
          : `${money(r.gp)} a year above its 25 closest look-alikes on supplies and drugs (${signedPct(r.gap_pct)}).`,
          gapTable(r)]),
      el("dt", {}, "Inside its system"), el("dd", {}, systemLine(r)),
      r.invd != null ? el("dt", {}, "Supplies and drugs on hand") : null,
      r.invd != null ? el("dd", {}, `${r.invd} days of what comparable hospitals spend in a day${view.sqSummary?.inventory ? ` (hospitals within 5% of their peers hold a median ${view.sqSummary.inventory.near_peers_median_days})` : ""}.`,
        stockAbove(r, view.sqSummary)) : null,
      view.svc ? el("dt", {}, "Support services") : null,
      view.svc ? el("dd", {}, servicesLine(view.svc, view.sqSummary)) : null));
    if (x.v === "incomplete") {
      lines.push(el("p", {}, "This hospital's latest report is missing revenue, operating income, supply, drug or Medicaid figures, so the squeeze cannot be sized."));
    } else {
      const parts = [["supplies", r.s * (a.supply_price + a.tariff_supply)], ["drugs", r.d * a.drug_price], ["Medicaid revenue", r.m * a.medicaid_cut]];
      if (a.opps_340b && r.o340) parts.push([r.o340 > 0 ? "2027 outpatient rule" : "2027 outpatient rule, a gain", Math.abs(r.o340 * a.opps_340b)]);
      lines.push(el("p", { class: "verdict " + x.v }, el("strong", {}, VERDICTS[x.v].label), " ", el("span", { class: "muted" }, VERDICTS[x.v].note)));
      lines.push(el("dl", { class: "sq" },
        el("dt", {}, "Exposure"), el("dd", {}, `${money(x.shock)} a year, ${pts(x.shock / r.npr)} of margin (`,
          parts.map(([k, v]) => `${k} ${money(v)}`).join(", "), ")"),
        el("dt", {}, "Margin on patient care"), el("dd", {}, `${pct(r.oi / r.npr, 1)} before, ${pct(x.after / r.npr, 1)} after (${money(r.oi)} to ${money(x.after)})`),
        r.gp ? el("dt", {}, "What its own gap could cover") : null,
        r.gp ? el("dd", {}, `Closing ${share()} of its ${money(r.gp)} gap to look-alikes is worth ${money(x.offset)} a year.`) : null,
        r.b340 ? el("dt", {}, "340B") : null,
        r.b340 ? el("dd", {}, `In the program as ${r.b340t}${r.b340y ? ` since ${r.b340y}` : ""}, with ${r.cp} active contract pharmacies${r.cpp != null && r.cp ? `, ${pct(r.cpp)} of them owned by an insurer or its PBM` : ""} (HRSA). Drug peers are other 340B hospitals.`,
          r.o340 != null ? ` Under Medicare's 2027 outpatient rule it ${r.o340 > 0 ? "loses" : "gains"} about ${money(Math.abs(r.o340))} a year beyond the annual update, by CMS's estimate${r.a340 ? "" : "; it is exempt from the drug cut"} (`  : "",
          r.o340 != null ? el("a", { href: "#/hospitals" }, "how this is sized") : "", r.o340 != null ? ")." : "") : null));
    }
    body.replaceChildren(...lines);
    if (x.v !== "incomplete") requestAnimationFrame(() => drawSteps(steps, r, a, x));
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
  const spendPanel = el("section", { class: "panel squeeze" },
    el("p", { class: "eyebrow" }, "Where it spends more than hospitals like it"),
    strip,
    el("p", { class: "muted small" }, "Each faint dot is a general acute hospital's supply and drug spend against its own 25 closest look-alikes; the blue dot is this hospital, orange dots its sister hospitals in the same system."),
    spendBody,
    el("p", { class: "muted small" }, "Each line is measured differently and they overlap, so they are not added together. Gaps are where to look, not proof of waste."));
  const panel = el("section", { class: "panel squeeze" },
    el("p", { class: "eyebrow" }, `If supply costs rise and Medicaid is cut, 2026 to 2028`),
    el("p", { class: "muted small" }, `${PRESSURES} Applied to this hospital's ${r.year} cost report:`),
    el("p", { class: "eyebrow" }, "Margin on patient care, a year"),
    steps,
    el("p", { class: "muted small" }, "Black marks are levels of margin; orange steps take margin away, blue steps add it back. The scale starts at the lowest level, not at zero, so the steps stay visible. Change the assumptions below and the steps follow."),
    body,
    sliders(summary, paint, { compact: true }),
    el("p", { class: "muted small" }, el("a", { href: "#/hospitals" }, "How this is calculated"), ". A stress test, not a forecast."));
  requestAnimationFrame(() => drawPosition(strip, r));
  return [spendPanel, panel];
}

// Waterfall of patient-care margin: as filed, each pressure, after, and what closing the gap gets back.
function drawSteps(node, r, a, x) {
  if (!node.isConnected) return;
  const items = [["As filed", r.oi, "total"],
    ["Supply prices and tariffs", -r.s * (a.supply_price + a.tariff_supply), "step"],
    ["Drug prices", -r.d * a.drug_price, "step"],
    ["Medicaid cut", -r.m * a.medicaid_cut, "step"]];
  if (a.opps_340b && r.o340) items.push(["2027 outpatient rule", -r.o340 * a.opps_340b, "step"]);
  items.push(["After the pressures", x.after, "total"]);
  if (x.offset) { items.push([`Close ${pct(a.gap_close)} of the gap`, x.offset, "step"]); items.push(["After closing it", x.after + x.offset, "total"]); }
  const base = [];
  let run = 0;
  for (const [, v, kind] of items) {
    if (kind === "total") { run = v; base.push(Math.min(0, v)); continue; }
    base.push(Math.min(run, run + v)); run += v;
  }
  // A bridge: levels are short markers, each step a floating bar between levels. The axis spans
  // the levels, not zero, so steps stay visible next to a large margin.
  const levels = items.map(([, v, kind], i) => (kind === "total" ? v : base[i] + Math.abs(v)));
  const lowest = Math.min(...items.map(([, v, kind], i) => (kind === "total" ? v : base[i])), ...levels);
  const highest = Math.max(...levels);
  const pad = Math.max((highest - lowest) * 0.18, Math.abs(highest) * 0.02, 1);
  const bars = items.map(([name, v, kind], i) => {
    const lo = kind === "total" ? v : base[i], hi = kind === "total" ? v : base[i] + Math.abs(v);
    const color = kind === "total" ? css("--ink") : css(v >= 0 ? "--accent" : "--twin");
    return { name, kind, value: [i, lo, hi, v], itemStyle: { color } };
  });
  if (node.clientWidth < 520) return drawStepsNarrow(node, items, bars, lowest - pad, highest + pad);
  const inst = echarts.getInstanceByDom(node) || chart(node);
  inst.setOption({
    grid: { left: 70, right: 16, top: 24, bottom: 58 },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.name}: ${money(p.data.value[3])}` },
    xAxis: { type: "category", data: items.map((d) => d[0]), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--muted"), fontSize: 11, interval: 0, width: 70, overflow: "break", lineHeight: 13 } },
    yAxis: { type: "value", min: lowest - pad, max: highest + pad, scale: true, axisLabel: { color: css("--muted"), formatter: (v) => minus(money(v, 0)) },
      splitNumber: 4, splitLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "custom", data: bars, renderItem: (params, api) => {
      const i = api.value(0), p0 = api.coord([i, api.value(1)]), p1 = api.coord([i, api.value(2)]);
      const w = api.size([1, 0])[0] * 0.56;
      const total = bars[params.dataIndex].kind === "total";
      const h = total ? 4 : Math.max(2, p0[1] - p1[1]);
      return { type: "group", children: [
        { type: "rect", shape: { x: p0[0] - w / 2, y: total ? p0[1] - 2 : p1[1], width: w, height: h, r: total ? 1 : 3 }, style: api.style() },
        { type: "text", style: { x: p0[0], y: (total ? p0[1] : p1[1]) - 6, text: minus(money(api.value(3))), align: "center", verticalAlign: "bottom",
          fill: css(total ? "--ink" : "--muted"), font: `${total ? 600 : 400} 11px IBM Plex Sans` } }] };
    }, encode: { x: 0, y: [1, 2] } }],
  }, true);
}

function drawStepsNarrow(node, items, bars, lo, hi) {
  node.style.height = `${items.length * 46 + 36}px`;
  const lw = Math.round(node.clientWidth * 0.46);
  const inst = echarts.getInstanceByDom(node) || chart(node);
  inst.setOption({
    grid: { left: lw, right: 12, top: 6, bottom: 28, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.name}: ${money(p.data.value[3])}` },
    yAxis: { type: "category", inverse: true, data: items.map((d) => d[0]), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { width: lw - 10, overflow: "truncate", formatter: (v, i) => { const [, val, kind] = items[i]; const nm = v === "Supply prices and tariffs" ? "Supply prices, tariffs" : v;
        return `{n|${nm}}\n{${kind === "total" ? "t" : "v"}|${kind !== "total" && val > 0 ? "+" : ""}${minus(money(val))}}`; },
        rich: { n: { color: css("--ink"), fontSize: 12, align: "right" }, t: { color: css("--ink"), fontSize: 12, fontWeight: 600, align: "right", lineHeight: 16 },
          v: { color: css("--muted"), fontSize: 12, align: "right", lineHeight: 16 } } } },
    xAxis: { type: "value", min: lo, max: hi, scale: true, splitNumber: 2, axisLabel: { color: css("--muted"), formatter: (v) => minus(money(v, 0)) },
      splitLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "custom", data: bars, renderItem: (params, api) => {
      const i = api.value(0), p0 = api.coord([api.value(1), i]), p1 = api.coord([api.value(2), i]);
      const h = api.size([0, 1])[1] * 0.46;
      const total = bars[params.dataIndex].kind === "total";
      return { type: "rect", shape: total ? { x: p0[0] - 2, y: p0[1] - h / 2, width: 4, height: h, r: 1 }
        : { x: p0[0], y: p0[1] - h / 2, width: Math.max(2, p1[0] - p0[0]), height: h, r: 3 }, style: api.style() };
    }, encode: { y: 0, x: [1, 2] } }],
  }, true);
}

// Supplies and drugs against peers: every general acute hospital as a faint dot, this one and its sisters marked.
function drawPosition(node, r) {
  if (!node.isConnected || !view.sqBy) return;
  const rows = [...view.sqBy.values()];
  const clip = (v) => Math.max(-50, Math.min(150, v * 100));
  const jitter = (c) => { let h = 0; for (const ch of c) h = (h * 31 + ch.charCodeAt(0)) % 997; return (h / 997 - 0.5) * 0.5; };
  const all = [], sis = [], me = [];
  [["sp", 0], ["dp", 1]].forEach(([k, y]) => {
    for (const h of rows) {
      if (h[k] == null) continue;
      const pt = { value: [clip(h[k]), y + jitter(h.ccn)], name: titleCase(h.name), raw: h[k], ccn: h.ccn };
      if (h.ccn === r.ccn) me.push({ ...pt, value: [clip(h[k]), y] });
      else if (r.sys && h.sys === r.sys) sis.push(pt);
      else all.push(pt);
    }
  });
  const fmt = (v) => signedPct(v);
  const nw = node.clientWidth < 520;
  const short = { "Sister hospitals": "Same system", "Other hospitals": "All others" };
  const inst = chart(node);
  inst.setOption({
    grid: { left: labelWidth(node, 150), right: 16, top: 34, bottom: 40, outerBoundsMode: "none" },
    legend: { top: 0, left: nw ? 0 : labelWidth(node, 150), itemGap: nw ? 8 : 10, textStyle: { color: css("--muted") }, formatter: (n) => (nw ? short[n] || n : n),
      data: ["This hospital", ...(sis.length ? ["Sister hospitals"] : []), "Other hospitals"] },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.name}: ${fmt(p.data.raw)} against its peers` },
    graphic: me.length ? [] : [{ type: "text", right: 16, top: 34, style: { text: "This hospital's spend could not be benchmarked", fill: css("--ink"), font: "600 12px IBM Plex Sans",
      backgroundColor: css("--panel"), padding: [3, 6] } }],
    xAxis: { type: "value", min: -50, max: 150, interval: 50, axisLabel: { color: css("--muted"), formatter: (v) => (v < 0 ? `\u2212${-v}%` : `${v > 0 ? "+" : ""}${v}%`) },
      axisLine: { onZero: false, lineStyle: { color: css("--line") } }, splitLine: { lineStyle: { color: css("--line") } }, name: "Spend against closest peers", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") } },
    yAxis: { type: "value", min: -0.5, max: 1.5, interval: 0.5, inverse: true, axisTick: { show: false }, axisLine: { show: false }, splitLine: { show: false },
      axisLabel: { color: css("--ink"), width: labelWidth(node, 150) - 12, overflow: "break", formatter: (v) => (v === 0 ? "Supplies and implants" : v === 1 ? "Drugs and pharmacy" : "") } },
    series: [
      { type: "scatter", name: "Other hospitals", data: all, symbolSize: 4, itemStyle: { color: css("--muted"), opacity: 0.14 }, large: true },
      { type: "scatter", name: "Sister hospitals", data: sis, symbolSize: 8, itemStyle: { color: css("--twin"), borderColor: css("--panel"), borderWidth: 1 } },
      { type: "scatter", name: "This hospital", data: me, symbolSize: 16, itemStyle: { color: css("--accent"), borderColor: css("--panel"), borderWidth: 2 }, z: 5,
        label: { show: true, position: "top", color: css("--ink"), fontWeight: 600, formatter: (p) => minus(fmt(p.data.raw)) } },
    ],
  });
  inst.on("click", (p) => { if (p.data && p.data.ccn && p.data.ccn !== r.ccn) location.hash = `#/${p.data.ccn}`; });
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
    card.type === "STH" ? el("p", { class: "use" }, el("strong", {}, "Use this to "), "prepare for a budget review or a supplier negotiation: where this hospital spends more than hospitals like it, what 2027 does to its margin, and which comparable hospital to call.") : null,
    card.type === "STH" && view.sq ? el("p", { class: "more" }, el("a", { class: "pill", href: `#/brief/${view.ccn}` }, "One-page brief to print")) : null,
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
  const odd = view.sq && view.sq.npr && view.sq.oi / view.sq.npr < -0.5
    ? el("p", { class: "notice" }, `Read this card with care: its cost report shows a margin on patient care of ${minus(pct(view.sq.oi / view.sq.npr))}. `,
      "Hospitals run by a county, a state or a university often book tax support and other public funding outside patient revenue, and some reports are filed in unusual ways. A figure this low says more about how the report is filed than how the hospital runs, and its other comparisons may be affected too.")
    : null;
  $("#app").replaceChildren(...head, odd || "", ...(sq || []), controls, spendSection,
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
  const [cards, tx, sqd, svc] = await Promise.all([loadState(entry.s || "XX"), getJSON("data/transplant/by_ccn.json").catch(() => ({})),
    loadSqueeze().catch(() => null), getJSON("data/squeeze/services.json").catch(() => ({}))]);
  view.svc = svc[ccn] || null;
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
  nav.replaceChildren(...sections.filter((x) => x.nav).map((x) => el("a", { href: `#/${x.path}` }, x.nav)));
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
