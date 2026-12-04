// Memo: where hospital operating expense growth went, 2011 to 2024 (thesis T19).
// Data: site/data/inputs/spending_mix.json from probes/spending_mix_probe.py --write.
import { el, css, chart, getJSON, money, isNarrow } from "../lib.js";

export default {
  path: "spending",
  nav: null,
  async render(app) {
    const D = await getJSON("data/inputs/spending_mix.json");
    const M = D.main, Y = D.years, E = D.b340_early, N = D.b340_never, PA = D.per_adjusted_discharge;
    const pc = (v, d = 1) => `${(v * 100).toFixed(d)}%`;
    const gr = (v) => `${Math.round(v * 100)}%`;
    const sh = (k) => `${pc(M[k].share_a)} to ${pc(M[k].share_b)}`;
    const peak = Y.reduce((a, r) => (r.contract_labor > a.contract_labor ? r : a), Y[0]);
    const order = ["other", "drugs", "contract_labor", "supplies", "implants", "depreciation", "benefits", "salaries"];
    const label = { other: "Everything else", salaries: "Salaries", drugs: "Drugs", supplies: "Supplies, implants", implants: "of which implants",
      benefits: "Benefits department", depreciation: "Depreciation", contract_labor: "Contract labor" };
    const barBox = el("div", { class: "panel chart", style: "height:320px" });
    const lineBox = el("div", { class: "panel chart", style: "height:300px" });

    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Memo · Medicare cost reports, 2011 to 2024 · for drug, supply and services investors and hospital finance leaders"),
      el("h1", {}, `Drugs rose from ${sh("drugs")} of hospital spending from 2011 to 2024, the largest gain of any input we can name`),
      el("p", { class: "deck" }, `The same ${D.panel_n.toLocaleString()} general acute hospitals, in nominal dollars. One hospital in ten accounts for ${gr(D.drug_top_tenth)} of the ${money(D.drug_increase, 0)} rise in drug cost, and it grew fastest at hospitals in the 340B drug discount program.`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Operating expense is what a hospital spends in a year to run its services, as it reports to Medicare. In these hospitals it rose ${gr(M.opex.growth)} in total and ${gr(M.opex.median_growth)} at the median hospital. Per adjusted discharge (inpatient stays scaled up for outpatient work) it rose ${gr(PA.opex.total)}, so part of the growth is more patients and more outpatient care.`),
        el("li", {}, `Labor lost share. Salaries went from ${sh("salaries")} of expense, and the employee benefits department line from ${sh("benefits")}. Depreciation fell from ${sh("depreciation")}. Contract nurses and other patient-care contract labor went from ${sh("contract_labor")}, after peaking at ${pc(peak.contract_labor)} across all hospitals in ${peak.year}.`),
        el("li", {}, `Drugs gained the most. At hospitals in 340B since 2011 or earlier, a federal program that lets hospitals serving many low-income patients buy outpatient drugs at a discount, drugs went from ${pc(E.drugs.share_a)} to ${pc(E.drugs.share_b)} of expense; at hospitals not in the program, from ${pc(N.drugs.share_a)} to ${pc(N.drugs.share_b)}. Because 340B lowers the recorded purchase cost, growth there points to more outpatient drug use and costlier drugs rather than higher prices; the cost report cannot separate the two.`),
        el("li", {}, `Supplies and implants charged to patients kept pace with spending: ${sh("supplies")}. Implants alone went from ${sh("implants")}. Supplies a hospital does not charge to patients, such as floor stock and most operating room disposables, are booked in each department and are not in this figure, so total supply spending is larger.`)),
      el("h2", {}, "Change in share of operating expense, 2011 to 2024"),
      el("p", {}, `Percentage points, the same ${D.panel_n.toLocaleString()} hospitals in both years. Supplies and implants are those charged to patients; everything else is operating expense left after the named items.`),
      barBox,
      el("h2", {}, "Drugs, supplies and contract labor, every year"),
      el("p", {}, "Share of operating expense, all general acute hospitals with a usable full-year report that year. Supplies and implants are those charged to patients."),
      lineBox,
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Drug makers and distributors: "), `hospital drug cost grew ${gr(M.drugs.growth)} against ${gr(M.opex.growth)} for all spending, and ${gr(D.drug_top_tenth)} of the increase came from one hospital in ten. The figure is what hospitals record as drug cost on their pharmacy lines, not the market for hospital drugs: retail and specialty pharmacies run by hospitals are often booked elsewhere.`),
        el("li", {}, el("strong", {}, "Supply and implant makers and distributors: "), "the supplies hospitals charge to patients grew with spending, not faster, through 2024."),
        el("li", {}, el("strong", {}, "Staffing firms: "), `contract labor's share roughly tripled from ${peak.year - 3} to ${peak.year} and has since fallen back most of the way, to ${pc(Y[Y.length - 1].contract_labor)} in ${Y[Y.length - 1].year}, still above ${pc(Y[0].contract_labor)} in ${Y[0].year}.`),
        el("li", {}, el("strong", {}, "Services vendors: "), `everything else grew to ${pc(M.other.share_b)} of expense. It holds purchased services, software and IT, insurance, utilities, rent and interest, but also labor billed to hospitals by their parent organization and drug cost that cost-report adjustments move off the drug lines. The cost report cannot say how much of it goes to outside vendors.`)),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Medicare cost reports, general acute hospitals paid under the inpatient system, full-year reports. The same-hospital view keeps the ${D.panel_n.toLocaleString()} hospitals with a usable report in 2011, 2015, 2019 and 2024, so hospitals that closed or merged away are out; their shares track all hospitals closely in every year. Nominal dollars.`),
          el("p", {}, "Operating expense: Worksheet G-3 line 4, which the form carries from the Worksheet A total, so the buckets and the total share a basis. Salaries: Worksheet A column 1, all lines. Employee benefits: Worksheet A line 4, the benefits department; hospitals increasingly book benefits in departments instead, but the separate wage-related cost line on Worksheet S-3 falls too, so the decline is not only booking. Contract labor: Worksheet S-3 Part II, direct patient care. Supplies and implants: Worksheet A column 7, lines 14, 71 and 72, less central supply salaries. Drugs: Worksheet A column 7, lines 15 and 73, less salaries on both lines. Depreciation: the cost report summary."),
          el("p", {}, "Drug cost that cost-report adjustments (Worksheet A column 6) take off the drug lines grew over the period; counting it would raise the 2024 drug share by about a point, and it otherwise sits in everything else. 340B status is from HRSA's current list, so hospitals that left the program are counted as never in it. Depreciation's fall is not leases moving onto the books: the lease cost line fell too. The cost report cannot split any bucket into price and volume. Probe: probes/spending_mix_probe.py.")))));

    requestAnimationFrame(() => {
      const nw = isNarrow(barBox);
      const lw = nw ? 130 : 180;
      const pts = order.map((k) => 100 * (M[k].share_b - M[k].share_a));
      chart(barBox).setOption({
        grid: { left: lw, right: 56, top: 8, bottom: 24, outerBoundsMode: "none" },
        tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => `${v > 0 ? "+" : ""}${v.toFixed(1)} points` },
        xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => `${v > 0 ? "+" : ""}${v}` }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: order.map((k) => label[k]), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
        series: [{ type: "bar", barWidth: 14, data: pts.map((v) => ({ value: v, itemStyle: { color: v >= 0 ? css("--accent") : css("--twin"), borderRadius: v >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] } })),
          label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => `${p.value > 0 ? "+" : ""}${p.value.toFixed(1)}` } }],
      });
      const yrs = Y.map((r) => String(r.year));
      const line = (name, k, col, type = "solid") => ({ type: "line", name, data: Y.map((r) => 100 * r[k]), symbol: "circle", symbolSize: 5,
        lineStyle: { width: 2, color: col, type }, itemStyle: { color: col } });
      chart(lineBox).setOption({
        grid: { left: 44, right: 16, top: nw ? 80 : 40, bottom: 30, outerBoundsMode: "none" },
        legend: { top: 0, left: 0, textStyle: { color: css("--muted"), fontSize: 11 } },
        tooltip: { trigger: "axis", valueFormatter: (v) => `${v.toFixed(1)}%` },
        xAxis: { type: "category", data: yrs, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "value", min: 0, axisLabel: { color: css("--muted"), formatter: (v) => `${v}%` }, splitLine: { lineStyle: { color: css("--line") } } },
        series: [line("Drugs", "drugs", css("--accent")), line("Supplies and implants", "supplies", css("--twin")),
          line("Contract labor, patient care", "contract_labor", css("--muted"), "dashed")],
      });
    });
  },
};
