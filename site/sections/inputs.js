// Inputs: what each medical input costs hospitals against comparable hospitals, category by category.
// Data: site/data/{insights,metrics}.json (export_cards.py) and site/data/squeeze/summary.json (export_squeeze.py).
import { $, el, getJSON, css, money, unitMoney, pct, signedPct, titleCase, orgName, chart, minus, labelWidth } from "../lib.js";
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
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "size where the money is, input by input, before choosing which category to work on first."),
        el("p", { class: "deck" },
          "Every hospital that takes Medicare files a cost report. Each hospital's spend on an input is compared with the 25 hospitals most like it in size, teaching, outpatient and payer mix, setting, case mix and specialty programs (cancer, cardiac surgery, transplant, burn and trauma care), and the difference is put in dollars. ",
          "This page goes input by input: what it costs, how far hospitals spread, and where the money sits."),
        el("nav", { class: "presets" }, el("span", { class: "muted small" }, "Jump to: "),
          ...[["spend", "Supplies, drugs, blood and linen"], ["drugs340", "Drugs and 340B"], ["inventory", "Inventory and cash"],
            ["equipment", "Equipment"], ["services", "Hospital services"], ["linen", "Linen"], ["organs", "Organs"]].map(([id, t]) =>
            el("a", { class: "pill", href: `#/inputs`, onclick: (e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); } }, t)))),
      el("h2", {}, `Spend above closest peers, by input, ${ins.year}`),
      el("div", { id: "by-input", class: "panel chart", style: "height:220px" }),
      el("p", { class: "muted small" }, "Total dollars that hospitals spending more than their peers spent above the peer median, summed over hospitals. Hover for how many hospitals were 15% or more above."),
      spendSection(ins, c, label),
      drugSection(summary, sq.rows),
      inventorySection(summary.inventory),
      equipmentSection(summary.equipment),
      servicesSection(summary.services),
      linenSection(summary.linen),
      organSection(),
      el("h2", {}, "How to read the numbers"),
      el("p", {}, "Figures are as each hospital filed them on its Medicare cost report, in nominal dollars. A gap is a starting point for a question, not proof of waste. Spend per adjusted discharge combines what a hospital pays per item, how much it uses and its mix of patients; the cost report cannot separate price from quantity."));

    drawTrend(c, label);
    drawByInput(c, label, ins.year);
    drawInventory(sq.rows);
    drawServices(summary.services);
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
      el("div", { id: "inv-scatter", class: "chart", style: "height:320px" }),
      el("p", { class: "muted small" }, "Each dot is a general acute hospital: supply and drug spend against its closest peers, and days of stock on hand against what those peers spend in a day. Worksheet G inventory, full-year reports. Values beyond the axes are drawn at the edge.")),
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

// Dollars above peers by input, one bar each.
function drawByInput(c, label, year) {
  const node = $("#by-input");
  if (!node) return;
  const keys = [...SPEND].sort((p, q) => (c(q).gap_dollars || 0) - (c(p).gap_dollars || 0));
  chart(node).setOption({
    grid: { left: labelWidth(node, 190), right: 64, top: 10, bottom: 10 },
    tooltip: { trigger: "item", formatter: (p) => `${label(keys[p.dataIndex])}: ${money(p.value)} above peers in ${year}; ${c(keys[p.dataIndex]).above_15.toLocaleString()} of ${c(keys[p.dataIndex]).hospitals.toLocaleString()} hospitals 15% or more above` },
    xAxis: { type: "value", show: false },
    yAxis: { type: "category", inverse: true, data: keys.map(label), axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 13, width: labelWidth(node, 190) - 12, overflow: "break" } },
    series: [{ type: "bar", barWidth: 18, data: keys.map((k) => c(k).gap_dollars || 0), itemStyle: { color: css("--accent"), borderRadius: [0, 4, 4, 0] },
      label: { show: true, position: "right", color: css("--ink"), fontFamily: "IBM Plex Mono", formatter: (p) => money(p.value) } }],
  });
}

// Days of stock against spend gap, every general acute hospital.
function drawInventory(rows) {
  const node = $("#inv-scatter");
  if (!node) return;
  const pts = rows.filter((r) => r.invd != null && r.gap_pct != null)
    .map((r) => ({ value: [Math.max(-50, Math.min(150, r.gap_pct * 100)), Math.min(200, r.invd)], name: titleCase(r.name), ccn: r.ccn, g: r.gap_pct, d: r.invd }));
  // Median days in 20-point bands of spend against peers, where a band holds 20 or more hospitals.
  const medians = [];
  for (let lo = -50; lo < 150; lo += 20) {
    const d = pts.filter((p) => p.g * 100 >= lo && p.g * 100 < lo + 20).map((p) => p.d).sort((x, y) => x - y);
    if (d.length >= 20) medians.push([lo + 10, d[Math.floor(d.length / 2)]]);
  }
  const c = chart(node);
  c.setOption({
    grid: { left: 64, right: 28, top: 30, bottom: 44 },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.name}<br>${minus(signedPct(p.data.g))} against peers, ${p.data.d} days on hand` },
    xAxis: { type: "value", min: -50, max: 150, interval: 50, name: "Supply and drug spend against closest peers", nameLocation: "middle", nameGap: 28,
      nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted"), formatter: (v) => minus(`${v > 0 ? "+" : ""}${v}%`) },
      axisLine: { onZero: false, lineStyle: { color: css("--line") } }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", min: 0, max: 200, name: "Days on hand", axisLine: { onZero: false, show: false }, nameTextStyle: { color: css("--muted") }, axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line") } } },
    legend: { top: 0, right: 20, textStyle: { color: css("--muted") } },
    series: [{ type: "scatter", name: "One hospital", data: pts, symbolSize: 5, itemStyle: { color: css("--accent"), opacity: 0.3 } },
      { type: "line", name: "Median days, by spend band", data: medians, symbolSize: 7, lineStyle: { color: css("--twin"), width: 2.5 }, itemStyle: { color: css("--twin") }, z: 5 }],
  });
  c.on("click", (p) => { if (p.data && p.data.ccn) location.hash = `#/${p.data.ccn}`; });
}

// Housekeeping, dietary, maintenance, plant and linen: in-house against contracted, by size (summary.services).
function servicesSection(S) {
  if (!S || !S.services) return "";
  const by = Object.fromEntries(S.services.map((s) => [s.line, s]));
  const diff = (s, i) => { const b = by[s].bands[i]; return b.in_house && b.contracted ? b.contracted / b.in_house - 1 : null; };
  const hk = by["09"].contracted_share, dt = by["10"].contracted_share;
  const say = (v) => (v == null ? "n/a" : `${Math.abs(Math.round(v * 100))}% ${v < 0 ? "less" : "more"}`);
  return el("section", { id: "services", class: "panel case" },
    el("p", { class: "eyebrow" }, "Hospital services"),
    el("h3", {}, "Contracting out housekeeping, dietary and maintenance has roughly doubled since 2012. It costs less at larger hospitals and more at small ones"),
    el("p", {},
      `The share of general acute hospitals with no staff of their own in housekeeping went from ${pct(hk[0][1])} in ${hk[0][0]} to ${pct(hk[hk.length - 1][1])} in ${hk[hk.length - 1][0]}, and in dietary from ${pct(dt[0][1])} to ${pct(dt[dt.length - 1][1])}. `,
      `Counting each department's share of buildings, equipment and benefits, hospitals of 100 to 249 beds that contract maintenance spend ${say(diff("06", 1))} per adjusted patient day than those that run it themselves, and ${say(diff("10", 1))} on dietary. `,
      `Under 100 beds the sign flips for housekeeping (${say(diff("09", 0))}) and maintenance (${say(diff("06", 0))}); one likely reason is that a contractor's fixed overhead and margin weigh more on a small hospital. `,
      "Hospitals choose to contract for reasons the cost report cannot see, such as a closed kitchen or a union contract, so these are places to look before a rebid, not a forecast of what switching would save."),
    el("div", { id: "svc-chart", class: "chart", style: "height:470px" }),
    el("p", { class: "muted small" }, `Median cost per adjusted patient day after overhead allocation, ${S.year}, general acute hospitals. In-house: salaries a quarter or more of the department's direct cost (Worksheet A); contracted: salaries under 5%. Hover a dot for the number of hospitals. Each hospital card compares its own services with hospitals its size.`),
    el("div", { id: "svc-trend", class: "chart", style: "height:230px" }),
    el("p", { class: "muted small" }, "Share of general acute hospitals with no salaries of their own in each service, first cost report year against latest. Probe: probes/purchased_services_probe.py."));
}

const SHORT = { "06": "Maintenance", "07": "Plant and utilities", "08": "Linen", "09": "Housekeeping", "10": "Dietary" };
const BAND = { "under 100 beds": "under 100 beds", "100 to 249 beds": "100\u2013249 beds", "250 beds or more": "250+ beds" };

function drawServices(S) {
  const node = $("#svc-chart"), tnode = $("#svc-trend");
  if (!node || !S) return;
  const rows = [], inh = [], ctr = [], links = [];
  for (const s of S.services) s.bands.forEach((b) => {
    const y = rows.length;
    rows.push(`${SHORT[s.line]} \u00b7 ${BAND[b.beds] || b.beds}`);
    if (b.in_house != null) inh.push({ value: [b.in_house, y], n: b.n_in_house });
    if (b.contracted != null) ctr.push({ value: [b.contracted, y], n: b.n_contracted });
    if (b.in_house != null && b.contracted != null) links.push({ coords: [[b.in_house, y], [b.contracted, y]] });
  });
  const lw = labelWidth(node, 240);
  chart(node).setOption({
    grid: { left: lw, right: 20, top: 30, bottom: 40 },
    legend: { top: 0, left: lw, textStyle: { color: css("--muted") }, data: ["In-house", "Contracted"] },
    tooltip: { trigger: "item", formatter: (p) => (p.data && p.data.n != null ? `${rows[p.data.value[1]]}<br>${p.seriesName}: ${unitMoney(p.data.value[0])} per adjusted patient day (${p.data.n} hospitals)` : "") },
    xAxis: { type: "value", min: 0, name: "Dollars per adjusted patient day", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => `$${v}` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: rows, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 12, overflow: "truncate" } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: links, lineStyle: { color: css("--line"), width: 3, opacity: 1 } },
      { type: "scatter", name: "In-house", data: inh, symbolSize: 10, itemStyle: { color: css("--accent"), borderColor: css("--panel"), borderWidth: 2 }, z: 3 },
      { type: "scatter", name: "Contracted", data: ctr, symbolSize: 10, itemStyle: { color: css("--twin"), borderColor: css("--panel"), borderWidth: 2 }, z: 4 },
    ],
  });
  if (!tnode) return;
  // First year against latest, one row per service.
  const names = S.services.map((s) => SHORT[s.line]);
  const y0 = S.services[0].contracted_share[0][0], y1 = S.services[0].contracted_share[S.services[0].contracted_share.length - 1][0];
  const v0 = S.services.map((s, i) => ({ value: [s.contracted_share[0][1], i] }));
  const v1 = S.services.map((s, i) => ({ value: [s.contracted_share[s.contracted_share.length - 1][1], i] }));
  const tw = labelWidth(tnode, 150);
  chart(tnode).setOption({
    grid: { left: tw, right: 40, top: 30, bottom: 36 },
    legend: { top: 0, left: tw, textStyle: { color: css("--muted") }, data: [String(y0), String(y1)] },
    tooltip: { trigger: "item", formatter: (p) => `${names[p.data.value[1]]}, ${p.seriesName}: ${pct(p.data.value[0])} of hospitals contract it out` },
    xAxis: { type: "value", min: 0, max: 0.7, axisLabel: { color: css("--muted"), formatter: (v) => pct(v) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 12 } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: v0.map((d, i) => ({ coords: [d.value, v1[i].value] })), lineStyle: { color: css("--line"), width: 3, opacity: 1 } },
      { type: "scatter", name: String(y0), data: v0, symbolSize: 10, itemStyle: { color: css("--muted"), borderColor: css("--panel"), borderWidth: 2 } },
      { type: "scatter", name: String(y1), data: v1, symbolSize: 11, itemStyle: { color: css("--accent"), borderColor: css("--panel"), borderWidth: 2 }, z: 4,
        label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => pct(p.data.value[0]) } },
    ],
  });
}
