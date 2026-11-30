// Hospital Cards. Plain ES modules, no build step. Reads the JSON written by export/export_*.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, charts, chart, disposeCharts, scenario, orgName, setScenario } from "./lib.js";
import sections from "./sections/index.js";
import { loadSqueeze, sliders, PRESSURES } from "./sections/squeeze-ui.js";
import { verdict, VERDICTS } from "./sections/squeeze-math.js";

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

  const row = (href, page, text) => el("a", { class: "finding homerow", href },
    el("p", { class: "eyebrow" }, page), el("p", {}, text));
  $("#app").replaceChildren(
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, "Medical inputs and equipment, from public Medicare data"),
      el("h1", {}, "What US hospitals spend on supplies, drugs and equipment, against the hospitals most like them"),
      el("p", { class: "deck" },
        "Every hospital that takes Medicare files a cost report. Each one's spending on medical inputs is compared with the 25 hospitals most like it in size, teaching, patient mix, case mix and specialty programs, and the gaps are followed up the chain: to the health systems that own hospitals, the buyers who acquire them, and the companies that sell to them.")),
    el("div", { class: "findings home" },
      row("#/inputs", "Inputs", `Hospitals that outspent their closest peers on supplies, drugs, blood and linen did so by ${money(above)} in ${ins.year}. ${C ? `Counted in days of their own spend, ${C.hospitals.toLocaleString()} benchmarked hospitals hold ${money(C.all.dollars)} of stock beyond the median ${C.reference_days} days.` : ""}`),
      row("#/hospitals", "Hospitals", `At sourced assumptions for 2026 to 2028, ${H.turn_negative} of ${H.positive_before.toLocaleString()} hospitals above zero on patient care go below it; closing half their supply and drug gap covers ${H.covered_by_gap_close}. Every hospital has a card.`),
      row("#/systems", "Systems", `Inside ${T.systems} health systems, the middle half of a system's hospitals sits ${pts(T.combined.real)} points apart against peers; random groups of the same hospitals sit ${pts(T.combined.random)} apart. Bringing each to its own system's leanest quarter is worth ${money(S.standardization_total)} a year.`),
      row("#/buyers", "Buyers", `Sold hospitals show financial warning signs about ${Math.round(warn.length / after.length / unsold)} times as often as hospitals that stay with their owner (${pct(warn.length / after.length, 1)} against ${pct(unsold, 1)}).`),
      po && poY ? row("#/transplant", "Organs", `Transplant centers passed on ${pct(po[poY].passed_on / po[poY].acquired)} of the organs they acquired in ${poY}, and the organ procurement organization serving a program explains part of what it pays for each organ.`) : "",
      dev ? row("#/makers", "Suppliers", `FDA recall records for ${dev.makers} device makers, grouped under their current parent companies, with each maker's record against the industry.`) : "",
      row("#/build", "How it's built", "One pipeline from 70 federal files to every number here, with a probe behind each claim, and a design for running the same architecture on a health system's own supply chain data.")),
    el("p", { class: "muted small" }, "Every figure is as hospitals filed it. Gaps are where to look, not proof of waste."));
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
      if (a.opps_340b && r.o340) parts.push([r.o340 > 0 ? "2027 outpatient rule" : "2027 outpatient rule, a gain", Math.abs(r.o340 * a.opps_340b)]);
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
        r.invd != null ? el("dd", {}, `${r.invd} days of what comparable hospitals spend in a day${view.sqSummary?.inventory ? ` (hospitals within 5% of their peers hold a median ${view.sqSummary.inventory.near_peers_median_days})` : ""}.`,
          stockAbove(r, view.sqSummary)) : null,
        r.b340 ? el("dt", {}, "340B") : null,
        r.b340 ? el("dd", {}, `In the program as ${r.b340t}${r.b340y ? ` since ${r.b340y}` : ""}, with ${r.cp} active contract pharmacies${r.cpp != null && r.cp ? `, ${pct(r.cpp)} of them owned by an insurer or its PBM` : ""} (HRSA). Drug peers are other 340B hospitals.`,
          r.o340 != null ? ` Under Medicare's 2027 outpatient rule it ${r.o340 > 0 ? "loses" : "gains"} about ${money(Math.abs(r.o340))} a year beyond the annual update, by CMS's estimate${r.a340 ? "" : "; it is exempt from the drug cut"} (`  : "",
          r.o340 != null ? el("a", { href: "#/hospitals" }, "how this is sized") : "", r.o340 != null ? ")." : "") : null));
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
    el("p", { class: "muted small" }, el("a", { href: "#/hospitals" }, "How this is calculated"), ". Gaps are where to look, not proof of waste."));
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
