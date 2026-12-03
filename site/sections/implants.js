// Memo: implant cost inside health systems. Data: site/data/implants.json from probes/implant_weights_probe.py.
import { el, css, chart, getJSON, money, isNarrow } from "../lib.js";
import { label, OWN_COLOR, ownGroup } from "./operators.js";

export default {
  path: "implants",
  nav: null,
  async render(app) {
    const { summary: S, systems } = await getJSON("data/implants.json");
    const top = systems.slice(0, 12);
    const box = el("div", { class: "panel chart" });
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, `Memo · Medicare cost reports and claims, ${S.year} · for value analysis, supply chain and medtech readers`),
      el("h1", {}, `Hospitals in the same health system differ ${S.within_iqr.toFixed(1)} times over in implant cost for the same mix of procedures`),
      el("ul", { class: "memo-points" },
        el("li", {}, `For each hospital, its Medicare inpatient implant cost is set against what its own mix of procedures should cost, using CMS's device charges for every MS-DRG. Across ${S.hospitals.toLocaleString()} larger hospitals, one at the 75th percentile spends ${S.iqr.toFixed(2)} times as much per case as one at the 25th, and the ranking holds from year to year (correlation ${S.persist_1y}).`),
        el("li", {}, `Belonging to a system narrows that only a little: a hospital's system accounts for ${Math.round(S.system_share * 100)}% of the variation, against ${Math.round(S.random_share * 100)}% for random groups. Inside a typical system, hospitals on the same contracts still sit ${S.within_iqr.toFixed(2)} times apart.`),
        el("li", {}, `Bringing each system's hospitals to its own best quarter would take about ${money(S.above_system_best)} a year out of Medicare inpatient implant cost alone, an upper bound and a fraction of all-payer spending. The benchmark is a sister hospital on the same contracts, which is the case a value analysis committee can make.`)),
      el("h2", {}, "Inside each system"),
      el("p", {}, "Each dot is a hospital: its implant cost per case against what its procedures imply (1.0 is the national pattern). The 12 systems with the most spending above their own best quarter; the figure on the right is that amount."),
      box,
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Value analysis and supply chain: "), "the spread survives shared contracts, so price alone does not explain it. What device is chosen, how many are used per case, and which surgeons prefer which vendor do. That is a standardization program, and each system's best quarter is an internal proof that it can be done."),
        el("li", {}, el("strong", {}, "Distributors and device makers: "), "systems with the widest internal spread are the likeliest to run standardization and vendor consolidation, which moves share among implant makers."),
        el("li", {}, el("strong", {}, "What it cannot show: "), "price against units against case complexity. The ratio carries all three, and sicker patients within the same procedure group raise it. Item-level prices from hospital price-transparency files would split them.")),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, "Actual: each hospital's Medicare inpatient cost for implantable devices charged to patients (cost report Worksheet D-3, line 72). Expected: its Medicare fee-for-service discharges by MS-DRG, times the average device charge per case for that DRG in CMS's FY2025 IPPS rate-setting (AOR) file, times the national implant cost-to-charge ratio, scaled for the small DRG cells CMS suppresses."),
          el("p", {}, `Hospitals need ${S.min_cases.toLocaleString()} or more Medicare discharges. Left out: implausible implant cost-to-charge ratios, ratios under 0.3 (implants booked on other lines) or over 5 (filing problems). Medicare fee-for-service inpatient only; the result holds when supplies charged to patients are added (correlation 0.72), and where a hospital books implants does not drive it. Smaller hospitals run somewhat higher, partly because suppressed cells are device-heavy. Teaching hospitals do not differ. Probe: probes/implant_weights_probe.py.`)))));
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
        yAxis: { type: "category", inverse: true, data: top.map((s) => label(s)), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
        series: [{ type: "scatter", symbolSize: 8, data: pts },
          { type: "scatter", symbolSize: 0, data: top.map((s, i) => ({ value: [4, i], s })),
            label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => money(p.data.s.above) } }],
      });
    });
  },
};
