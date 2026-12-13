// Memo: the implants, supplies and drugs that ride with surgery Medicare lets out of the inpatient setting in 2027 and next,
// and where joint implant dollars went after the last move. Data: site/data/inputs/site_of_care.json from probes/site_of_care_probe.py.
import { el, css, chart, getJSON, money, unitMoney, isNarrow, labelWidth } from "../lib.js";

const INPUT = [["implant", "Implants"], ["supply", "Supplies"], ["drug", "Drugs"]];
const inputColor = () => ({ implant: css("--twin"), supply: css("--accent"), drug: css("--muted") });
const WAVE = [[2027, "Off the inpatient-only list in 2027"], [2028, "Expected next: heart and brain surgery"], [2018, "Already moved: hip and knee"]];

export default {
  path: "site-of-care",
  nav: null,
  async render(app) {
    const D = await getJSON("data/inputs/site_of_care.json");
    const F = D.families, P = D.precedent;
    const tot = (w, k) => F.filter((f) => f.wave === w).reduce((a, f) => a + f[`${k}_total`], 0);
    const all = (w) => tot(w, "implant") + tot(w, "supply") + tot(w, "drug");
    const fam = (name) => F.find((f) => f.family === name);
    const tavr = fam("Catheter heart valve replacement and repair"), colon = fam("Colon and small bowel"), lung = fam("Lung and chest");
    const hk = P["Hip and knee replacement"], apc = P["Outpatient APC 5115"], hkd = P["Hip and knee implants and supplies, inpatient, at 2023 cost per case"];
    const drop = (k) => P[k]["2024"] / P[k]["2017"] - 1;
    const m = (v) => money(v, v >= 1e9 ? 1 : 0);
    const pc = (v) => `${Math.round(Math.abs(v) * 100)}%`;
    const share = (a, b) => `${Math.round((100 * a) / b)}%`;
    const knee = D.representative.find((r) => r.family === "Hip and knee replacement");
    const lineBox = el("div", { class: "panel chart", style: "height:340px" });
    const barBox = el("div", { class: "panel chart" });
    const row = (r) => el("tr", {},
      el("td", {}, r.family, el("div", { class: "meta" }, `Uncomplicated stay (DRG ${r.drg}); outpatient ${r.code} ${r.descriptor}`)),
      el("td", { class: "num" }, unitMoney(r.implant)),
      el("td", { class: "num" }, unitMoney(r.supply)),
      el("td", { class: "num" }, unitMoney(r.drug)),
      el("td", { class: "num" }, share(r.implant + r.supply, r.inpatient)),
      el("td", { class: "num" }, share(r.implant + r.supply, r.outpatient)));

    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Memo · CMS CY2027 outpatient final rule, Medicare claims and cost reports · for implant, supply, drug and distribution investors"),
      el("h1", {}, `Inpatient stays for the surgery Medicare also pays as outpatient from 2027 use ${m(all(2027))} a year of implants, supplies and drugs, and ${m(all(2028))} for the heart and brain surgery expected next. Most of these stays are complex and will stay inpatient.`),
      el("p", { class: "deck" }, `Traditional Medicare patients only. The 2027 wave is the surgery Medicare's 2027 outpatient rule lets out of the inpatient-only list; the next is the heart and brain surgery expected after it, with ${m(tavr.implant_total)} in catheter heart valves and valve repair clips. Spine and transplant surgery are also expected next and are not counted here.`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Medicare's inpatient-only list names procedures it pays for only as hospital admissions. CMS is phasing it out over three years. Its CY2027 rule removes 637 more services from January 2027, mostly abdominal, chest and urinary surgery, whose inputs are mainly supplies (${m(tot(2027, "supply"))} a year in traditional Medicare) and drugs (${m(tot(2027, "drug"))}), with few implants (${m(tot(2027, "implant"))}). Heart valve, bypass, aorta and brain surgery stay on the list for 2027 and are expected next; their implants alone come to ${m(tot(2028, "implant"))} a year. Their code list waits for the CY2028 rule.`),
        el("li", {}, `The last move shows where implant dollars go. When Medicare began paying for knee replacement as an outpatient case in 2018, inpatient hip and knee cases fell by ${Math.round((hk["2017"] - hk["2018"]) / 1000)}K that year and hospital outpatient cases in the matching payment group rose by ${Math.round((apc["2018"] - apc["2017"]) / 1000)}K. Implants and supplies for traditional Medicare's inpatient hip and knee cases fell from about ${m(hkd["2017"])} in 2017 to ${m(hkd["2024"])} in 2024 at 2023 cost per case, down ${pc(drop("Hip and knee replacement"))} against ${pc(drop("Surgery still inpatient-only"))} for surgery that stayed inpatient-only. Inpatient hip and knee cases fell much faster than other surgery while hospital outpatient joint cases rose; part of the gap is COVID, Medicare Advantage and surgery centers.`),
        el("li", {}, `What changes for the input is the payment it sits inside. A knee implant and its supplies take ${share(knee.implant + knee.supply, knee.inpatient)} of Medicare's inpatient rate for an uncomplicated stay and ${share(knee.implant + knee.supply, knee.outpatient)} of the outpatient rate. The implant travels with the case one for one; drugs and floor supplies shrink with a shorter stay.`)),
      el("h2", {}, "Implants, supplies and drugs per year, by group of procedures"),
      el("p", {}, `Traditional Medicare inpatient cases a year times estimated cost per case, split by input. Catheter heart valve replacement and repair (mostly TAVR) carries about ${unitMoney(tavr.implant)} of implant per case on ${Math.round(tavr.cases / 1000)}K cases; colon surgery carries ${unitMoney(colon.supply)} of supplies and ${unitMoney(colon.drug)} of drugs per case, lung surgery ${unitMoney(lung.supply)} of supplies.`),
      barBox,
      el("h2", {}, "Where joint implants went after the last move"),
      el("p", {}, "Traditional Medicare inpatient cases, 2017 = 100. Every line falls after 2019 as people move to Medicare Advantage and COVID cut admissions. The gap between hip and knee replacement and surgery that stayed inpatient-only is mostly the move to outpatient care and surgery centers; COVID and the 2020 hip rule land in the same years."),
      lineBox,
      el("h2", {}, "The input's share of the payment, inpatient and outpatient"),
      el("p", {}, "For an uncomplicated stay in each group: implant, supply and drug cost per case, and implants plus supplies as a share of Medicare's inpatient rate (brought to 2027, approximate) and of the CY2027 outpatient rate for a common procedure in the group. The higher the outpatient share, the harder a moved case presses on what the hospital pays for its implants and supplies."),
      el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Procedure group"), el("th", { class: "num" }, "Implants"), el("th", { class: "num" }, "Supplies"), el("th", { class: "num" }, "Drugs"),
          el("th", { class: "num" }, "Implants and supplies, share of inpatient rate"), el("th", { class: "num" }, "Share of outpatient rate"))),
        el("tbody", {}, ...D.representative.map(row)))),
      el("h2", {}, "What it means"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Implant makers: "), `the 2027 list carries few implants. The implant dollars sit in the heart and brain surgery expected next, led by catheter valves. At least ${pc(tavr.short_stay)} of catheter valve stays are already one night or less. Coverage rules require on-site heart surgery backup, so a move would be to the hospital's outpatient department, not to surgery centers, and it stays a scenario until CMS publishes the list. A device paid inside a smaller outpatient rate may press on device prices; we have not tested that.`),
        el("li", {}, el("strong", {}, "Supply makers and distributors: "), `the 2027 list is a supply story: about ${m(tot(2027, "supply"))} a year, led by colon and lung surgery. Only about ${pc(colon.short_stay)} of colon and ${pc(lung.short_stay)} of lung surgery stays are one night or less, so most of it stays in the inpatient setting for now; sleeve gastrectomy, with at least ${pc(fam("Bariatric").short_stay)} of stays at one night or less, is the likelier early mover.`),
        el("li", {}, el("strong", {}, "Drug suppliers: "), "inpatient drug spend for these cases is mostly given on the ward after surgery, so a move to same-day care removes it rather than relocating it.")),
      el("h2", {}, "Who sells into these pools"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Catheter heart valves: "), "the transcatheter aortic valves sold in the US include those of Abbott, Edwards Lifesciences and Medtronic."),
        el("li", {}, el("strong", {}, "Surgical supplies for the 2027 list: "), "staplers, energy devices and laparoscopic instruments come from makers including Applied Medical, B. Braun, Johnson & Johnson MedTech (Ethicon), Medtronic, Olympus and Stryker, mostly through national distributors; robotic instruments and accessories come from Intuitive Surgical."),
        el("li", {}, "Companies are listed alphabetically as makers hospitals buy from, not ranked and not as winners or losers. The dollar pools are traditional Medicare hospital spending, not these companies' revenue, which also comes from other payers, surgery centers and abroad at contract prices. Moving a surgery off the inpatient-only list changes where it is done and how the hospital is paid; it does not remove the procedure.")),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, "Cost per case: CMS's FY2025 inpatient rate-setting file (AOR, FY2023 claims) gives charges for every MS-DRG in 19 departments. Implant, supply and drug charges are converted to cost with national department cost-to-charge ratios from hospital cost reports (Worksheet C, FY2022: implants 0.27, supplies 0.31, drugs 0.19) and scaled to claims charges. These are estimates: at an implant ratio of 0.30 to 0.35, catheter valve implant cost would be 10% to 30% higher. Cases are all traditional Medicare inpatient claims in that file; Medicare Advantage and commercial cases are not counted, so the all-payer pool is larger. This cost build runs below hospitals' own reported costs overall, so the input dollars may run low."),
          el("p", {}, "Procedure groups are mapped by hand from the removal list in the CY2027 outpatient final rule (CMS-1850-FC) to MS-DRGs. Groups whose common procedures were already payable as outpatient cases (gallbladder, hernia, prostate, hysterectomy, thyroid, partial nephrectomy) are left out as groups, though a few such procedures still sit inside the mapped MS-DRGs. The heart and brain group is what is still on the list for 2027; CMS describes a three-year phase-out with 2027 as the second year. The catheter valve group (MS-DRG 266 and 267) also holds catheter mitral valve repair."),
          el("p", {}, "Precedent: traditional Medicare discharges from CMS's Inpatient Hospitals by Provider and Service files, which hide cells under 11 cases: in 2023 they keep about 84% of hip and knee cases and 76% of the comparison surgery, so counts are floors and the comparison is approximate. Hip and knee includes MS-DRG 469, 470, 521 and 522; dollars hold 2023 cost per case fixed. Surgery that stayed inpatient-only: colectomy, coronary bypass and open valve. Outpatient cases: Medicare's level 5 musculoskeletal comprehensive payment group (APC 5115), which also holds other procedures. The hip rule (2020), surgery-center listing (2020 and 2021) and bundled payment for joints overlap the later years."),
          el("p", {}, "Rates: the outpatient figure is one code's national unadjusted CY2027 rate. The inpatient figure is the lowest-severity payment group of the family, with each hospital's FY2023 payment divided by its wage, teaching and safety-net adjustments (FY2025 IPPS Impact File) and aged to FY2027 at about 3% a year."),
          el("p", {}, "Not published: profit per procedure group. Built two ways from public data, the groups ranked in unrelated orders, so neither ranking is reliable. Probe: probes/site_of_care_probe.py.")))));

    requestAnimationFrame(() => {
      const nw = isNarrow(lineBox);
      const years = Object.keys(P["All cases"]);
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
      // Groups ordered by wave, then by total; a header row names each wave.
      const rows = [];
      for (const [w, name] of WAVE) {
        rows.push({ head: name });
        F.filter((f) => f.wave === w).sort((a, b) => b.implant_total + b.supply_total + b.drug_total - (a.implant_total + a.supply_total + a.drug_total)).forEach((f) => rows.push(f));
      }
      const lw = nw ? Math.round(barBox.clientWidth * 0.42) : labelWidth(barBox, 250);
      barBox.style.height = `${rows.length * 26 + 70}px`;
      const col = inputColor();
      chart(barBox).setOption({
        grid: { left: lw, right: nw ? 56 : 70, top: 30, bottom: 20, outerBoundsMode: "none" },
        legend: { top: 0, left: nw ? 0 : lw, textStyle: { color: css("--muted"), fontSize: 11 } },
        tooltip: { trigger: "item", formatter: (p) => { const f = rows[p.dataIndex]; if (!f || f.head) return "";
          return `${f.family}<br>${f.cases.toLocaleString()} traditional Medicare cases a year<br>` + INPUT.map(([k, n]) => `${n}: ${money(f[k])} a case, ${m(f[`${k}_total`])} a year`).join("<br>"); } },
        xAxis: { type: "value", axisLabel: { color: css("--muted"), formatter: (v) => money(v, v >= 1e9 ? 1 : 0) }, splitLine: { lineStyle: { color: css("--line") } } },
        yAxis: { type: "category", inverse: true, data: rows.map((f) => (f.head ? `— ${f.head}` : f.family)), axisTick: { show: false }, axisLine: { show: false },
          axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate", formatter: (v) => (v.startsWith("—") ? `{h|${v.slice(1).trim()}}` : v),
            rich: { h: { color: css("--muted"), fontSize: 11, fontWeight: 600 } } } },
        series: INPUT.map(([k, name], i) => ({
          type: "bar", name, stack: "x", barWidth: 14, itemStyle: { color: col[k], borderColor: css("--panel"), borderWidth: 1 },
          data: rows.map((f) => (f.head ? null : f[`${k}_total`])),
          label: i === INPUT.length - 1 ? { show: true, position: "right", color: css("--ink"), fontSize: 11,
            formatter: (p) => { const f = rows[p.dataIndex]; return f && !f.head ? m(f.implant_total + f.supply_total + f.drug_total) : ""; } } : { show: false },
        })),
      });
    });
  },
};
