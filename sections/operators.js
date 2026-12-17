// Health systems under the stress test: margin before and after one year of pressure, for the systems
// that buy the most supplies and drugs. Used on the home page and the Hospitals page.
import { el, css, chart, money, pct, isNarrow } from "../lib.js";

export const OWN_COLOR = () => ({ "Investor-owned": css("--twin"), Nonprofit: css("--accent"), Public: css("--muted") });
export const ownGroup = (own) => (/investor/i.test(own) ? "Investor-owned" : /public/i.test(own) ? "Public" : "Nonprofit");
// Publicly traded parents, so an investor can find them at a glance.
const TICKER = { "HCA Healthcare": "HCA", "Tenet Healthcare": "THC", "Community Health Systems": "CYH", "Universal Health Services": "UHS", "Ardent Health Services": "ARDT" };
const short = (n) => n.replace(/ Health(care)? System$| Health(care)?$| Healthcare Services$/i, "").replace("University of California", "Univ. of California").replace("New York City Health and Hospitals Corporation", "NYC Health + Hospitals");
export const label = (g) => { const s = short(g.name), t = TICKER[g.name]; return t && t !== s ? `${s} (${t})` : s; };

// Dumbbell: margin before (hollow) and after (filled, coloured by ownership), largest buyers first.
export function drawOperators(node, ops) {
  const rows = [...ops].sort((p, q) => q.sd - p.sd);
  const nw = isNarrow(node), lw = nw ? Math.round(node.clientWidth * 0.42) : 230;
  node.style.height = `${rows.length * 30 + 70}px`;
  const col = OWN_COLOR();
  const clip = (v) => Math.max(-0.1, Math.min(0.3, v)) * 100;
  const c = echarts.getInstanceByDom(node) || chart(node);
  c.setOption({
    grid: { left: lw, right: 16, top: 34, bottom: 40, outerBoundsMode: "none" },
    legend: { top: 0, left: nw ? 0 : lw, data: ["Investor-owned", "Nonprofit", "Public"], textStyle: { color: css("--muted") } },
    tooltip: { trigger: "item", formatter: (p) => { const g = p.data.g; return `${g.name}<br>${g.n} hospitals, ${money(g.sd)} of supplies and drugs<br>margin ${pct(g.before, 1)} before, ${pct(g.after, 1)} after<br>${money(g.shock)} a year (${(g.pts * 100).toFixed(1)} points)`; } },
    xAxis: { type: "value", min: -10, max: 30, interval: nw ? 10 : 5, name: nw ? "Margin, %" : "Margin of the system's hospitals, before and after one year of pressure, %", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), formatter: (v) => `${v}%` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: rows.map(label), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: rows.map((g, i) => ({ coords: [[clip(g.before), i], [clip(g.after), i]] })), lineStyle: { color: css("--line"), width: 4, opacity: 1 } },
      { type: "scatter", name: "Before", data: rows.map((g, i) => ({ value: [clip(g.before), i], g })), symbolSize: 9, itemStyle: { color: css("--panel"), borderColor: css("--muted"), borderWidth: 2 }, z: 3 },
      ...["Investor-owned", "Nonprofit", "Public"].map((k) => ({ type: "scatter", name: k, z: 4, symbolSize: 11, itemStyle: { color: col[k], borderColor: css("--panel"), borderWidth: 2 },
        data: rows.map((g, i) => (ownGroup(g.own) === k ? { value: [clip(g.after), i], g } : null)).filter(Boolean) })),
      { type: "line", silent: true, data: [], markLine: { silent: true, symbol: "none", data: [{ xAxis: 0 }], lineStyle: { color: css("--ink"), type: "solid", width: 1 }, label: { show: false } } },
    ],
  }, true);
}

// Table of systems, largest dollar hit first.
export function operatorTable(ops, limit = 25) {
  const rows = [...ops].filter((g) => g.n >= 3).sort((p, q) => q.shock - p.shock).slice(0, limit);
  return el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
    el("thead", {}, el("tr", {}, el("th", {}, "Health system"), el("th", { class: "num" }, "Hospitals"), el("th", { class: "num" }, "Supplies and drugs a year"),
      el("th", { class: "num" }, "Taken by one year of pressure"), el("th", { class: "num" }, "Margin before to after"), el("th", { class: "num" }, "Hospitals going below zero"))),
    el("tbody", {}, ...rows.map((g) => el("tr", {},
      el("td", {}, label(g), el("div", { class: "meta" }, g.own)),
      el("td", { class: "num" }, String(g.n)),
      el("td", { class: "num" }, money(g.sd)),
      el("td", { class: "num strong" }, `${money(g.shock)}`, el("div", { class: "meta" }, `${(g.pts * 100).toFixed(1)} points`)),
      el("td", { class: "num" }, `${pct(g.before, 1)} to ${pct(g.after, 1)}`),
      el("td", { class: "num" }, String(g.neg)))))));
}

// The largest buyers: supply and drug spend by system, with each one's share of the national total.
export function drawMarket(node, rows, total) {
  const nw = isNarrow(node), lw = nw ? Math.round(node.clientWidth * 0.42) : 230;
  node.style.height = `${rows.length * 26 + 60}px`;
  const col = OWN_COLOR();
  const c = echarts.getInstanceByDom(node) || chart(node);
  c.setOption({
    grid: { left: lw, right: nw ? 70 : 90, top: 30, bottom: 16, outerBoundsMode: "none" },
    legend: { top: 0, left: nw ? 0 : lw, data: ["Investor-owned", "Nonprofit", "Public"], textStyle: { color: css("--muted") } },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.r.name}<br>${money(p.data.r.v)} of supplies and drugs, ${pct(p.data.r.v / total, 1)} of all hospitals'` },
    xAxis: { type: "value", show: false },
    yAxis: { type: "category", inverse: true, data: rows.map((r) => label(r)), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
    series: ["Investor-owned", "Nonprofit", "Public"].map((k) => ({ type: "bar", name: k, stack: "x", barWidth: 14, itemStyle: { color: col[k] },
      data: rows.map((r) => (ownGroup(r.own) === k ? { value: r.v, r, itemStyle: { color: col[k], borderRadius: [0, 3, 3, 0] } } : { value: 0, r })),
      label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => (ownGroup(p.data.r.own) === k ? `${money(p.data.r.v)} · ${pct(p.data.r.v / total, 1)}` : "") } })),
  }, true);
}
