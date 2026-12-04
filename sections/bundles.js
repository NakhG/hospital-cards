// Memo: implant dollars inside the episodes Medicare bundles (TEAM from 2026, CJR-X from 2028).
// Data: site/data/inputs/bundle_implants.json from probes/bundle_implant_probe.py.
import { el, css, chart, getJSON, money, unitMoney, isNarrow, labelWidth } from "../lib.js";

const STATUS = [["team", "TEAM, since January 2026"], ["cjrx", "CJR-X, finalized to start January 2028"], ["none", "Outside both"]];
const statusColor = () => ({ team: css("--twin"), cjrx: css("--accent"), none: css("--muted") });

export default {
  path: "bundles",
  nav: null,
  async render(app) {
    const D = await getJSON("data/inputs/bundle_implants.json");
    const E = D.episodes, T = D.totals;
    const sum = (f, k) => E.filter(f).reduce((a, e) => a + (k ? e.status[k] : e.implant_total), 0);
    const spine = (k) => sum((e) => e.episode === "Spinal fusion", k);
    const joints = (k) => sum((e) => e.episode === "Hip and knee replacement", k);
    const ep = (k, s) => E.find((e) => e.episode === k && e.setting === s);
    const jop = ep("Hip and knee replacement", "Hospital outpatient"), sip = ep("Spinal fusion", "Inpatient");
    const m = (v) => money(v, v >= 1e9 ? 1 : 0);
    const pc = (v) => `${Math.round(Math.abs(v) * 100)}%`;
    const tgt = (d) => D.target.find((t) => t.drg === d);
    const ratio = (t) => `${Math.round((100 * t.implant) / t.target)}%`;
    const P = D.precedent.all;
    const fmt1 = (v) => `${v < 0 ? "−" : "+"}${Math.abs(v * 100).toFixed(1)}%`;
    const barBox = el("div", { class: "panel chart" });

    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Memo · CMS TEAM and CJR-X bundled payment models, Medicare claims and cost reports · for implant investors and hospital supply leaders"),
      el("h1", {}, `Medicare's surgical bundles cover up to ${m(T.team)} a year of hospital implant spending today and ${m(T.team + T.cjrx_joints)} from 2028`),
      el("p", { class: "deck" }, `Traditional Medicare patients only. The jump in 2028 is hip and knee replacement joining nationwide; spinal fusion stays mostly outside.`),
      el("ul", { class: "memo-points" },
        el("li", {}, `A bundle makes the hospital answer for all of Medicare's spending on a surgery and the weeks after it, measured against a target price. Traditional Medicare is the government-run fee-for-service program, as opposed to private Medicare Advantage plans.`),
        el("li", {}, `TEAM (the Transforming Episode Accountability Model) has been mandatory since January 2026 for about 720 hospitals in selected metro areas. It covers five surgeries whose implants cost hospitals about ${m(T.all)} a year for traditional Medicare patients, and TEAM hospitals hold ${pc(T.team_lo / T.all)} to ${pc(T.team / T.all)} of that implant spending.`),
        el("li", {}, `CJR-X, the national expansion of Medicare's Comprehensive Care for Joint Replacement model, was finalized in July 2026 and starts in January 2028. It puts hip and knee replacement at nearly every other hospital paid under Medicare's inpatient system into a 90-day bundle (Maryland, critical access and TEAM hospitals are out), adding about ${m(T.cjrx_joints)} of joint implants. Joint implants total ${m(joints())} a year, and ${pc(T.outpatient_share)} of that is already in hospital outpatient departments, which both models cover. Surgery centers are covered by neither.`),
        el("li", {}, `Spinal fusion is the other large pool: ${m(spine())} a year, about ${unitMoney(sip.implant_per_case)} of implant per inpatient case. Only TEAM covers it, so about ${m(spine("none"))} of spinal implants sits outside both models.`)),
      el("h2", {}, "Implant dollars by surgery, setting and the bundle that covers the hospital"),
      el("p", {}, `Traditional Medicare implant cost a year: inpatient cases at 2024 volume (spinal fusion at 2023), hospital outpatient cases from 2025 claims. An outpatient hip or knee replacement carries about ${unitMoney(jop.implant_per_case)} of implant on ${Math.round(jop.cases / 1000)}K cases a year.`),
      barBox,
      el("h2", {}, "Implant cost against the target price"),
      el("p", {}, `Rows are MS-DRGs, the diagnosis groups Medicare uses to pay inpatient stays. The hospital's implant cost per case set against TEAM's first-year target price for the whole 30-day episode (hospital, surgeon, rehabilitation and readmissions, in Medicare's standardized dollars). Implant cost and Medicare payment are different measures, so read the implant as a share of the target: for a routine joint replacement or neck fusion, the implant equals about a third of the target (${ratio(tgt("470"))} and ${ratio(tgt("473"))}). For a hip fracture repair it is ${ratio(tgt("482"))}, because the target is mostly hospital days and rehabilitation.`),
      el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Episode"), el("th", { class: "num" }, "Implant cost per case"),
          el("th", { class: "num" }, "Target price"), el("th", { class: "num" }, "Ratio"))),
        el("tbody", {}, ...D.target.map((t) => el("tr", {},
          el("td", {}, t.label, el("div", { class: "meta" }, `MS-DRG ${t.drg}${t.outpatient_share ? `; ${pc(t.outpatient_share)} of cases outpatient` : ""}`)),
          el("td", { class: "num" }, unitMoney(t.implant)), el("td", { class: "num" }, unitMoney(t.target)), el("td", { class: "num" }, ratio(t))))))),
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "How a bundle reaches the implant. "), "The year-end settlement compares what Medicare paid with the target. Medicare pays the hospital the same rate whatever its implant cost, so a cheaper implant raises the hospital's own margin on that payment but earns nothing in the settlement."),
        el("li", {}, el("strong", {}, "Where the pressure may land. "), "Bundles may reach implant dollars through where and whether surgery happens (outpatient instead of inpatient), implant choices that change complications and readmissions, and savings shared with surgeons. The two-year evaluation of the earlier joint bundle (Barnett and colleagues, New England Journal of Medicine, 2019) found its savings came mainly from less use of nursing homes and other institutional care after discharge. Our own test of that bundle's effect on implant cost was inconclusive (see the method note)."),
        el("li", {}, el("strong", {}, "Joint implant makers: "), `from 2028 almost every traditional Medicare joint replacement in a hospital falls inside a bundle. Cases that move to surgery centers leave both models.`),
        el("li", {}, el("strong", {}, "Spine implant makers: "), `${m(spine("none"))} of ${m(spine())} in spinal fusion implants sits outside both models. TEAM covers fusion only in its metro areas, and CJR-X does not cover it.`)),
      el("h2", {}, "Who sells into these pools"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Hip and knee implants: "), "DePuy Synthes (Johnson & Johnson, which plans to separate it by mid-2027), Smith+Nephew, Stryker and Zimmer Biomet."),
        el("li", {}, el("strong", {}, "Spinal fusion implants: "), "Alphatec, DePuy Synthes, Globus Medical (which merged with NuVasive), Medtronic, Orthofix (which merged with SeaSpine) and VB Spine (Stryker's former US spinal implant business, sold in April 2025), among others."),
        el("li", {}, "Companies are listed alphabetically as makers hospitals buy from, not ranked and not as winners or losers. These are implant dollars the hospital carries inside bundle target prices for traditional Medicare patients, not these companies' revenue. How bundles affect implant prices or makers' shares is not measured here.")),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Traditional (fee-for-service) Medicare only. Medicare Advantage, about half of beneficiaries, and commercial patients are not counted, and neither are surgery centers; the implant market these bundles touch is larger than these figures.`),
          el("p", {}, `Inpatient implant cost per case: CMS's FY2025 inpatient rate-setting file (AOR, FY2023 claims) gives implant department charges for every MS-DRG, converted to cost with the national implant cost-to-charge ratio from hospital cost reports (Worksheet C line 72, FY2022, 0.27). Check: summed over all MS-DRGs this gives ${m(D.check.aor)}, against ${m(D.check.cost_report)} that hospitals report as their own Medicare inpatient implant cost (Worksheet D-3 line 72, FY2023). Cases are aged to 2024 claims volume, except spinal fusion: CMS split its MS-DRGs in October 2024, and the late-2024 cases scatter into new cells too small to be shown, so the 2024 count understates it; it stays at FY2023 volume.`),
          el("p", {}, "Episodes: TEAM's five surgical episode types from its first-year target price file, written in the FY2023 MS-DRGs (spinal fusion 453 to 455, 459, 460 and 471 to 473, before the FY2025 split). Hospital outpatient episodes: knee (27447), hip (27130) and ankle (27702, TEAM only) replacement and five spinal fusion codes, all claims January to September 2025 in CMS's CY2027 rate-setting file, annualized; implant cost per case is each code's geometric mean cost times its device share in the CY2027 final rule (Addendum P)."),
          el("p", {}, `Hospitals: TEAM from CMS's participant list (August 2026). CMS has not published a CJR-X list, so it is derived here: hospitals paid under the inpatient system, outside Maryland and TEAM, with 31 or more joint cases (CJR-X does not settle hospitals below that). Cases by hospital come from CMS files that hide cells under 11; the TEAM range runs from every hidden case falling outside TEAM to hidden cases split like visible ones. Outpatient spinal fusion is spread across hospitals by their inpatient fusion cases.`),
          el("p", {}, `Precedent tested and not reported as a finding: CMS's 2016 joint bundle (CJR) drew 67 metro areas at random. Hospitals there show ${fmt1(P.did)} in Medicare inpatient implant cost against what their case mix predicts, 2017 to 2019 against 2013 to 2015, compared with hospitals in other metro areas (95% range ${fmt1(P.lo)} to ${fmt1(P.hi)}). Our rule, set before the result, needed the range inside ±5% to call that no effect; this one is wider, so it is inconclusive either way. Probe: probes/bundle_implant_probe.py.`)))));

    requestAnimationFrame(() => {
      const nw = isNarrow(barBox);
      const rows = [...E].sort((a, b) => b.implant_total - a.implant_total);
      const name = (e) => (e.episode === "Hip and knee replacement" || e.episode === "Spinal fusion" ? `${e.episode}, ${e.setting === "Inpatient" ? "inpatient" : "outpatient"}` : e.episode);
      const lw = nw ? Math.round(barBox.clientWidth * 0.42) : labelWidth(barBox, 260);
      barBox.style.height = `${rows.length * 30 + 80}px`;
      const col = statusColor();
      chart(barBox).setOption({
        grid: { left: lw, right: nw ? 56 : 70, top: nw ? 56 : 34, bottom: 20, outerBoundsMode: "none" },
        legend: { top: 0, left: nw ? 0 : lw, textStyle: { color: css("--muted"), fontSize: 11 } },
        tooltip: { trigger: "item", formatter: (p) => { const e = rows[p.dataIndex];
          return `${name(e)}<br>${e.cases.toLocaleString()} traditional Medicare cases a year, ${money(e.implant_per_case)} implant a case<br>` + STATUS.map(([k, n]) => `${n}: ${m(e.status[k])}`).join("<br>"); } },
        xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => money(v, v >= 1e9 ? 1 : 0) }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: rows.map(name), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
        series: STATUS.map(([k, n], i) => ({
          type: "bar", name: n, stack: "x", barWidth: 14, itemStyle: { color: col[k], borderColor: css("--panel"), borderWidth: 1 },
          data: rows.map((e) => e.status[k]),
          label: i === STATUS.length - 1 ? { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => m(rows[p.dataIndex].implant_total) } : { show: false },
        })),
      });
    });
  },
};
