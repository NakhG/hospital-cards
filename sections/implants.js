// Memo: implant cost inside health systems. Data: site/data/implants.json from probes/implant_outpatient_probe.py (inpatient + outpatient).
import { el, css, chart, getJSON, money, isNarrow } from "../lib.js";
import { label, OWN_COLOR, ownGroup } from "./operators.js";

export default {
  path: "implants",
  nav: null,
  async render(app) {
    const { summary: S, systems } = await getJSON("data/implants.json");
    const top = systems.slice(0, 12);
    const shareAll = S.above_system_best / systems.reduce((a, x) => a + x.cost, 0);
    const box = el("div", { class: "panel chart" });
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, `Memo · Medicare cost reports and claims, ${S.year} · for value analysis, supply chain and medtech readers`),
      el("h1", {}, `About ${money(S.above_system_best, 0)} a year of hospitals' implant cost for Medicare patients sits above each health system's own best quarter`),
      el("ul", { class: "memo-points" },
        el("li", {}, `For each hospital, its Medicare implant cost, inpatient and outpatient, is set against what its own mix of procedures should cost, using CMS's device charges for every inpatient payment group (MS-DRG), converted to cost, and CMS's device cost for every comprehensive outpatient payment group (APC). Outpatient cases carry ${Math.round(S.outpatient_share * 100)}% of the expected cost at the median hospital. Across ${S.hospitals.toLocaleString()} larger hospitals, one at the 75th percentile spends ${S.iqr.toFixed(2)} times as much for its procedures as one at the 25th, and the ranking holds from year to year (correlation ${S.persist_1y}).`),
        el("li", {}, `A hospital's system accounts for ${Math.round(S.system_share * 100)}% of the variation, against ${Math.round(S.random_share * 100)}% for random groups. Inside a typical system, hospitals still sit ${S.within_iqr.toFixed(2)} times apart from the 25th to the 75th percentile.`),
        el("li", {}, `That gap, summed over systems with five or more hospitals, is about ${money(S.above_system_best)} a year of Medicare fee-for-service implant cost: about ${Math.round(shareAll * 100)}% of these systems' Medicare implant cost, an upper bound, and a fraction of all-payer spending. The benchmark is a sister hospital in the same system, which is the case a value analysis committee can make.`)),
      el("h2", {}, "Inside each system"),
      el("p", {}, "Each dot is a hospital: its implant cost against what its procedures imply (1.0 is the national pattern). The 12 systems with the most spending above their own best quarter; the figure on the right is that amount and its share of the system's Medicare implant cost, and the number after each name is its hospitals. Dollars grow with system size, so the share is the fairer comparison. A few academic systems sit high on every hospital because their cases are more complex within the same payment group, which the ratio cannot separate."),
      box,
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Value analysis and supply chain: "), "the spread persists inside systems, which often share purchasing contracts, so price alone is unlikely to explain it. What device is chosen, how many are used per case, and which surgeons prefer which vendor do. That is a standardization program, and each system's best quarter is an internal proof that it can be done."),
        el("li", {}, el("strong", {}, "Distributors and device makers: "), "systems with the widest internal spread are the likeliest to run standardization and vendor consolidation, which moves share among implant makers."),
        el("li", {}, el("strong", {}, "What it cannot show: "), "price against units against case complexity. The ratio carries all three, and sicker patients within the same procedure group raise it. Item-level prices from hospital price-transparency files would split them.")),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, "Actual: each hospital's Medicare cost for implantable devices charged to patients, inpatient (cost report Worksheet D-3, line 72) and outpatient (Worksheet D Part V, line 72). Expected, inpatient: its Medicare fee-for-service discharges by MS-DRG, times the average device charge per case for that DRG in CMS's FY2025 IPPS rate-setting (AOR) file, times the national implant cost-to-charge ratio, scaled for the small DRG cells CMS suppresses. Expected, outpatient: its Medicare outpatient services by APC, times CMS's device cost for that APC (the CY2023 OPPS device offsets, averaged over the APC's procedures by national volume). Each side is scaled so its expected cost matches actual cost across the sample before the two are added."),
          el("p", {}, `Hospitals need ${S.min_cases.toLocaleString()} or more Medicare discharges. Left out: implausible implant cost-to-charge ratios, inpatient ratios under 0.3 (implants booked on other lines) or over 5 (filing problems), outpatient ratios outside 0.1 to 10, and combined ratios under 0.4, where part of the implant cost is almost certainly booked on another line (14 hospitals; with them in, a few systems' best quarter is set by those hospitals). Medicare fee-for-service only. An earlier version of this memo used inpatient cost alone and reported hospitals in the same system 1.47 times apart. We had set 1.4 times in advance as the bar for that claim; the combined measure gives ${S.within_iqr.toFixed(2)}, so the earlier figure was too wide, partly from noise in one year of inpatient cases. On the same hospitals, inpatient cost alone puts $563M above each system's best quarter; adding outpatient raises the dollars because the base is larger, not because the gaps are wider. The two measures rank hospitals much the same (correlation ${S.agree_r}). The inpatient result holds when supplies charged to patients are added (correlation 0.72), and where a hospital books implants does not drive either measure. Smaller hospitals run somewhat higher: on the inpatient side partly because suppressed cells are device-heavy; the outpatient side has no such correction, though its size gradient is smaller. Teaching hospitals do not differ. Probes: probes/implant_outpatient_probe.py (this version) and probes/implant_weights_probe.py (inpatient).`)))));
    requestAnimationFrame(() => {
      const nw = isNarrow(box), lw = nw ? Math.round(box.clientWidth * 0.4) : 220;
      box.style.height = `${top.length * 30 + 70}px`;
      const col = OWN_COLOR();
      const pts = top.flatMap((s, i) => s.ratios.map((r) => ({ value: [Math.min(4, r), i], r, itemStyle: { color: col[ownGroup(s.own)], opacity: 0.7 } })));
      chart(box).setOption({
        grid: { left: lw, right: nw ? 50 : 70, top: 16, bottom: 40, outerBoundsMode: "none" },
        tooltip: { trigger: "item", formatter: (p) => (p.data.r != null ? `${p.data.r.toFixed(2)} times its expected implant cost` : "") },
        xAxis: { type: "log", min: 0.3, max: 4, name: "Implant cost against what its procedures imply", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") },
          axisLabel: { color: css("--muted"), formatter: (v) => `${v}x` }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: top.map((s) => `${label(s)} (${s.ratios.length})`), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
        series: [{ type: "scatter", symbolSize: 8, data: pts },
          { type: "scatter", symbolSize: 0, data: top.map((s, i) => ({ value: [4, i], s })),
            label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => `${money(p.data.s.above)} · ${Math.round(100 * p.data.s.above / p.data.s.cost)}%` } }],
      });
    });
  },
};
