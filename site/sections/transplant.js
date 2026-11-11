// Transplant programs: organ acquisition cost against comparable programs.
// Data: site/data/transplant/{programs,insights}.json from export/export_transplant.py.
import { $, el, getJSON, titleCase, css, money, unitMoney, pct, signedPct, chart } from "../lib.js";

const ORGANS = ["kidney", "liver", "heart", "lung", "pancreas"];
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const load = () => Promise.all([getJSON("data/transplant/programs.json"), getJSON("data/transplant/insights.json")]);

export default {
  path: "transplant",
  nav: "Transplant programs",
  async render(app, params) {
    const [programs, ins] = await load();
    if (params[0]) return renderProgram(app, programs, ins, params[0], params[1]);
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
    el("h2", {}, "How to read this"),
    el("p", {}, "Cost per usable organ includes organs a program procures and passes on to others, so each card also shows cost per organ transplanted here. Peers are matched on volume, the share of organs bought from procurement organizations, the share transplanted here, living-donor share, beds and teaching, never on cost."),
    el("p", {}, "A gap is a question to ask, not proof of waste: the procurement organization a program depends on sets much of its cost, and that is a regional fact, not a management choice.")));

  drawOpoChart(ins);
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
      endLabel: { show: true, formatter: cap(k), color: palette[i], fontWeight: 600 },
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
  chart(node).setOption({
    grid: { left: 250, right: 50, top: 10, bottom: 24 },
    tooltip: { trigger: "item", formatter: (p) => {
      const e = rows[p.dataIndex];
      return `${e.opo_name || e.opo_code}<br>${signedPct(e.effect)} (unshrunk ${signedPct(e.effect_raw)})<br>${e.programs} kidney programs · federal tier ${e.tier ?? "not published"}`;
    } },
    xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `${Math.round(v * 100)}%` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", data: rows.map((e) => { const n = e.opo_name || e.opo_code || "OPO not named"; return `${n.length > 34 ? n.slice(0, 33) + "…" : n} · tier ${e.tier ?? "–"}`; }),
      axisLabel: { color: css("--ink"), fontSize: 11 }, axisTick: { show: false }, axisLine: { lineStyle: { color: css("--line") } } },
    series: [{ type: "bar", barWidth: 12, data: rows.map((e) => ({ value: e.effect, itemStyle: { color: e.effect > 0 ? css("--bad") : css("--good"), borderRadius: 3 } })),
      label: { show: true, position: "right", color: css("--muted"), fontSize: 11, formatter: (p) => signedPct(p.value) } }],
  });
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
  return el("p", {}, `It sits in the service area of ${p.opo.name || p.opo.code} (${tier}). `, note);
}

function renderProgram(app, programs, ins, ccn, organ) {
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
      opoLine(p, ins));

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
