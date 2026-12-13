// Follow the dollar, second story: one outpatient atrial fibrillation ablation, and how much of Medicare's payment for it
// CMS attributes to the devices used. Data: data/dollar/ablation.json from export/export_ablation.py. Reached at
// #/dollar/ablation; dollar.js hands the route here.
import { el, getJSON, chart, css, isNarrow } from "../lib.js";

const usd = (v) => `$${Math.round(v).toLocaleString()}`;
const M = (v) => `$${Math.round(v / 1e6).toLocaleString()}M`;
const B = (v) => `$${(v / 1e9).toFixed(1)}B`;
const pct = (v) => `${Math.round(v * 100)}%`;
const pts = (v) => `${(v * 100).toFixed(v < 0.01 ? 1 : 0)} point${Math.abs(v * 100 - 1) < 0.05 ? "" : "s"}`;

// CMS's split of the rate: device share and everything else, one bar per rule year.
function splitChart(node, s) {
  const c = chart(node), narrow = isNarrow(node);
  const lab = (p) => (narrow ? `${p.rule_year}` : `${p.rule_year} rule\n(${p.claims_year} claims)`);
  c.setOption({
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: usd },
    legend: { bottom: 0, textStyle: { color: css("--muted") } },
    grid: { left: 56, right: 8, top: 24, bottom: narrow ? 52 : 64 },
    xAxis: { type: "category", data: s.map(lab), axisTick: { show: false }, axisLine: { lineStyle: { color: css("--line") } }, axisLabel: { color: css("--muted"), lineHeight: 14 } },
    yAxis: { type: "value", min: 0, splitNumber: 3, axisLabel: { color: css("--muted"), formatter: (v) => `$${v / 1000}K` }, splitLine: { lineStyle: { color: css("--line") } } },
    series: [
      { name: "Devices (CMS's share)", type: "bar", stack: "r", barWidth: "52%", data: s.map((p) => p.device), itemStyle: { color: css("--twin"), borderColor: css("--panel"), borderWidth: 1 },
        label: { show: true, position: "inside", color: "#fff", fontSize: narrow ? 10 : 12, fontWeight: 600, formatter: (p) => pct(s[p.dataIndex].pct) } },
      { name: "Everything else", type: "bar", stack: "r", data: s.map((p) => p.other), itemStyle: { color: css("--accent"), borderRadius: [4, 4, 0, 0], borderColor: css("--panel"), borderWidth: 1 },
        label: { show: true, position: "top", color: css("--ink"), fontSize: narrow ? 10 : 12, fontWeight: 600, formatter: (p) => usd(s[p.dataIndex].rate) } },
    ],
  });
}

// 2025: what the claims say an ablation cost against what Medicare paid; then the 2027 rate.
function lagChart(node, L) {
  const c = chart(node), narrow = isNarrow(node);
  const rows = [
    { name: "Medicare's rate, 2025", v: L.paid_2025, color: css("--accent") },
    { name: "Ablation group's cost, 2025 claims", v: L.cost_2025, color: css("--twin") },
    { name: "Medicare's rate, 2027", v: L.paid_2027, color: css("--accent") },
  ];
  c.setOption({
    tooltip: { trigger: "item", formatter: (p) => `${rows[p.dataIndex].name}: ${usd(rows[p.dataIndex].v)}` },
    grid: { left: narrow ? 112 : 190, right: 64, top: 4, bottom: 8 },
    xAxis: { type: "value", show: false, min: 0 },
    yAxis: { type: "category", inverse: true, data: rows.map((r) => r.name), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: narrow ? 11 : 13, width: narrow ? 104 : 180, overflow: "break" } },
    series: [{ type: "bar", barWidth: "56%", data: rows.map((r) => ({ value: r.v, itemStyle: { color: r.color, borderRadius: [0, 4, 4, 0] } })),
      label: { show: true, position: "right", color: css("--ink"), fontSize: 12, fontWeight: 600, formatter: (p) => usd(p.value) } }],
  });
}

export async function renderAblation(app, switcher) {
  const d = await getJSON("data/dollar/ablation.json");
  const s = d.series[d.code], f0 = s[0], f1 = s[s.length - 1], ch = d.change, mi = d.mirror, L = d.lag, P = d.patient;
  const t0 = d.trend[0], t1 = d.trend[d.trend.length - 1];
  const prev = s[s.length - 2], gap = L.cost_2025 - L.paid_2025, jump = f1.rate - prev.rate;
  const link = (k, txt = "Source") => el("a", { href: d.sources[k].url, target: "_blank", rel: "noopener" }, txt);
  const split = el("div", { class: "fd-split", role: "img", "aria-label": "Medicare's ablation rate and CMS's device share of it, by rule year" });
  const lag = el("div", { class: "fd-lag", role: "img", "aria-label": "Hospitals' 2025 cost for an ablation against Medicare's 2025 and 2027 rates" });
  app.replaceChildren(
    switcher,
    el("section", { class: "intro" },
      el("p", { class: "eyebrow" }, `Follow the dollar · ${d.as_of}`),
      el("h1", {}, `Heart ablation: by CMS's own estimate, a case cost hospitals about ${usd(Math.round(gap / 100) * 100)} more than Medicare's 2025 rate. In 2027 Medicare's rate jumps ${pct(jump / prev.rate)} to catch up.`),
      el("p", { class: "deck" }, `Catheter ablation is the main procedure for keeping atrial fibrillation from coming back. Atrial fibrillation is the most common irregular heartbeat and a major cause of stroke. Outpatient heart ablations for traditional Medicare patients doubled from ${t0.year} to ${t1.year}. From the 2023 to the 2027 rule, the devices used in each case (ablation, mapping and imaging catheters) went from ${pct(f0.pct)} to ${pct(f1.pct)} of what Medicare pays, with the biggest steps in the 2026 and 2027 rules, built on the first claims with pulsed field catheters. Medicare sets each year's rate from claims two years old, so hospitals carried that cost first.`),
      el("p", { class: "use" }, el("strong", {}, "Why it matters")),
      el("ul", { class: "fd-out" },
        el("li", {}, el("strong", {}, "Hospitals: "), `the 2027 rate, ${usd(f1.rate)}, is about ${usd(Math.round(jump / 100) * 100)} more per case than 2026's, about 5% above the payment group's 2025 cost, though still below what atrial fibrillation cases averaged. Ablation programs that ran thin on Medicare cases in 2025 get a raise, and their device contracts decide how much of it they keep.`),
        el("li", {}, el("strong", {}, "Device makers: "), `CMS now counts more than half of Medicare's rate for atrial fibrillation ablation as device cost, and Medicare's rate follows hospitals' device costs up, two years late.`),
        el("li", {}, el("strong", {}, "Patients: "), `the copayment for one ablation is capped at the hospital inpatient deductible (${usd(P.copay_cap)} in 2026, updated each year), whatever the devices cost.`))),
    el("div", { class: "ab-tiles" },
      el("div", { class: "ab-tile" }, el("strong", {}, `+${pts(ch.share_pts)}`), el("span", {}, "device share of the rate, 2023 to 2027 rule"), el("em", {}, `typical device-heavy procedure: +${pts(mi.median_pts)}`)),
      el("div", { class: "ab-tile" }, el("strong", {}, `+${pct(L.ratio - 1)}`), el("span", {}, "ablation payment group's 2025 cost above its 2025 rate"), el("em", {}, `typical payment group: +${pct(L.median_ratio - 1)}`)),
      el("div", { class: "ab-tile" }, el("strong", {}, `${(t1.services / t0.services).toFixed(1)}x`), el("span", {}, `outpatient heart ablations of all types, traditional Medicare, ${t0.year} to ${t1.year}`), el("em", {}, `${M(t0.allowed)} to ${B(t1.allowed)} a year, not adjusted for inflation`))),
    el("h2", {}, "Medicare's rate for one ablation, and CMS's device share of it"),
    el("p", { class: "muted small" }, "CMS sets each year's rate from hospitals' claims two years earlier, so the 2027 rule reflects 2025. The device share comes from the device costs hospitals report on those claims; the bar splits the rate by that share."),
    split,
    el("p", {}, `Between the 2023 and 2027 rules the rate rose ${usd(ch.rate)} and CMS's device portion rose ${usd(ch.device)}. About ${usd(ch.from_rate)} of that came from the higher rate at the old share, and ${usd(ch.from_share)} from the share rising from ${pct(f0.pct)} to ${pct(f1.pct)}. Across ${mi.codes} device-heavy outpatient procedures that stayed in the same payment group, the median share moved ${pts(mi.median_pts)}; ablation's ${pts(mi.focus_pts)} is above 9 in 10 of them.`),
    el("h2", {}, "The two years in between"),
    el("p", {}, `Because the rate follows cost with a two-year lag, a fast rise in device cost lands on the hospital first. Medicare sets one rate for the whole ablation payment group. CMS's own estimate from 2025 claims put the group's cost at ${usd(L.cost_2025)}, against a 2025 rate of ${usd(L.paid_2025)}. Hospitals' costs run above Medicare's outpatient rates for most payment groups, by a median ${pct(L.median_ratio - 1)} across ${L.groups} common ones, but the ablation group's ${pct(L.ratio - 1)} gap is above ${pct(L.percentile)} of them. Atrial fibrillation cases, the costliest in the group, averaged ${usd(L.focus_cost_2025)}. The 2027 rate, ${usd(L.paid_2027)}, is ${pct(L.cover_2027)} above the group's 2025 cost.`),
    lag,
    el("p", { class: "muted small" }, "Cost is CMS's geometric mean from hospitals' 2025 claims, January to September, converted from charges with each hospital's cost-to-charge ratio. It includes overhead, so it is not cash spent on the case. The rate includes the patient's copayment."),
    el("h2", {}, "Why device cost rose"),
    el("p", {}, `Volume was already climbing before the device share did. The share's biggest steps came in the 2026 and 2027 rules, built on 2024 and 2025 claims, the first two years of pulsed field ablation in the U.S.; a pulsed field system was approved in January 2024 (`, link("fda_pfa", "ACC"), `). That timing fits, but the claims do not say which catheter a case used. More mapping and imaging catheters per case, sicker patients and changes in how hospitals charge for devices would also raise the share. Over the same rules the device share for the two other ablations in the group, for rhythms pulsed field catheters are not approved to treat, rose ${pts(d.peer_pts["93653"])} (supraventricular tachycardia) and ${pts(d.peer_pts["93654"])} (ventricular tachycardia), against ${pts(ch.share_pts)} for atrial fibrillation. Part of the rise is common to ablation; pulsed field ablation may explain some of the rest, and the claims cannot confirm it.`),
    el("h2", {}, "Who pays whom for one ablation in 2027"),
    el("ul", { class: "fd-out" },
      el("li", {}, `Medicare pays the hospital ${usd(f1.rate)}. The patient's copayment is capped at the inpatient deductible, ${usd(P.copay_cap)}; Medicare pays the other ${usd(P.medicare)}, less the 2% sequestration cut on its share.`),
      el("li", {}, `The hospital buys the ablation catheter, mapping and imaging catheters, sheaths and patches from their makers, directly or under a group purchasing contract. CMS's split puts them at about ${usd(f1.device)} of the rate. Mapping consoles bought as equipment are not in it.`),
      el("li", {}, `About ${usd(f1.other)} is left for the lab, staff, supplies and recovery. The electrophysiologist and anesthesiologist are paid separately.`)),
    el("h2", {}, "For a hospital's ablation program"),
    el("ul", { class: "fd-out" },
      el("li", {}, `Compare your own device cost per atrial fibrillation ablation (ablation catheter, mapping and imaging disposables, sheaths) with CMS's national ${usd(f1.device)}.`),
      el("li", {}, "Compare pulsed field and older catheters on the whole case: device cost, mapping use, lab and anesthesia time, same-day discharge and repeat procedures, not catheter price alone."),
      el("li", {}, "Commercial insurers pay by contract, as case rates or a percent of Medicare, sometimes with devices carved out, so Medicare's lag does not carry over directly.")),
    el("h2", {}, "What this leaves out"),
    el("ul", { class: "fd-out" },
      el("li", {}, "Traditional Medicare outpatient cases at national rates, before each area's wage adjustment. Inpatient ablations are paid by admission, in a group that also includes left atrial appendage closures, so they are not split here. Medicare Advantage and commercial insurers pay by contract."),
      el("li", {}, "The device share is all device cost on the claim, not one catheter's price: it moves with prices and with how many devices a case uses. It is an average across hospitals."),
      el("li", {}, "The rate is shared with two other ablations (for other heart rhythms) in the same payment group; atrial fibrillation ablation is about three quarters of its cases."),
      el("li", {}, "From 2026 Medicare also pays ambulatory surgery centers for ablation, at a lower rate (", link("asc", "ACC"), "). Whether that rate covers device cost there is not tested here.")),
    el("details", { class: "panel fd-sources" }, el("summary", {}, "Where each number comes from"),
      el("ul", {},
        el("li", {}, "Rates and device shares: CMS's outpatient final rules, Addendum P (device offsets) for 2023 to 2027 (", link("addp", "CMS"), "), CPT 93656. The patient's copayment: the 2027 rule's Addendum B."),
        el("li", {}, "Cost in 2025 claims: CMS's preliminary two-times file for the 2027 rule (", link("twotimes", "CMS"), "), payment-group costs compared with the 2025 rule's payment rates for every comprehensive outpatient payment group with at least 1,000 claims."),
        el("li", {}, "Volume and spending: Medicare outpatient hospitals by provider and service, payment group 5213, allowed amounts including the patient's share (", link("opps", "CMS"), ")."))));
  splitChart(split, s);
  lagChart(lag, L);
}
