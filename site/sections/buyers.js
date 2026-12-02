// Buyers: what happens to a hospital's finances after it is sold.
// Data: site/data/buyers/{sales,summary}.json from export/export_buyers.py.
import { el, getJSON, money, pct, titleCase, orgName, css, chart, labelWidth } from "../lib.js";

const load = () => Promise.all([getJSON("data/buyers/sales.json"), getJSON("data/buyers/summary.json")]);
const SIGNALS = {
  revenue: "revenue down 25% or more",
  margin: "patient care margin down 10 points or more",
  bills: "unpaid bills over 90 days of expenses and at least doubled",
  cash: "cash below zero",
};
// Published reporting on a sale, where it exists. Facts only; each with its source.
const REPORTING = {
  "140125": [["More than $120M in unpaid Illinois provider assessments and penalties reported for Gateway Regional and Vista Medical Center East", "https://www.staffingindustry.com/news/global-daily-news/us-hospitals-are-emerging-from-bankruptcy-only-to-falter-again"],
    ["Payroll delays put the owner's two Illinois hospitals on ambulance bypass", "https://www.beckershospitalreview.com/finance/2-illinois-hospitals-on-bypass-amid-payroll-delays-after-ceos-1m-loan/"]],
  "450469": [["Bought by Reno-based American Healthcare Systems", "https://www.beckershospitalreview.com/hospital-transactions-and-valuation/california-company-buys-texas-hospital/"]],
};

export default {
  path: "buyers",
  nav: "Buyers",
  async render(app) {
    const [sales, S] = await load();
    const after = sales.filter((s) => s.after);
    const warn = sales.filter((s) => s.warning).sort((p, q) => q.signals.length - p.signals.length || p.date.localeCompare(q.date));
    const soldShare = warn.length / after.length;
    const u = S.unsold;
    const unsoldShare = (u.losing_before.share * u.losing_before.pairs + u.positive_before.share * u.positive_before.pairs) / (u.losing_before.pairs + u.positive_before.pairs);
    const x = Math.round(soldShare / unsoldShare);
    const fmt = (v, kind) => (v == null ? "n/a" : kind === "money" ? money(v) : kind === "pct" ? pct(v, 1) : `${Math.round(v)}`);
    const pair = (s, key, kind) => `${fmt(s.before[key], kind)} to ${s.after ? fmt(s.after[key], kind) : "n/a"}`;

    const row = (s) => el("tr", {},
      el("td", {}, el("a", { href: `#/${s.ccn}` }, titleCase(s.name)), el("div", { class: "meta" }, `${titleCase(s.city || "")}, ${s.state}`)),
      el("td", {}, orgName(s.buyer), el("div", { class: "meta" }, `${s.date}${s.after && s.after.parent ? ` · reports ${orgName(s.after.parent)} as its parent` : ""}`)),
      el("td", { class: "num" }, pair(s, "npr", "money")),
      el("td", { class: "num" }, pair(s, "margin", "pct")),
      el("td", { class: "num" }, s.after && s.after.home_office_statement ? "n/a" : pair(s, "ap_days", "days")),
      el("td", { class: "num" }, s.after && s.after.home_office_statement ? "n/a" : pair(s, "cash", "money")),
      el("td", {}, s.signals.map((k) => el("span", { class: "vtag short" }, k)),
        ...(REPORTING[s.ccn] || []).map(([t, u]) => el("div", { class: "meta" }, el("a", { href: u, target: "_blank", rel: "noopener" }, t)))));
    const table = (list) => el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", {}, "Buyer and sale date"), el("th", { class: "num" }, "Revenue, before to after"),
        el("th", { class: "num" }, "Patient care margin"), el("th", { class: "num" }, "Unpaid bills, days of expenses"), el("th", { class: "num" }, "Cash"),
        el("th", {}, "Warning signs"))),
      el("tbody", {}, ...list.map(row))));

    const rateBox = el("div", { class: "panel chart", style: "height:260px" });
    const slopeBox = el("div", { class: "panel chart", style: `height:${warn.length * 34 + 80}px` });
    requestAnimationFrame(() => { drawRates(rateBox, S); drawSlopes(slopeBox, warn); });
    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "Buyers"),
        el("h1", {}, "Sold hospitals show financial warning signs more often than hospitals that stay with their owner"),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "check what has happened to hospitals after a sale before one is sold to a buyer, or before lending against or investing in one."),
        el("p", { class: "deck" },
          `CMS records ${S.sales} sales of general acute and critical access hospitals between 2019 and mid-2024 that have a full-year cost report from before the sale; ${after.length} also have one from after. `,
          `${warn.length} of those (${pct(soldShare, 1)}) show two or more warning signs afterwards. Among hospitals never sold, the same signs appear over a two-year span in ${pct(unsoldShare, 1)}. `,
          "Sold hospitals are followed over a median of about five years and never-sold ones over two, and longer spans catch more warning signs, so the two rates overstate the difference; how much is being re-measured on matched spans."),
        el("p", { class: "lede" },
          "The warning signs, comparing the last full-year cost report before the sale with the latest one after it: ",
          Object.values(SIGNALS).join("; "), "."),
        el("details", { class: "benchwrap" }, el("summary", {}, "How to read the warning signs"),
          el("div", { class: "method" },
            el("p", {}, "Unpaid bills and cash count only where no home office cost statement is filed for the hospital after the sale, because a parent that files one books what its hospitals owe it as their payables."),
            el("p", {}, "A revenue or margin drop can also come from closing services on purpose, so these are places to look, not findings of wrongdoing. The sample is small, and cost reports lag a year or more, so recent sales may not show anything yet.")))),
      el("h2", {}, "How often warning signs follow"),
      rateBox,
      el("p", { class: "muted small" }, `Share showing two or more warning signs. Sold: the last full-year report before the sale against the latest after it (${after.length} sales). Never sold: each report from 2020 to 2022 against the one two years later.`),
      el("h2", {}, "Sales followed by warning signs: margin on patient care, before and after"),
      slopeBox,
      el("p", { class: "muted small" }, "Each row is a sold hospital with two or more warning signs. Margins below -100% are drawn at the edge; hover for the value. The table below has every figure."),
      table(warn),
      el("p", { class: "muted small" }, "Values as filed. Where a buyer has been the subject of published reporting, the links are shown; no link means none was checked, not that none exists."),
      el("details", { class: "benchwrap" }, el("summary", {}, `All ${after.length} sales with a report from after the sale`),
        table([...after].sort((p, q) => q.date.localeCompare(p.date)))),
      el("p", { class: "muted small" }, "Sources: CMS hospital change-of-ownership records; Medicare hospital cost reports (CMS form 2552-10); CMS Provider of Services file for exits. Method in export/export_buyers.py and probes/buyer_probe.py."));
  },
};

// Warning-sign rate, sold against never sold, split by whether the hospital was already losing money.
function drawRates(node, S) {
  const u = S.unsold;
  const groups = ["Already losing money before", "Making money before"];
  const sold = [S.sold_losing_before, S.sold_positive_before];
  const never = [u.losing_before, u.positive_before];
  const lab = (v) => `${(v * 100).toFixed(1)}%`;
  chart(node).setOption({
    grid: { left: labelWidth(node, 210), right: 56, top: 36, bottom: 24 },
    legend: { top: 4, left: labelWidth(node, 210), textStyle: { color: css("--muted") } },
    tooltip: { trigger: "item", formatter: (p) => p.seriesIndex === 0
      ? `${groups[p.dataIndex]}, sold: ${sold[p.dataIndex].warning} of ${sold[p.dataIndex].sales} sales (${lab(p.value)})`
      : `${groups[p.dataIndex]}, never sold: ${lab(p.value)} of ${never[p.dataIndex].pairs.toLocaleString()} two-year spans` },
    xAxis: { type: "value", show: false, max: (v) => v.max * 1.15 },
    yAxis: { type: "category", inverse: true, data: groups, axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 13, width: labelWidth(node, 210) - 12, overflow: "break" } },
    series: [
      { type: "bar", name: "Sold", data: sold.map((g) => g.share), barWidth: 16, barGap: "30%", itemStyle: { color: css("--twin"), borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: "right", color: css("--ink"), fontFamily: "IBM Plex Mono", formatter: (p) => lab(p.value) } },
      { type: "bar", name: "Never sold", data: never.map((g) => g.share), barWidth: 16, itemStyle: { color: css("--muted"), borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: "right", color: css("--ink"), fontFamily: "IBM Plex Mono", formatter: (p) => lab(p.value) } },
    ],
  });
}

// Margin before and after the sale for each flagged hospital, joined by a line.
function drawSlopes(node, warn) {
  const clip = (v) => Math.max(-1, Math.min(0.3, v));
  const names = warn.map((s) => titleCase(s.name));
  const before = [], after = [], lines = [];
  warn.forEach((s, i) => {
    const b = s.before.margin, a = s.after && s.after.margin;
    if (b != null) before.push({ value: [clip(b) * 100, i], raw: b, s });
    if (a != null) after.push({ value: [clip(a) * 100, i], raw: a, s });
    if (b != null && a != null) lines.push([[clip(b) * 100, i], [clip(a) * 100, i]]);
  });
  const fmt = (v) => `${(v * 100).toFixed(1)}%`;
  const nw = node.clientWidth < 520, lw = nw ? Math.round(node.clientWidth * 0.4) : labelWidth(node, 230);
  const c = chart(node);
  c.setOption({
    grid: { left: lw, right: 16, top: 36, bottom: 40, outerBoundsMode: "none" },
    legend: { top: 4, left: nw ? "center" : lw, textStyle: { color: css("--muted") }, data: ["Before the sale", "After"] },
    tooltip: { trigger: "item", formatter: (p) => p.data && p.data.s ? `${titleCase(p.data.s.name)} (${p.data.s.state})<br>${p.seriesName}: ${fmt(p.data.raw)} margin on patient care<br>Buyer: ${orgName(p.data.s.buyer)}, ${p.data.s.date}` : "" },
    xAxis: { type: "value", min: -100, max: 30, interval: node.clientWidth < 500 ? 40 : 20, name: "Margin on patient care, %", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), hideOverlap: false, formatter: (v) => (v === -100 ? "≤−100%" : v < 0 ? `−${-v}%` : `${v}%`) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 14, overflow: "truncate" } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: lines.map((l) => ({ coords: l })), lineStyle: { color: css("--line"), width: 3, opacity: 1 } },
      { type: "scatter", name: "Before the sale", data: before, symbolSize: 11, itemStyle: { color: css("--muted"), borderColor: css("--panel"), borderWidth: 2 }, z: 3 },
      { type: "scatter", name: "After", data: after, symbolSize: 11, itemStyle: { color: css("--twin"), borderColor: css("--panel"), borderWidth: 2 }, z: 4 },
    ],
  });
  c.on("click", (p) => { if (p.data && p.data.s) location.hash = `#/${p.data.s.ccn}`; });
}
