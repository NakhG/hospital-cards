// Field guide: reading hospital price files. Data: site/data/pricefiles.json from probes/hpt_field_guide_probe.py.
import { el, css, chart, getJSON, pct, isNarrow } from "../lib.js";

const x = (v) => `${v.toFixed(2)}x`;
const SYS = { commonspirit: "CommonSpirit", providence: "Providence" };

// One row per group: a dot at the median and a bar over the middle half, on a shared "times Medicare" axis.
function dotbar(box, items) {
  const nw = isNarrow(box), lw = nw ? Math.round(box.clientWidth * 0.46) : 330;
  box.style.height = `${items.length * 40 + 64}px`;
  const ink = css("--ink"), muted = css("--muted"), accent = css("--accent");
  chart(box).setOption({
    grid: { left: lw, right: nw ? 40 : 60, top: 16, bottom: 42, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => { const s = items[p.data.i]; return `${s.name}<br>median ${x(s.med)}, middle half ${x(s.p25)} to ${x(s.p75)}<br>${s.rows} rates at ${s.hospitals} hospitals; counting each hospital once, ${x(s.hm)}`; } },
    xAxis: { type: "value", min: 0, max: 3.5, interval: 0.5, name: nw ? "Rate over Medicare" : "DRG 470 rate over the same hospital's Medicare payment", nameLocation: "middle", nameGap: 28,
      nameTextStyle: { color: muted }, axisLabel: { color: muted, formatter: (v) => `${v}x` }, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: items.map((s) => s.name), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: ink, fontSize: 12, width: lw - 12, overflow: "break" } },
    series: [
      { type: "custom", data: items.map((s, i) => ({ value: [s.p25, Math.min(s.p75, 3.5), i], i })),
        renderItem: (params, api) => {
          const a = api.coord([api.value(0), api.value(2)]), b = api.coord([api.value(1), api.value(2)]);
          return { type: "rect", shape: { x: a[0], y: a[1] - 3, width: Math.max(2, b[0] - a[0]), height: 6, r: 3 }, style: { fill: accent, opacity: 0.25 } };
        } },
      { type: "scatter", symbolSize: 11, itemStyle: { color: accent, borderColor: "#fff", borderWidth: 2 },
        data: items.map((s, i) => ({ value: [s.med, i], i })),
        label: { show: true, position: "right", distance: 8, color: ink, fontSize: 12, formatter: (p) => x(items[p.data.i].med) },
        markLine: { silent: true, symbol: "none", lineStyle: { color: muted, type: "dashed" }, label: { formatter: "Medicare", color: muted, position: "insideStartTop" },
          data: [{ xAxis: 1 }] } },
    ],
  });
}

export default {
  path: "pricefiles",
  nav: null,
  async render(app) {
    const D = await getJSON("data/pricefiles.json");
    const [NAT, RENT, REG, PART] = D.classes, G = D.grid, P = D.pool;
    const cs = G.commonspirit, pv = G.providence, mcs = D.ma_sys.commonspirit, mpv = D.ma_sys.providence;
    const box = el("div", { class: "panel chart" });
    const pat = (title, body, detect, size) => el("li", {}, el("strong", {}, title + " "), body, " ", el("em", {}, "Test: "), detect,
      size ? [" ", el("span", { class: "muted" }, size)] : null);
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Field guide · hospital price files from two nonprofit systems, 2026 · for teams that build on price-transparency data"),
      el("h1", {}, `National and Blue insurers have agreed to about ${cs[NAT].row_median.toFixed(1)} times Medicare for a hip or knee replacement in two systems' price files`),
      el("p", { class: "deck" }, `That counts rates not flagged as unused. A median of every row labelled commercial says ${P["every row"].row_median.toFixed(1)} times; the gap is what this guide is about.`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Hospitals must publish the rates each insurer has agreed to pay them. We read ${D.files} of these files from CommonSpirit and Providence and took one price: the inpatient rate for MS-DRG 470, the Medicare payment group for a hip or knee replacement without major complications, over what traditional Medicare paid the same hospital for it in 2024.`),
        el("li", {}, `For national insurers and Blue plans the two systems land close together: a median of ${x(cs[NAT].row_median)} Medicare at CommonSpirit and ${x(pv[NAT].row_median)} at Providence, or ${x(cs[NAT].hospital_median)} and ${x(pv[NAT].hospital_median)} counting each hospital once. These are agreed rates, not weighted by volume, and ${pct(cs[NAT].est_share)} of the CommonSpirit Medicare figures behind them are estimated (see the method note). At CommonSpirit that rests on ${cs[NAT].hospitals} of the ${D.nat_any_cs} hospitals where these insurers file a DRG 470 rate; at the other ${D.nat_any_cs - cs[NAT].hospitals}, their rates are all marked as unused, or are daily rates or rates marked “other”. Of CommonSpirit's ${D.cs_rows} commercial rows, ${D.cs_placeholders} are rates no one used and ${D.low_cs_ma} carry a Medicare Advantage figure from the same file.`),
        el("li", {}, "The six patterns below each come with a simple test. The sizes are for these two systems; other systems' files will differ, so the tests matter more than the numbers.")),
      el("h2", {}, "The same price, by system and kind of payer"),
      el("p", {}, "The dot is the median rate and the bar spans the middle half. The top two rows take every rate filed under a commercial plan name. The rest drop rates no one used, daily rates and rates marked “other”, then split by payer."),
      box,
      el("p", { class: "muted small" }, "National or Blue: UnitedHealthcare, Aetna, Cigna and Blue Cross Blue Shield plans, Anthem and Wellpoint, Regence and Premera. Rented networks (discount networks that insurers and employers rent) are left out of the chart: 10 rates. Medicaid, Medicare Advantage, medical-group or prison plans: plans for public programs, or groups of doctors paid to manage care, listed under commercial plan names. “Other regional plan” at CommonSpirit still includes HMO and regional plans whose figures look partial. Rows show the number of rates."),
      el("h2", {}, "The patterns, and how to test for each"),
      el("ol", { class: "memo-points" },
        pat("A rate the insurer did not use.", `Many rows carry a note such as “No services performed during 12-month lookback period”: a contract term the insurer did not use at that hospital that year. For national and Blue insurers at CommonSpirit they sit at a median ${x(D.nat_placeholder.row_median)} Medicare (${D.nat_placeholder.rows} rates), against ${x(cs[NAT].row_median)} for the rates in use. They make up ${pct(D.placeholder_share.commonspirit)} of CommonSpirit's commercial DRG dollar rates and none of Providence's, so leaving them in also changes which system a pooled figure reflects.`,
          "search payer notes for “lookback” or “no services” and report those rates apart; compare systems separately before pooling.", null),
        pat("A low figure that repeats across payers.", `CommonSpirit's Medicare Advantage rates for DRG 470 (Medicare Advantage plans are private plans that provide Medicare benefits) sit at a median ${x(mcs.row_median)} what traditional Medicare pays, with about three distinct figures shared by around ten plans per file. Providence's sit at ${x(mpv.row_median)}, close to 1.0, as they should be. Of CommonSpirit's commercial rates below 0.7 times Medicare, ${D.low_cs_ma} of ${D.low_cs} equal one of those figures on the same file to the cent; none match a figure from another file. All come from medical groups, Medi-Cal and Medicare Advantage plans and other regional plans, none from national insurers. Whatever the figure is, it is too low to be a full payment for the stay, and the files do not say what it covers. It is labelled a case rate and rises with the DRG's weight, so a mislabelled daily rate is unlikely; a default schedule keyed in once for many plans, or a partial payment where a medical group carries the rest, would both fit.`,
          "Medicare Advantage rates should sit near 1.0 times Medicare. Check that first, then compare commercial figures with Medicare Advantage figures on the same file.", null),
        pat("Public-program plans filed as commercial.", `Medicaid managed-care plans (Medi-Cal in California), Medicare Advantage plans, groups of doctors paid to manage care, and a prison health program appear under commercial plan names. At CommonSpirit their DRG 470 rates sit at a median ${x(cs[PART].row_median)} Medicare (${cs[PART].rows} rates at ${cs[PART].hospitals} hospitals). Medicaid plans usually pay well below Medicare, and medical groups may be paid a fixed monthly amount per member instead; the files do not say which applies.`,
          "classify payers before averaging, and treat any rate below 0.7 times Medicare as a partial or public-program rate until shown otherwise.", null),
        pat("One insurer, many products.", "Under one insurer at one hospital sit PPO (preferred provider, with out-of-network coverage), HMO (in-network only), narrow-network, exchange and individual-market products, each priced separately.",
          "classify plan names into products and compare like with like.",
          `For national and Blue insurers, the highest product rate at a hospital is a median ${x(D.product_spread)} the lowest (${D.product_pairs} insurer-hospital pairs; a quarter of pairs at ${x(D.product_p75)} or more).`),
        pat("A daily rate beside case rates.", "Some DRG rows are per diems, a payment for each day of the stay, filed in the same column as payments for the whole case.",
          "read the methodology field before treating a dollar amount as a case price.", `${pct(D.perdiem_share)} of commercial DRG dollar rates in these files.`),
        pat("The name that matches the wrong hospital.", "These files carry no state and no Medicare provider number, and hospitals in one system share names (St. Joseph, St. Luke's, Providence).",
          "match only among the system's own hospitals, list any provider number claimed by two files, and check each match by name and city; leave doubtful ones unmatched.",
          `Matching location names against every U.S. hospital, as a tool without state would, put roughly a third of matches (${D.naive_outside} to 41 of ${D.naive_matched}, depending on how ties are broken) on a hospital outside the file's own system.`)),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Files: ${D.files} machine-readable standard-charge files (CMS format, version 2) from CommonSpirit and Providence, dated April and September 2026. Two systems are not a sample of U.S. hospitals. Rates: inpatient dollar amounts for MS-DRG 470 under plan names containing “commercial”; percent-of-charge rates are left out. Hospitals: matched to Medicare provider numbers among each system's own hospitals in AHRQ's list of health systems, with doubtful matches left out.`),
          el("p", {}, `Medicare: each hospital's average total Medicare payment for DRG 470 in 2024 claims. Where that figure is withheld for privacy (under 11 cases), the hospital's average Medicare payment relative to the national average across all its DRGs, times the national DRG 470 payment, which comes within 2% of the actual figure at the median where both exist; this fills ${pct(P.filtered.est_share)} of the filtered rates. Using only hospitals with an actual Medicare figure, national and Blue insurers come to 2.46x at CommonSpirit and 2.38x at Providence. Medicare's inpatient base rates rose about 3% a year after 2024, so against 2026 Medicare each multiple would be a few percent lower.`),
          el("p", {}, `Medians count each rate once, so a file that lists many products for one insurer weighs more. Counting each hospital once gives national and Blue insurers ${x(cs[NAT].hospital_median)} at CommonSpirit and ${x(pv[NAT].hospital_median)} at Providence. Payer classes are matched on payer and plan names; the lists are in the probe.`),
          el("p", {}, "Probe: probes/hpt_field_guide_probe.py. Hospital matching: probes/hpt_match.py. More patterns across Medicare data: DATA_QUIRKS.md in the repository."))),
    ));
    const items = [];
    for (const k of ["commonspirit", "providence"]) { const s = G[k]["every row"]; items.push({ name: `${SYS[k]}: every commercial row (${s.rows})`, med: s.row_median, p25: s.p25, p75: s.p75, rows: s.rows, hospitals: s.hospitals, hm: s.hospital_median }); }
    for (const cl of [NAT, REG, RENT, PART]) for (const k of ["commonspirit", "providence"]) {
      const s = G[k][cl];
      if (s.rows >= 10) items.push({ name: `${SYS[k]}: ${cl} (${s.rows})`, med: s.row_median, p25: s.p25, p75: s.p75, rows: s.rows, hospitals: s.hospitals, hm: s.hospital_median });
    }
    requestAnimationFrame(() => dotbar(box, items));
  },
};
