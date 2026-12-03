// Field guide: reading hospital price files. Data: site/data/pricefiles.json from probes/hpt_field_guide_probe.py.
import { el, css, chart, getJSON, pct, isNarrow } from "../lib.js";

const x = (v) => `${v.toFixed(2)}x`;

// One row per step: a dot at the median and a bar over the middle half, on a shared "times Medicare" axis.
function dotbar(box, items, label) {
  const nw = isNarrow(box), lw = nw ? Math.round(box.clientWidth * 0.42) : 300;
  box.style.height = `${items.length * 44 + 60}px`;
  const ink = css("--ink"), muted = css("--muted"), accent = css("--accent");
  chart(box).setOption({
    grid: { left: lw, right: nw ? 24 : 60, top: 12, bottom: 42, outerBoundsMode: "none" },
    tooltip: { trigger: "item", formatter: (p) => { const s = items[p.data.i]; return `${s.name}<br>median ${x(s.med)}, middle half ${x(s.p25)} to ${x(s.p75)}<br>${s.rows} rates at ${s.hospitals} hospitals`; } },
    xAxis: { type: "value", min: 0, max: 3.5, name: label, nameLocation: "middle", nameGap: 28, nameTextStyle: { color: muted },
      axisLabel: { color: muted, formatter: (v) => `${v}x` }, interval: 0.5, splitLine: { lineStyle: { color: css("--line") } } },
    yAxis: { type: "category", inverse: true, data: items.map((s) => s.name), axisTick: { show: false }, axisLine: { show: false },
      axisLabel: { color: ink, fontSize: 12, width: lw - 12, overflow: "break" } },
    series: [
      { type: "custom", data: items.map((s, i) => ({ value: [s.p25, s.p75, i], i })),
        renderItem: (params, api) => {
          const a = api.coord([api.value(0), api.value(2)]), b = api.coord([api.value(1), api.value(2)]);
          return { type: "rect", shape: { x: a[0], y: a[1] - 3, width: b[0] - a[0], height: 6, r: 3 }, style: { fill: accent, opacity: 0.25 } };
        } },
      { type: "scatter", symbolSize: 11, itemStyle: { color: accent, borderColor: css("--bg") || "#fff", borderWidth: 2 },
        data: items.map((s, i) => ({ value: [s.med, i], i })),
        label: { show: true, position: "right", distance: 8, color: ink, fontSize: 12, formatter: (p) => x(items[p.data.i].med) } },
      { type: "line", markLine: { silent: true, symbol: "none", lineStyle: { color: muted, type: "dashed" }, label: { formatter: "Medicare", color: muted, position: "insideStartTop" },
        data: [{ xAxis: 1 }] }, data: [] },
    ],
  });
}

export default {
  path: "pricefiles",
  nav: null,
  async render(app) {
    const D = await getJSON("data/pricefiles.json");
    const L = D.ladder, first = L[0], last = L[L.length - 1], S = D.split, nat = S["national or Blue carrier"];
    const odd = S["Medicare Advantage, Medi-Cal or prison plan"], rented = S["rented network"];
    const pv = D.ma_sys.providence, cs = D.ma_sys.commonspirit;
    const box1 = el("div", { class: "panel chart" }), box2 = el("div", { class: "panel chart" });
    const trap = (title, body, detect, size) => el("li", {}, el("strong", {}, title + " "), body, " ",
      el("em", {}, "Detect: "), detect, size ? [" ", el("span", { class: "muted" }, size)] : null);
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, `Field guide · hospital price files, CommonSpirit and Providence, 2026 · for teams that build on price-transparency data`),
      el("h1", {}, `The same files put a commercial hip or knee replacement at ${first.row_median.toFixed(1)} or ${last.row_median.toFixed(1)} times Medicare, depending on five filtering choices`),
      el("ul", { class: "memo-points" },
        el("li", {}, `Hospitals now publish what each insurer pays them. We read ${D.files} of these files from two large nonprofit systems and took one price: the commercial rate for MS-DRG 470, a hip or knee replacement without major complications, over what traditional Medicare paid the same hospital for it.`),
        el("li", {}, `Taking every row labelled commercial gives a median of ${x(first.row_median)} Medicare. Removing rates the payer never used, daily rates, figures shared across many payers, and products that are not broad commercial plans gives ${x(last.row_median)}. For national and Blue carriers alone it is ${x(nat.row_median)}.`),
        el("li", {}, `Each filter below is a pattern in the files with a simple test for it. The sizes are for these two systems; other systems' files will differ, so the tests matter more than the numbers.`)),
      el("h2", {}, "How the price moves as each filter is applied"),
      el("p", {}, "Commercial DRG 470 rates over the same hospital's Medicare payment. The dot is the median rate; the bar spans the middle half. Filters apply in order, each on top of the ones above."),
      box1,
      el("p", { class: "muted small" }, `Rates: ${first.rows} at ${first.hospitals} hospitals before filtering, ${last.rows} at ${last.hospitals} after. Counting each hospital once gives ${x(first.hospital_median)} and ${x(last.hospital_median)}: files that list many products for one carrier weigh more in the row median.`),
      el("h2", {}, "Who is left under “commercial” after filtering"),
      el("p", {}, "The same filtered rates, split by the kind of payer. A median across all of them still mixes very different contracts."),
      box2,
      el("h2", {}, "The patterns, and how to test for each"),
      el("ol", { class: "memo-points" },
        trap("A rate nobody paid.", "Many rows carry a note such as “No services performed during 12-month lookback period”: a contract term the payer did not use at that hospital that year. These rates run lower than the ones in use, so leaving them in pulls the median down more than any other filter here.",
          "search payer notes for “lookback” or “no services”; report those rates apart.",
          `${pct(D.placeholder_share)} of commercial DRG dollar rates across both systems, all of them in CommonSpirit's files.`),
        trap("A daily rate beside case rates.", "Some DRG rows are per diems, a payment per day of the stay, filed in the same column as payments per case.",
          "read the methodology field before treating a dollar amount as a case price.", `${pct(D.perdiem_share)} of commercial DRG dollar rates.`),
        trap("One figure, many payers.", "The same dollar amount for the same DRG on one file under four or more unrelated payers is usually a default or one component of a payment, not a negotiated price.",
          "count payers per file, DRG and dollar amount.", `${pct(D.shared_share)} of payer rates on DRG rows. It barely moves the commercial joint price, and a payer that truly pays Medicare's rate will legitimately share a figure with others, so check before dropping.`),
        trap("“Commercial” is many products.", "Under one carrier sit PPO, HMO, narrow-network, exchange and individual-market products, each priced separately.",
          "classify plan names into broad and narrow products, and compare like with like.",
          `At the same hospital, the same carrier's highest DRG 470 product rate is a median ${x(D.product_spread)} its lowest (${D.product_pairs} carrier-hospital pairs).`),
        trap("Payers that are not commercial at all.", "Medicare Advantage plans, Medi-Cal managed care plans and a prison health program appear under commercial plan names. Their DRG rates are a fraction of a full case, which suggests the rest of the payment comes some other way, such as capitation. That is an inference; the files do not say. Rented networks such as First Health sit at the other end, at up to six or seven times Medicare.",
          "classify payers before averaging, and read any rate below 0.7 times Medicare as a partial payment until shown otherwise.",
          `After filtering: ${x(odd.row_median)} Medicare for these plans (${odd.rows} rates), ${x(rented.row_median)} for rented networks with a middle half up to ${x(rented.p75)}.`),
        trap("A Medicare Advantage case rate that cannot be a full payment.", `CommonSpirit lists Medicare Advantage case rates only for implant-heavy DRGs (joint replacement, spinal fusion, pacemakers, heart valves), at a median ${x(cs.row_median)} what Medicare pays, the same for nearly every plan. Providence's Medicare Advantage DRG rates sit at ${x(pv.row_median)} Medicare, as expected. The CommonSpirit figure is most likely a partial payment, perhaps for the implant alone; the files do not say.`,
          "check that Medicare Advantage rates sit near 1.0 times Medicare before trusting your Medicare figure, and look at which DRGs carry a rate at all.", null),
        trap("The name that matches the wrong hospital.", "Price files carry no state and no Medicare provider number, and hospitals in a system share names (St. Joseph, St. Luke's, Providence).",
          "limit candidates to the system's own hospitals, list any provider number claimed by two files, and check each match by name, city and state; leave doubtful ones unmatched.",
          `Matching location names against every U.S. hospital, ${D.naive_outside_system} of ${D.naive_matched} matches landed on a hospital outside the file's own system, several in other states.`),
        trap("Many DRGs, one contract.", "A carrier's DRG rates at a hospital are usually one base rate times each DRG's weight, so its gap to other carriers is nearly the same on every DRG.",
          "before counting results across DRGs as separate evidence, check how much a carrier's gap moves between DRGs at the same hospital.", "Here it barely moved (log standard deviation 0.015).")),
      el("details", { class: "benchwrap" }, el("summary", {}, "Method and caveats"),
        el("div", { class: "method" },
          el("p", {}, `Files: ${D.files} machine-readable standard-charge files (CMS format, version 2) from CommonSpirit and Providence, dated April and September 2026. Rates: inpatient dollar amounts for MS-DRG 470 under plan names containing “commercial”; percent-of-charge rates are left out. Hospitals: matched to Medicare provider numbers among each system's own hospitals in AHRQ's Compendium, with doubtful matches left out.`),
          el("p", {}, `Medicare: each hospital's average total Medicare payment for DRG 470 in 2023 claims. Where that cell is suppressed (under 11 cases), the hospital's Medicare payment level across all its DRGs times the national DRG 470 payment (within 3% of the actual figure at the median where both exist); this fills ${pct(last.est_share)} of the filtered rates. Medicare's inpatient rates rose about 9% from 2023 to 2026, so against current Medicare each multiple here is about 8% lower.`),
          el("p", {}, "Filters and payer classes are regular expressions on payer and plan names, listed in the probe. The order of the filters changes each step's size, so the probe also reports what the final figure would be with each filter left out: the placeholder filter matters most."),
          el("p", {}, "Probe: probes/hpt_field_guide_probe.py. Hospital matching: probes/hpt_match.py. More patterns across Medicare data: DATA_QUIRKS.md in the repository."))),
    ));
    requestAnimationFrame(() => {
      dotbar(box1, L.map((s, i) => ({ name: i ? `${s.step}` : "every row labelled commercial", med: s.row_median, p25: s.p25, p75: s.p75, rows: s.rows, hospitals: s.hospitals })), "Commercial rate over Medicare, DRG 470");
      dotbar(box2, Object.entries(S).filter(([, s]) => s.rows).map(([k, s]) => ({ name: `${k} (${s.rows})`, med: s.row_median, p25: s.p25, p75: Math.min(s.p75, 3.5), rows: s.rows, hospitals: s.hospitals })), "Commercial rate over Medicare, DRG 470");
    });
  },
};
