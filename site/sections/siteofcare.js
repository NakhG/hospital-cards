// Memo: which surgeries Medicare lets leave the inpatient setting in 2027 and next, the supplies and implants that go with them,
// and how fast earlier removals left. Data: site/data/inputs/site_of_care.json from probes/site_of_care_probe.py.
import { el, css, chart, getJSON, money, unitMoney, isNarrow, labelWidth } from "../lib.js";

const WAVE = { 2027: "Off the list in 2027", 2028: "Still inpatient-only", 2018: "Already moved" };
const waveColor = () => ({ 2027: css("--accent"), 2028: css("--twin"), 2018: css("--muted") });

export default {
  path: "site-of-care",
  nav: null,
  async render(app) {
    const D = await getJSON("data/inputs/site_of_care.json");
    const F = D.families, P = D.precedent;
    const sum = (w) => F.filter((f) => f.wave === w).reduce((a, f) => a + f.supply_implant_total, 0);
    const cases = (w) => F.filter((f) => f.wave === w).reduce((a, f) => a + f.cases, 0);
    const fam = (name) => F.find((f) => f.family === name);
    const tavr = fam("Catheter heart valve replacement and repair"), colon = fam("Colon and small bowel"), lung = fam("Lung and chest");
    const hk = P["Hip and knee replacement"], apc = P["Outpatient APC 5115"];
    const ratio = (f) => `${Math.round(100 * rep[f].outpatient / rep[f].inpatient)}%`;
    const drop = (k) => P[k]["2024"] / P[k]["2017"] - 1;
    const m = (v) => money(v, v >= 1e9 ? 1 : 0);
    const pc = (v) => `${Math.round(Math.abs(v) * 100)}%`;
    const rep = Object.fromEntries(D.representative.map((r) => [r.family, r]));
    const lineBox = el("div", { class: "panel chart", style: "height:340px" });
    const barBox = el("div", { class: "panel chart" });
    const row = (r) => el("tr", {},
      el("td", {}, r.family, el("div", { class: "meta" }, `Outpatient: ${r.code} ${r.descriptor}. Inpatient: DRG ${r.drg}`)),
      el("td", { class: "num" }, unitMoney(r.inpatient)),
      el("td", { class: "num" }, unitMoney(r.outpatient)),
      el("td", { class: "num" }, `${Math.round(100 * r.outpatient / r.inpatient)}%`),
      el("td", { class: "num" }, unitMoney(r.supply_implant)),
      el("td", { class: "num" }, `${Math.round(100 * r.supply_implant / r.outpatient)}%`));

    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Memo · CMS CY2027 outpatient final rule, Medicare claims and cost reports · for device, ASC, distributor and hospital investors"),
      el("h1", {}, `The surgeries Medicare lets out of the hospital in 2027 carry about ${m(sum(2027))} a year of supplies and implants; the heart and brain surgery expected next carries ${m(sum(2028))}, ${m(tavr.supply_implant_total)} of it in catheter heart valves`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Medicare's inpatient-only list names procedures it pays for only as hospital admissions. CMS is phasing the list out over three years. Its CY2027 rule removes 637 more services from January 2027, mostly abdominal, chest and urinary surgery. Heart valve, bypass, aorta and brain surgery stay on the list for 2027; under the three-year plan they are expected to come off next, and their code list waits for the CY2028 rule.`),
        el("li", {}, `Coming off the list lets Medicare pay for a procedure as an outpatient case, at a lower rate. The precedent is knee replacement. In 2018, the year Medicare first paid for it as an outpatient case, traditional Medicare's inpatient hip and knee cases fell by ${Math.round((hk["2017"] - hk["2018"]) / 1000)}K while hospital outpatient cases in the matching orthopedic payment group rose by ${Math.round((apc["2018"] - apc["2017"]) / 1000)}K. By 2024 inpatient hip and knee cases were down ${pc(drop("Hip and knee replacement"))}, against ${pc(drop("Surgery still inpatient-only"))} for surgery that stayed inpatient-only, which fell with the move to Medicare Advantage and COVID.`),
        el("li", {}, `The supplies and implants go wherever the case goes, but the payment shrinks. For an uncomplicated case, Medicare's 2027 outpatient rate is ${ratio("Colon and small bowel")} of the comparable inpatient rate for a laparoscopic colectomy, so hospitals have little reason to move it, and ${ratio("Bariatric")} to ${ratio("Kidney and ureter")} for sleeve gastrectomy and nephrectomy, close to knee replacement's ${ratio("Hip and knee replacement")}. At least ${pc(fam("Bariatric").short_stay)} of sleeve gastrectomy stays are already one night or less.`)),
      el("h2", {}, "How fast earlier removals left the inpatient setting"),
      el("p", {}, "Traditional Medicare inpatient cases, 2017 = 100. Every line falls after 2019 as people move to Medicare Advantage and COVID cut admissions. The gap between hip and knee replacement and the surgery that stayed inpatient-only is the move to outpatient care."),
      lineBox,
      el("h2", {}, "Supply and implant cost that rides with each group of procedures"),
      el("p", {}, `Traditional Medicare inpatient cases a year, times estimated supply and implant cost per case. The bar is the yearly total; the label adds cost per case. Catheter heart valve replacement and repair (mostly TAVR) alone, at about ${money(tavr.supply_implant)} a case on ${Math.round(tavr.cases / 1000)}K cases, outweighs everything that comes off the list in 2027.`),
      barBox,
      el("h2", {}, "What Medicare pays if the case is done as an outpatient"),
      el("p", {}, "One common procedure from each group: its CY2027 national outpatient rate, against the national inpatient rate for an uncomplicated stay in the matching payment group, brought to 2027 (approximate). Supply and implant cost is for that uncomplicated stay. Where the outpatient rate is close to the inpatient one, cases moved; where it is a fraction, a hospital loses money by moving them."),
      el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Procedure group"), el("th", { class: "num" }, "Inpatient rate, uncomplicated stay"), el("th", { class: "num" }, "Outpatient rate"),
          el("th", { class: "num" }, "Outpatient as share"), el("th", { class: "num" }, "Supplies and implants"), el("th", { class: "num" }, "Share of outpatient rate"))),
        el("tbody", {}, ...D.representative.map(row)))),
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Surgery centers and their suppliers: "), `the 2027 list is mostly abdominal, chest and urinary surgery with modest supply cost per case (${money(colon.supply_implant)} for colon surgery, ${money(lung.supply_implant)} for lung). The ones that pay close to their inpatient rate as outpatient cases, and already have short stays, are the ones to watch.`),
        el("li", {}, el("strong", {}, "Device makers: "), `the implant dollars sit in the heart and brain surgery expected next. At least ${pc(tavr.short_stay)} of catheter valve stays are already one night or less. Coverage rules require on-site heart surgery backup, so any move would be to the hospital's outpatient department, not to surgery centers, and it stays a scenario until CMS publishes the list. When a device-heavy case is paid as an outpatient case, the implant becomes a larger share of a smaller payment, which presses on device prices before it changes units.`),
        el("li", {}, el("strong", {}, "Hospitals: "), `coming off the list allows a move; it does not require one. Colon and lung surgery stay inpatient for clinical reasons (bowel recovery, chest tubes), and only about ${pc(colon.short_stay)} and ${pc(lung.short_stay)} of those stays are one night or less. Medicare's two-midnight rule keeps longer stays inpatient.`)),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, "Supply and implant cost per case: CMS's FY2025 inpatient rate-setting file (AOR, FY2023 claims) gives charges for every MS-DRG in 19 departments. Supply and implant charges are converted to cost with national department cost-to-charge ratios from hospital cost reports (Worksheet C, FY2022: supplies 0.31, implants 0.27) and scaled to claims charges. These are estimates: at an implant ratio of 0.30 to 0.35, catheter valve implant cost would be 10% to 30% higher. Cases are all traditional Medicare inpatient claims in that file. Medicare Advantage and commercial cases are not counted, so the all-payer pool is larger."),
          el("p", {}, "Procedure groups are mapped by hand from the removal list in the CY2027 outpatient final rule (CMS-1850-FC) to MS-DRGs. Groups whose common procedures were already payable as outpatient cases (gallbladder, hernia, prostate, hysterectomy, thyroid, partial nephrectomy) are left out. The heart and brain group is what is still on the list for 2027; CMS describes a three-year phase-out with 2027 as the second year. The catheter valve group (MS-DRG 266 and 267) also holds catheter mitral valve repair."),
          el("p", {}, "Precedent: traditional Medicare discharges from CMS's Inpatient Hospitals by Provider and Service files, which hide cells under 11 cases, so the decline is overstated by a few points. Hip and knee includes MS-DRG 469, 470, 521 and 522. Surgery that stayed inpatient-only: colectomy, coronary bypass and open valve. Outpatient cases: Medicare's level 5 musculoskeletal comprehensive payment group (APC 5115), which also holds other procedures. The hip rule (2020), surgery-center listing (2020 and 2021) and bundled payment for joints overlap the later years. Lumbar fusion is not shown: payment-group changes in 2018 and 2024 moved cases between fusion groups."),
          el("p", {}, "Payment ratio: the outpatient figure is one code's national unadjusted CY2027 rate. The inpatient figure is the lowest-severity payment group of the family, with each hospital's FY2023 payment divided by its wage, teaching and safety-net adjustments (FY2025 IPPS Impact File) and aged to FY2027 at about 3% a year. The representative code drives the ratio: open colectomy and open lobectomy pay much less as outpatient cases."),
          el("p", {}, "Not published: profit per procedure group. Built two ways from public data (each hospital's own cost-to-charge ratio, or national department ratios), the groups ranked in unrelated orders, so neither ranking is reliable. Probe: probes/site_of_care_probe.py.")))));

    requestAnimationFrame(() => {
      const nw = isNarrow(lineBox);
      const years = Object.keys(P["All cases"]).filter((y) => +y >= 2013);
      const S = [["Hip and knee replacement", css("--twin"), "solid"], ["Surgery still inpatient-only", css("--accent"), "solid"], ["Medical cases, no rule change", css("--muted"), "dashed"]];
      const nice = { "Surgery still inpatient-only": "Surgery still inpatient-only (colectomy, bypass, open valve)", "Medical cases, no rule change": "Medical admissions, no rule change" };
      chart(lineBox).setOption({
        grid: { left: 44, right: 16, top: nw ? 80 : 50, bottom: 30, outerBoundsMode: "none" },
        legend: { top: 0, left: 0, textStyle: { color: css("--muted"), fontSize: 11 } },
        tooltip: { trigger: "axis", valueFormatter: (v) => `${Math.round(v)}` },
        xAxis: { type: "category", data: years, axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "value", min: 0, max: 120, axisLabel: { color: css("--muted") }, splitLine: { lineStyle: { color: css("--line") } } },
        series: S.map(([k, col, ty]) => ({
          type: "line", name: nice[k] || k, symbol: "circle", symbolSize: 5, lineStyle: { width: 2, color: col, type: ty }, itemStyle: { color: col },
          data: years.map((y) => (100 * P[k][y]) / P[k]["2017"]),
          markLine: k === "Hip and knee replacement" ? { silent: true, symbol: "none", lineStyle: { color: css("--line"), type: "dotted" },
            label: { color: css("--muted"), fontSize: 10, formatter: (p) => p.name }, data: [{ xAxis: "2018", name: "Knee off list" }, { xAxis: "2020", name: "Hip off list" }] } : undefined,
        })),
      });
      const rows = [...F].sort((a, b) => b.supply_implant_total - a.supply_implant_total);
      const lw = nw ? Math.round(barBox.clientWidth * 0.42) : labelWidth(barBox, 230);
      barBox.style.height = `${rows.length * 26 + 70}px`;
      const col = waveColor();
      chart(barBox).setOption({
        grid: { left: lw, right: nw ? 70 : 150, top: 40, bottom: 20, outerBoundsMode: "none" },
        legend: { top: 0, left: nw ? 0 : lw, textStyle: { color: css("--muted"), fontSize: 11 }, data: Object.values(WAVE) },
        tooltip: { trigger: "item", formatter: (p) => p.data.f ? `${p.data.f.family}<br>${p.data.f.cases.toLocaleString()} Medicare cases a year<br>${money(p.data.f.supply_implant)} supplies and implants per case (${money(p.data.f.implant)} implants), estimated<br>${money(p.data.f.supply_implant_total)} a year<br>At least ${Math.round(100 * p.data.f.short_stay)}% of stays one night or less` : "" },
        xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => money(v, 1) }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: rows.map((f) => f.family), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate" } },
        series: Object.entries(WAVE).map(([w, name]) => ({
          type: "bar", name, stack: "x", barWidth: 14, itemStyle: { color: col[w], borderRadius: [0, 4, 4, 0] },
          data: rows.map((f) => (String(f.wave) === w ? { value: f.supply_implant_total, f } : null)),
          label: { show: true, position: "right", color: css("--ink"), fontSize: 11, formatter: (p) => p.data && p.data.f ? `${money(p.data.f.supply_implant_total, p.data.f.supply_implant_total >= 1e9 ? 1 : 0)}${nw ? "" : ` · ${money(p.data.f.supply_implant)} a case`}` : "" },
        })),
      });
    });
  },
};
