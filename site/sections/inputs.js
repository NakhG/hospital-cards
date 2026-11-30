// Inputs: what each medical input costs hospitals against comparable hospitals, category by category.
// Data: site/data/{insights,metrics}.json (export_cards.py) and site/data/squeeze/summary.json (export_squeeze.py).
import { $, el, getJSON, css, money, unitMoney, pct, signedPct, titleCase, orgName, chart } from "../lib.js";
import { loadSqueeze } from "./squeeze-ui.js";

const SPEND = ["supplies", "drugs", "blood", "linen"];

export default {
  path: "inputs",
  nav: "Inputs",
  async render(app) {
    const [ins, metrics, sq] = await Promise.all([getJSON("data/insights.json"), getJSON("data/metrics.json"), loadSqueeze()]);
    const { summary } = sq;
    const c = (k) => ins.categories[k];
    const label = (k) => metrics.spend_categories.find((x) => x.key === k).label;
    const totalAbove = SPEND.reduce((a, k) => a + (c(k).gap_dollars || 0), 0);

    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "Inputs"),
        el("h1", {}, `Hospitals that outspend their closest peers on supplies, drugs, blood and linen did so by ${money(totalAbove)} in ${ins.year}`),
        el("p", { class: "deck" },
          "Every hospital that takes Medicare files a cost report. Each hospital's spend on an input is compared with the 25 hospitals most like it in size, teaching, outpatient and payer mix, setting, case mix and specialty programs (cancer, cardiac surgery, transplant, burn and trauma care), and the difference is put in dollars. ",
          "This page goes input by input: what it costs, how far hospitals spread, and where the money sits."),
        el("nav", { class: "presets" }, el("span", { class: "muted small" }, "Jump to: "),
          ...[["spend", "Supplies, drugs, blood and linen"], ["drugs340", "Drugs and 340B"], ["inventory", "Inventory and cash"],
            ["equipment", "Equipment"], ["linen", "Linen"], ["organs", "Organs"]].map(([id, t]) =>
            el("a", { class: "pill", href: `#/inputs`, onclick: (e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); } }, t)))),
      spendSection(ins, c, label),
      drugSection(summary, sq.rows),
      inventorySection(summary.inventory),
      equipmentSection(summary.equipment),
      linenSection(summary.linen),
      organSection(),
      el("h2", {}, "How to read the numbers"),
      el("p", {}, "Figures are as each hospital filed them on its Medicare cost report, in nominal dollars. A gap is a starting point for a question, not proof of waste. Spend per adjusted discharge combines what a hospital pays per item, how much it uses and its mix of patients; the cost report cannot separate price from quantity."));

    drawTrend(c, label);
    drawEquipment(summary.equipment);
  },
};

// Supplies, drugs, blood and linen against peers, with hospitals that closed a gap.
function spendSection(ins, c, label) {
  const findings = SPEND.map((k) => {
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
  return el("section", { id: "spend" },
    el("h2", {}, "Supply cost per hospital stay, 2011 onward"),
    el("div", { id: "trend", class: "panel chart" }),
    el("p", { class: "muted small" }, "Median spend per adjusted discharge across general acute hospitals, in dollars of each year. Not adjusted for inflation."),
    el("h2", {}, "Where the gaps are, and who closed them"),
    el("div", { class: "findings" }, ...findings),
    el("p", { class: "muted small" }, "Drug peers are matched on cancer programs, but outpatient infusion volume is not published per hospital, so a large infusion business can still lift the drug line. ",
      el("a", { href: "#/screen" }, "Screen every hospital"), "."));
}

function drawTrend(c, label) {
  const node = $("#trend");
  if (!node) return;
  const years = Object.keys(c("supplies").trend_median_unit);
  const palette = [css("--accent"), css("--twin"), css("--good"), css("--muted")];
  chart(node).setOption({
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
}

// 340B: contract pharmacy ownership and the drug line.
function drugSection(summary, rows) {
  const med = (xs) => { const s = [...xs].sort((p, q) => p - q), n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
  const b = rows.filter((r) => r.b340 && r.dp != null && r.cp != null);
  const big = med(b.filter((r) => r.cp >= 10).map((r) => r.dp)), few = med(b.filter((r) => r.cp < 10).map((r) => r.dp));
  const owners = summary.contract_pharmacy_owners || [];
  const arrTotal = owners.reduce((t, o) => t + o.arrangements, 0);
  const pbm = owners.filter((o) => o.owner_type === "insurer or PBM owned");
  return el("section", { id: "drugs340", class: "panel case" },
    el("p", { class: "eyebrow" }, "Drugs and 340B"),
    el("h3", {}, arrTotal ? `${pct(pbm.reduce((t, o) => t + o.arrangements, 0) / arrTotal)} of hospital 340B contract pharmacy arrangements are with pharmacies owned by an insurer or its PBM` : "340B contract pharmacies"),
    el("p", {},
      "The federal 340B program lets hospitals that serve many low-income patients buy outpatient drugs at a discount and dispense them through outside contract pharmacies. ",
      arrTotal ? `Across all hospitals in the program, the largest owners of those pharmacies are ${pbm.slice(0, 3).map((o) => `${o.parent} (${pct(o.arrangements / arrTotal)})`).join(", ")}. ` : "",
      big != null && few != null ? `340B hospitals with ten or more contract pharmacies run a median ${signedPct(big)} against their 340B peers on drugs, against ${signedPct(few)} for those with fewer, so a large network goes with a higher drug line. ` : "",
      "A gap can also mean outpatient infusion and oncology volume booked on the drug line, which the cost report cannot tell apart."),
    el("p", { class: "more" }, el("a", { href: "#/screen/drugs340" }, "340B hospitals 15% or more above their 340B peers on drugs")),
    el("p", { class: "muted small" }, "Contract pharmacies and their owners from HRSA's 340B covered entity daily export. Drug peers share census region, transplant status and 340B status."));
}

// Inventory: stock on hand, the cash it holds, and how fast hospitals pay for it.
function inventorySection(inv) {
  if (!inv) return "";
  const q = inv.median_days_by_gap_quarter;
  const sth = inv.by_type.filter((r) => r.type === "STH"), cah = inv.by_type.filter((r) => r.type === "CAH");
  const last = (rows) => rows[rows.length - 1];
  const C = inv.cash, A = C && C.independent;
  return el("section", { id: "inventory" },
    el("section", { class: "panel case" },
      el("p", { class: "eyebrow" }, "Inventory"),
      el("h3", {}, "Hospitals that spend most above their peers also keep the most stock on hand"),
      el("p", {}, `Inventory on the balance sheet, set against what comparable hospitals would spend on supplies and drugs in a day: hospitals in the quarter furthest above their peers hold a median ${q[3]} days, those in the leanest quarter ${q[0]}, and those within 5% of their peers ${inv.near_peers_median_days}. `,
        `Across ${inv.hospitals.toLocaleString()} general acute hospitals the rank correlation is ${inv.rank_corr.toFixed(2)}, so spending more and stocking more tend to go together. `,
        sth.length && cah.length ? `Critical access hospitals, mostly small and rural, hold far more: a median ${last(cah).median_days} days of their own spend in ${last(cah).year}, against ${last(sth).median_days} for general acute hospitals. ` : ""),
      el("p", { class: "muted small" }, "Worksheet G inventory over supplies and drugs spend per day of the report period. Full-year reports.")),
    A ? el("section", { class: "panel case" },
      el("p", { class: "eyebrow" }, "Cash held in stock"),
      el("h3", {}, `The ${C.hospitals.toLocaleString()} benchmarked general acute hospitals hold ${money(C.all.inventory)} of supplies and drugs, ${money(C.all.dollars)} of it beyond the median ${C.reference_days} days of their own spend`),
      el("p", {},
        `The card above counts days against what comparable hospitals would spend, so hospitals with different spending can be compared. Here days are of each hospital's own supplies and drugs spend, so a hospital's dollars are not inflated by spending above its peers. On that count the median hospital holds ${C.reference_days} days. `,
        `Bringing every hospital above it down to that level would release ${money(C.all.dollars)}, a one-time gain separate from any saving on what hospitals spend. `,
        `The largest ten hold ${pct(C.all.top10_share)} of it, mostly system flagships, several holding far more than a year's typical stock for one hospital. A system may keep stock for its sister hospitals at one of them, which the cost report does not show.`),
      el("p", {},
        "A home office is a system's head office, named on each hospital's cost report; AHRQ's Compendium of U.S. Health Systems is a federal list of systems drawn independently. ",
        `The cleanest test is hospitals in neither: ${C.in_system.no_home_office} hospitals that file without a home office still belong to an AHRQ system. `,
        `The ${A.hospitals} independent hospitals hold ${money(A.inventory)} of stock, ${money(A.dollars)} of it beyond the median, a median ${money(A.median_above)} for each of the ${A.above} above it. `,
        `Among them, the quarter holding the most stock pays its bills in a median ${A.payables_days_most_stock} days of expenses and the quarter holding least in ${A.payables_days_least_stock} (about ${A.quarter_n[0]} hospitals each, and the bills include more than suppliers), so heavier stock does not appear to be financed by paying suppliers later. `,
        "Some extra stock is deliberate, a buffer against shortages built after 2020, hospitals differ in whether they expense supplies on receipt or hold them as inventory, and a year-end balance can catch a hospital just after a large delivery."),
      el("div", { class: "tablewrap" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", { class: "num" }, "Days of own spend"), el("th", { class: "num" }, "Stock beyond the median"),
          el("th", {}, "System"))),
        el("tbody", {}, ...C.top.map((h) => el("tr", {},
          el("td", {}, el("a", { href: `#/${h.ccn}` }, titleCase(h.name)), el("div", { class: "meta" }, h.state)),
          el("td", { class: "num" }, String(Math.round(h.days))),
          el("td", { class: "num strong" }, money(h.above)),
          el("td", {}, h.system ? orgName(h.system) : h.ahrq ? "In a system, per AHRQ" : "Independent")))))),
      el("p", { class: "muted small" }, `Stock beyond the median is inventory times one minus ${C.reference_days} over the hospital's days on hand. Days to pay bills is accounts payable over operating expense per day, independent hospitals only. Latest full-year reports; ${C.left_off} reports showing more than ${C.max_days} days of stock are left off as filing problems. Probe: probes/inventory_cash_probe.py.`)) : "");
}

// Equipment: purchases, leases and age, general acute hospitals.
function equipmentSection(eq) {
  if (!eq || eq.length < 2) return "";
  const a = eq[0], b = eq[eq.length - 1];
  return el("section", { id: "equipment", class: "panel case" },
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

// Linen: in-house laundry against outsourced, after overhead allocation.
function linenSection(L) {
  if (!L || !L.by_beds) return "";
  const big = L.by_beds.find((b) => b.beds === "150 beds or more"), small = L.by_beds.find((b) => b.beds === "under 150 beds");
  const m = L.metros;
  return el("section", { id: "linen", class: "panel case" },
    el("p", { class: "eyebrow" }, "Laundry and linen"),
    el("h3", {}, "Larger hospitals that run their own laundry spend less on linen than those that buy the service"),
    el("p", {},
      `Counting the plant's share of buildings, equipment and benefits, hospitals of 150 beds or more with their own laundry spent a median $${big.in_house.toFixed(2)} per adjusted patient day on linen in ${L.year}, against $${big.outsourced.toFixed(2)} for those with no laundry staff (${big.n_in_house} and ${big.n_outsourced} hospitals). `,
      `Under 150 beds the two come out about even ($${small.in_house.toFixed(2)} against $${small.outsourced.toFixed(2)}). `,
      `Hospitals in the same metro area are somewhat more alike on linen than hospitals picked at random, a spread of ${Math.round(m.real * 100)}% of the median against ${Math.round(m.random * 100)}%, but still far apart for a service bought from the same local market. `,
      "The cost report does not show which vendor a hospital uses, so whether pooling volume would lower the price is untested."),
    el("p", { class: "muted small" }, "In-house means laundry salaries are a quarter or more of direct linen cost (Worksheet A line 8); cost after overhead allocation is Worksheet B Part I line 8. General acute hospitals, full-year reports; metros are CBSAs with five or more hospitals."));
}

// Organs: a pointer to the transplant pages, which hold the analysis.
function organSection() {
  return el("section", { id: "organs", class: "panel case" },
    el("p", { class: "eyebrow" }, "Organs"),
    el("h3", {}, "The same kidney costs very different amounts depending on who procures it"),
    el("p", {}, "The cost a transplant hospital records for acquiring an organ has risen sharply since 2011, the organ procurement organization serving a program explains part of the difference between programs, and transplant centers pass on a growing share of the organs they acquire. ",
      el("a", { href: "#/transplant" }, "Organ costs and transplant programs"), "."));
}
