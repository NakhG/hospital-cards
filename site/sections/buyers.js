// Buyers: what happens to a hospital's finances after it is sold.
// Data: site/data/buyers/{sales,summary}.json from export/export_buyers.py.
import { el, getJSON, money, pct, titleCase, orgName } from "../lib.js";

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

    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "Buyers"),
        el("h1", {}, `Sold hospitals show financial warning signs about ${x} times as often as hospitals that stay with their owner`),
        el("p", { class: "deck" },
          `CMS records ${S.sales} sales of general acute and critical access hospitals between 2019 and mid-2024 that have a full-year cost report from before the sale; ${after.length} also have one from after. `,
          `${warn.length} of those (${pct(soldShare, 1)}) show two or more warning signs afterwards. Among hospitals never sold, the same signs appear over a two-year span in ${pct(unsoldShare, 1)}. `,
          `The gap holds for hospitals that were already losing money before: ${pct(S.sold_losing_before.share, 1)} of those sold against ${pct(u.losing_before.share, 1)} of those not.`),
        el("p", { class: "lede" },
          "The warning signs, comparing the last full-year cost report before the sale with the latest one after it: ",
          Object.values(SIGNALS).join("; "), ". ",
          "Unpaid bills and cash count only where no home office cost statement is filed for the hospital after the sale, because a parent that files one books what its hospitals owe it as their payables. ",
          "A revenue or margin drop can also come from closing services on purpose, so these are places to look, not findings of wrongdoing. The sample is small, and cost reports lag a year or more, so recent sales may not show anything yet.")),
      el("h2", {}, "Sales followed by warning signs"),
      table(warn),
      el("p", { class: "muted small" }, "Values as filed. Where a buyer has been the subject of published reporting, the links are shown; no link means none was checked, not that none exists."),
      el("details", { class: "benchwrap" }, el("summary", {}, `All ${after.length} sales with a report from after the sale`),
        table([...after].sort((p, q) => q.date.localeCompare(p.date)))),
      el("p", { class: "muted small" }, "Sources: CMS hospital change-of-ownership records; Medicare hospital cost reports (CMS form 2552-10); CMS Provider of Services file for exits. Method in export/export_buyers.py and probes/buyer_probe.py."));
  },
};
