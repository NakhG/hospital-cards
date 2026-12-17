// Generic injectables with one or two makers: shortage history, Medicare payment trend, and whether few makers foretold a shortage.
// Data: site/data/drugs/fragility.json from probes/drug_fragility_probe.py --write (thesis T10).
import { $, el, getJSON, css, pct, signedPct, chart, minus, labelWidth } from "../lib.js";

export const loadDrugWatch = () => Promise.all([getJSON("data/drugs/fragility.json"), getJSON("data/drugs/pricing_power.json").catch(() => null)])
  .then(([f, pp]) => { f.pp = pp; return f; }).catch(() => null);

// Price by number of makers and after entry (probes/generic_pricing_power_review_probe.py, thesis T15 after review).
const ab = (v) => `${Math.abs(v * 100).toFixed(1)}%`;
const sp = (v) => minus(`${v > 0 ? "+" : ""}${(v * 100).toFixed(1)}%`);
function priceBlock(pp) {
  if (!pp) return [];
  const e4 = pp.entry12_4q, e8 = pp.entry12_8q, pre = pp.entry12_pre, cl = pp.entry12_clean_4q;
  return [
    el("h3", {}, "Fewer makers, firmer prices; a new maker cuts them"),
    el("p", { class: "context" },
      `Among these drugs, Medicare's average sales price for a drug whose only maker stayed alone rose a median ${sp(pp.drift_1.median)} a year (${pp.first} to ${pp.last}, ${pp.drift_1.molecules} drugs). With two makers it held flat (${sp(pp.drift_2.median)}), with three to five it fell ${ab(pp.drift_3_5.median)}, and with six or more ${ab(pp.drift_6.median)}. `,
      `When a maker entered a drug that had one or two, its price fell a median ${ab(e4.median)} within a year (95% interval ${sp(e4.lo)} to ${sp(e4.hi)}; ${e4.n} entries in ${e4.molecules} drugs) and ${ab(e8.median)} within two, against drugs in the same group whose maker count did not change. Entry into drugs with three or more makers moved price less (down ${ab(pp.entry3_4q.median)} in a year).`),
    el("div", { id: "dw-price", class: "panel chart dw-chart" }),
    el("p", { class: "muted small" },
      `Price is the Part B payment limit per billing unit (106% of the average sales price, net of discounts, across all US buyers), which trails sales by two quarters; it is not what a hospital pays under its purchasing contract. Prices were already drifting down in the year before an entry (${sp(pre.median)}), partly because CMS lists a new maker about a year after its first sales; for entries with no other maker change in the year before, the one-year drop is ${ab(cl.median)}. `,
      "What the files cannot show is a maker leaving: CMS keeps a maker on its list a median of about nine quarters after its products stop being marketed, so exits cannot be dated and are not reported. Lines are 95% intervals from resampling whole drugs. Probe: probes/generic_pricing_power_review_probe.py."),
  ];
}

const cap = (s) => s.toLowerCase().replace(/(^|[\s+(-])([a-z])/g, (m, a, b) => a + b.toUpperCase()).replace(/\+/g, " + ");
const years = (ys) => {
  if (!ys.length) return "none since 2014";
  const runs = [];
  for (const y of ys) { const r = runs.at(-1); if (r && y === r[1] + 1) r[1] = y; else runs.push([y, y]); }
  return runs.map(([a, b]) => (a === b ? `${a}` : `${a}–${String(b).slice(2)}`)).join(", ");
};

const ratio = (r) => `${r.rr.toFixed(2)}, 95% interval ${r.lo.toFixed(2)} to ${r.hi.toFixed(2)}`;
const p1 = (v) => `${(v * 100).toFixed(1)}%`;

function words(F) {
  const T = F.test, U = F.universe, n12 = U.by_makers["1"] + U.by_makers["2"], R = T.rows, row = (l) => R.find((r) => r.label === l);
  const gained = row("Gained one or more"), lost = row("Lost one or more"), same = row("No change");
  return {
    title: "Generic injectables with one or two makers",
    deck: `${n12} of the ${U.n} generic injectables that Medicare pays for separately have one or two makers. We could not show that having few makers leads to shortages; drugs that had recently gained a maker went short less often.`,
    lede: [
      "A maker here is a company holding the FDA application behind a product on sale, the brand's holder included. Relabelers count under the original application and companies under one owner count once. "
        + `The set covers injectable drugs with their own Medicare Part B billing code and a generic version listed for sale in CMS's July 2026 crosswalk. Many operating room and ICU drugs, such as rocuronium, dexmedetomidine and IV fluids, have no such code and are not here: only ${F.coverage.matched} of the ${F.coverage.names} injectables FDA has listed as short since 2014 match a drug in this set.`,
      `We set a test before looking at the results: were drugs with one or two makers in a year likelier to go onto FDA's shortage list within the next two years than drugs with four or more, for 2015 to 2024? As first defined they went short at about the same rate, ${p1(T.rr_registered.a)} against ${p1(T.rr_registered.b)}. That definition was flawed: it counted brands whose generic was approved but never sold as one-maker drugs, so it did not test the idea. `
        + `Counting only drugs with a generic on sale, a correction made after seeing the data, one-maker drugs went short ${p1(R[1].rate)} of the time against ${p1(row("6 or more").rate)} for six or more makers, but three-maker drugs went short ${p1(R[3].rate)} of the time and the ratio for one or two makers against four or more (${ratio(T.rr_generic)}) does not exclude no difference. Neither result shows that few makers foretell a shortage, and neither rules it out. We have set the corrected test to run on shortages from 2027 on.`,
      `The clearer pattern is entry. Drugs that had gained a maker over the two years before went short ${p1(T.entry.a)} of the time, against ${p1(T.entry.b)} for the rest (rate ratio ${ratio(T.entry)}; ${T.entry.events} shortages in ${T.entry.n} drug-years). `
        + `It holds after allowing for the year, the number of makers and the price, and among drugs that had been generic for at least two years and had no shortage in the three years before (${p1(T.entry_established.a)} against ${p1(T.entry_established.b)}), so it is not only drugs just out of a shortage or new generics after a patent expiry. Drugs that lost a maker went short no more often than drugs with no change (${p1(lost.rate)} against ${p1(same.rate)}). This is an association: makers may choose to enter steady, profitable markets.`,
    ],
    chart_note: `Share of drug-years in which a drug not then short went onto FDA's shortage list within the next two years, ${T.n.toLocaleString()} drug-years for ${T.molecules} drugs with a generic on sale, 2015 to 2024. Lines are 95% intervals from resampling whole drugs; the dashed line is all drugs. Probe: probes/drug_fragility_probe.py.`,
    list_title: "The list",
    list_note: "Makers: FDA application holders behind the NDCs CMS lists for Part B billing, July 2026, with the 2021 count where it differs. "
      + `On FDA's shortage list: years a drug appeared as a current shortage in at least one archived capture of FDA's shortage page (${F.asof.captures} captures from June 2014; "short now" as FDA listed it on 3 December 2026). `
      + "Medicare limit: change in the Part B payment limit per billing unit (average sales price plus 6%), July 2021 to July 2026; n/a where the billing code or its unit changed, or the change is too large to be a like-for-like price.",
    limits: [
      "A count of makers is a screen, not a risk score. It says nothing about market share, how many plants make the drug, where the active ingredient comes from, or whether one maker supplies most of the market. One company may run several plants, and several application holders may use the same contract plant.",
      "FDA's list records fewer shortages than ASHP's, whose data is not free to download. The history comes from archived captures of FDA's shortage page and, for September 2024 to September 2025 when the page was not archived, of FDA's shortage download: 7 to 12 a year from 2015, so short episodes can be missed. Compounding outsourcers (503B facilities) are not counted. Makers are not named here: the automated count misses some products, such as dental cartridges and drugs approved as brands but sold as commodities, so check a drug's suppliers with your wholesaler or GPO before acting on it.",
    ],
  };
}

export function drugWatchSection(F) {
  if (!F) return null;
  F.text = words(F);
  const T = F.test, W = F.watch;
  const filter = el("select", { class: "mk-filter", "aria-label": "Which drugs to show" },
    el("option", { value: "lead" }, `Short now or short in the last three years (${W.filter((w) => w.recent).length})`),
    el("option", { value: "all" }, `All ${W.length} with one or two makers`));
  const list = el("div", { class: "panel mk-index dw-index" });
  const paint = () => {
    const rows = filter.value === "all" ? W : W.filter((w) => w.recent);
    list.replaceChildren(el("div", { class: "dw-row dw-head" }, el("span", {}, "Drug, injectable"), el("span", {}, "Makers"),
      el("span", {}, "On FDA's shortage list"), el("span", {}, "Medicare limit, 2021 to 2026")),
    ...rows.map((w) => el("div", { class: "dw-row" },
      el("span", { class: "mk-iname" }, cap(w.name), w.short_now ? el("span", { class: "badge worse dw-now" }, "short now") : null),
      el("span", { class: "mk-inum" }, `${w.makers}`, el("span", { class: "basis" }, w.makers_2021 != null && w.makers_2021 !== w.makers ? ` (${w.makers_2021} in 2021)` : "")),
      el("span", { class: "dw-years" }, years(w.short_years)),
      el("span", { class: "mk-inum" }, w.price_chg == null ? el("span", { class: "basis" }, "n/a") : minus(signedPct(w.price_chg))))));

  };
  filter.addEventListener("change", paint);
  paint();
  return el("section", { id: "drug-watch" },
    el("h2", {}, F.text.title),
    el("p", { class: "deck" }, F.text.deck),
    ...F.text.lede.map((p) => el("p", { class: "context" }, p)),
    el("div", { id: "dw-chart", class: "panel chart dw-chart" }),
    el("p", { class: "muted small" }, F.text.chart_note),
    ...priceBlock(F.pp),
    el("h3", {}, F.text.list_title),
    filter, list,
    el("p", { class: "muted small" }, F.text.list_note),
    el("h3", {}, "How to read this"),
    ...F.text.limits.map((p) => el("p", { class: "context" }, p)));
}

// Share entering a new FDA shortage within two years, by makers at the start and by the change in makers over the two years before.
export function drawDrugWatch(F) {
  const node = $("#dw-chart");
  if (!node || !F) return;
  const T = F.test, R = T.rows, names = R.map((r) => r.label), f = (v) => `${(v * 100).toFixed(1)}%`;
  const nw = node.clientWidth < 520, lw = nw ? 118 : labelWidth(node, 220);
  const max = Math.ceil(Math.max(...R.map((r) => r.hi)) * 20) / 20;
  chart(node).setOption({
    grid: { left: lw, right: nw ? 12 : 24, top: 8, bottom: 40, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => { const r = R[p.data.value[1]];
      return `${r.label}: ${f(r.rate)} went short within two years (95% interval ${f(r.lo)} to ${f(r.hi)}), ${r.n.toLocaleString()} drug-years`; } },
    xAxis: { type: "value", min: 0, max, name: nw ? "New FDA shortage within two years" : "Share entering a new FDA shortage within two years", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => `${Math.round(v * 100)}%` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate", formatter: (v) => (v.startsWith("—") ? `{h|${v.slice(1).trim()}}` : v),
        rich: { h: { color: css("--muted"), fontSize: 11, fontWeight: 600 } } } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: R.map((r, i) => (r.n ? { coords: [[r.lo, i], [r.hi, i]] } : null)).filter(Boolean),
        lineStyle: { color: css("--accent-soft"), width: 4, opacity: 1, cap: "round" } },
      { type: "scatter", name: "Share", symbolSize: 11, z: 4, data: R.map((r, i) => (r.n ? { value: [r.rate, i] } : null)).filter(Boolean),
        itemStyle: { color: css("--accent"), borderColor: css("--panel"), borderWidth: 2 },
        label: { show: !nw, position: "top", distance: 4, color: css("--ink"), fontSize: 11, formatter: (p) => f(p.data.value[0]) },
        markLine: { silent: true, symbol: "none", data: [{ xAxis: T.base }], lineStyle: { color: css("--muted"), type: "dashed", width: 1 },
          label: { show: true, position: "end", color: css("--muted"), fontSize: 11, formatter: `all ${f(T.base)}` } } },
    ],
  });
}

// Yearly price change by number of makers, then the change after a maker enters a one- or two-maker drug.
export function drawPricePower(F) {
  const node = $("#dw-price");
  if (!node || !F || !F.pp) return;
  const pp = F.pp;
  const R = [["— Yearly change, maker count unchanged"], ["1 maker", pp.drift_1], ["2 makers", pp.drift_2], ["3 to 5 makers", pp.drift_3_5], ["6 or more", pp.drift_6],
    ["— After a maker enters a 1- or 2-maker drug"], ["Within a year", pp.entry12_4q], ["Within two years", pp.entry12_8q]];
  const names = R.map((r) => r[0]), nw = node.clientWidth < 520, lw = nw ? 118 : labelWidth(node, 250);
  node.style.height = `${R.length * 30 + 60}px`;
  const lo = Math.floor(Math.min(...R.filter((r) => r[1]).map((r) => r[1].lo)) * 20) / 20, hi = Math.ceil(Math.max(...R.filter((r) => r[1]).map((r) => r[1].hi)) * 20) / 20;
  chart(node).setOption({
    grid: { left: lw, right: nw ? 12 : 24, top: 8, bottom: 40, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => { const [l, r] = R[p.data.value[1]];
      return `${l}: median ${sp(r.median)} (95% interval ${sp(r.lo)} to ${sp(r.hi)}), ${r.n.toLocaleString()} ${l.startsWith("Within") ? "entries" : "drug-years"}, ${r.molecules} drugs`; } },
    xAxis: { type: "value", min: lo, max: Math.max(hi, 0.05), name: "Change in Medicare's price", nameLocation: "middle", nameGap: 26, nameTextStyle: { color: css("--muted") },
      axisLabel: { color: css("--muted"), formatter: (v) => minus(`${Math.round(v * 100)}%`) }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: names, axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: css("--ink"), fontSize: 12, width: lw - 10, overflow: "truncate", formatter: (v) => (v.startsWith("—") ? `{h|${v.slice(1).trim()}}` : v),
        rich: { h: { color: css("--muted"), fontSize: 11, fontWeight: 600 } } } },
    series: [
      { type: "lines", coordinateSystem: "cartesian2d", silent: true, data: R.map((r, i) => (r[1] ? { coords: [[r[1].lo, i], [r[1].hi, i]] } : null)).filter(Boolean),
        lineStyle: { color: css("--accent-soft"), width: 4, opacity: 1, cap: "round" } },
      { type: "scatter", symbolSize: 11, z: 4, data: R.map((r, i) => (r[1] ? { value: [r[1].median, i], itemStyle: { color: r[1].median > 0 ? css("--twin") : css("--accent"), borderColor: css("--panel"), borderWidth: 2 } } : null)).filter(Boolean),
        label: { show: !nw, position: "top", distance: 4, color: css("--ink"), fontSize: 11, formatter: (p) => sp(p.data.value[0]) },
        markLine: { silent: true, symbol: "none", data: [{ xAxis: 0 }], lineStyle: { color: css("--muted"), type: "dashed", width: 1 }, label: { show: false } } },
    ],
  });
}
