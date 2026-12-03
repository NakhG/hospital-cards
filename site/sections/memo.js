// Memo: the margin squeeze, for distributors, purchasing groups and investors. One page, three charts.
// Every number is computed here from the same rows and stress-test math as the Hospitals page, at the defaults.
import { el, css, chart, money, pct } from "../lib.js";
import { loadSqueeze } from "./squeeze-ui.js";
import { verdict, operators, byOwnership } from "./squeeze-math.js";
import { drawOperators, drawMarket, ownGroup, OWN_COLOR } from "./operators.js";

const GROUPS = ["Investor-owned", "Nonprofit", "Public"];

export default {
  path: "memo",
  nav: null,
  async render(app) {
    const { summary, rows } = await loadSqueeze();
    const a = summary.defaults, names = summary.ahrq_systems, g = a.revenue_growth || 0;
    // what each pressure takes, by ownership of the hospital's system
    const parts = Object.fromEntries(GROUPS.map((k) => [k, { npr: 0, medicaid: 0, prices: 0, rule: 0, m: 0, mfw: 0 }]));
    let total = 0, tMed = 0, tPrice = 0, tRule = 0, spend = 0;
    const bySys = new Map();
    for (const h of rows) {
      spend += (h.s || 0) + (h.d || 0);
      if (h.asys) bySys.set(h.asys, (bySys.get(h.asys) || 0) + (h.s || 0) + (h.d || 0));
      const x = verdict(h, a);
      if (x.v === "incomplete") continue;
      const med = h.m * a.medicaid_cut * (h.mf ?? 1), pr = h.s * (a.supply_price + a.tariff_supply - g) + h.d * (a.drug_price - g), ru = (h.o340 || 0) * a.opps_340b;
      total += x.shock; tMed += med; tPrice += pr; tRule += ru;
      if (!h.asys) continue;
      const p = parts[ownGroup(names[h.asys][1])];
      p.npr += h.npr; p.medicaid += med; p.prices += pr; p.rule += ru; p.m += h.m; p.mfw += (h.mf ?? 1) * h.npr;
    }
    const ops = operators(rows, a, names), G = byOwnership(ops);
    const ranked = [...bySys.entries()].sort((p, q) => q[1] - p[1]);
    const top15 = ranked.slice(0, 15).reduce((s, [, v]) => s + v, 0) / spend;
    const pts = (v) => (v * 100).toFixed(1);
    const P = (k) => parts[k];

    const c1 = el("div", { class: "panel chart" }), c2 = el("div", { class: "panel chart", style: "height:220px" }), c3 = el("div", { class: "panel chart" });
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, `Memo · ${summary.data_year} Medicare cost reports · for distributors, purchasing groups and investors`),
      el("h1", {}, "The Medicaid squeeze lands on the health systems that buy most of the supplies"),
      el("ul", { class: "memo-points" },
        el("li", {}, `One year of the 2025 law's Medicaid cuts, supply and drug prices rising faster than revenue, and Medicare's 2027 outpatient rule takes about ${money(total)} from hospital margins. The Medicaid cut is ${money(tMed)} of it.`),
        el("li", {}, `It falls on nonprofit and public systems: their hospitals lose ${pts(G.Nonprofit.pts)} and ${pts(G.Public.pts)} points of margin, against ${pts(G["Investor-owned"].pts)} for investor-owned chains, which start from a far higher margin.`),
        el("li", {}, `Those systems are the largest buyers in a fragmented market: hospitals booked ${money(spend)} of supplies and drugs, and the 15 largest systems bought ${pct(top15, 0)} of it, most of them nonprofit or public.`)),

      el("h2", {}, "1. Who loses margin"),
      el("p", {}, "The 15 systems that buy the most supplies and drugs. The hollow dot is their hospitals' combined margin today; the coloured dot is after one year of the pressures. The chains barely move; the large Catholic, academic and public systems slide toward or further below zero."),
      c1,

      el("h2", {}, "2. Why the chains are insulated"),
      el("p", {}, `Two things, neither of them operating skill. Geography: the law's cuts are smallest in states that did not expand Medicaid, such as Texas and Florida, where the chains are concentrated; weighted by revenue, their hospitals sit in states facing ${(P("Investor-owned").mfw / P("Investor-owned").npr).toFixed(2)} times the national cut, against ${(P("Nonprofit").mfw / P("Nonprofit").npr).toFixed(2)} for nonprofit systems. `,
        `And 340B: Medicare's 2027 outpatient rule cuts payment for drugs bought at the 340B discount, which nonprofit and public hospitals use and investor-owned ones do not; the rule's offsetting raise in other outpatient payments leaves the chains slightly ahead. Medicaid is also a smaller share of the chains' revenue (${pct(P("Investor-owned").m / P("Investor-owned").npr, 1)}, against ${pct(P("Public").m / P("Public").npr, 1)} for public systems).`),
      c2,
      el("p", { class: "muted small" }, `Points of margin each pressure takes, as a share of each group's net patient revenue; in total ${pts(G["Investor-owned"].pts)} for investor-owned, ${pts(G.Nonprofit.pts)} nonprofit, ${pts(G.Public.pts)} public. Left of zero is a gain.`),

      el("h2", {}, "3. Who buys"),
      el("p", {}, "The same systems lead supply and drug spending. For a distributor or purchasing group, the accounts under the most margin pressure are among the largest; the long tail of hundreds of smaller systems holds most of the volume."),
      c3,

      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Distributors and purchasing groups: "), "expect the hardest price and payment-term pressure from large nonprofit and public accounts in high-cut states (California and New York carry about a quarter of the total), and more appetite for standardization programs there than at the chains."),
        el("li", {}, el("strong", {}, "Investors: "), "the chains' exposure is small and mostly geographic, so it is a state-mix question, not an operating one. Under these assumptions the systems most exposed in margin points are public and academic systems in expansion states."),
        el("li", {}, el("strong", {}, "Hypothesis, not tested here: "), "pressure on nonprofit systems in high-cut states raises the odds of asset sales and affiliations. Hospitals that get sold are already weaker than those that are not (a median patient-care margin of about −7.5% the year before a sale, against −3.8%), but this data cannot say whether the law will speed sales up.")),

      el("h2", {}, "What would change the call"),
      el("ul", {},
        el("li", {}, "States replacing lost provider-tax and directed-payment money with their own funds, which would shrink the Medicaid hit where it is largest."),
        el("li", {}, "Medicare Advantage contracts priced off Medicare rates, which would carry the 2027 outpatient rule further than traditional Medicare alone."),
        el("li", {}, "Other income: investment returns that lift nonprofit total margins in good years and cut them in bad ones.")),

      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Each general acute hospital's latest Medicare cost report (${summary.data_year} for most) is run through one year of pressure at the site's default assumptions: Medicaid net revenue cut ${pct(a.medicaid_cut)} nationally, scaled by each state's share of the law's federal Medicaid cut as KFF allocates CBO's estimates; supply prices +${pct(a.supply_price)} and drug prices +${pct(a.drug_price)} against revenue growth of ${pct(g, 1)}; and CMS's own hospital-level estimate of the 2027 outpatient rule.`),
          el("p", {}, "Margins are hospital books, not company accounts: they leave out interest, taxes and corporate costs not charged to hospitals, so investor-owned chains show hospital margins well above their reported company margins; the change is the comparable part. Supply spend is what the cost report's supply and drug lines hold, which understates what some hospitals spend. Systems follow AHRQ's Compendium of U.S. Health Systems (2023). The test is reproducible from the site's public code: export/export_squeeze.py and site/sections/squeeze-math.js."),
          el("p", {}, el("a", { href: "#/hospitals" }, "Change the assumptions and see every system and hospital"), ".")))));

    requestAnimationFrame(() => {
      drawOperators(c1, [...ops].sort((p, q) => q.sd - p.sd).slice(0, 15));
      drawMarket(c3, ranked.slice(0, 15).map(([id, v]) => ({ id, v, name: names[id][0], own: names[id][1] })), spend);
      const col = [css("--flag"), css("--good"), css("--muted")];
      chart(c2).setOption({
        grid: { left: 120, right: 50, top: 30, bottom: 24, outerBoundsMode: "none" },
        legend: { top: 0, left: 120, textStyle: { color: css("--muted") } },
        tooltip: { trigger: "item", valueFormatter: (v) => `${v.toFixed(2)} points` },
        xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `${v}` }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: GROUPS, axisTick: { show: false }, axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 12 } },
        series: [["Medicaid cut", "medicaid"], ["Supply and drug prices", "prices"], ["2027 outpatient rule", "rule"]].map(([n, k], i) => ({
          type: "bar", name: n, stack: "s", barWidth: 18, itemStyle: { color: col[i] },
          data: GROUPS.map((gr) => +(100 * P(gr)[k] / P(gr).npr).toFixed(2)) })),
      });
    });
  },
};
