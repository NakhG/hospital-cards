// Follow the dollar: one dose of one drug, priced each way the payment system prices it, and the hospital's margin on it.
// Data: data/dollar/keytruda.json from export/export_dollar.py. Each amount carries a tier (measured, estimate,
// not public). What a hospital pays for the drug is never public, so costs and margins are ranges; the flow chart
// draws the middle of each range and the text gives both ends.
import { el, getJSON, chart, css, isNarrow } from "../lib.js";

const usd = (v) => `${v < 0 ? "−" : ""}$${Math.abs(Math.round(v)).toLocaleString()}`;
const signed = (v) => `${v > 0 ? "+" : ""}${usd(v)}`;
const round = (v, to = 100) => Math.round(v / to) * to;
const span = (r) => `${signed(r.low)} to ${signed(r.high)}`;
const TIER = { measured: "Published price, rule or posted rate", estimate: "Estimate from published figures", not_public: "Exists, not public" };

function tierKey() {
  return el("div", { class: "fd-key", "aria-label": "How sure each amount is" },
    ...Object.entries(TIER).map(([k, t]) => el("span", {}, el("i", { class: `fd-sw ${k}`, "aria-hidden": "true" }), t)));
}

// Every price of the same dose as one row on a shared dollar axis (a dot plot); ranges are bands.
function ladder(d) {
  const u = d.upstream, c = d.commercial, a = u.asp.value;
  const pts = [
    ["Commercial insurers' posted rate, median (band: middle half)", a * c.p50, "measured", [a * c.p25, a * c.p75]],
    ["List price (wholesale acquisition cost)", u.wac.value, "measured"],
    ["What Medicare pays (ASP plus 6%)", u.payment_limit.value, "measured"],
    ["What a hospital outside 340B pays (not public)", null, "estimate", [u.cost_non.low, u.cost_non.high]],
    ["ASP: makers' average net price outside 340B", a, "measured"],
    ["What a 340B hospital pays: the ceiling price (not public)", null, "estimate", [u.cost340.low, u.cost340.high]],
    ["What Medicare pays for 340B doses from 2027 (ASP minus 28%)", u.rate340_2027.value, "measured"],
  ];
  const max = a * c.p75 * 1.03, x = (v) => `${(v / max) * 100}%`;
  const ticks = [0, 5000, 10000, 15000, 20000, 25000, 30000].filter((t) => t < max);
  return el("div", { class: "fd-ladder", role: "img", "aria-label": "Prices of one 200 mg dose on one dollar axis" },
    ...pts.map(([lab, v, tier, band]) => el("div", { class: "fd-lrow" },
      el("span", { class: "fd-llab" }, lab),
      el("span", { class: "fd-lval" }, v === null ? `${usd(band[0])}–${usd(band[1]).slice(1)}` : usd(v)),
      el("span", { class: "fd-lplot" },
        el("i", { class: "fd-grid" }, ...ticks.map((t) => el("b", { style: `left:${x(t)}` }))),
        band ? el("i", { class: `fd-band ${v === null ? "est" : ""}`, style: `left:${x(band[0])};width:calc(${x(band[1])} - ${x(band[0])})`, title: `${usd(band[0])} to ${usd(band[1])}` }) : null,
        v !== null ? el("i", { class: `fd-dot ${tier}`, style: `left:${x(v)}` }) : null))),
    el("div", { class: "fd-lrow fd-axisrow" }, el("span", {}), el("span", {}),
      el("span", { class: "fd-lplot" }, ...ticks.map((t) => el("em", { style: `left:${x(t)}` }, t ? `$${t / 1000}K` : "$0")))));
}

// The money for one dose as a flow: payers to the hospital, the hospital to the wholesaler and the maker, and the margin.
function flow(node, legend) {
  const c = chart(node);
  const col = { pay: css("--accent"), patient: "#8fa6ff", hosp: css("--ink"), whole: "#8a94a8", maker: "#5a657a", margin: css("--twin"), loss: "#c0392b" };
  const narrow = () => isNarrow(node);
  return (s) => {
    const got = s.received, est = s.buy.low !== s.buy.high;
    // A margin range that spans zero is drawn as break-even, not as a small gain or loss.
    const mid = s.margin.low < 0 && s.margin.high > 0 ? got : (s.buy.low + s.buy.high) / 2;
    const maker = s.buy.via === "340B" ? "Merck, at the 340B price" : "Merck";
    const nodes = [], links = [];
    const add = (name, color, depth, extra = {}) => nodes.push({ name, depth, itemStyle: { color }, ...extra });
    for (const f of s.inflow) {
      add(f.label, f.id === "patient" ? col.patient : col.pay, 0);
      links.push({ source: f.label, target: "Hospital", value: f.value, lineStyle: { color: f.id === "patient" ? col.patient : col.pay } });
    }
    add("Hospital", col.hosp, 1);
    add("Wholesaler", col.whole, 2);
    add(maker, col.maker, 3);
    if (mid === got) {
      links.push({ source: "Hospital", target: "Wholesaler", value: got, lineStyle: { color: col.whole } });
    } else if (mid < got) {
      add("Hospital's drug margin", col.margin, 2);
      links.push({ source: "Hospital", target: "Wholesaler", value: mid, lineStyle: { color: col.whole } });
      links.push({ source: "Hospital", target: "Hospital's drug margin", value: got - mid, lineStyle: { color: col.margin, opacity: 0.6 } });
    } else {
      add("Loss, paid from the hospital's other income", col.loss, 1);
      links.push({ source: "Hospital", target: "Wholesaler", value: got, lineStyle: { color: col.whole } });
      links.push({ source: "Loss, paid from the hospital's other income", target: "Wholesaler", value: mid - got, lineStyle: { color: col.loss, opacity: 0.6 } });
    }
    links.push({ source: "Wholesaler", target: maker, value: mid, lineStyle: { color: col.maker } });
    const approx = (name, v) => (["Wholesaler", maker, "Hospital's drug margin", "Loss, paid from the hospital's other income"].includes(name) && est ? "≈ " : "") + usd(v);
    c.setOption({
      tooltip: { trigger: "item", formatter: (p) => (p.dataType === "edge" ? `${p.data.source} → ${p.data.target}: ${usd(p.data.value)}` : p.name) },
      series: [{
        type: "sankey", left: 4, right: narrow() ? 4 : 190, top: 12, bottom: 12, nodeWidth: 12, nodeGap: 18, draggable: false,
        layoutIterations: 0, emphasis: { focus: "adjacency" }, animationDurationUpdate: 700,
        label: { show: !narrow(), color: css("--ink"), fontSize: narrow() ? 10 : 12, lineHeight: narrow() ? 13 : 16,
          formatter: (p) => `{n|${p.name}}\n{v|${approx(p.name, p.value)}}`,
          width: narrow() ? 88 : 180, overflow: "break",
          rich: { n: { fontSize: narrow() ? 10 : 12, color: css("--muted") }, v: { fontSize: narrow() ? 12 : 14, fontWeight: 600, fontFamily: '"IBM Plex Mono", monospace', color: css("--ink") } } },
        lineStyle: { curveness: 0.5, opacity: 0.35 },
        data: nodes, links,
      }],
    }, { replaceMerge: ["series"] });
    // On a phone the chart has no room for labels: list every node with its color and amount underneath.
    const total = (nm) => links.filter((l) => l.target === nm || (l.source === nm && !links.some((k) => k.target === nm))).reduce((t, l) => t + (l.target === nm ? l.value : 0), 0)
      || links.filter((l) => l.source === nm).reduce((t, l) => t + l.value, 0);
    legend.replaceChildren(...nodes.map((nd) => el("li", {}, el("i", { style: `background:${nd.itemStyle.color}` }), nd.name, " ", el("b", {}, approx(nd.name, total(nd.name))))));
  };
}

function detail(s) {
  const m = s.margin;
  const loss = m.high < 0, mixed = m.low < 0 && m.high > 0;
  return el("div", { class: "fd-detail" },
    el("p", { class: "fd-keepline" }, "The hospital's margin on the drug: ",
      el("strong", { class: loss ? "loss" : "" }, mixed ? `about break-even (${span(m)})` : span(m)), " per dose."),
    el("p", { class: "fd-cap" }, [`Paid to the hospital for the drug: ${usd(s.received)}`, ...s.inflow.map((f) => `${f.label}: ${usd(f.value)}`),
      s.withheld ? `held back by Medicare's 2% across-the-board cut (sequestration), which applies to Medicare's share only: ${usd(s.withheld)}` : null,
      `Cost of the drug: ${usd(s.buy.low)} to ${usd(s.buy.high)}`].filter(Boolean).join(" · ")),
    s.allowed_range ? el("p", { class: "fd-cap" }, `Posted rates vary by contract. The middle half runs from ${usd(s.allowed_range[0])} to ${usd(s.allowed_range[1])}, which moves the margin by the same amount.`) : null,
    s.note ? el("p", { class: "fd-note" }, s.note) : null,
    el("p", { class: "muted small" }, s.buy.note));
}

function choiceTile(label, r, sub) {
  const loss = r.high < 0;
  return el("div", { class: `fd-choice ${loss ? "loss" : ""}` }, el("span", {}, label), el("strong", {}, span(r)), el("em", {}, sub));
}

export default {
  path: "dollar",
  nav: "Follow the dollar",
  async render(app) {
    const d = await getJSON("data/dollar/keytruda.json");
    const S = Object.fromEntries(d.scenarios.map((s) => [s.id, s]));
    const c = d.commercial, u = d.upstream, ch = d.choice2027;
    const comMid = (S.commercial.margin.low + S.commercial.margin.high) / 2;
    let cur = "medicare";
    const flowNode = el("div", { class: "fd-flow", role: "img", "aria-label": "Where the money for one dose goes" });
    const flowLegend = el("ul", { class: "fd-flowkey" });
    const detailNode = el("div", {});
    const toggle = el("div", { class: "seg fd-toggle", role: "group", "aria-label": "Who pays for this dose" });
    let drawFlow;
    const draw = () => {
      toggle.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.id === cur)));
      drawFlow(S[cur]);
      detailNode.replaceChildren(detail(S[cur]));
    };
    for (const s of d.scenarios) toggle.append(el("button", { "data-id": s.id, onclick: () => { cur = s.id; draw(); } }, s.label));
    const link = (k, txt = "Source") => el("a", { href: d.sources[k].url, target: "_blank", rel: "noopener" }, txt);
    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, `Follow the dollar · ${d.as_of}`),
        el("h1", {}, `One infusion of ${d.drug.name}: about break-even for the hospital when traditional Medicare pays, about ${usd(round(comMid, 500))} when a commercial insurer pays`),
        el("p", { class: "deck" }, `Same drug, same dose, same list price of ${usd(u.wac.value)}. The hospital's margin on the drug depends on who pays, and on whether it buys through 340B, the federal program that lets qualifying hospitals buy drugs at a steep discount. In 2027 Medicare's new 340B rate takes about ${usd(round(ch.lost[0]))} to ${usd(round(ch.lost[1]))} per Medicare dose from those hospitals.`),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "see what one infusion is worth to a hospital under each payer, and what a 340B hospital can do about Medicare's 2027 cut.")),
      el("h2", {}, "Each price of one dose"),
      ladder(d),
      tierKey(),
      el("p", { class: "muted small" }, `List price is ${usd(u.wac.value)}. Makers net an average ${usd(u.asp.value)} from buyers outside 340B (ASP, the average sales price, reported with a two-quarter lag), after discounts, rebates and prompt-payment terms. A posted rate is the price an insurer agreed to in its contract with the hospital, which hospitals must now publish; it is not always what the hospital collects. These come from ${c.contracts} contracts (one per system, insurer and plan) covering ${c.hospitals} hospitals in two large nonprofit systems, mostly in western states: a median of ${c.p50.toFixed(1)} times ASP, and between ${c.median_range[0].toFixed(1)} and ${c.median_range[1].toFixed(1)} times under every cleaning rule we tried. The same files show traditional Medicare at ${c.medicare_check.toFixed(2)} times ASP, as the rules require.`),
      el("h2", {}, "Where the money for one dose goes"),
      toggle,
      el("div", { class: "fd-flowwrap" }, flowNode, flowLegend),
      detailNode,
      el("p", { class: "muted small" }, "The hospital buys the drug from a wholesaler, which buys it from Merck. Merck pays the wholesaler's distribution fee and any group purchasing organization (GPO) fee out of its own price; neither is public for one drug. The chart draws the middle of each cost range, and a margin range that spans zero as break-even."),
      el("h2", {}, "The 2027 choice for a 340B hospital"),
      el("p", {}, "Margin on one traditional Medicare dose:"),
      el("div", { class: "fd-choices" },
        choiceTile("2026, bought through 340B", ch.y2026, "Medicare pays ASP plus 6%"),
        choiceTile("2027, bought through 340B", ch.through, "Medicare pays ASP minus 28%"),
        choiceTile("2027, bought outside 340B", ch.outside, "Medicare pays ASP plus 6%; the hospital pays about list")),
      el("p", {}, `Either way, the 2027 rule removes about ${usd(round(ch.lost[0]))} to ${usd(round(ch.lost[1]))} per Medicare dose. Buying those doses outside 340B keeps the drug line near break-even instead of a loss, at the cost of tracking which doses went to which patients. Commercial doses keep the 340B discount.`),
      el("h2", {}, "What changes next"),
      el("ol", { class: "fd-changes" }, ...d.changes.map((x) => el("li", {}, el("span", { class: "fd-date" }, x.date), el("span", {}, x.what, " ", link(x.src))))),
      el("h2", {}, "What this leaves out"),
      el("ul", { class: "fd-out" },
        el("li", {}, "Traditional Medicare only. Medicare Advantage plans, which cover about half of Medicare patients, pay by contract. Medicaid is not shown."),
        el("li", {}, "Posted rates are not collected amounts: denials, unpaid patient balances and lesser-of-charges clauses all lower them."),
        el("li", {}, "Some insurers require the drug to come from their own specialty pharmacy (white bagging); then the hospital neither buys nor bills it."),
        el("li", {}, "Unpaid Medicare coinsurance is reimbursed only in part (65%) as bad debt."),
        el("li", {}, "Medicare's 6% add-on is meant to cover pharmacy handling; after sequestration it is closer to 4.3%. Waste, handling and 340B program costs are not subtracted. The infusion visit itself is paid separately."),
        el("li", {}, "Any hospital types the 2027 rule exempts are not modeled.")),
      el("details", { class: "panel fd-sources" }, el("summary", {}, "Where each number comes from"),
        el("ul", {},
          el("li", {}, el("strong", {}, "Published price or rule: "), "the list price (", link("wac", "Merck"), "), Medicare's rate of ASP plus 6% (", link("asp6", "CMS"), ", from the ", link("asp", "October 2026 file"), "), the 20% coinsurance (", link("coins", "Medicare.gov"), "), the 2% sequestration cut to Medicare's share (", link("seq", "explainer"), "), and the 2027 340B rate (", link("rule2027", "CMS final rule"), ")."),
          el("li", {}, el("strong", {}, "Posted rates: "), `${c.rows} commercial rates from hospital price files. A rate is kept only when its unit (per milligram or per vial) can be read one way; ${c.dropped} more were dropped as likely vial or milliliter misreads. Median under each cut: `,
            Object.entries(c.sensitivity).map(([k, v]) => `${k} ${v.toFixed(2)}x`).join("; "), "."),
          el("li", {}, el("strong", {}, "Estimates: "), `what a hospital pays for the drug. Outside 340B: from ASP plus 2.7%, what CMS's survey found hospitals paid on average across all drugs (`, link("survey", "technical report"), `), to list. In 340B: the legal ceiling price, at least 23.1% below the maker's average manufacturer price (AMP), taken to lie between ASP and list (`, link("ceiling", "statute"), `). CMS's survey average for all 340B drugs, ASP minus 33.4% (${usd(u.survey340.value)} here), is lower, but it is driven by generics and older drugs and only ${Math.round(d.survey.response_340b * 100)}% of 340B hospitals answered.`),
          el("li", {}, el("strong", {}, "Rules named, not linked: "), "HRSA's group purchasing prohibition for 340B hospitals (Policy Release 2013-1)."),
          el("li", {}, el("strong", {}, "Not public: "), "the wholesaler's fee, the GPO's admin fee and any one hospital's contract price."))));
    drawFlow = flow(flowNode, flowLegend);
    draw();
  },
};
