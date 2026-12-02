// Transplant programs: organ acquisition cost against comparable programs.
// Data: site/data/transplant/{programs,insights,passed_on}.json from export/export_transplant.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, chart, isNarrow, minus } from "../lib.js";

const ORGANS = ["kidney", "liver", "heart", "lung", "pancreas"];
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const load = () => Promise.all([getJSON("data/transplant/programs.json"), getJSON("data/transplant/insights.json"),
  getJSON("data/transplant/passed_on.json").catch(() => ({}))]);

export default {
  path: "transplant",
  nav: null,
  async render(app, params) {
    const [programs, ins, passed] = await load();
    if (params[0]) return renderProgram(app, programs, ins, params[0], params[1], passed);
    return renderLanding(app, programs, ins);
  },
};

function renderLanding(app, programs, ins) {
  const o = ins.organs;
  const first = (k) => Object.keys(o[k].trend_cost_per_transplant)[0];
  const lastY = (k) => Object.keys(o[k].trend_cost_per_transplant).slice(-1)[0];
  const t = (k, y) => o[k].trend_cost_per_transplant[y];
  const kidneyGrowth = t("kidney", lastY("kidney")) / t("kidney", first("kidney")) - 1;
  const totalGap = ORGANS.reduce((a, k) => a + (o[k].gap_dollars || 0), 0);
  let organ = "kidney";

  const leadsBox = el("div", {});
  const tabs = el("div", { class: "seg tx-tabs", role: "group", "aria-label": "Organ" });
  const paintLeads = () => {
    tabs.replaceChildren(...ORGANS.map((k) => el("button", { type: "button", "aria-pressed": k === organ ? "true" : "false",
      onclick: () => { organ = k; paintLeads(); } }, cap(k))));
    const x = o[organ];
    leadsBox.replaceChildren(
      el("p", { class: "context" },
        `${x.above_15} of ${x.programs} ${organ} programs spent at least 15% more per usable organ than their 10 closest peers in ${ins.year}, `,
        `${money(x.gap_dollars)} above the peer medians in total. Programs at the 90th percentile spent ${unitMoney(x.p90_cpu)} per usable organ, `,
        `against ${unitMoney(x.p10_cpu)} at the 10th.`),
      el("div", { class: "panel" }, ...x.leads.map((l) => el("a", { class: "tx-lead", href: `#/transplant/${l.ccn}/${organ}` },
        el("div", { class: "grow" }, el("strong", {}, titleCase(l.name)), el("div", { class: "meta" },
          `${l.state} · ${unitMoney(l.cpu)} per usable organ against ${unitMoney(l.peer)} for peers · Medicare share ${pct(l.medicare_share)}`)),
        el("div", { class: "tx-gap" }, signedPct(l.gap), el("div", { class: "basis" }, `${money(l.dollars)} a year`))))),
      x.closed_share !== null ? el("p", { class: "muted small" },
        `Of ${organ} programs that were 15% or more above their peers, ${pct(x.closed_share)} were within 5% of them three years later.`) : null);
  };
  paintLeads();

  app.replaceChildren(el("section", { class: "intro" },
    el("p", { class: "eyebrow" }, "Transplant programs"),
    el("h1", {}, `The cost of acquiring a kidney for transplant rose ${pct(kidneyGrowth)} from ${first("kidney")} to ${lastY("kidney")}`),
    el("p", { class: "use" }, el("strong", {}, "Use this to "), "see what a transplant program pays per organ against its peers, and how much of that depends on the procurement organization serving it."),
    el("p", { class: "lede" },
      `Median acquisition cost per kidney transplanted went from ${unitMoney(t("kidney", first("kidney")))} to ${unitMoney(t("kidney", lastY("kidney")))}. `,
      `Hearts went from ${unitMoney(t("heart", first("heart")))} to ${unitMoney(t("heart", lastY("heart")))}, and lungs from ${unitMoney(t("lung", first("lung")))} to ${unitMoney(t("lung", lastY("lung")))}.`),
    el("p", { class: "lede" },
      "Every Medicare-certified transplant program reports what it spends to obtain organs: procurement organization fees, donor care, surgeons' excision fees, tissue typing and transport. ",
      `Compared with programs of the same organ that are most alike in volume, organ sources and hospital size, programs above their peers spent ${money(totalGap)} more in ${ins.year}. `,
      "Medicare reimburses its share of that cost, so the rest lands on other payers and the hospital."),
    el("h2", {}, "Acquisition cost per organ transplanted"),
    el("div", { id: "tx-trend", class: "panel chart" }),
    el("p", { class: "muted small" }, "Median across programs, in dollars of each year. Not adjusted for inflation."),
    el("h2", {}, "Programs furthest above their peers"),
    tabs, leadsBox,
    ...opoSection(ins),
    ...opoCostSection(ins),
    ...passedOnSection(ins),
    el("h2", {}, "How to read this"),
    el("p", {}, "Cost per usable organ includes organs a program procures and passes on to others, so each card also shows cost per organ transplanted here. Peers are matched on volume, the share of organs bought from procurement organizations, the share transplanted here, living-donor share, beds and teaching, never on cost."),
    el("p", {}, "A gap is a question to ask, not proof of waste: the procurement organization a program depends on sets much of its cost, and that is a regional fact, not a management choice.")));

  drawOpoChart(ins);
  drawOpoCostCharts(ins);
  drawPassedOn(ins);
  const palette = [css("--accent"), css("--twin"), css("--good"), css("--bad"), css("--muted")];
  const years = Object.keys(o.kidney.trend_cost_per_transplant);
  chart($("#tx-trend")).setOption({
    grid: { left: 64, right: 90, top: 16, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: (v) => unitMoney(v) },
    xAxis: { type: "category", data: years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `$${Math.round(v / 1000)}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    series: ORGANS.map((k, i) => ({
      type: "line", name: cap(k), symbolSize: 4, data: years.map((y) => o[k].trend_cost_per_transplant[y] ?? null),
      lineStyle: { width: 2.5, color: palette[i] }, itemStyle: { color: palette[i] },
      endLabel: { show: true, formatter: cap(k), color: palette[i], fontWeight: 600 }, labelLayout: { moveOverlap: "shiftY" },
    })),
  });
}

// ------------------------------------------------- procurement organizations
function opoSection(ins) {
  const k = ins.opo && ins.opo.kidney;
  if (!k) return [];
  const top = k.effects[0];
  const t = ins.opo_tier_test;
  return [
    el("h2", {}, "Does the procurement organization set the price?"),
    el("p", { class: "context" },
      `Each transplant hospital sits in one procurement organization's federally assigned service area, and much of what it pays for organs is that organization's fee. `,
      `For kidneys, which organization serves a program accounts for about ${pct(k.share)} of the difference in cost between programs, after volume and organ sources. `,
      top ? `Kidney programs in ${top.opo_name}'s area run about ${signedPct(top.effect)} above comparable programs elsewhere.` : ""),
    el("div", { id: "tx-opo", class: "panel chart tx-opo" }),
    el("p", { class: "muted small" },
      `Organizations serving four or more kidney programs, 2019 to 2024. Effects are shrunk toward zero for organizations with few programs, so small areas are not overstated. `,
      t ? `The federal performance tier does not predict cost: programs served by tier 1 organizations were ${signedPct(t.tier1_vs_rest)} against the rest, a difference random reshuffling of tiers produces ${pct(t.share_of_shuffles_as_low)} of the time. ` : "",
      "For livers, hearts, lungs and pancreases, too few programs share an organization to separate its effect from chance."),
  ];
}

function drawOpoChart(ins) {
  const k = ins.opo && ins.opo.kidney;
  const node = $("#tx-opo");
  if (!k || !node) return;
  const rows = [...k.effects].reverse();
  node.style.height = `${Math.max(260, rows.length * 22 + 40)}px`;
  const nw = isNarrow(node), cut = nw ? 17 : 34, lw = nw ? Math.round(node.clientWidth * 0.5) : 250;
  chart(node).setOption({
    grid: { left: lw, right: 46, top: 10, bottom: 24, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => {
      const e = rows[p.dataIndex];
      return `${e.opo_name || e.opo_code}<br>${signedPct(e.effect)} (unshrunk ${signedPct(e.effect_raw)})<br>${e.programs} kidney programs · federal tier ${e.tier ?? "not published"}`;
    } },
    xAxis: { type: "value", interval: nw ? 0.1 : 0.05, axisLabel: { color: css("--muted"), hideOverlap: false, formatter: (v) => minus(signedPct(v)) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", data: rows.map((e) => { const n = e.opo_name || e.opo_code || "OPO not named"; return `${n.length > cut ? n.slice(0, cut - 1) + "…" : n} · tier ${e.tier ?? "–"}`; }),
      axisLabel: { color: css("--ink"), fontSize: 11, width: lw - 10, overflow: "truncate" }, axisTick: { show: false }, axisLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "bar", barWidth: 12, data: rows.map((e) => ({ value: e.effect, itemStyle: { color: e.effect > 0 ? css("--bad") : css("--good"), borderRadius: 3 } })),
      label: { show: true, position: "right", color: css("--muted"), fontSize: 11, formatter: (p) => signedPct(p.value) } }],
  });
}

// ------------------------------------------------- what OPOs themselves spend
function opoCostSection(ins) {
  const c = ins.opo_costs;
  if (!c || !c.latest.length) return [];
  const yrs = Object.keys(c.trend);
  const y0 = yrs[0], y1 = yrs[yrs.length - 1];
  const k0 = c.trend[y0].kidney, k1 = c.trend[y1].kidney;
  const ranked = c.latest.filter((r) => r.kidney);
  const hi = ranked[0], lo = ranked[ranked.length - 1];
  const t = c.cost_vs_program_effect;
  return [
    el("h2", {}, `Procurement organizations' own cost per kidney rose ${pct(k1 / k0 - 1)} in ${yrs.length - 1} years`),
    el("p", { class: "context" },
      `Independent procurement organizations file their own Medicare cost reports. The median organization spent ${unitMoney(k0)} per viable kidney in ${y0} and ${unitMoney(k1)} in ${y1}; `,
      `livers went from ${unitMoney(c.trend[y0].liver)} to ${unitMoney(c.trend[y1].liver)}, hearts from ${unitMoney(c.trend[y0].heart)} to ${unitMoney(c.trend[y1].heart)}. `,
      `In ${y1}, ${hi.opo_name} spent ${unitMoney(hi.kidney)} per viable kidney and ${lo.opo_name} ${unitMoney(lo.kidney)}. `,
      t ? `Organizations that spend more per kidney serve transplant programs that pay more for kidneys: across ${t.opos} organizations the rank correlation is ${t.rank_corr.toFixed(2)}, which random pairings reach ${pct(t.share_of_shuffles_as_high)} of the time.` : ""),
    el("div", { id: "tx-opo-trend", class: "panel chart" }),
    el("div", { id: "tx-opo-cost", class: "panel chart tx-opo" }),
    el("p", { class: "muted small" },
      `Cost per viable organ is the organization's total acquisition cost for that organ, after overhead, over organs recovered that were not found unusable (form CMS-216-94, Worksheet B column 11 and Worksheet S-1). `,
      `Full-year reports; ${c.latest.length} independent organizations in ${y1}. Hospital-based organizations do not file this form. Dollars of each year, not adjusted for inflation.`),
  ];
}

function drawOpoCostCharts(ins) {
  const c = ins.opo_costs;
  if (!c || !$("#tx-opo-trend")) return;
  const yrs = Object.keys(c.trend);
  const palette = [css("--accent"), css("--twin"), css("--good"), css("--bad")];
  chart($("#tx-opo-trend")).setOption({
    grid: { left: 64, right: 90, top: 16, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: (v) => unitMoney(v) },
    xAxis: { type: "category", data: yrs, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `$${Math.round(v / 1000)}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    series: ["kidney", "liver", "heart", "lung"].map((k, i) => ({
      type: "line", name: cap(k), symbolSize: 4, data: yrs.map((y) => c.trend[y][k]),
      lineStyle: { width: 2.5, color: palette[i] }, itemStyle: { color: palette[i] },
      endLabel: { show: true, formatter: cap(k), color: palette[i], fontWeight: 600 }, labelLayout: { moveOverlap: "shiftY" } })),
  });
  const rows = c.latest.filter((r) => r.kidney).reverse();
  const node = $("#tx-opo-cost");
  node.style.height = `${Math.max(260, rows.length * 18 + 40)}px`;
  const med = c.trend[yrs[yrs.length - 1]].kidney;
  const nw = isNarrow(node), cut = nw ? 20 : 34, lw = nw ? Math.round(node.clientWidth * 0.5) : 250;
  chart(node).setOption({
    grid: { left: lw, right: nw ? 16 : 60, top: 10, bottom: 40, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => { const r = rows[p.dataIndex];
      return `${r.opo_name || r.opo_code}<br>${unitMoney(r.kidney)} per viable kidney, ${r.viable_kidneys} viable kidneys<br>federal tier ${r.tier ?? "not published"}`; } },
    xAxis: { type: "value", scale: true, splitNumber: nw ? 2 : 5, name: "Cost per viable kidney", nameLocation: "middle", nameGap: 24, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => `$${Math.round(v / 1000)}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", data: rows.map((r) => { const n = r.opo_name || r.opo_code; return n.length > cut ? n.slice(0, cut - 1) + "…" : n; }),
      axisLabel: { color: css("--ink"), fontSize: 11, width: lw - 10, overflow: "truncate" }, axisTick: { show: false }, axisLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "scatter", symbolSize: 9, data: rows.map((r) => ({ value: r.kidney, itemStyle: { color: r.kidney > med ? css("--twin") : css("--accent") } })),
      label: { show: !nw, position: "right", color: css("--muted"), fontSize: 10, formatter: (p) => `$${Math.round(p.value / 1000)}K` },
      markLine: { silent: true, symbol: "none", lineStyle: { type: "dashed", color: css("--muted") }, label: { formatter: "median", color: css("--muted") }, data: [{ xAxis: med }] } }],
  });
}

// ------------------------------------------------- organs passed on
function passedOnSection(ins) {
  const po = ins.passed_on;
  if (!po) return [];
  const yrs = Object.keys(po.kidney);
  const y0 = "2019", y1 = yrs[yrs.length - 1];
  const k = po.kidney, a = po.all_organs;
  const share = (x) => x.passed_on / x.acquired;
  return [
    el("h2", {}, `Transplant centers passed on ${a[y1].passed_on.toLocaleString()} organs in ${y1}, ${pct(share(a[y1]))} of those they acquired`),
    el("p", { class: "context" },
      `A transplant center that recovers or buys an organ and sends it to another center or procurement organization still books the cost, and under CMS guidance the organ counts as usable for Medicare's share. `,
      `For kidneys, centers passed on ${k[y1].passed_on.toLocaleString()} in ${y1} against ${k[y0].passed_on.toLocaleString()} in ${y0} (${pct(share(k[y1]))} of kidneys acquired, from ${pct(share(k[y0]))}). `,
      `In September 2026 the HHS Office of Inspector General estimated that Medicare paid about ${money(po.oig.estimate)} over ${po.oig.years} (90% range ${money(po.oig.low)} to ${money(po.oig.high)}) for organs that were not used in Medicare transplants, because that guidance conflicts with the statute. `,
      el("a", { href: po.oig.url, target: "_blank", rel: "noopener" }, "OIG report."),
      " Organs passed on are where that question starts; the cost report does not show where each one went."),
    el("div", { id: "tx-passed", class: "panel chart" }),
    el("p", { class: "muted small" }, "Worksheet D-4 Part IV: organs acquired, less transplanted here, sent to research and found unusable. Full-year reports of Medicare-certified transplant centers."),
  ];
}

function drawPassedOn(ins) {
  const po = ins.passed_on;
  if (!po || !$("#tx-passed")) return;
  const yrs = Object.keys(po.all_organs);
  chart($("#tx-passed")).setOption({
    grid: { left: 54, right: 84, top: 16, bottom: 28 },
    tooltip: { trigger: "axis", valueFormatter: (v) => pct(v) },
    xAxis: { type: "category", data: yrs, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", min: 0, axisLabel: { color: css("--muted"), formatter: (v) => pct(v) }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [["All organs", po.all_organs, css("--accent")], ["Kidneys", po.kidney, css("--twin")]].map(([n, d, col]) => ({
      type: "line", name: n, symbolSize: 4, data: yrs.map((y) => (d[y] ? d[y].passed_on / d[y].acquired : null)),
      lineStyle: { width: 2.5, color: col }, itemStyle: { color: col }, endLabel: { show: true, formatter: n, color: col, fontWeight: 600 }, labelLayout: { moveOverlap: "shiftY" } })),
  });
}

function passedLine(d, organ) {
  if (!d) return null;
  const ys = Object.keys(d).sort();
  const y = ys[ys.length - 1];
  const [acq, , pas] = d[y];
  if (!acq) return null;
  return el("p", {}, `In ${y} it acquired ${acq} ${organ}s and passed on ${pas} to other centers or procurement organizations (${pct(pas / acq)}), which count as Medicare usable under CMS guidance.`);
}

function opoLine(p, ins) {
  if (!p.opo) return null;
  const tier = p.opo.tier ? `federal tier ${p.opo.tier}` : "tier not published";
  const eff = (ins.opo?.[p.organ]?.effects || []).find((e) => e.opo_code === p.opo.code);
  const kidney = p.organ === "kidney" && eff;
  let note = "";
  if (kidney && Math.abs(eff.effect) >= 0.1) {
    note = `Kidney programs in that area run about ${signedPct(eff.effect)} against comparable programs elsewhere, so part of any gap reflects the organization's charges rather than the hospital's management.`;
  } else if (kidney) {
    note = `Kidney programs in that area run within ${pct(Math.max(Math.abs(eff.effect), 0.01))} of comparable programs elsewhere, so the organization explains little of this program's position.`;
  }
  const own = (ins.opo_costs?.latest || []).find((r) => r.opo_code === p.opo.code);
  const ranked = (ins.opo_costs?.latest || []).filter((r) => r.kidney);
  const ownLine = own && own.kidney ? `That organization spent ${unitMoney(own.kidney)} per viable kidney in ${own.year}, ${ranked.indexOf(own) + 1} of ${ranked.length} independent organizations from the most expensive. ` : "";
  return el("p", {}, `It sits in the service area of ${p.opo.name || p.opo.code} (${tier}). `, ownLine, note);
}

function renderProgram(app, programs, ins, ccn, organ, passed = {}) {
  const keys = Object.keys(programs).filter((k) => k.startsWith(`${ccn}-`));
  if (!keys.length) { app.replaceChildren(el("p", {}, "No transplant program with that provider number.")); return; }
  const p = programs[`${ccn}-${organ}`] || programs[keys[0]];
  organ = p.organ;
  const i = p.years.length - 1;
  const li = p.peer.map((v, k) => (v !== null ? k : -1)).filter((k) => k >= 0).pop();
  const at = li ?? i;
  const gap = p.peer[at] ? p.cpu[at] / p.peer[at] - 1 : null;
  const dollars = p.peer[at] ? (p.cpu[at] - p.peer[at]) * p.usable[at] : null;
  const j = p.years.indexOf(p.years[at] - 3);
  const before = j >= 0 && p.peer[j] ? p.cpu[j] / p.peer[j] - 1 : null;
  const others = keys.filter((k) => k !== `${ccn}-${organ}`).map((k) => programs[k].organ);

  const summary = gap === null ? el("p", { class: "context muted" },
    "No benchmark for the latest year. Programs need at least 5 usable organs and a full-year report.")
    : el("div", { class: "summary" },
      el("p", { class: "headline" }, dollars > 0
        ? `Spent ${money(dollars)} more acquiring ${organ}s in ${p.years[at]} than its 10 closest peers would have, ${signedPct(gap)} per usable organ.`
        : `Spent ${money(-dollars)} less acquiring ${organ}s in ${p.years[at]} than its 10 closest peers would have, ${signedPct(gap)} per usable organ.`),
      el("p", {},
        `${unitMoney(p.cpu[at])} per usable organ against ${unitMoney(p.peer[at])} for peers. Medicare's share of its usable organs was ${pct(p.s_medicare[at])}, `,
        dollars > 0 ? `so roughly ${money(dollars * (1 - (p.s_medicare[at] || 0)))} of the gap falls on other payers and the hospital.` : "."),
      before !== null ? el("p", {}, `Three years earlier it was ${signedPct(before)} against its peers, so the gap is `,
        el("strong", {}, gap < before - 0.05 ? "narrowing" : gap > before + 0.05 ? "widening" : "holding"), ".") : null,
      opoLine(p, ins), passedLine(passed[`${ccn}|${organ}`], organ));

  const turn = p.turnaround ? el("section", {},
    el("h2", {}, "Programs that closed a gap like this"),
    el("p", { class: "context" }, `Of the ${p.turnaround.n} most similar ${organ} programs that were once 15% or more above their peers, ${p.turnaround.closed} were within 5% three years later.`),
    p.turnaround.examples.length ? el("div", { class: "panel" }, ...p.turnaround.examples.map((e) => el("div", { class: "twin" },
      el("div", { class: "grow" }, el("a", { href: `#/transplant/${e.ccn}/${organ}` }, titleCase(e.name)),
        el("div", { class: "meta" }, `${e.state} · ${unitMoney(e.cpu_from)} in ${e.from_year} (${signedPct(e.gap_from)}), ${unitMoney(e.cpu_to)} in ${e.to_year} (${signedPct(e.gap_to)})`))))) : null) : null;

  const peerBox = p.peers ? el("section", {},
    el("h2", {}, "The peers"),
    el("p", { class: "context" }, `The 10 ${organ} programs most like this one in ${p.peers.year} on volume, organ sources, living-donor share, beds and teaching.`),
    el("div", { class: "panel" }, ...p.peers.list.map((q) => el("div", { class: "twin" },
      el("div", { class: "grow" }, el("a", { href: `#/transplant/${q.ccn}/${organ}` }, titleCase(q.name)),
        el("div", { class: "meta" }, `${q.state} · ${Math.round(q.usable)} usable organs · ${unitMoney(q.cpu)} per usable organ`)))))) : null;

  const last = (arr) => arr[at];
  app.replaceChildren(
    el("p", { class: "eyebrow" }, el("a", { href: "#/transplant" }, "Transplant programs"), ` · ${cap(organ)}`),
    el("h1", {}, titleCase(p.name)),
    el("p", { class: "facts" }, `${titleCase(p.city || "")}, ${p.state} · ${Math.round(last(p.usable) || 0)} usable ${organ}s and ${Math.round(last(p.transplanted) || 0)} transplanted in ${p.years[at]} · `,
      el("a", { href: `#/${ccn}` }, "hospital card"),
      ...others.map((x) => [" · ", el("a", { href: `#/transplant/${ccn}/${x}` }, `${x} program`)])),
    el("section", {}, el("h2", {}, "Acquisition cost against peers"), summary,
      el("div", { id: "tx-hist", class: "panel chart" })),
    el("div", { class: "tx-facts panel" },
      ...[["Cost per organ transplanted here", unitMoney(last(p.cpt))], ["Bought from procurement organizations", pct(last(p.s_opo))],
        ["Transplanted here", pct(last(p.s_tx))], ["Living donors", pct(last(p.s_living))], ["Medicare share", pct(last(p.s_medicare))]]
        .map(([k, v]) => el("div", {}, el("div", { class: "basis" }, k), el("div", { class: "tx-v" }, v)))),
    turn || "", peerBox || "");

  chart($("#tx-hist")).setOption({
    grid: { left: 64, right: 12, top: 30, bottom: 24 },
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 } },
    tooltip: { trigger: "axis", valueFormatter: (v) => unitMoney(v) },
    xAxis: { type: "category", data: p.years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", scale: true, axisLabel: { color: css("--muted"), formatter: (v) => `$${Math.round(v / 1000)}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [
      { type: "line", name: "Cost per usable organ", data: p.cpu.map((v, k) => (p.extreme[k] ? null : v)), symbolSize: 6,
        lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") } },
      { type: "line", name: "Peer median", data: p.peer, symbolSize: 4, lineStyle: { color: css("--twin"), width: 2, type: "dashed" }, itemStyle: { color: css("--twin") } },
    ],
  });
}
