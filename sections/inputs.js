// Inputs: what each medical input costs hospitals against comparable hospitals, category by category.
// Data: site/data/{insights,metrics}.json (export_cards.py) and site/data/squeeze/summary.json (export_squeeze.py).
import { $, el, getJSON, css, money, unitMoney, pct, signedPct, titleCase, orgName, chart, minus, labelWidth, stacked } from "../lib.js";
import { loadSqueeze } from "./squeeze-ui.js";
import { drawMarket } from "./operators.js";


export default {
  path: "inputs",
  nav: "Inputs",
  async render(app) {
    const [ins, metrics, sq, bench] = await Promise.all([getJSON("data/insights.json"), getJSON("data/metrics.json"), loadSqueeze(), getJSON("data/benchmark.json")]);
    const B = bench.summary;
    const bySys = new Map(); let total = 0;
    for (const h of sq.rows) {
      const v = (h.s || 0) + (h.d || 0); total += v;
      if (h.asys) bySys.set(h.asys, (bySys.get(h.asys) || 0) + v);
    }
    const ranked = [...bySys.entries()].sort((p, q) => q[1] - p[1]);
    const share = (k) => ranked.slice(0, k).reduce((s, [, v]) => s + v, 0) / total;
    const mkt = { total, top15: share(15), top50: share(50), systems: ranked.length };
    const marketBox = el("div", { class: "panel chart" });
    requestAnimationFrame(() => drawMarket(marketBox, ranked.slice(0, 15).map(([id, v]) => ({ id, v, name: summary.ahrq_systems[id][0], own: summary.ahrq_systems[id][1] })), total));
    const { summary } = sq;
    const c = (k) => ins.categories[k];
    const label = (k) => metrics.spend_categories.find((x) => x.key === k).label;

    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "Inputs"),
        el("h1", {}, `Hospitals booked ${money(mkt.total)} of supplies and drugs in ${B.year}, and the 15 largest health systems bought only ${pct(mkt.top15, 0)} of it`),
        el("p", { class: "deck" }, `The top 50 systems account for ${pct(mkt.top50, 0)}, spread across ${mkt.systems} systems in all, so the buying power that contracts are built on is far more scattered than the largest names suggest. ${B.supply_flags} hospitals spend well above hospitals like them; the section below says which.`),
        marketBox,
        el("p", { class: "muted small" }, "Supply and drug spend on each general acute hospital's latest Medicare cost report, summed by health system as AHRQ's Compendium defines them (2023). The cost report's supply lines miss supplies some hospitals book inside departments, so totals understate spend; shares are a guide to concentration, not exact."),
        el("nav", { class: "presets" }, el("span", { class: "muted small" }, "Jump to: "),
          ...[["spend", "Supplies, drugs, blood and linen"], ["drugs340", "Drugs and 340B"], ["inventory", "Inventory and cash"],
            ["equipment", "Equipment"], ["services", "Hospital services"], ["linen", "Linen"], ["organs", "Organs"]].map(([id, t]) =>
            el("a", { class: "pill", href: `#/inputs`, onclick: (e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); } }, t)))),
      el("h2", { id: "flags" }, `${B.supply_flags} hospitals spent the most on supplies for what they treat, two years running`),
      el("p", {},
          `In both ${B.years[0]} and ${B.years[1]}, ${B.supply_flags} of the ${B.tested.toLocaleString()} general acute hospitals benchmarked were in the costliest quarter for supply cost per adjusted discharge (a discharge scaled up for outpatient work, so inpatient and outpatient volume count together), after accounting for their Medicare case mix, outpatient services, size, teaching, specialty programs, 340B status and state. `,
          "Their total non-salary clinical cost was also in the costliest quarter both years, so the gap is not a matter of where they book supplies on the cost report. ",
          `In ${B.year} they spent about ${money(B.supply_dollars)} more on supplies than the level that marks the costliest quarter for hospitals with their profile, which is itself ${signedPct(B.supply_level)} above the typical one.`),
        el("p", {},
          `Much of that sits in a few academic medical centers with rare, complex care and in public or integrated hospitals whose patients Medicare's data describe poorly. Leaving out hospitals with very few traditional Medicare patients and those under 60 beds gives ${B.supply_flags_clean} hospitals and ${money(B.supply_dollars_clean)}. `,
          "It is an upper bound on what is worth a look, not a saving. Each hospital's own page shows whether it is flagged and why the comparison may not fit it. ",
          `On drugs, ${B.drug_flags} hospitals were in the costliest quarter both years; much of that is likely outpatient infusion, specialty pharmacy or 340B volume, which public data cannot separate from purchasing.`),
      spendSection(),
      drugSection(summary, sq.rows),
      inventorySection(summary.inventory),
      equipmentSection(summary.equipment),
      servicesSection(summary.services),
      linenSection(summary.linen),
      organSection(),
      el("h2", {}, "How to read the numbers"),
      el("p", {}, "Figures are as each hospital filed them on its Medicare cost report, in nominal dollars. Spend per adjusted discharge combines what a hospital pays per item, how much it uses and its mix of patients; the cost report cannot separate price from quantity."),
      el("details", { class: "benchwrap" }, el("summary", {}, "How the costliest quarter is found"),
        el("div", { class: "method" },
          el("p", {}, "For each year, each hospital's supply cost per adjusted discharge is compared with what hospitals of its kind spend: the same Medicare inpatient case mix and share of surgical and device-heavy cases, the same Medicare outpatient mix, outpatient share of revenue, beds, teaching, Medicaid share, specialty programs (open heart, burn, trauma, transplant, cancer, implants), 340B status and state. The model explains about three quarters of the differences between hospitals."),
          el("p", {}, "A hospital's position is steady from year to year (correlation 0.84), so the flags are not one-year noise, though lasting differences in patients or bookkeeping would persist too. Because hospitals book supplies on different lines of the cost report, a flag counts only when the hospital is also in the costliest quarter on all non-salary clinical cost, which does not depend on those choices. Hospitals whose outpatient share jumped by more than 15 points, usually a change in how the report is filed, are not flagged."),
          el("p", {}, "What it cannot see: rare, complex care that Medicare's case mix measures poorly, prices that differ within a state, and the patients of hospitals that see few traditional Medicare patients. Probe: probes/benchmark_probe.py."))));

    drawTrend(c, label);
    drawServices(summary.services);
    drawSwitch();
    drawEquipment(summary.equipment);
  },
};

// Supplies, drugs, blood and linen against peers, with hospitals that closed a gap.
function spendSection() {
  return el("section", { id: "spend" },
    el("h2", {}, "Supply cost per hospital stay, 2011 onward"),
    el("div", { id: "trend", class: "panel chart" }),
    el("p", { class: "muted small" }, "Median spend per adjusted discharge across general acute hospitals that filed each year, in dollars of each year. Not adjusted for inflation, and the set of hospitals changes a little from year to year."));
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
    el("h3", {}, arrTotal ? `${pct(pbm.reduce((t, o) => t + o.arrangements, 0) / arrTotal)} of hospital 340B contract pharmacy arrangements are with pharmacies owned by a company that also runs an insurer or a PBM` : "340B contract pharmacies"),
    el("p", {},
      "The federal 340B program lets hospitals that serve many low-income patients buy outpatient drugs at a discount and dispense them through outside contract pharmacies. ",
      arrTotal ? `Across all hospitals in the program, the largest owners of those pharmacies are ${pbm.slice(0, 3).map((o) => `${o.parent} (${pct(o.arrangements / arrTotal)})`).join(", ")}. Most CVS arrangements are its retail stores rather than its PBM's mail or specialty pharmacies, and the count is of arrangements, not of prescriptions filled. ` : "",
      big != null && few != null ? `340B hospitals with ten or more contract pharmacies run a median ${signedPct(big)} against their 340B peers on drugs, against ${signedPct(few)} for those with fewer. The link is weak, and the likeliest reason is accounting: a hospital restocks contract pharmacies with drugs bought at the 340B price, and those purchases land on its own drug line with no patient volume behind them. ` : "",
      "A drug gap can also be outpatient infusion and oncology volume, which the cost report cannot tell apart."),
    el("p", { class: "more" }, el("a", { href: "#/screen/drugs340" }, "340B hospitals in the costliest quarter on drugs, two years running")),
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
    A ? el("section", { class: "panel case" },
      el("p", { class: "eyebrow" }, "Cash held in stock"),
      el("h3", {}, `The ${C.hospitals.toLocaleString()} benchmarked general acute hospitals hold ${money(C.all.inventory)} of inventory, ${money(C.all.dollars)} of it beyond the median ${C.reference_days} days of their own supply and drug spend`),
      el("p", {},
        `Inventory is everything on the balance sheet's inventory line, mostly supplies and drugs. Days are counted against each hospital's own supply and drug spend, so a hospital's dollars are not inflated by spending above its peers. On that count the median hospital holds ${C.reference_days} days. `,
        "That spend is only the part booked on the cost report's supply and drug lines, which differs by hospital, so the total is more reliable than any one hospital's figure. ",
        `Bringing every hospital above it down to that level would release ${money(C.all.dollars)}, a one-time gain separate from any saving on what hospitals spend. `,
        `The largest ten hold ${pct(C.all.top10_share)} of it, mostly system flagships, several holding far more than a year's typical stock for one hospital. A system may keep stock for its sister hospitals at one of them, which the cost report does not show.`),
      el("p", {},
        "A home office is a system's head office, named on each hospital's cost report; AHRQ's Compendium of U.S. Health Systems is a federal list of systems drawn independently. ",
        `The cleanest test is hospitals in neither: ${C.in_system.no_home_office} hospitals that file without a home office still belong to an AHRQ system. `,
        `The ${A.hospitals} independent hospitals hold ${money(A.inventory)} of stock, ${money(A.dollars)} of it beyond the median, a median ${money(A.median_above)} for each of the ${A.above} above it. `,
        `Among them, the quarter holding the most stock pays its bills in a median ${A.payables_days_most_stock} days of expenses and the quarter holding least in ${A.payables_days_least_stock} (about ${A.quarter_n[0]} hospitals each, and the bills include more than suppliers). Groups this small do not support a conclusion about how stock is financed. `,
        "Some extra stock is deliberate, a buffer against shortages built after 2020, hospitals differ in whether they expense supplies on receipt or hold them as inventory, and a year-end balance can catch a hospital just after a large delivery."),
      el("div", { class: "tablewrap" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", { class: "num" }, "Days of own spend"), el("th", { class: "num" }, "Stock beyond the median"),
          el("th", {}, "System"))),
        el("tbody", {}, ...C.top.map((h) => el("tr", {},
          el("td", {}, el("a", { href: `#/${h.ccn}` }, titleCase(h.name)), el("div", { class: "meta" }, h.state)),
          el("td", { class: "num" }, String(Math.round(h.days))),
          el("td", { class: "num strong" }, money(h.above)),
          el("td", {}, h.system ? orgName(h.system) : h.ahrq ? "In a system, per AHRQ" : "Independent")))))),
      el("p", { class: "muted small" }, `Stock beyond the median is inventory times one minus ${C.reference_days} over the hospital's days on hand. Days to pay bills is accounts payable over operating expense per day, independent hospitals only. Latest full-year reports; ${C.left_off} reports showing more than ${C.max_days} days of stock are left off as filing problems. Probe: probes/inventory_cash_probe.py.`),
      el("h4", {}, "Holding little stock before COVID did not show up as higher supply spending through 2021"),
      el("p", {},
        "Hospitals with the fewest days of inventory on their own books at the end of fiscal 2019 (under 42 days, the lowest quarter of 2,578 general acute hospitals) saw supply and drug spending per case-mix-adjusted discharge rise about as much through fiscal 2021 as hospitals of the same size, system status and region: 0.4 points less, against a rise of about 16% for both. ",
        "The 95% interval rules out a gap of more than about 2 points either way. Before 2020 the two groups moved together, and the same comparison over 2015 to 2017 shows nothing. "),
      el("p", {},
        "What this cannot see: most of these hospitals belong to systems, which can hold stock in a system warehouse or on consignment rather than on the hospital's books, and too few independent hospitals were in the comparison to say anything about them. ",
        "Protective equipment was too small a share of spending to register (on one industry estimate, about $25,000 a year at a 200-bed hospital before 2020), and donated or government-supplied equipment never appears as cost. ",
        "Nor do expediting fees booked elsewhere, cancelled cases or staff time spent finding supplies. Measuring each hospital's stock on its last report before March 2020, and its spending in the first full year after, gives the same answer (0.4 points, interval about 2 points either way), whether that report ended weeks or months before the shock. Probes: probes/lean_covid_probe.py and probes/lean_covid_timing_probe.py."),
      el("h4", {}, "Medicare's payment for a stock of essential medicines goes by size and ownership, and is unrelated to how much stock a hospital holds"),
      el("p", {},
        "Since October 2024, Medicare pays inpatient-payment (IPPS) hospitals with 100 beds or fewer that are not part of a chain for keeping six months of 86 essential medicines on hand. ",
        "On 2024 cost reports, which come before the payment started, between about 280 and 470 general acute IPPS hospitals (9% to 15%) fit that description: the higher count uses the cost report's home office field, the lower also drops hospitals that AHRQ places in a health system. ",
        "Among the quarter of hospitals holding the fewest days of supply and drug spend, 16% would qualify, the same as among all hospitals, and 64% of that quarter have more than 100 beds. Small hospitals hold more days of stock than large ones (a median of about 61 to 65 days against 50), whether or not they belong to a chain. "),
      el("p", {},
        "The payment covers only Medicare's inpatient share of the cost. At the median eligible hospital, Medicare inpatient care is about 5.5% of charges (middle half 3.6% to 8.8%), so if CMS shares the cost that way, it would pay for a small part of a six-month stock. The 1,350 critical access hospitals are paid outside IPPS and are not covered. ",
        "Days of inventory here are all supplies and drugs, so they cannot show how much of the 86 medicines a hospital keeps, or stock held for it by a system warehouse or wholesaler. Probe: probes/buffer_stock_probe.py.")) : "");
}

// Equipment: purchases, leases and age, general acute hospitals.
function equipmentSection(eq) {
  if (!eq || eq.length < 2) return "";
  const a = eq[0], b = eq[eq.length - 1];
  return el("section", { id: "equipment", class: "panel case" },
    el("p", { class: "eyebrow" }, "Equipment"),
    el("h3", {}, `Hospitals spent ${money(b.purchases)} on equipment in ${b.year}, and the equipment they own keeps getting older`),
    el("p", {}, `General acute hospitals reported ${money(a.purchases)} of movable equipment purchases in ${a.year} and ${money(b.purchases)} in ${b.year}, in dollars of each year, not adjusted for inflation. `,
      `The median hospital's purchases held at about ${pct(b.reinvestment, 1)} of its opening equipment balance. Lease spending stayed roughly flat (${money(a.lease)} to ${money(b.lease)}) while operating expense grew, so its share of expense fell from ${pct(a.lease_share_opex, 2)} to ${pct(b.lease_share_opex, 2)}. `,
      `Accumulated depreciation now equals a median ${b.age_years.toFixed(1)} years of annual depreciation, up from ${a.age_years.toFixed(1)}. That measure counts fully depreciated equipment still on the books, so it shows direction better than exact age. `,
      "Per-scan and managed equipment service contracts may be booked as purchased services, which the cost report does not separate, so a shift to those would not show here."),
    el("div", { id: "eq-chart", class: "chart eq" }),
    el("p", { class: "muted small" }, `Worksheet A-7, full-year reports of general acute hospitals (${b.hospitals.toLocaleString()} in ${b.year}). Dollars of each year. Purchases larger than three times a hospital's opening equipment balance, or over $50M with none, are left out as filing errors (${b.trimmed ?? 0} reports in ${b.year}).`));
}

function drawEquipment(eq) {
  const node = $("#eq-chart");
  if (!node || !eq) return;
  stacked(node, eq.map((r) => String(r.year)),
    { title: "Equipment purchases, all general acute hospitals", type: "bar", data: eq.map((r) => r.purchases), color: css("--accent"), fmt: (v) => `$${v / 1e9}B`, tip: (v) => money(v) },
    { title: "Age of equipment: accumulated depreciation in years of annual depreciation (median)", type: "line", data: eq.map((r) => r.age_years), color: css("--twin"), fmt: (v) => `${v} yr`, tip: (v) => `${v.toFixed(1)} years` });
}

// Linen: in-house laundry against outsourced, after overhead allocation.
function linenSection(L) {
  if (!L || !L.by_beds) return "";
  const big = L.by_beds.find((b) => b.beds === "150 beds or more"), small = L.by_beds.find((b) => b.beds === "under 150 beds");
  const m = L.metros;
  return el("section", { id: "linen", class: "panel case" },
    el("p", { class: "eyebrow" }, "Laundry and linen"),
    el("h3", {}, "Larger system hospitals that run their own laundry spend less on linen than those that buy the service; independent hospitals do not"),
    el("p", {},
      `Counting the plant's share of buildings, equipment and benefits, hospitals of 150 beds or more with their own laundry spent a median $${big.in_house.toFixed(2)} per adjusted patient day on linen in ${L.year}, against $${big.outsourced.toFixed(2)} for those with no laundry staff (${big.n_in_house} and ${big.n_outsourced} hospitals). `,
      `Under 150 beds the two come out about even ($${small.in_house.toFixed(2)} against $${small.outsourced.toFixed(2)}). `,
      `Hospitals in the same metro area are somewhat more alike on linen than hospitals picked at random, a spread of ${Math.round(m.real * 100)}% of the median against ${Math.round(m.random * 100)}%, but still far apart for a service bought from the same local market. `,
      "The in-house advantage comes from hospitals in health systems, where a central laundry may serve several hospitals and recover its cost from them; among independent hospitals of 150 beds or more it reverses. ",
      "The cost report does not show which vendor a hospital uses, so whether pooling volume would lower the price is untested."),
    el("p", { class: "muted small" }, "In-house means laundry salaries are a quarter or more of direct linen cost (Worksheet A line 8); cost after overhead allocation is Worksheet B Part I line 8. General acute hospitals, full-year reports; metros are CBSAs with five or more hospitals."));
}

// Organs: a pointer to the transplant pages, which hold the analysis.
function organSection() {
  return el("section", { id: "organs", class: "panel case" },
    el("p", { class: "eyebrow" }, "Organs"),
    el("h3", {}, "What transplant programs spend per usable kidney has risen by half since 2011"),
    el("p", {}, "What adult transplant programs spend per usable kidney rose about half from 2011 to 2024 in dollars of each year, and centers pass on a growing share of the organs they acquire. ",
      el("a", { href: "#/transplant" }, "Organ costs and transplant programs"), "."));
}

// Dollars above peers by input, one bar each.

// Housekeeping, dietary, maintenance, plant and linen: in-house against contracted, by size (summary.services).
function servicesSection(S) {
  if (!S || !S.services) return "";
  const by = Object.fromEntries(S.services.map((s) => [s.line, s]));
  const hk = by["09"].contracted_share, dt = by["10"].contracted_share;
  return el("section", { id: "services", class: "panel case" },
    el("p", { class: "eyebrow" }, "Hospital services"),
    el("h3", {}, "The share of hospitals with no staff of their own in housekeeping, dietary and maintenance has roughly doubled since 2012, mostly in health systems"),
    el("p", {},
      `The share of general acute hospitals with no staff of their own in housekeeping went from ${pct(hk[0][1])} in ${hk[0][0]} to ${pct(hk[hk.length - 1][1])} in ${hk[hk.length - 1][0]}, and in dietary from ${pct(dt[0][1])} to ${pct(dt[dt.length - 1][1])}. `,
      "Most of the rise is in hospitals that belong to a system, where staff may sit on a sister company's payroll rather than with an outside contractor, so “no staff of its own” is not always a vendor. ",
      "The chart compares cost per adjusted patient day for hospitals with and without their own staff in each service. Read it with care: many hospitals book maintenance together with plant operations, and dietary looks cheaper when contracted only after overhead is spread across departments, not on its own direct cost. ",
      "Hospitals choose to contract for reasons the cost report cannot see, such as a closed kitchen or a union contract, so these are questions to ask before a rebid, not a forecast of what switching would save."),
    el("div", { id: "svc-chart", class: "chart", style: "height:330px" }),
    el("p", { class: "muted small" }, `Each dot compares the median cost per adjusted patient day of hospitals that contract a service with hospitals of the same size that run it themselves, after overhead allocation, ${S.year}, general acute hospitals. Left of the line, contracting costs less. In-house: salaries a quarter or more of the department's direct cost (Worksheet A); contracted: salaries under 5%. Hover a dot for the dollars and the number of hospitals. Each hospital card compares its own services with hospitals its size.`),
    el("div", { id: "svc-trend", class: "chart", style: "height:230px" }),
    el("p", { class: "muted small" }, "Share of general acute hospitals with no salaries of their own in each service, first cost report year against latest. Probe: probes/purchased_services_probe.py."),
    el("h4", {}, "When hospitals switched to a contractor, housekeeping cost did not fall"),
    el("p", {},
      `We followed ${SWITCH.n_hk} general acute hospitals that moved housekeeping from their own staff to a contractor between 2013 and 2022, and compared each with hospitals of the same size, ownership (for-profit or not), region and year that kept their own staff. `,
      `Two years after the switch, housekeeping cost was about ${SWITCH.hk_all}% above the peers' trend. That holds whether it is counted in total dollars or per square foot or hour served (the measure each hospital uses to spread housekeeping cost across its departments, which stayed flat). `,
      `None of the measures shows a saving. At the median switcher, about ${SWITCH.hk_dollars} a year on a housekeeping budget of ${SWITCH.hk_budget}. `,
      `The rise sits mostly with for-profit hospitals and with hospitals that also contracted out dietary in the same year; nonprofit and government hospitals were close to flat. Dietary switchers (${SWITCH.n_dt}) show no clear change in total dollars.`),
    el("p", {},
      "This shows what happened alongside the switch and does not prove that contracting caused it. Hospitals that switched also cut payroll in other departments, about 9% in all against their peers, and the cost report cannot see what a contract covers, whether work booked elsewhere moved onto the line, or how clean the rooms were. ",
      "Studies of English hospitals found contracted cleaning cheaper (and, in one, linked to more MRSA infections), so a US hospital weighing a contract has reason to test the promised saving against its own cost a year or two later."),
    el("div", { id: "svc-switch", class: "chart", style: "height:250px" }),
    el("p", { class: "muted small" }, "Change in the service's cost after overhead allocation (Worksheet B Part I) from the two years before the switch to the two years after, minus the median change at peer hospitals that kept their own staff. Bars are 95% intervals from resampling whole hospitals; the two rows splitting housekeeping switchers have none. Switch: salaries at least half of the department's direct cost for two years, then a tenth or less for two years. Housekeeping is per unit of the hospital's own housekeeping allocation statistic (Worksheet B-1); dietary is in total dollars, because contractors count meals differently. Before the switch, switchers' cost moved with their peers (−0.3%), and hospitals that brought housekeeping back in-house moved the other way (−3.3%). Probe: probes/contracting_switch_probe.py."));
}

// Contracting switch test (probes/contracting_switch_probe.py, run 2026-12-03); value and 95% interval in percent.
const SWITCH = {
  n_hk: 383, n_dt: 351, hk_all: 4, hk_dollars: "$67K", hk_budget: "$1.55M",
  rows: [
    ["Housekeeping, all switchers", 3.9, 1.1, 8.1, 376],
    ["For-profit hospitals", 9.0, 3.2, 13.9, 149],
    ["Nonprofit and government", 1.6, -1.4, 5.3, 227],
    ["Housekeeping and dietary together", 8.3, null, null, 133],
    ["Housekeeping alone", 2.3, null, null, 243],
    ["Dietary, all switchers", 2.3, -2.9, 6.8, 342],
  ],
};

function drawSwitch() {
  const node = $("#svc-switch");
  if (!node) return;
  const R = SWITCH.rows, names = R.map((r) => r[0]), f = (v) => minus(`${v > 0 ? "+" : ""}${v.toFixed(1)}%`);
  const lw = node.clientWidth < 520 ? 150 : labelWidth(node, 230);
  chart(node).setOption({
    grid: { left: lw, right: 24, top: 8, bottom: 40 },
    tooltip: { trigger: "item", formatter: (p) => { const r = R[p.data.value[1]];
      return `${r[0]}: ${f(r[1])}${r[2] != null ? ` (95% interval ${f(r[2])} to ${f(r[3])})` : ""}, ${r[4]} hospitals`; } },
    xAxis: { type: "value", min: -5, max: 15, name: "Cost change against peers that kept their own staff", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => (v === 0 ? "same" : minus(`${v > 0 ? "+" : ""}${v}%`)) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: R.map((r, i) => r[2] == null ? null : { coords: [[r[2], i], [r[3], i]] }).filter(Boolean),
        lineStyle: { color: css("--accent-soft"), width: 4, opacity: 1, cap: "round" } },
      { type: "scatter", name: "Change", symbolSize: 11, z: 4, data: R.map((r, i) => ({ value: [r[1], i] })),
        itemStyle: { color: css("--accent"), borderColor: css("--panel"), borderWidth: 2 },
        label: { show: true, position: "top", distance: 4, color: css("--ink"), fontSize: 11, formatter: (p) => minus(`${p.data.value[0] > 0 ? "+" : ""}${p.data.value[0].toFixed(1)}%`) },
        markLine: { silent: true, symbol: "none", data: [{ xAxis: 0 }], lineStyle: { color: css("--ink"), type: "solid", width: 1 }, label: { show: false } } },
    ],
  });
}

const SHORT = { "06": "Maintenance", "07": "Plant and utilities", "08": "Linen", "09": "Housekeeping", "10": "Dietary" };
const BAND = { "under 100 beds": "under 100 beds", "100 to 249 beds": "100\u2013249 beds", "250 beds or more": "250+ beds" };

function drawServices(S) {
  const node = $("#svc-chart"), tnode = $("#svc-trend");
  if (!node || !S) return;
  const names = S.services.map((s) => SHORT[s.line]);
  const bands = S.services[0].bands.map((b) => b.beds);
  const shades = [css("--accent-soft"), "#7b93fa", css("--accent")];
  const nw = node.clientWidth < 520, lw = nw ? 124 : labelWidth(node, 150);
  const series = bands.map((band, j) => ({
    type: "scatter", name: BAND[band] || band, symbolSize: 11, symbolOffset: [0, (j - 1) * 9],
    itemStyle: { color: shades[j], borderColor: j ? css("--panel") : css("--accent"), borderWidth: j ? 2 : 1.5 },
    data: S.services.map((s, i) => { const b = s.bands[j]; if (!b || b.in_house == null || b.contracted == null) return null;
      return { value: [Math.round((b.contracted / b.in_house - 1) * 100), i], b }; }).filter(Boolean),
    markLine: j ? undefined : { silent: true, symbol: "none", data: [{ xAxis: 0 }], lineStyle: { color: css("--ink"), type: "solid", width: 1 }, label: { show: false } },
  }));
  chart(node).setOption({
    grid: { left: lw, right: 16, top: nw ? 50 : 34, bottom: 44, outerBoundsMode: "none" },
    legend: { top: 0, left: nw ? 0 : lw, textStyle: { color: css("--muted") } },
    tooltip: { trigger: "item", formatter: (p) => { const b = p.data.b;
      return `${names[p.data.value[1]]}, ${p.seriesName}<br>contracted ${unitMoney(b.contracted)} (${b.n_contracted} hospitals) against in-house ${unitMoney(b.in_house)} (${b.n_in_house}) per adjusted patient day`; } },
    xAxis: { type: "value", name: nw ? "Contracting costs less ← → more" : "Contracted against in-house: costs less to the left, more to the right", nameLocation: "middle", nameGap: 28, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => (v === 0 ? "same" : minus(`${v > 0 ? "+" : ""}${v}%`)) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      splitArea: { show: true, areaStyle: { color: ["rgba(0,0,0,0)", css("--track")], opacity: 0.4 } },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
    series,
  });
  if (!tnode) return;
  // First year against latest, one row per service.
  // names: as above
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
