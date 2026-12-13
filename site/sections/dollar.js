// Follow the dollar: one dose of one drug, priced each way the payment system prices it, and the hospital's margin on it.
// Data: data/dollar/keytruda.json from export/export_dollar.py. Each amount carries a tier (measured, estimate,
// not public). What a hospital pays for the drug is never public, so costs and margins are ranges; the flow chart
// draws the middle of each range and the text gives both ends.
import { el, getJSON, chart, css, isNarrow } from "../lib.js";
import { renderAblation } from "./ablation.js";
import { renderJoint } from "./joint.js";

// Two stories share the route: #/dollar (one drug dose) and #/dollar/ablation (one device-heavy procedure).
const switcher = (cur) => el("nav", { class: "fd-stories", "aria-label": "Stories" },
  el("a", { href: "#/dollar", "aria-current": cur === "drug" ? "page" : null }, "One Keytruda dose"),
  el("a", { href: "#/dollar/ablation", "aria-current": cur === "ablation" ? "page" : null }, "One heart ablation"),
  el("a", { href: "#/dollar/joint", "aria-current": cur === "joint" ? "page" : null }, "One knee replacement"));

const usd = (v) => `${v < 0 ? "−" : ""}$${Math.abs(Math.round(v)).toLocaleString()}`;
const signed = (v) => `${v > 0 ? "+" : ""}${usd(v)}`;
const round = (v, to = 100) => Math.round(v / to) * to;
const span = (r) => (Math.round(r.low) === Math.round(r.high) ? signed(r.low) : `${signed(r.low)} to ${signed(r.high)}`);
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
      el("strong", { class: loss ? "loss" : "" }, mixed ? `thin, roughly break-even (${span(m)})` : span(m)), " per dose."),
    el("p", { class: "fd-cap" }, [`Paid to the hospital for the drug: ${usd(s.received)}`, ...s.inflow.map((f) => `${f.label}: ${usd(f.value)}`),
      s.withheld ? `held back by Medicare's 2% across-the-board cut (sequestration), which applies to Medicare's share only: ${usd(s.withheld)}` : null,
      `Cost of the drug: ${s.buy.low === s.buy.high ? `about ${usd(s.buy.low)}` : `${usd(s.buy.low)} to ${usd(s.buy.high)}`}`].filter(Boolean).join(" · ")),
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
  async render(app, params = []) {
    if (params[0] === "ablation") return renderAblation(app, switcher("ablation"));
    if (params[0] === "joint") return renderJoint(app, switcher("joint"));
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
    const SHORT = { medicare: "Medicare", commercial: "Commercial", medicare340: "340B · Medicare 2026", medicare340_2027: "340B · Medicare 2027, in 340B",
      medicare340_2027_out: "340B · Medicare 2027, outside", commercial340: "340B · Commercial" };
    for (const s of d.scenarios) toggle.append(el("button", { "data-id": s.id, "aria-label": s.label, onclick: () => { cur = s.id; draw(); } },
      el("span", { class: "fd-lg" }, s.label), el("span", { class: "fd-sm", "aria-hidden": "true" }, SHORT[s.id] || s.label)));
    const link = (k, txt = "Source") => el("a", { href: d.sources[k].url, target: "_blank", rel: "noopener" }, txt);
    app.replaceChildren(
      switcher("drug"),
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, `Follow the dollar · ${d.as_of}`),
        el("h1", {}, `One 200 mg infusion of ${d.drug.name}: roughly break-even for the hospital when traditional Medicare pays, about ${usd(round(comMid, 500))} at the median posted commercial rate in two hospital systems`),
        el("p", { class: "deck" }, `Keytruda is Merck's immunotherapy for lung cancer, melanoma and more than a dozen other cancers, often given in a hospital's infusion center every three weeks (or every six weeks at double the dose), and the drug traditional Medicare's Part B spends the most on. Same drug, same dose, same list price of ${usd(u.wac.value)}. The hospital's margin on the drug depends on who pays, and on whether it buys through 340B, the federal program that lets qualifying hospitals buy drugs at a steep discount. From 2027, a 340B hospital that changes nothing is paid ${usd(round(ch.stay_loss))} less per traditional Medicare dose, and likely loses money on it, since Keytruda's 340B ceiling price probably sits above the ASP minus 28% Medicare will pay.`),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "see what one infusion is worth to a hospital under each payer, and what a 340B hospital can do about Medicare's 2027 cut.")),
      el("p", { class: "muted small" }, "Terms used below. ASP (average sales price): what the maker nets on average from buyers outside 340B, after discounts. CMS: the federal agency that runs Medicare. Coinsurance: the patient's share of Medicare's rate, 20%, often paid by a supplemental plan."),
      el("h2", {}, "Each price of one dose"),
      ladder(d),
      tierKey(),
      el("p", { class: "muted small" }, `List price is ${usd(u.wac.value)}. Makers net an average ${usd(u.asp.value)} from buyers outside 340B (ASP, the average sales price, reported with a two-quarter lag), after discounts, rebates and prompt-payment terms. A posted rate is the price an insurer agreed to in its contract with the hospital, which hospitals must now publish; it is not always what the hospital collects. These come from ${c.contracts} contracts (one per system, insurer and plan) covering ${c.hospitals} hospitals in two large nonprofit systems, mostly in western states: a median of ${c.p50.toFixed(1)} times ASP, and between ${c.median_range[0].toFixed(1)} and ${c.median_range[1].toFixed(1)} times under every cut we tried. Contracts count equally, not by how many doses they pay for. Medicare Advantage plans' contracts in the same files have a median of ${c.ma_check.toFixed(2)} times ASP, near traditional Medicare's 1.06, which fits a correct reading of the rates posted per billing unit.`),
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
      el("p", {}, `A 340B hospital that keeps buying through 340B is paid ${usd(round(ch.stay_loss))} less per traditional Medicare dose, all of its old margin and more. Buying its Medicare doses outside 340B instead gives up ${usd(round(ch.lost[0]))} to ${usd(round(ch.lost[1]))} of the 2026 margin but loses ${usd(round(ch.advantage[0]))} to ${usd(round(ch.advantage[1]))} less per dose than staying.`),
      el("p", {}, el("strong", {}, "The number to check: "), `staying in 340B for Medicare doses only pays if the hospital's 340B price for Keytruda is below about ${usd(round(ch.breakeven[0]))} to ${usd(round(ch.breakeven[1]))}, roughly a third under list. A 340B hospital can read its own ceiling price in HRSA's pricing system. An inflation penalty would lower the ceiling toward that line, but since ${d.inflation.since} Keytruda's ASP has risen ${Math.round(d.inflation.asp_growth * 100)}%, slower than consumer prices (${Math.round(d.inflation.cpi_growth * 100)}%, `, link("cpi", "BLS"), `), so any penalty would come only from increases between launch in 2014 and ${d.inflation.since}, which these files do not cover. 2027 figures use late-2026 prices; a list increase in January would deepen both 2027 losses before Medicare's rate catches up.`),
      el("p", {}, "In practice the choice is a setting, not a new way of buying. Many 340B hospitals stock one supply and let split-billing software decide, dose by dose after the fact, which account replaces it: 340B, GPO or WAC (list price). Buying Medicare doses outside 340B means routing them to the WAC account and billing them with the new ND modifier instead of JG, the modifier that marks a 340B dose. The cost is the lost spread, plus keeping the accounts clean enough for an audit."),
      el("p", { class: "muted small" }, "These are gross figures. To keep total spending level, the rule raises payment for other outpatient services by an estimated 7.5% at every hospital paid under the outpatient system. Separately, from 2027 nearly all of those hospitals (all but ones enrolled after January 2018) take a 2% cut on non-drug payments, up from 0.5%, to recoup the 2018 to 2022 remedy. A 340B hospital's net loss depends on how much else it bills. Rural sole community hospitals, children's hospitals and cancer hospitals exempt from the payment system keep ASP plus 6% on all drugs. Among the hospitals left, disproportionate share hospitals cannot buy outpatient drugs for their registered sites through a GPO, so they pay about list price on a non-340B account and face the trade shown here; other 340B hospitals, such as rural referral centers, can buy outside 340B through a GPO, nearer ASP, and lose less by doing so. Keytruda also holds an FDA orphan designation, and the 340B law leaves orphan drugs out of the program at rural referral centers and sole community hospitals, so many of them may not buy it through 340B at all."),
      el("h2", {}, "What each side does next"),
      el("ul", { class: "fd-out" },
        el("li", {}, el("strong", {}, "The hospital: "), `flips one setting so traditional Medicare doses are bought on the non-340B account and billed with the ND modifier, checks its Keytruda ceiling price against the break-even line above, and leans harder on its commercial contracts, where buying through 340B still saves about ${usd(round(ch.lost[0]))} to ${usd(round(ch.lost[1]))} a dose; the 2027 rule does not touch commercial payment. Watch for insurers that pay less on claims marked 340B.`),
        el("li", {}, el("strong", {}, "Merck and the wholesaler: "), `every Medicare dose that moves out of 340B is sold at about list instead of the ceiling price, roughly ${usd(round(ch.lost[0]))} to ${usd(round(ch.lost[1]))} more per dose, before the wholesaler's fee. Sales at 340B prices are left out of ASP, so more full-price sales can nudge ASP, and Medicare's payment, up slightly two quarters later.`),
        el("li", {}, el("strong", {}, "The patient: "), `keeps getting the drug. A hospital buying outside 340B still roughly covers its cost, so nothing here gives it a reason to stop. The patient's share barely moves: Medicare's 20% coinsurance for one outpatient service is capped at the hospital inpatient deductible ($1,736 in 2026, updated each year), so a dose costs the patient (or their supplemental plan) $1,736 at most hospitals and about ${usd(round(S.medicare340_2027.inflow[1].value))} at one that keeps buying through 340B. What shrinks is the spread many 340B hospitals say pays for charity care and other services.`)),
      el("h2", {}, "What changes next"),
      el("ol", { class: "fd-changes" }, ...d.changes.map((x) => el("li", {}, el("span", { class: "fd-date" }, x.date), el("span", {}, x.what, " ", link(x.src))))),
      el("h2", {}, "What this leaves out"),
      el("ul", { class: "fd-out" },
        el("li", {}, "Traditional Medicare only. Medicare Advantage plans, which cover about half of Medicare patients, pay by contract. Medicaid is not shown."),
        el("li", {}, "Posted rates are not collected amounts: denials, unpaid patient balances and lesser-of-charges clauses all lower them."),
        el("li", {}, "Some insurers require the drug to come from their own specialty pharmacy (white bagging); then the hospital neither buys nor bills it."),
        el("li", {}, "Unpaid Medicare coinsurance is reimbursed only in part (65%) as bad debt."),
        el("li", {}, "Medicare's 6% add-on is meant to cover pharmacy handling; after sequestration it is closer to 4.3%. Waste, handling and 340B program costs are not subtracted. The infusion visit itself is paid separately."),
        el("li", {}, "No blended figure across payers: a large share of Keytruda doses are paid by Medicare, traditional or Advantage, so the commercial margin is not the average dose. A 400 mg dose every six weeks doubles each figure.")),
      el("details", { class: "panel fd-sources" }, el("summary", {}, "Where each number comes from"),
        el("ul", {},
          el("li", {}, el("strong", {}, "Published price or rule: "), "the list price (", link("wac", "Merck"), "), Medicare's rate of ASP plus 6% (", link("asp6", "CMS"), ", from the ", link("asp", "October 2026 file"), "), the 20% coinsurance (", link("coins", "Medicare.gov"), "), capped at the inpatient deductible, $1,736 in 2026 (", link("cap", "Addendum B"), "), the 2% sequestration cut to Medicare's share (", link("seq", "explainer"), "), and the 2027 340B rate, exemptions and modifiers (", link("rule2027", "CMS fact sheet"), ", ", link("fr2027", "final rule"), ")."),
          el("li", {}, el("strong", {}, "Posted rates: "), `${c.rows} commercial rates from hospital price files. A rate is kept only when its unit (per milligram or per vial) can be read one way; ${c.dropped} more were dropped as likely vial or milliliter misreads. Median under each cut: `,
            Object.entries(c.sensitivity).map(([k, v]) => `${k} ${v.toFixed(2)}x`).join("; "), "."),
          el("li", {}, el("strong", {}, "Estimates: "), `what a hospital pays for the drug. Outside 340B: from ASP to list. CMS's survey found hospitals outside 340B paid ASP plus 2.7% on average across all drugs (`, link("survey", "technical report"), `). Bought outside 340B by a hospital barred from GPOs: list, less up to an assumed 2% for prompt payment. In 340B: the legal ceiling price, at least 23.1% below the maker's average manufacturer price (AMP), taken to lie between ASP and list (`, link("ceiling", "statute"), `). CMS's survey average for all 340B drugs, ASP minus 33.4% (${usd(u.survey340.value)} here), is lower. CMS's own calculation puts the average 340B ceiling price at ASP minus 28%; Keytruda's is likely higher because its discount is probably near the legal minimum. Only ${Math.round(d.survey.response_340b * 100)}% of 340B hospitals answered.`),
          el("li", {}, el("strong", {}, "Group purchasing ban: "), "42 U.S.C. 256b(a)(4)(L)(iii) and (M), for disproportionate share, children's and free-standing cancer hospitals (", link("ceiling", "statute"), ")."),
          el("li", {}, el("strong", {}, "Not public: "), "the wholesaler's fee, the GPO's admin fee and any one hospital's contract price."))));
    drawFlow = flow(flowNode, flowLegend);
    draw();
  },
};
