// Hospital Supply Spending. Plain ES modules, no build step. Reads the JSON written by export/export_*.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, charts, chart, disposeCharts, scenario, orgName, setScenario, minus, labelWidth, entity340b } from "./lib.js";
import { renderNav as siteNav, decorate } from "./nav.js";
import sections from "./sections/index.js";
import { loadSqueeze, sliders, PRESSURES } from "./sections/squeeze-ui.js";
import { verdict, VERDICTS, operators, byOwnership } from "./sections/squeeze-math.js";
import { drawOperators } from "./sections/operators.js";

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

// Two kinds of state: data that has been loaded, which is kept, and what is on screen now, which is
// replaced with each page.
const store = { index: null, metrics: null, meta: null, peers: null, insights: null, states: new Map() };
const view = { ccn: null, card: null, yi: 0, mode: "cmi" };

// Load a state's hospitals the first time one is opened, and reuse the file after that.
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
// Gaps are worked out here from stored costs and peer medians, so switching how peers are chosen needs
// no new data. Extreme gaps are flagged and kept out of totals, because they usually mean a cost was
// booked elsewhere.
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
// Three years back, not one: a single year moves too much with timing and one-off purchases.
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
  const opt = (p) => getJSON(p).catch(() => null);
  const [sq, ins, buyers, sales, tx, dev, bench, SOC, BUN, EQ, IMP, PP, MIX] = await Promise.all([loadSqueeze(), getJSON("data/insights.json"),
    getJSON("data/buyers/summary.json"), getJSON("data/buyers/sales.json"),
    getJSON("data/transplant/insights.json").catch(() => null), getJSON("data/devices/insights.json").catch(() => null), getJSON("data/benchmark.json"),
    opt("data/inputs/site_of_care.json"), opt("data/inputs/bundle_implants.json"), opt("data/inputs/equipment.json"), opt("data/implants.json"), opt("data/drugs/pricing_power.json"), opt("data/inputs/spending_mix.json")]);
  const [AB, JT, ARC] = await Promise.all(["data/dollar/ablation.json", "data/dollar/joint.json", "data/architecture.json"].map(opt));
  const BM = bench.summary;
  if (token !== homeToken || location.hash.split("/")[1]) return;
  const { summary } = sq;
  const S = summary.systems, T = summary.system_test, H = summary.headline, C = summary.inventory?.cash;
  const pts = (v) => Math.round(v * 100);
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
  // Lines: only the first and last points are marked and labelled.
  const ends = (n, txt) => ({ symbolSize: (v, p) => (p.dataIndex === 0 || p.dataIndex === n - 1 ? 5 : 0),
    label: { show: true, position: "top", fontSize: 10, color: css("--ink"), formatter: (p) => (p.dataIndex === 0 || p.dataIndex === n - 1 ? txt(p.value) : "") } });
  const miniCurve = (n) => chart(n).setOption(base({
    xAxis: { type: "category", data: summary.curve.map((c) => `${Math.round(c.price * 100)}%`), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 10, interval: 9 } },
    grid: { left: 36, right: 40, top: 20, bottom: 18 },
    yAxis: { ...ax, type: "value", min: 0 }, series: [{ type: "line", silent: true, data: summary.curve.map((c) => c.turn_negative), lineStyle: { color: css("--twin"), width: 2 },
      itemStyle: { color: css("--twin") }, areaStyle: { color: css("--twin-soft") }, ...ends(summary.curve.length, (v) => `${v} hospitals`) }] }));
  const miniBuyers = (n) => chart(n).setOption(base({ grid: { left: 70, right: 40, top: 4, bottom: 4 },
    yAxis: { type: "category", inverse: true, data: ["Sold", "Not sold"], axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--muted"), fontSize: 11 } },
    xAxis: { ...ax, type: "value", max: (v) => v.max * 1.25 },
    series: [{ type: "bar", silent: true, barWidth: 12, data: [{ value: buyers.rate, itemStyle: { color: css("--twin") } }, { value: buyers.expected_rate, itemStyle: { color: css("--muted") } }],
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
  // Lead: what one year of pressure takes from hospital margins, and which systems carry it.
  const dflt = summary.defaults;
  const totalShock = sq.rows.reduce((t, h) => { const x = verdict(h, dflt); return x.v === "incomplete" ? t : t + x.shock; }, 0);
  const ops = operators(sq.rows, dflt, summary.ahrq_systems);
  const G = byOwnership(ops);
  const top = [...ops].sort((p, q) => q.sd - p.sd).slice(0, 15);
  const hero = el("div", { class: "panel chart" });
  minis.push([hero, (n) => drawOperators(n, top)]);
  const pt = (v) => (v * 100).toFixed(1);
  // The findings, one line each, newest policy first. Numbers come from each memo's own data file.
  const bn = (v) => money(v, v >= 1e9 ? 1 : 0), pr = (v) => `${Math.round(Math.abs(v) * 100)}%`;
  const found = [];
  let socStory = null;
  if (SOC) {
    const F = SOC.families, w = (y) => F.filter((f) => f.wave === y).reduce((a, f) => a + f.implant_total + f.supply_total + f.drug_total, 0);
    const tv = F.find((f) => f.family === "Catheter heart valve replacement and repair");
    // Against a control: traditional Medicare inpatient counts fell for every kind of case as patients moved to Medicare Advantage.
    const P = SOC.precedent || {}, hk = P["Hip and knee replacement"], io = P["Surgery still inpatient-only"];
    const hkFall = hk && io && hk["2017"] && io["2017"] && hk["2024"] && io["2024"] ? [hk["2024"] / hk["2017"] - 1, io["2024"] / io["2017"] - 1] : null;
    if (hkFall) socStory = ["#/site-of-care", "Surgery leaving the hospital · implant makers and surgery centers",
      "When Medicare lets surgery leave the hospital admission, inpatient cases fall fast and the implant dollars follow",
      `After hip and knee replacement got that permission, traditional Medicare's inpatient hip and knee cases fell ${pr(hkFall[0])} from 2017 to 2024, against ${pr(hkFall[1])} for surgery that stayed inpatient-only. The heart and brain surgery expected next carries ${bn(w(2028))} a year of implants, supplies and drugs${tv ? `, ${bn(tv.implant_total)} of it in catheter heart valves and valve repair clips` : ""}.`,
      "Follow the surgery →"];
    found.push(["#/site-of-care", "Surgery leaving the hospital admission", `Inpatient stays for the surgery Medicare also pays as outpatient from 2027 use ${bn(w(2027))} a year of implants, supplies and drugs, mostly in complex stays that will stay inpatient; the heart and brain surgery expected next uses ${bn(w(2028))}${tv ? `, ${bn(tv.implant_total)} of it in catheter heart valves and valve repair clips` : ""}.${hkFall ? ` After hip and knee replacement got the same permission, traditional Medicare's inpatient hip and knee cases fell ${pr(hkFall[0])} from 2017 to 2024, against ${pr(hkFall[1])} for surgery that stayed inpatient-only.` : ""}`]);
  }
  if (BUN) {
    const T = BUN.totals, sp = BUN.episodes.filter((e) => e.episode === "Spinal fusion").reduce((a, e) => a + e.status.none, 0);
    found.push(["#/bundles", "Implants inside Medicare's surgical bundles", `Up to ${bn(T.team)} a year of traditional Medicare implant cost sits in surgeries that hospitals now answer for under a Medicare bundle, and ${bn(T.team + T.cjrx_joints)} from 2028 at today's volumes, when hip and knee replacement joins nationwide. ${bn(sp)} of spinal fusion implants stays outside both models.`]);
  }
  if (PP) found.push(["#/makers", "Generic injectable prices", `Medicare's price for a generic injectable with one maker rose a median ${pr(PP.drift_1.median)} a year; after CMS listed a new maker for a drug with one or two, its price fell about ${PP.entry12_clean_4q ? `${pr(PP.entry12_clean_4q.median)} to ` : ""}${pr(PP.entry12_4q.median)} within a year compared with similar drugs, and part of that fall began before the listing.`]);
  if (EQ) {
    const P = EQ.panel, a = P[0], b = P[P.length - 1];
    found.push(["#/equipment", "Equipment buying", `Across ${EQ.panel_n.toLocaleString()} hospitals reporting every year, equipment purchases rose ${pr(b.purchases / a.purchases - 1)} from 2011 to 2024 while operating expense rose ${pr(b.opex / a.opex - 1)}, in current dollars, so equipment fell from ${(a.share * 100).toFixed(1)}% to ${(b.share * 100).toFixed(1)}% of spending. Last year's margin moves purchases only slightly.`]);
  }
  if (MIX) found.push(["#/spending", "Where hospital spending went", `Drugs rose from ${(MIX.main.drugs.share_a * 100).toFixed(1)}% to ${(MIX.main.drugs.share_b * 100).toFixed(1)}% of hospital operating expense from 2011 to 2024, the largest gain of any named input, with ${pr(MIX.drug_top_tenth)} of the increase at one hospital in ten. Only the unnamed remainder (purchased services, IT, insurance and other costs) gained more. Salaries, benefits and depreciation lost share; supplies charged to patients held theirs.`]);
  if (IMP) found.push(["#/implants", "Implant cost inside health systems", `Up to ${money(IMP.summary.above_system_best, 0)} a year of traditional Medicare implant cost sits above what the lowest-cost quarter of hospitals in the same system already reach, and the same hospitals sit high year after year.`]);
  found.push(["#/systems", "Multi-state nonprofit systems", "Hospitals in nonprofit systems spanning five or more states report about 9% lower operating cost per adjusted discharge than similar hospitals in single-state nonprofit systems, and about 13% lower clinical cost other than salaries. Linked with lower cost; scale may not be the cause."]);
  found.push(["#/inputs", "Supplies, drugs and services", `${BM.supply_flags} hospitals were in the costliest quarter on supplies for the patients and services they have, in both 2023 and 2024. Hospitals that contracted out housekeeping saw its cost rise about 4% more than peers did.`]);
  const ORDER = ["#/implants", "#/site-of-care", "#/bundles", "#/inputs", "#/systems", "#/makers", "#/equipment", "#/spending"];
  found.sort((a, b) => ORDER.indexOf(a[0]) - ORDER.indexOf(b[0]));
  const findingRow = ([href, page, text]) => el("a", { class: "finding homerow", href }, el("p", { class: "eyebrow" }, page), el("p", {}, text));
  // Follow the dollar: each card leads with the takeaway, with its number in context.
  const usd = (v) => "$" + Math.round(v).toLocaleString("en-US");
  const r100 = (v) => usd(Math.round(v / 100) * 100);
  const story = (href, eyebrow, head, body, more) => el("a", { class: "story-card", href }, el("p", { class: "eyebrow" }, eyebrow), el("h3", {}, head), el("p", {}, body), el("span", { class: "more" }, more));
  const stories = [];
  if (AB) {
    const s = AB.series[AB.code], prev = s[s.length - 2], last = s[s.length - 1];
    stories.push(story("#/dollar/ablation", "Heart ablation · hospitals and device makers",
      "Ablation devices got costlier faster than Medicare's rate could follow, and hospitals carried the gap",
      `By CMS's own estimate, a case in the ablation payment group cost hospitals ${r100(AB.lag.cost_2025 - AB.lag.paid_2025)} more than Medicare's 2025 rate as pulsed field catheters spread: ${pct(AB.lag.ratio - 1, 0)} over, against ${pct(AB.lag.median_ratio - 1, 0)} for a typical group. Medicare sets rates from costs two years old, so its 2027 rate rises ${pct((last.rate - prev.rate) / prev.rate, 0)} to catch up.`,
      "Follow the ablation dollar →"));
  }
  if (JT) {
    const op = JT.settings[1], asc = JT.settings[2];
    stories.push(story("#/dollar/joint", "Knee replacement · surgery centers and implant makers",
      "At a surgery center, the implant takes most of what Medicare pays for a knee",
      `CMS counts ${r100(asc.implant)} of the ${r100(asc.payment)} surgery-center payment as implant cost, leaving ${r100(asc.rest)} for staff, room and everything else, against ${r100(op.rest)} at a hospital outpatient department. As knee replacements move to surgery centers, implant price decides whether the program pays.`,
      "Follow the knee dollar →"));
  }
  if (socStory) stories.push(story(...socStory));
  const cred = ARC ? el("p", { class: "muted small cred" }, `Built from ${ARC.sources.files_in_used_folders} federal data files through ${ARC.counts.models} dbt models. ${ARC.build.tests.passed} of ${ARC.counts.tests} data tests pass and ${ARC.build.tests.warned} raise warnings; rebuilt ${ARC.generated}. `, el("a", { href: "#/build" }, "How it's built →")) : null;
  $("#app").replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Public Medicare data · for hospital supply leaders, device investors and data teams"),
      el("h1", {}, "Where hospital money for implants, supplies and equipment goes, one procedure at a time"),
      el("p", { class: "byline" }, "Built by ", el("a", { href: "https://nakhg.github.io/", target: "_blank", rel: "noopener" }, "George Nakhleh"),
        " from public federal data. ", el("a", { href: "#/build" }, "How it's built"), " · ",
        el("a", { href: "https://github.com/NakhG/hospital-cards", target: "_blank", rel: "noopener" }, "Code on GitHub"), " · ",
        el("a", { href: "https://nakhg.github.io/supply-chain-game/", target: "_blank", rel: "noopener" }, "Play the supply chain game"))),
    stories.length ? el("h2", {}, "Follow the dollar") : null,
    stories.length ? el("div", { class: "story-cards" }, ...stories) : null,
    cred,
    el("h2", {}, "Findings"),
    el("div", { class: "findings home" }, ...found.map(findingRow)),
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Stress test"),
      el("h2", {}, `One year of Medicaid cuts and rising costs would take ${money(totalShock)} from hospital margins, and it falls hardest on nonprofit and public systems`),
      el("p", { class: "deck" },
        `Investor-owned chains' hospitals would lose ${pt(G["Investor-owned"].pts)} points of a ${pct(G["Investor-owned"].before, 0)} margin. Nonprofit systems would lose ${pt(G.Nonprofit.pts)} points of ${pct(G.Nonprofit.before, 0)}, and public systems ${pt(G.Public.pts)} of ${pct(G.Public.before, 0)}. `,
        "Those nonprofit and public systems are also the largest buyers of supplies and drugs."),
      el("p", {}, "The pressures: the 2025 law's Medicaid cuts, scaled to each state's share; supply and drug prices rising faster than revenue; and Medicare's 2027 outpatient rule. Each hospital's latest cost report is run through one year of them. Below, the 15 systems that buy the most supplies and drugs, ranked by that spend: the hollow dot is their hospitals' margin today, the coloured dot after the pressures.")),
    hero,
    el("p", { class: "muted small" }, "Margins are the systems' hospitals' combined margin on their Medicare cost reports, including other income: hospital books, not company accounts. They leave out interest, taxes and corporate costs not charged to hospitals, so for investor-owned chains they run well above reported company margins; the change is the comparable part. Systems as defined by AHRQ's Compendium of U.S. Health Systems (2023). ",
      el("a", { href: "#/hospitals" }, "Every system and hospital, with the assumptions you can change"), ". ",
      el("a", { href: "#/memo" }, "The stress-test memo: why the chains are insulated, and what it means for suppliers"), ". ",
      el("a", { href: "#/pricefiles" }, "Field guide: reading hospital price files"), "."),
    el("h2", {}, "Tools and method"),
    el("div", { class: "findings home" },
      row("#/hospitals", "Hospitals", `One year of a Medicaid cut, supply and drug prices rising faster than revenue, and Medicare's 2027 outpatient rule would push ${H.turn_negative} of ${H.positive_before.toLocaleString()} hospitals now above zero on total margin below it, ${H.thin_cash} of them with under 90 days of cash. The Medicaid cut does most of it. The chart: how the count grows as prices rise from 0% to 20%.`, miniCurve, "Which hospitals would a Medicaid cut push into losses?"),
      row("https://nakhg.github.io/supply-chain-game/", "Game", "Play a health system, a purchasing group or a distributor in 2027 or 2032. Build margin from the same supply dollar without letting the relationship overheat.", null, "Can you run the playbook from the other side of the table?"),
      row("#/playbook", "Playbook", "The yearly routine for getting money back from suppliers, group purchasing organizations and distributors, and for narrowing the implant choices that cost the most, with links to the data pages that support it.", null, "What should a supply chain team do every year?"),
      row("#/build", "How it's built", `One pipeline from ${ARC ? ARC.sources.files_in_used_folders : "the"} federal data files to every number here, with a probe behind each claim, and a design for running the same architecture on a health system's own supply chain data.`, null, "Can the numbers be trusted?")),
    el("p", { class: "muted small" }, "Dollar figures built from claims cover traditional (fee-for-service) Medicare patients, so the market behind each one is larger. Cost-report figures cover every patient, as hospitals filed them. Gaps mark places to look."));
  requestAnimationFrame(() => minis.forEach(([box, draw]) => draw(box)));
}

// Supplies and drugs separately, with the sister hospital's position beside them.
// The booking-proof benchmark (export/export_benchmark.py): supply cost against what hospitals
// with the same service mix, size, teaching, programs, 340B and state spend.
const BENCH_NOTES = {
  few_medicare: "it sees few traditional Medicare patients, so Medicare data describe its patients poorly",
  public: "it is publicly owned, and public hospitals often report costs differently",
  academic: "it is a major teaching hospital, whose rarest and most complex care the case mix may not capture",
  small: "it has under 60 beds, where a few costly cases move the figures",
};
function benchLine({ s, h }) {
  const parts = [`Supply cost per adjusted discharge ${signedPct(h.s)} against what hospitals with its service mix, size, teaching, programs, 340B status and state spend (${s.year}).`];
  if (h.sf) parts.push(` In the costliest quarter in both ${s.years[0]} and ${s.years[1]}, on the supply lines and on all non-salary clinical cost, about ${money(h.sx)} above the level that marks the costliest quarter. A place to look, not a saving.`);
  else if (h.s > s.supply_level) parts.push(" High on the supply lines, but not on all non-salary clinical cost or not both years, so part of it may be where costs are booked.");
  if (h.df) parts.push(` Its drug cost is also in the costliest quarter both years, which public data cannot separate from infusion, specialty pharmacy or 340B volume.`);
  if (h.notes.length && (h.sf || h.s > s.supply_level)) parts.push(` Read with care: ${h.notes.map((k) => BENCH_NOTES[k]).join("; ")}.`);
  parts.push(" This model differs from the 25 look-alikes below, which compare the supply lines alone, so the two figures can disagree.");
  return parts.join("");
}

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
  const parts = [` That is ${Math.round(days)} days of its own supply and drug spend, against a median of ${C.reference_days}`];
  if (days > 2 * C.reference_days) parts.push(`, well above most hospitals${independent ? "" : ", though a system may keep stock for sister hospitals here"}. Days depend partly on which spending the cost report's supply lines capture`);
  if (independent && r.apd != null) parts.push(`. It pays its bills in ${r.apd} days of expenses`);
  return parts.join("") + ".";
}

// Housekeeping, dietary, maintenance, plant and linen against general acute hospitals of the same size
// (data/squeeze/services.json: [cost per adjusted patient day, size-band median, dollars above, mode]).
function servicesLine(svc, summary) {
  const names = Object.fromEntries(((summary && summary.services && summary.services.services) || []).map((s) => [s.line, s.name.toLowerCase()]));
  const above = Object.entries(svc).filter(([, v]) => v[2] > 0).sort((p, q) => q[1][2] - p[1][2]);
  if (!above.length) return "At or below the median for hospitals its size, at its local wages, on housekeeping, dietary, maintenance and linen.";
  return ["Above the median for hospitals its size at its local wages, per adjusted patient day after overhead allocation: ",
    above.slice(0, 3).map(([k, v]) => `${names[k] || k} ${unitMoney(v[0])} against ${unitMoney(v[1])} (${{ "in-house": "run in-house", contracted: "contracted", mixed: "partly contracted" }[v[3]]})`).join("; "),
    ". Overhead allocation and how a department is booked move these figures, so they are a question to ask, not dollars to save. Plant operations is left out because it carries building costs. ", el("a", { href: "#/inputs" }, "In-house against contracted"), "."];
}

// The squeeze verdict at the top of a general acute card.
function squeezePanel(r, summary) {
  const body = el("div", {}), spendBody = el("div", {});
  const steps = el("div", { class: "chart steps" });
  const strip = el("div", { class: "chart strip2" });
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
      view.bench && view.bench.h ? el("dt", {}, "For what it treats") : null,
      view.bench && view.bench.h ? el("dd", {}, benchLine(view.bench)) : null,
      el("dt", {}, "Inside its system"), el("dd", {}, systemLine(r)),
      r.invd != null ? el("dt", {}, "Inventory on hand") : null,
      r.invd != null ? el("dd", {}, stockAbove(r, view.sqSummary).trim()) : null,
      view.svc ? el("dt", {}, "Support services") : null,
      view.svc ? el("dd", {}, servicesLine(view.svc, view.sqSummary)) : null));
    if (x.v === "incomplete") {
      lines.push(el("p", {}, "This hospital's latest report is missing revenue, operating income, supply, drug or Medicaid figures, so the squeeze cannot be sized."));
    } else {
      const g = a.revenue_growth || 0;
      const parts = [["supplies", r.s * (a.supply_price + a.tariff_supply - g)], ["drugs", r.d * (a.drug_price - g)], ["Medicaid revenue", r.m * a.medicaid_cut * (r.mf ?? 1)]];
      if (a.opps_340b && r.o340) parts.push([r.o340 > 0 ? "2027 outpatient rule" : "2027 outpatient rule, a gain", Math.abs(r.o340 * a.opps_340b)]);
      lines.push(el("p", { class: "verdict " + x.v }, el("strong", {}, VERDICTS[x.v].label), " ", el("span", { class: "muted" }, VERDICTS[x.v].note)));
      lines.push(el("dl", { class: "sq" },
        el("dt", {}, "Exposure"), el("dd", {}, `${money(x.shock)} a year, ${pts(x.shock / r.npr)} of margin (`,
          parts.map(([k, v]) => `${k} ${money(v)}`).join(", "), ")"),
        el("dt", {}, a.other_income ? "Total margin" : "Margin on patient care"), el("dd", {}, `${money(x.base)} before, ${money(x.after)} after`,
          a.other_income && r.ot ? ` (patient care ${money(r.oi)}, other income ${money(r.ot)})` : ""),
        r.dc != null ? el("dt", {}, "Cash on hand") : null,
        r.dc != null ? el("dd", {}, `${r.dc} days of operating expense${r.dc < 90 ? ", under the 90 days lenders often look for" : ""}.`) : null,
        r.b340 ? el("dt", {}, "340B") : null,
        r.b340 ? el("dd", {}, `In the program as ${entity340b(r.b340t)}${r.b340y ? ` since ${r.b340y}` : ""}, with ${r.cp} active contract pharmacies${r.cpp != null && r.cp ? `, ${pct(r.cpp)} of them owned by an insurer or its pharmacy benefit manager (PBM)` : ""} (HRSA). Drug peers are other 340B hospitals.`,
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
    const lean = view.sqSys ? `, against ${signedPct(view.sqSys.q25)} for the leanest quarter of its system's hospitals` : "";
    const drugLed = r.dg > 0 && r.dg > 2 * Math.max(r.sg || 0, 0);
    return [`On supplies and drugs combined it sits ${signedPct(r.gap_pct)} against comparable hospitals${lean}. Matching that leaner group inside `, el("a", { href: `#/systems/${r.sys}` }, orgName(r.sys_name)), ` is worth up to ${money(r.gs)} a year, an upper bound. `,
      drugLed ? "Most of the gap is drugs, which at a transplant or cancer center usually reflects the patients it treats more than what it pays. " : "",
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
    el("p", { class: "eyebrow" }, "If Medicaid is cut and supply costs rise, one year"),
    el("p", { class: "muted small" }, `${PRESSURES} Applied to this hospital's ${r.year} cost report:`),
    el("p", { class: "eyebrow" }, "Margin, a year"),
    steps,
    el("p", { class: "muted small" }, "Black marks are levels of margin; orange steps take margin away, blue steps add it back. The scale starts at the lowest level, not at zero, so the steps stay visible. Change the assumptions below and the steps follow."),
    body,
    sliders(summary, paint, { compact: true }),
    el("p", { class: "muted small" }, el("a", { href: "#/hospitals" }, "How this is calculated"), ". A stress test, not a forecast."));
  requestAnimationFrame(() => drawPosition(strip, r));
  return [spendPanel, panel];
}

// Waterfall of patient-care margin: as filed, each pressure, after, and what closing the gap gets back.
// A bridge from the margin as filed to the margin after pressure. Two bars would show the size of the
// drop; the steps show which pressure causes it.
function drawSteps(node, r, a, x) {
  if (!node.isConnected) return;
  const g = a.revenue_growth || 0;
  const items = a.other_income && r.ot
    ? [["Patient care, as filed", r.oi, "total"], ["Other income", r.ot, "step"]]
    : [["As filed", r.oi, "total"]];
  items.push(["Supply prices and tariffs", -r.s * (a.supply_price + a.tariff_supply - g), "step"],
    ["Drug prices", -r.d * (a.drug_price - g), "step"],
    ["Medicaid cut", -r.m * a.medicaid_cut * (r.mf ?? 1), "step"]);
  if (a.opps_340b && r.o340) items.push(["2027 outpatient rule", -r.o340 * a.opps_340b, "step"]);
  items.push(["After the pressures", x.after, "total"]);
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
      axisLabel: { width: lw - 10, overflow: "truncate", formatter: (v, i) => { const [, val, kind] = items[i]; const nm = v === "Supply prices and tariffs" ? "Supply prices, tariffs" : v.startsWith("Close ") ? v.replace(" of the supply excess", ", supplies") : v;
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
// Three outcomes are kept apart: measured, not reported, and too extreme to trust. Showing the last two
// as zero would mislead.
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

// Say it in a sentence before showing the table, and call it a position against peers, never a saving.
function summary(card, i, mode) {
  const cats = store.metrics.spend_categories.filter((c) => c.direction === "lower");
  const rows = cats.map((c) => spendAt(card, c.key, i, mode)).filter((r) => r && !r.extreme);
  if (!rows.length) return null;
  const over = rows.filter((r) => r.gap > 0);
  const totalOver = over.reduce((a, r) => a + r.gap, 0);
  const npr = rows[0].npr;
  const worst = [...rows].sort((a, b) => b.gap - a.gap)[0];
  const parts = [];
  if (totalOver > 0) {
    parts.push(el("p", { class: "headline" },
      `Above its 25 look-alikes on ${over.map((r) => r.cat.label.toLowerCase()).join(", ")}, ${money(totalOver)} a year at its own volume.`));
    if (npr > 0) parts.push(el("p", {},
      `That is ${(100 * totalOver / npr).toFixed(1)}% of ${money(npr)} of net patient revenue, a measure of position on the cost report's lines, not a saving: part of it can be where costs are booked, and lines below peers are not netted. `,
      `The largest is ${worst.cat.label.toLowerCase()}, ${signedPct(worst.gapPct)} against peers.`));
  } else {
    parts.push(el("p", { class: "headline" }, "Spends at or below its peers on every supply line it reports."));
  }
  return el("div", { class: "summary" }, ...parts);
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
    card.type === "STH" ? el("p", { class: "use" }, el("strong", {}, "Use this to "), "prepare for a budget review or a supplier negotiation: where this hospital spends more than hospitals like it, what 2027 does to its margin.") : null,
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
    peersPanel(card, yi) || "",
    el("section", {},
      el("h2", {}, "Context"),
      el("p", { class: "context muted" }, "Where this hospital sits among all hospitals of its type that year. These explain a gap; they are not scored."),
      el("details", { class: "panel rows" }, el("summary", {}, "Show all measures"), ...groups.flat())));
}

// The card is assembled from several analyses. Any one of them can be missing for a hospital, and the
// rest still show.
async function renderCard(ccn, year) {
  const entry = store.index.find((h) => h.c === ccn);
  if (!entry) { $("#app").replaceChildren(el("p", {}, "No hospital with that number.")); return; }
  const [cards, tx, sqd, svc, bench] = await Promise.all([loadState(entry.s || "XX"), getJSON("data/transplant/by_ccn.json").catch(() => ({})),
    loadSqueeze().catch(() => null), getJSON("data/squeeze/services.json").catch(() => ({})), getJSON("data/benchmark.json").catch(() => null)]);
  view.svc = svc[ccn] || null;
  view.bench = bench ? { s: bench.summary, h: bench.by_ccn[ccn] || null } : null;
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
    el("p", {}, `Cost report data retrieved ${cr.retrieved || "n/a"}. Values are as filed and have not been audited or corrected here.`),
    el("p", { class: "foot-by" }, "Built by ", el("a", { href: "https://nakhg.github.io/" }, "George Nakhleh")));
}

// ----------------------------------------------------------------- start
// The address after the # decides the page: a named section, a hospital number, or home. That makes
// every view linkable without a server.
function route() {
  closeDrawer();
  disposeCharts();
  const [, first, ...rest] = location.hash.split("/");
  const section = sections.find((x) => x.path === first);
  if (section) {
    view.ccn = null; window.scrollTo({ top: 0 });
    const hash = location.hash;
    $("#app").replaceChildren(el("p", { class: "muted loading" }, "Loading…"));
    Promise.resolve(section.render($("#app"), rest)).then(() => { if (location.hash === hash) decorate($("#app"), hash); });
    return;
  }
  if (first) { const hash = location.hash; Promise.resolve(renderCard(first, rest[0])).then(() => { if (location.hash === hash) decorate($("#app"), hash); }); } else { view.ccn = null; renderHome(); }
}

function renderNav() {
  const nav = $("#nav");
  if (!nav) return;
  siteNav(nav);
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
