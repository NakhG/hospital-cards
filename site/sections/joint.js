// Follow the dollar, third story: one total knee replacement, what Medicare pays in each setting and how much of it is
// the implant. Data: data/dollar/joint.json from export/export_joint.py. Reached at #/dollar/joint; dollar.js hands
// the route here.
import { el, getJSON, chart, css, isNarrow } from "../lib.js";

const usd = (v) => `$${Math.round(v).toLocaleString()}`;
const K = (v) => `${Math.round(v / 1000)}K`;
const pct = (v) => `${Math.round(v * 100)}%`;

// One bar per setting: implant and everything else.
function settingsChart(node, S) {
  const c = chart(node), narrow = isNarrow(node);
  c.setOption({
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: usd },
    legend: { bottom: 0, textStyle: { color: css("--muted") } },
    grid: { left: narrow ? 96 : 150, right: 70, top: 4, bottom: 58 },
    xAxis: { type: "value", min: 0, splitNumber: 3, axisLabel: { color: css("--muted"), formatter: (v) => `$${v / 1000}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: S.map((s) => s.label), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: narrow ? 11 : 13, width: narrow ? 90 : 140, overflow: "break" } },
    series: [
      { name: "Implant", type: "bar", stack: "p", barWidth: "54%", data: S.map((s) => s.implant), itemStyle: { color: css("--twin"), borderColor: css("--panel"), borderWidth: 1 },
        label: { show: true, position: "inside", color: "#fff", fontSize: 12, fontWeight: 600, formatter: (p) => pct(S[p.dataIndex].implant_share) } },
      { name: "Everything else", type: "bar", stack: "p", data: S.map((s) => s.rest), itemStyle: { color: css("--accent"), borderRadius: [0, 4, 4, 0], borderColor: css("--panel"), borderWidth: 1 },
        label: { show: true, position: "right", color: css("--ink"), fontSize: 12, fontWeight: 600, formatter: (p) => usd(S[p.dataIndex].payment) } },
    ],
  });
}

// Medicare knee and hip replacements a year: surgery centers against hospitals.
function volumeChart(node, V) {
  const c = chart(node), narrow = isNarrow(node);
  const hosp = V.map((v) => v.knee + v.hip - v.knee_asc - v.hip_asc), asc = V.map((v) => v.knee_asc + v.hip_asc);
  c.setOption({
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: (v) => Math.round(v).toLocaleString() },
    legend: { bottom: 0, textStyle: { color: css("--muted") } },
    grid: { left: 48, right: 8, top: 24, bottom: 52 },
    xAxis: { type: "category", data: V.map((v) => (narrow ? `'${String(v.year).slice(2)}` : v.year)), axisTick: { show: false }, axisLine: { lineStyle: { color: css("--line") } }, axisLabel: { color: css("--muted") } },
    yAxis: { type: "value", min: 0, splitNumber: 3, axisLabel: { color: css("--muted"), formatter: K }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [
      { name: "Hospitals (stay or outpatient)", type: "bar", stack: "v", barWidth: "58%", data: hosp, itemStyle: { color: "#a8b3c7", borderColor: css("--panel"), borderWidth: 1 } },
      { name: "Surgery centers", type: "bar", stack: "v", data: asc, itemStyle: { color: css("--twin"), borderRadius: [4, 4, 0, 0], borderColor: css("--panel"), borderWidth: 1 },
        label: { show: !narrow, position: "top", color: css("--ink"), fontSize: 11, formatter: (p) => (p.value ? K(p.value) : "") } },
    ],
  });
}

export async function renderJoint(app, switcher) {
  const d = await getJSON("data/dollar/joint.json");
  const S = d.settings, stay = S[0], op = S[1], asc = S[2];
  const s0 = d.share[0].knee, s1 = d.share[d.share.length - 1].knee;
  const v19 = d.volume.find((v) => v.year === 2019), v24 = d.volume[d.volume.length - 1];
  const link = (k, txt = "CMS") => el("a", { href: d.sources[k].url, target: "_blank", rel: "noopener" }, txt);
  const settings = el("div", { class: "fd-settings", role: "img", "aria-label": "Medicare's 2027 payment for a knee replacement by setting, split into implant and everything else" });
  const volume = el("div", { class: "fd-volume", role: "img", "aria-label": "Medicare knee and hip replacements a year, hospitals and surgery centers, 2016 to 2024" });
  app.replaceChildren(
    switcher,
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, `Follow the dollar · ${d.as_of}`),
      el("h1", {}, `One knee replacement: CMS counts about ${usd(Math.floor(asc.implant / 100) * 100)} to ${usd(Math.ceil(op.implant / 100) * 100)} of implant cost, ${pct(op.implant_share)} of a hospital outpatient payment and ${pct(asc.implant_share)} of a surgery center's`),
      el("p", { class: "deck" }, `Medicare pays one bundled rate for a total knee replacement, and the rate depends on where it happens. In 2027 a hospital gets about ${usd(stay.payment)} whether the patient is admitted or treated as an outpatient (who may still stay a night). A surgery center, a freestanding outpatient surgery facility, gets ${usd(asc.payment)}. CMS builds nearly the same implant amount into the hospital outpatient and surgery center rates, so it is a much larger share of the smaller one. The inpatient rate has no separate implant amount, but inpatient implant costs for this group come to a similar figure.`),
      el("p", { class: "use" }, el("strong", {}, "Use this to "), "see why implant pricing decides whether a surgery center's joint program works, and why Medicare's move of these cases out of the hospital matters to implant makers.")),
    el("div", { class: "ab-tiles" },
      el("div", { class: "ab-tile" }, el("strong", {}, usd(asc.rest)), el("span", {}, "left at a surgery center after CMS's implant allowance"), el("em", {}, `against ${usd(op.rest)} at a hospital outpatient department`)),
      el("div", { class: "ab-tile" }, el("strong", {}, pct(d.asc_share_2024)), el("span", {}, `at least, of traditional Medicare knee and hip replacements in surgery centers, ${v24.year}`), el("em", {}, "allowed from 2020 (knee) and 2021 (hip)")),
      el("div", { class: "ab-tile" }, el("strong", {}, `${pct(s0.pct)} → ${pct(s1.pct)}`), el("span", {}, "implant share of the hospital outpatient knee rate"), el("em", {}, "2023 to 2027 rule"))),
    el("h2", {}, "Medicare's 2027 payment for one knee replacement, by setting"),
    el("p", { class: "muted small" }, "National rates before each area's wage adjustment, including the patient's share, which is capped at the inpatient deductible in both hospital settings. The hospital stay is MS-DRG 470 (no major complications) without extra payments to teaching and low-income-serving hospitals. Its implant amount is the outpatient figure, shown for comparison: the inpatient rate does not set one."),
    settings,
    el("p", {}, `CMS sets the implant allowance from device costs on hospitals' outpatient claims: ${usd(op.implant)} in the hospital rate and ${usd(asc.implant)} in the surgery center rate. It pays the surgery center that amount in full and a lower rate only on everything else, which leaves about ${usd(asc.rest)} for the operating room, staff, supplies and recovery, against about ${usd(stay.rest)} at a hospital. What surgery centers actually pay for implants is not public. The hospital stay figure uses the same outpatient allowance; inpatient device charges for this group give a similar figure.`),
    el("h2", {}, "Where Medicare's knee and hip replacements happen"),
    el("p", {}, `Medicare paid for knee replacement only as a hospital stay through 2017, and hip replacement through 2019. It added both to the surgery center list in 2020 (knee) and 2021 (hip). Total volume in traditional Medicare, whose enrollment shrank as Medicare Advantage grew, has been roughly flat, about ${Math.round((v19.knee + v19.hip) / 1000)},000 a year in ${v19.year} and ${Math.round((v24.knee + v24.hip) / 1000)},000 in ${v24.year}, so surgery centers' ${Math.round((v24.knee_asc + v24.hip_asc) / 1000)},000 cases in ${v24.year} came out of hospitals. Within hospitals most cases are now outpatient: about ${Math.round(d.outpatient_2025 / 1000)},000 a year in 2025 claims, against roughly 60,000 to 75,000 inpatient stays.`),
    volume,
    el("p", { class: "muted small" }, "Counts are surgeons' claims for CPT 27447 (knee) and 27130 (hip, which also covers some hip-fracture repairs), accurate to within about 10 percent. Surgeons with fewer than 11 cases are hidden, so totals are a floor. Physician assistants and nurse practitioners who bill the same code are left out. Surgery-center counts leave out centers with fewer than 11 Medicare cases, so they are a floor."),
    el("h2", {}, "The implant's share of the rate is shrinking"),
    el("p", {}, `CMS's estimate of the implant share of the hospital outpatient knee rate fell in each of the 2023 to 2027 rules (2021 to 2025 claims): ${d.share.map((x) => (x.knee.pct * 100).toFixed(1) + "%").join(", ")}. The implant dollar figure dipped and came back to about where it started (${usd(s0.device)} in 2023, ${usd(s1.device)} in 2027) while the rate rose, so the share fell. The heart ablation story runs the other way: its device share rose 10 points over the same rules (`, el("a", { href: "#/dollar/ablation" }, "one heart ablation"), `).`),
    el("h2", {}, "For an orthopedic program"),
    el("ul", { class: "fd-out" },
      el("li", {}, `At a surgery center, $500 above or below CMS's allowance on the implant is about ${pct(500 / asc.rest)} of what is left for everything else. At a hospital it is ${pct(500 / stay.rest)}. That is why surgery centers push for capped or bundled implant prices and limit how many implant systems their surgeons can choose from.`),
      el("li", {}, "Compare your own device cost per knee (all device items billed on the claim) with CMS's allowance, setting by setting. Robotic and navigation costs are not in the allowance; they come out of what is left."),
      el("li", {}, "Commercial insurers pay by contract: often a case rate, sometimes with the implant paid separately at invoice plus a markup. There, the Medicare split does not carry over.")),
    el("h2", {}, "What this leaves out"),
    el("ul", { class: "fd-out" },
      el("li", {}, "Traditional Medicare only. Medicare Advantage and commercial insurers pay by contract."),
      el("li", {}, "CMS's implant allowance is all device cost on hospitals' outpatient claims two years earlier (implant components and other device items billed on the claim), converted from charges with each hospital's cost-to-charge ratio. It is an average cost estimate, not a price."),
      el("li", {}, "Surgery center patients tend to be healthier than hospital patients, so the cost of the rest of the case differs too."),
      el("li", {}, "The surgeon's fee is paid separately and is not in these rates. So is the anesthesiologist's."),
      el("li", {}, "Hospital stays for hip fractures and revisions are paid in other groups and are not compared here."),
      el("li", {}, "In about 720 hospitals in Medicare's TEAM model, the hospital is also held to a target for the whole episode, surgery plus 30 days. Surgery-center cases fall outside it. See ", el("a", { href: "#/bundles" }, "the bundles memo"), ".")),
    el("details", { class: "panel fd-sources" }, el("summary", {}, "Where each number comes from"),
      el("ul", {},
        el("li", {}, "Hospital stay: FY2027 inpatient final rule, MS-DRG 470 weight times the national standardized amount and capital rate (", link("ipps"), ")."),
        el("li", {}, "Hospital outpatient payment and implant amount: CY2027 outpatient final rule, Addendum P, CPT 27447; earlier years from the 2023 to 2026 rules (", link("addp"), ")."),
        el("li", {}, "Surgery center payment and implant amount: CY2027 ASC final rule, Addenda AA and FF (", link("asc"), ")."),
        el("li", {}, "Volume: Medicare Physician & Other Practitioners by Provider and Service, 2016 to 2024 (", link("ppas"), "); hospital outpatient count from CMS's two-times file (", link("twotimes"), ")."))));
  settingsChart(settings, S);
  volumeChart(volume, d.volume);
}
