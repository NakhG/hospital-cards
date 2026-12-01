// Hospitals: the 2026 to 2028 stress test across every general acute hospital, and the way into the screen and cards.
// Data: site/data/squeeze/{summary,hospitals}.json from export/export_squeeze.py.
import { el, css, money, pct, titleCase, orgName, chart, scenario, setScenario, minus, labelWidth } from "../lib.js";
import { loadSqueeze, sliders } from "./squeeze-ui.js";
import { headline, curve, verdict, VERDICTS } from "./squeeze-math.js";

const VERDICT_ORDER = ["absorbs", "covers", "short", "lean", "nogap", "below_gap", "losing", "incomplete"];
const VERDICT_COLOR = { absorbs: "--good", covers: "--accent", short: "--twin", lean: "--muted", nogap: "--line",
  below_gap: "--bad", losing: "--flag", incomplete: "--track" };
const SCENARIOS = {
  base: ["Base case", {}],
  tariff: ["Tariff spike", { tariff_supply: 0.15 }],
  medicaid: ["Severe Medicaid cut", { medicaid_cut: 0.3 }],
  no340: ["Without the 2027 outpatient rule", { opps_340b: 0 }],
};
const LISTS = [
  ["below_gap_other", "Losing money even with other income, and 15%+ above peers"],
  ["below_gap", "Below zero on patient care, 15%+ above peers"],
  ["covers", "Where the supply gap covers the hit"],
  ["drugs340", "340B hospitals 15%+ above 340B peers on drugs"],
];

// Medicare's CY2027 outpatient rule by hospital, from CMS's impact file (summary.rule_340b, export_squeeze.py opps_340b_rule).
function rule340Section(R, rows) {
  if (!R) return "";
  const box = el("div", { class: "chart", style: "height:230px" });
  requestAnimationFrame(() => drawRule(box, rows));
  return el("section", { class: "panel case" },
    el("p", { class: "eyebrow" }, "Final rule, 1 January 2027"),
    el("h3", {}, `Medicare's 2027 outpatient rule takes about ${money(R.in_340b_net)} a year from 340B hospitals and gives ${money(-R.others_net)} to the rest`),
    el("p", {},
      "From January 2027 Medicare pays hospitals in the 340B discount program the drug's average sales price minus 28% for outpatient drugs they bought at the discount, instead of plus 6%. ",
      "To keep the total unchanged, every hospital's other outpatient payments rise 7.5%, and a 2% deduction from those payments repays Medicare for raises it made from 2018 to 2022. Rural sole community, children's and cancer hospitals are exempt from the drug cut. ",
      `CMS publishes its own estimate of each hospital's outpatient payments under the rule. Beyond the 2.3% annual update, ${R.affected_losing.toLocaleString()} of the ${R.affected.toLocaleString()} 340B hospitals the cut applies to come out behind, a median ${money(R.affected_median)} a year, and ${R.others_gaining.toLocaleString()} of ${R.others.toLocaleString()} hospitals outside the program come out ahead. `,
      `The stress test includes it by default: ${R.turn_negative_on} hospitals go below zero on patient care with it and ${R.turn_negative_off} without, and closing half the gap covers ${R.covered_on} with it.`),
    box,
    el("p", { class: "muted small" }, "Each dot is a hospital: its gain or loss under the rule as a share of its net patient revenue. Effects beyond two points are drawn at the edge; hover for the hospital, click for its card."),
    el("div", { class: "tablewrap" }, el("table", { class: "sq-table" },
      el("thead", {}, el("tr", {}, el("th", {}, "Largest net losses"), el("th", { class: "num" }, "A year"), el("th", { class: "num" }, "Margin points"))),
      el("tbody", {}, ...R.largest_losses.map((h) => el("tr", {},
        el("td", {}, el("a", { href: `#/${h.ccn}` }, titleCase(h.name)), el("div", { class: "meta" }, h.state)),
        el("td", { class: "num strong" }, money(h.o340)),
        el("td", { class: "num" }, h.points == null ? "n/a" : `${(h.points * 100).toFixed(1)}`)))))),
    el("p", { class: "muted small" }, `CMS's facility-specific impact file for the final rule (CMS-1850-FC): estimated 2027 payments minus estimated 2026 payments raised by the 2.3% update. Traditional Medicare, program and patient payments. The file also carries the rule's smaller changes (site-neutral imaging, wage index, outliers), which it does not separate. ${R.missing} hospitals are not in CMS's file and count as unaffected. An independent estimate from the cost report agrees closely on direction (correlation 0.71) and less on size; probes/opps_340b_probe.py.`));
}

// Each hospital's gain or loss under the 2027 rule, in points of margin, by whether the drug cut applies.
function drawRule(node, rows) {
  const groups = ["340B, drug cut applies", "Everyone else"];
  const jitter = (c) => { let h = 0; for (const ch of c) h = (h * 31 + ch.charCodeAt(0)) % 997; return (h / 997 - 0.5) * 0.55; };
  const pts = [[], []];
  for (const r of rows) {
    if (r.o340 == null || !r.npr) continue;
    const v = -r.o340 / r.npr * 100;
    const g = r.a340 ? 0 : 1;
    pts[g].push({ value: [Math.max(-2, Math.min(2, v)), g + jitter(r.ccn)], raw: v, name: titleCase(r.name), ccn: r.ccn, d: -r.o340 });
  }
  const c = chart(node);
  c.setOption({
    grid: { left: labelWidth(node, 170), right: 16, top: 16, bottom: 40 },
    tooltip: { trigger: "item", formatter: (p) => `${p.data.name}: ${p.data.d >= 0 ? "gains" : "loses"} ${money(Math.abs(p.data.d))} a year, ${minus(p.data.raw.toFixed(2))} points` },
    xAxis: { type: "value", min: -2, max: 2, interval: 0.5, name: "Points of margin: loss to the left, gain to the right", nameLocation: "middle", nameGap: 26,
      nameTextStyle: { color: css("--muted") }, axisLine: { onZero: false, lineStyle: { color: css("--line") } },
      axisLabel: { color: css("--muted"), formatter: (v) => minus(`${v > 0 ? "+" : ""}${v}`) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "value", min: -0.5, max: 1.5, interval: 0.5, inverse: true, axisTick: { show: false }, axisLine: { show: false }, splitLine: { show: false },
      axisLabel: { color: css("--ink"), width: labelWidth(node, 170) - 12, overflow: "break", formatter: (v) => (v === 0 ? groups[0] : v === 1 ? groups[1] : "") } },
    series: [
      { type: "scatter", name: groups[0], data: pts[0], symbolSize: 5, itemStyle: { color: css("--twin"), opacity: 0.6 } },
      { type: "scatter", name: groups[1], data: pts[1], symbolSize: 5, itemStyle: { color: css("--accent"), opacity: 0.5 },
        markLine: { silent: true, symbol: "none", data: [{ xAxis: 0 }], lineStyle: { color: css("--ink"), type: "solid", width: 1 }, label: { show: false } } },
    ],
  });
  c.on("click", (p) => { if (p.data && p.data.ccn) location.hash = `#/${p.data.ccn}`; });
}

export default {
  path: "hospitals",
  nav: "Hospitals",
  async render(app) {
    const { summary, rows } = await loadSqueeze();

    // The scenario math in the browser must reproduce the export at the defaults, count for count.
    const check = headline(rows, summary.defaults);
    const same = (x, y) => JSON.stringify(Object.entries(x).sort()) === JSON.stringify(Object.entries(y).sort());
    window.__squeezeParity = same(check.counts, summary.headline.counts)
      && ["positive_before", "turn_negative", "covered_by_gap_close", "turn_negative_with_gap_measured"].every((k) => check[k] === summary.headline[k]);
    if (!window.__squeezeParity) console.error("Squeeze math differs from the export", check, summary.headline);

    const yr = summary.data_year, d = summary.defaults;
    const sqHead = el("h2", {});
    const sqLine = el("p", {});
    const vbar = el("div", { class: "panel chart vbar" });
    const curveBox = el("div", { class: "panel chart" });
    const curveNote = el("p", { class: "muted small" });
    const covers = el("ol", { class: "plain" });
    const sliderSlot = el("div", {});
    const scenSeg = el("div", { class: "seg", role: "group", "aria-label": "Scenario" });
    const sameScen = (patch) => Object.keys(d).every((k) => Math.abs(scenario.values[k] - (k in patch ? patch[k] : d[k])) < 1e-9);
    const paintSeg = () => scenSeg.replaceChildren(...Object.entries(SCENARIOS).map(([k, [lbl, patch]]) =>
      el("button", { type: "button", "aria-pressed": sameScen(patch) ? "true" : "false",
        onclick: () => { setScenario({ ...d, ...patch }); sliderSlot.replaceChildren(sliders(summary, paint)); paint(); } }, lbl)));
    sliderSlot.append(sliders(summary, () => paint()));

    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, `Hospitals, ${yr} Medicare cost reports`),
        el("h1", {}, "What rising supply costs and Medicaid cuts would do to each hospital, 2026 to 2028"),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "see which hospitals the 2026 to 2028 pressures push below zero, and whether closing part of their own spending gap could cover the hit."),
        el("p", { class: "deck" },
          "Supply and drug prices are rising faster than inflation, tariffs threaten imported supplies, and the 2025 reconciliation law limits Medicaid provider taxes and steps down state-directed payments from 2028. ",
          "Each general acute hospital's latest cost report is put through those pressures to see which would start losing money on patient care (revenue from patients minus the cost of treating them, before investment income and donations). Against each hit is what the hospital spends above its 25 closest look-alikes, the part it could most plausibly cut. ",
          "Pick a scenario, or set each assumption yourself.")),
      el("div", { class: "screenbar" }, scenSeg),
      el("details", { class: "edit" }, el("summary", {}, "Edit assumptions"), sliderSlot),
      sqHead, sqLine, vbar,
      el("h3", {}, "As supply and drug prices rise"),
      curveBox, curveNote,
      el("h3", {}, "Where the supply gap covers the hit"),
      covers,
      rule340Section(summary.rule_340b, rows),
      el("h2", {}, "Lists to start from"),
      el("p", { class: "muted small" }, "Each opens the screen: every general acute hospital under the scenario above, with filters for state, ownership, 340B, size and Medicaid share, and a CSV download."),
      el("div", { class: "presets" }, ...LISTS.map(([k, t]) => el("a", { class: "pill", href: `#/screen/${k}` }, t)),
        el("a", { class: "pill", href: "#/screen" }, "All hospitals")),
      el("details", { class: "benchwrap" }, el("summary", {}, "How this is calculated"),
        el("div", { class: "method" },
          el("p", {}, `Figures are as filed on each general acute hospital's latest full-year Medicare cost report (${yr} for ${summary.coverage.hospitals.toLocaleString()} hospitals). Nothing is audited or corrected.`),
          el("p", {}, "Peers are the 25 hospitals most like each one in beds, teaching, outpatient share, Medicaid share, rural or urban setting, estimated case mix and specialty programs, never in spending. The gap is the hospital's own spend minus the peers' median cost per adjusted discharge times its own volume, for supplies and implants and for drugs and pharmacy. Drug peers must also share the census region, transplant status and 340B status that year. Gaps beyond -60% or +150% of peers are left out as booking differences."),
          el("p", {}, "Specialty programs matched on: open heart surgery, burn and trauma units, transplant activity and implant-heavy surgery for supplies; chemotherapy, burn units, cancer discharges and radiation therapy for drugs (CMS Provider of Services file, Medicare discharges by DRG, cost report lines). After that matching, those programs explain about 1% of the differences that remain between hospitals (2024). Hospitals with burn units still run about 23% above their peers on drugs, and outpatient infusion volume is not published per hospital."),
          el("p", {}, "The squeeze is a stress test: revenue, volume and costs held as filed, then supply and drug prices, a tariff on supplies and a cut to net Medicaid revenue applied. It is not a forecast. Margin on patient care is revenue from patients minus the cost of caring for them. It leaves out other income (investments, donations, grants, cafeteria and parking), which is why about half of hospitals are below zero on it; with other income the median 2024 margin is about +6.5%. The Medicaid cut is one percentage for every state."),
          el("p", {}, "Sources: Medicare hospital cost reports (CMS form 2552-10), Medicare inpatient discharges by DRG, the CMS Provider of Services file, the HRSA 340B covered entity daily export; scenario defaults from Kaufman Hall, AHA and HFMA, cited under each slider."))));

    const vChart = chart(vbar), cChart = chart(curveBox);
    const axis = { axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } }, splitLine: { lineStyle: { color: css("--line") } } };

    function paint() {
      paintSeg();
      const a = scenario.values;
      const h = headline(rows, a);
      const share = pct(a.gap_close);
      const hp = headline(rows, { ...a, medicaid_cut: 0, opps_340b: 0 });
      const hm = headline(rows, { ...a, supply_price: 0, drug_price: 0, tariff_supply: 0, opps_340b: 0 });
      sqHead.textContent = `${h.turn_negative.toLocaleString()} of ${h.positive_before.toLocaleString()} hospitals above zero on patient care go below it; closing ${share} of the supply gap covers ${h.covered_by_gap_close.toLocaleString()}`;
      sqLine.textContent = `${h.counts.lean || 0} of them are already at or below their peers, with no supply gap to close. The gap does more against prices than against Medicaid: with these price increases alone it covers ${hp.covered_by_gap_close} of ${hp.turn_negative}; with this Medicaid cut alone, ${hm.covered_by_gap_close} of ${hm.turn_negative}.`;

      const counts = VERDICT_ORDER.map((k) => h.counts[k] || 0);
      vChart.setOption({
        grid: { left: 270, right: 60, top: 6, bottom: 6 },
        tooltip: { trigger: "item", formatter: (p) => `${VERDICTS[VERDICT_ORDER[p.dataIndex]].note}` },
        xAxis: { type: "value", show: false },
        yAxis: { type: "category", inverse: true, data: VERDICT_ORDER.map((k) => VERDICTS[k].label), axisTick: { show: false },
          axisLine: { show: false }, axisLabel: { color: css("--ink"), fontSize: 13 } },
        series: [{ type: "bar", barWidth: 16, data: counts.map((v, i) => ({ value: v, itemStyle: { color: css(VERDICT_COLOR[VERDICT_ORDER[i]]), borderRadius: 4 } })),
          label: { show: true, position: "right", color: css("--ink"), fontFamily: "IBM Plex Mono", formatter: (p) => p.value.toLocaleString() } }],
      }, true);

      const cv = curve(rows, a);
      const xs = cv.map((c) => `${Math.round(c.price * 100)}%`);
      const at = Math.min(20, Math.round(a.supply_price * 100));
      cChart.setOption({
        grid: { left: 48, right: 24, top: 48, bottom: 32 },
        legend: { top: 0, textStyle: { color: css("--muted") } },
        tooltip: { trigger: "axis" },
        xAxis: { type: "category", data: xs, ...axis, splitLine: { show: false } },
        yAxis: { type: "value", ...axis, name: "hospitals", nameTextStyle: { color: css("--muted") } },
        series: [
          { type: "line", name: "Go below zero", data: cv.map((c) => c.turn_negative), symbolSize: 4,
            lineStyle: { width: 2.5, color: css("--twin") }, itemStyle: { color: css("--twin") },
            markLine: { silent: true, symbol: "none", lineStyle: { color: css("--muted"), type: "dashed" },
              label: { formatter: "supply price now", position: "insideEndTop", color: css("--muted") }, data: [{ xAxis: at }] } },
          { type: "line", name: `Still below zero after closing ${share} of the gap`, data: cv.map((c) => c.turn_negative - c.covered), symbolSize: 4,
            lineStyle: { width: 2.5, color: css("--accent") }, itemStyle: { color: css("--accent") },
            areaStyle: { color: css("--accent-soft"), opacity: 0.5 } },
        ],
      }, true);
      curveNote.textContent = `Supply and drug prices rising together by the amount on the axis, tariffs at zero, Medicaid revenue down ${pct(a.medicaid_cut)}. The distance between the lines is what closing ${share} of the supply and drug gap is worth, counted in hospitals kept at zero or better.`;

      const list = rows.map((r) => ({ r, x: verdict(r, a) })).filter((o) => o.x.v === "covers")
        .sort((p, q) => q.r.gp - p.r.gp).slice(0, 8);
      covers.replaceChildren(...(list.length ? list.map(({ r, x }) => el("li", {},
        el("a", { href: `#/${r.ccn}` }, titleCase(r.name)), ` (${titleCase(r.city || "")}, ${r.state}${r.sys_name ? ", " + orgName(r.sys_name) : ""}): `,
        `${money(x.after)} on patient care after the shock; ${share} of its gap is ${money(x.offset)}.`))
        : [el("li", {}, "None under these assumptions.")]));
    }
    paint();
  },
};
