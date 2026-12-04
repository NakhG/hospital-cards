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
  nav: null,
  async render(app) {
    const [sales, S] = await load();
    const after = sales.filter((s) => s.after && !s.public);
    const warn = after.filter((s) => s.warning).sort((p, q) => q.signals.length - p.signals.length || p.date.localeCompare(q.date));
    const fmt = (v, kind) => (v == null ? "n/a" : kind === "money" ? money(v) : kind === "pct" ? pct(v, 1) : `${Math.round(v)}`);
    const pair = (s, key, kind) => `${fmt(s.before[key], kind)} to ${s.after ? fmt(s.after[key], kind) : "n/a"}`;
    const row = (s) => el("tr", {},
      el("td", {}, el("a", { href: `#/${s.ccn}` }, titleCase(s.name)), el("div", { class: "meta" }, `${titleCase(s.city || "")}, ${s.state}`)),
      el("td", {}, orgName(s.buyer), el("div", { class: "meta" }, `${s.date}${s.after && s.after.parent ? ` · reports ${orgName(s.after.parent)} as its parent` : ""}`)),
      el("td", { class: "num" }, pair(s, "npr", "money")),
      el("td", { class: "num" }, pair(s, "margin", "pct")),
      el("td", { class: "num" }, s.after && s.after.home_office ? "n/a" : pair(s, "ap_days", "days")),
      el("td", { class: "num" }, s.after && s.after.home_office ? "n/a" : pair(s, "cash", "money")),
      el("td", {}, s.signals.map((k) => el("span", { class: "vtag short" }, k)),
        ...(REPORTING[s.ccn] || []).map(([t, u]) => el("div", { class: "meta" }, el("a", { href: u, target: "_blank", rel: "noopener" }, t)))));
    const table = (list) => el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", {}, "Buyer and sale date"), el("th", { class: "num" }, "Revenue, before to after"),
        el("th", { class: "num" }, "Patient care margin"), el("th", { class: "num" }, "Unpaid bills, days of expenses"), el("th", { class: "num" }, "Cash"),
        el("th", {}, "Warning signs"))),
      el("tbody", {}, ...list.map(row))));

    const slopeBox = el("div", { class: "panel chart", style: `height:${Math.max(3, warn.length) * 40 + 90}px` });
    requestAnimationFrame(() => drawSlopes(slopeBox, warn));
    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "Buyers"),
        el("h1", {}, `Hospitals that get sold were already weaker: a median margin on patient care of ${pct(S.before_margin_median_sold, 1)} the year before the sale, against ${pct(S.margin_median_unsold, 1)} for hospitals never sold`),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "see what the public record shows about hospitals after a sale, and which sales to look into, before lending against, investing in or selling to a buyer."),
        el("p", { class: "deck" },
          `CMS records ${S.sales} sales of general acute and critical access hospitals between 2019 and mid-2024. For ${S.observed} of them, the hospital filed a full-year cost report under the same provider number at least a year after the sale. `,
          `${S.warning} of those (${pct(S.rate, 1)}) show two or more serious warning signs that last. Hospitals never sold, compared over the same number of years and starting from the same margin, show them about ${pct(S.expected_rate, 1)} of the time. `,
          `So a sale on its own is not a warning sign; the hospital's condition before it is. The few that did struggle afterwards are listed below, with what changed.`),
        el("p", { class: "lede" },
          "The warning signs, comparing the last full-year cost report before the sale with the first full year that starts at least twelve months after it, and still present in the latest report: ",
          Object.values(SIGNALS).join("; "), "."),
        el("details", { class: "benchwrap" }, el("summary", {}, "What is left out, and why"),
          el("div", { class: "method" },
            el("p", {}, `${S.unobserved} sales have no full-year report under the same provider number a year or more after the sale: the hospital was merged into another provider number, closed, or has not filed yet. Their outcome is not observed here, and a hospital that closed would be among them.`),
            el("p", {}, `${S.public_takeovers} sales moved the hospital into public ownership (a county, a district, a state university), which is not a sale to a buyer in the usual sense; they are listed but not counted.`),
            el("p", {}, "The first year after a sale is skipped because a new owner's first report often covers a short or unusual period, with one-off accounting. Unpaid bills and cash count only where the hospital files without a home office, because leaving a chain moves payables from corporate books onto the hospital's own."),
            el("p", {}, "A revenue or margin drop can also come from closing services on purpose. These are places to look, not findings of wrongdoing.")))),
      el("h2", {}, "A sale does not show up as a large cut in supply spending"),
      el("p", {},
        "Across 98 general acute hospitals sold to a new owner between 2016 and 2022, supply and drug spending per case in the two full years after the sale changed no more than at similar unsold hospitals of the same size, region and system status: 0.0% on the cost report's supply and drug lines and −1.0% on all non-salary clinical cost, which does not depend on where a hospital books its supplies. ",
        "The data rule out a cut of more than about 6% to 7%, though a rise of up to about 8% is still possible. Studies of purchase orders find a saving of about 1.5% on supply prices after a merger, which is too small for this many sales to detect. ",
        "Transfers between parts of the same system are left out, and so are mergers that retire the seller's provider number; rebuilt as seller plus buyer, those 28 rose rather than fell. Probes: probes/acquisition_supply_probe.py and probes/acquisition_supply_review_probe.py."),
      el("h2", {}, "Sales followed by lasting warning signs"),
      slopeBox,
      el("p", { class: "muted small" }, "Margin on patient care in the last full year before the sale and the first full year at least twelve months after it. Margins below -100% are drawn at the edge; hover for the value."),
      table(warn),
      el("p", { class: "muted small" }, "Salt Lake Regional's report before the sale covers only part of a year and its later reports look restructured. Values as filed."),
      el("details", { class: "benchwrap" }, el("summary", {}, `All ${after.length} sales with a report from a year or more after the sale`),
        table([...after].sort((p, q) => q.date.localeCompare(p.date)))),
      el("details", { class: "benchwrap" }, el("summary", {}, `${S.public_takeovers} moves into public ownership`),
        table(sales.filter((s) => s.public && s.after))),
      el("p", { class: "muted small" }, "Sources: CMS hospital change-of-ownership records; Medicare hospital cost reports (CMS form 2552-10); CMS Provider of Services file for exits. Method in export/export_buyers.py and probes/buyer_probe.py."));
  },
};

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
