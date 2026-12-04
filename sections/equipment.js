// Memo: movable equipment, how much hospitals buy and how closely it follows their margin.
// Data: site/data/inputs/equipment.json from probes/equipment_probe.py.
import { el, css, chart, getJSON, money, isNarrow } from "../lib.js";

export default {
  path: "equipment",
  nav: null,
  async render(app) {
    const D = await getJSON("data/inputs/equipment.json");
    const SQ = await getJSON("data/squeeze/summary.json").catch(() => null);
    const AG = SQ && SQ.equipment && SQ.equipment.length > 1 ? [SQ.equipment[0], SQ.equipment[SQ.equipment.length - 1]] : null;
    const Y = D.years, T = D.test, P = D.panel;
    const first = Y[0], last = Y[Y.length - 1];
    const p0 = P[0], p1 = P[P.length - 1];
    const pc = (v, d = 1) => `${(v * 100).toFixed(d)}%`;
    const cents = (v) => `${(v * 100).toFixed(1)} cents`;
    const n = T["neutral scale: purchases over the hospital's mean 2011-19 opex"];
    const ind = T["neutral scale, independent"], raw = T["no winsorizing"];
    const rep = (y) => Y.find((r) => r.year === y).replacement;
    const worn = (y) => Y.find((r) => r.year === y).worn;
    const shareBox = el("div", { class: "panel chart", style: "height:300px" });
    const idxBox = el("div", { class: "panel chart", style: "height:300px" });

    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Memo · Medicare cost reports, 2011 to 2024 · for equipment investors and hospital capital and supply leaders"),
      el("h1", {}, `Hospitals' equipment purchases rose ${pc(p1.purchases / p0.purchases - 1, 0)} from 2011 to 2024 while their operating expense rose ${pc(p1.opex / p0.opex - 1, 0)}`),
      el("p", { class: "deck" }, `So equipment fell from ${pc(p0.share)} to ${pc(p1.share)} of hospital spending, while purchases held near ${pc(rep(2024), 0)} a year of the cost of the equipment hospitals own. Every patient, from cost reports.`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Movable equipment is what a hospital can move: imaging, monitors, beds, pumps, surgical equipment, computers, furniture and vehicles. Operating expense is everything a hospital spends to run patient care in a year (salaries, supplies, drugs, services, depreciation); operating margin is patient and other operating revenue minus that expense, as a share of revenue. Depreciation spreads an asset's purchase cost over its useful life. The headline figures follow the same ${D.panel_n.toLocaleString()} hospitals across all years; at the median hospital, equipment fell from ${pc(p0.median_share)} to ${pc(p1.median_share)} of operating expense.`),
        el("li", {}, `Hospitals barely slowed their replacement. Across hospitals combined, each year's purchases equal about ${pc(rep(2024), 0)} of the original cost of the equipment they hold (${pc(rep(2011), 0)} in 2011)${AG ? `; for the median hospital about ${pc(AG[1].reinvestment, 0)}` : ""}, and between 1.2 and 1.4 times its depreciation. What changed is the rest of the bill: operating expense grew much faster than the equipment base. Salaries fell as a share of that expense too, so most of the extra growth was in other costs such as drugs and purchased services (we did not split them).`),
        el("li", {}, `Last year's margin moves equipment buying, but weakly: about ${cents(n.slope)} of equipment over the next two years per dollar of operating margin, ${cents(ind.slope)} at independent hospitals, 2012 to 2019. This rests on ${pc(D.sample / D.base, 0)} of hospital-years, short of the 75% coverage we set in advance, and on trimming the most extreme 1% at each end; without the trimming the range includes zero. Buying tracks the equipment hospitals own far more than last year's margin.`)),
      el("h2", {}, "Equipment's share of hospital operating expense"),
      el("p", {}, "Movable equipment purchases over operating expense, all hospitals paid under Medicare's inpatient system with a usable report that year: total across hospitals and the median hospital."),
      shareBox,
      el("h2", {}, "Purchases kept pace with the equipment base while spending doubled"),
      el("p", {}, "Per hospital, 2011 = 100: equipment purchases, depreciation on movable equipment, and operating expense."),
      idxBox,
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Equipment makers: "), `on these books, hospital equipment purchases move with the equipment hospitals already own far more than with their revenue or margins. A margin squeeze, such as the Medicaid cut in the stress test on our Hospitals page, would likely trim purchases at the edges rather than stop them. Independent hospitals respond more: ${cents(ind.slope)} per dollar of margin against ${cents(n.slope)} for all hospitals.`),
        el("li", {}, el("strong", {}, "What these books miss: "), "equipment provided under managed equipment service or subscription contracts, where the vendor keeps the asset, is booked as a purchased service, not as equipment, and so is cloud software. Purchases made and held by a system parent may not reach the hospital's report. These may hold part of the spending that left this line, but the cost report cannot show how much."),
        el("li", {}, el("strong", {}, "Age: "), `accumulated depreciation is ${pc(worn(2011), 0)} of the cost of hospitals' movable equipment in 2011 and ${pc(worn(2024), 0)} in 2024. ${AG ? `Counted in years of annual depreciation, the median hospital's equipment went from ${AG[0].age_years.toFixed(1)} to ${AG[1].age_years.toFixed(1)} years (${AG[0].year} to ${AG[1].year}, from the equipment chart on our Inputs page): ` : ""}hospitals are keeping equipment on the books longer even as the replacement rate holds. Both measures count fully depreciated equipment still in use, so they show direction better than age.`)),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Worksheet A-7 Part I line 6 (major movable equipment) of Medicare cost reports, hospitals paid under the inpatient system, full-year reports. Designated health IT assets (line 7) are left out; adding them barely changes the trend. Removed before any result: blank purchases (about 13% of reports), purchases above total acquisitions, purchases over three times the opening balance or an opening balance under a tenth of the closing one (equipment taken on at a change of owner and booked as purchases), and years within one of a change of ownership. Totals are sums over the hospitals left each year (${first.hospitals.toLocaleString()} in 2011, ${last.hospitals.toLocaleString()} in 2024), not national totals; the same-hospital figures in the text avoid that drift. Capital-related equipment lease cost on the same worksheet stayed near ${money(last.lease, 1)} a year, so leasing booked there did not replace buying.`),
          el("p", {}, `Margin test, set out before the result: purchases in a year and the next over the prior year's operating expense, on the prior year's operating margin, comparing each hospital with itself and each year with others, 2012 to 2019 (relief funds and delivery backlogs distort 2020 to 2022). The pre-set version gives ${cents(T["pooled 2012-2019"].slope)}; because last year's operating expense sits in both the outcome and the margin, the figure above divides purchases by each hospital's average spending instead (${cents(n.slope)}, 95% range ${cents(n.lo)} to ${cents(n.hi)}). As a check on direction, margin two years later does not rise with purchases (its slope is negative), so the link is not equipment spending feeding through into later margins. Without trimming the extreme 1% at each end the slope is ${cents(raw.slope)} with a range that includes zero. Usable reports covered ${pc(D.sample / D.base, 0)} of hospital-years, short of the 75% we required, with small hospitals under-represented, so we do not turn the slope into a dollar scenario for the stress test. Probe: probes/equipment_probe.py.`)))));

    requestAnimationFrame(() => {
      const nw = isNarrow(shareBox);
      const yrs = Y.map((r) => String(r.year));
      const base = { grid: { left: 44, right: 16, top: nw ? 60 : 40, bottom: 30, outerBoundsMode: "none" },
        legend: { top: 0, left: 0, textStyle: { color: css("--muted"), fontSize: 11 } },
        xAxis: { type: "category", data: yrs, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } } };
      const line = (name, data, col, type = "solid") => ({ type: "line", name, data, symbol: "circle", symbolSize: 5, lineStyle: { width: 2, color: col, type }, itemStyle: { color: col } });
      chart(shareBox).setOption({ ...base,
        tooltip: { trigger: "axis", valueFormatter: (v) => `${v.toFixed(2)}%` },
        yAxis: { type: "value", min: 0, axisLabel: { color: css("--muted"), formatter: (v) => `${v}%` }, splitLine: { lineStyle: { color: css("--line") } } },
        series: [line("All hospitals combined", Y.map((r) => 100 * r.share), css("--twin")), line("Median hospital", Y.map((r) => 100 * r.median_share), css("--accent"), "dashed")],
      });
      const idx = (k) => Y.map((r) => (100 * (r[k] / r.hospitals)) / (first[k] / first.hospitals));
      chart(idxBox).setOption({ ...base,
        tooltip: { trigger: "axis", valueFormatter: (v) => `${Math.round(v)}` },
        yAxis: { type: "value", min: 90, axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line") } } },
        series: [line("Operating expense", idx("opex"), css("--muted"), "dashed"), line("Equipment purchases", idx("purchases"), css("--twin")), line("Equipment depreciation", idx("depreciation"), css("--accent"))],
      });
    });
  },
};
