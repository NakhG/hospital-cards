// One-page brief for a general acute hospital: every figure the site holds on it, the questions the
// cost report cannot answer, and who to call. Printable. #/brief/<provider number>.
// Data: index.json, state/<st>.json (card), squeeze/{summary,hospitals,systems,services}.json.
import { el, getJSON, money, unitMoney, pct, signedPct, titleCase, orgName, minus, entity340b } from "../lib.js";
import { loadSqueeze } from "./squeeze-ui.js";
import { verdict, VERDICTS } from "./squeeze-math.js";

const SVC = { "06": "maintenance and repairs", "07": "plant operations and utilities", "08": "laundry and linen", "09": "housekeeping", "10": "dietary" };
const MODE = { "in-house": "run in-house", contracted: "contracted", mixed: "partly contracted" };
const CAT = { supplies: "supplies and implants", drugs: "drugs and pharmacy", blood: "blood", linen: "laundry and linen" };

export default {
  path: "brief",
  nav: null,
  async render(app, params = []) {
    const ccn = params[0];
    const [index, sq, svcAll, bench] = await Promise.all([getJSON("data/index.json"), loadSqueeze(), getJSON("data/squeeze/services.json").catch(() => ({})),
      getJSON("data/benchmark.json").catch(() => null)]);
    const bh = bench ? bench.by_ccn[ccn] : null;
    const entry = index.find((h) => h.c === ccn);
    const r = sq.byCcn.get(ccn);
    if (!entry || !r) {
      app.replaceChildren(el("p", {}, "A brief needs a current general acute hospital. ", entry ? el("a", { href: `#/${ccn}` }, "Open its card") : el("a", { href: "#/screen" }, "Find one on the screen"), "."));
      return;
    }
    const cards = await getJSON(`data/state/${entry.s}.json`).catch(() => ({}));
    const card = cards[ccn] || {};
    const S = sq.summary, d = S.defaults, x = verdict(r, d);
    const svc = svcAll[ccn] || {};
    const sys = r.sys ? sq.systems.find((s) => s.num === r.sys) : null;
    const C = S.inventory && S.inventory.cash;
    const ownDays = r.invd != null && r.gap_pct != null ? r.invd / (1 + r.gap_pct) : null;
    const stockAbove = C && r.inv && ownDays && ownDays > C.reference_days && ownDays <= C.max_days ? r.inv * (1 - C.reference_days / ownDays) : null;
    const svcAbove = Object.entries(svc).filter(([, v]) => v[2] > 0).sort((p, q) => q[1][2] - p[1][2]);

    // Where to look: one row per measure, never summed (they overlap).
    const look = [];
    if (bh) look.push(["Supply cost for what it treats", signedPct(bh.s),
      bh.sf ? `costliest quarter in ${bench.summary.years.join(" and ")} on the supply lines and on all non-salary clinical cost; about ${money(bh.sx)} above that level, an upper bound`
        + (bh.notes.includes("academic") ? "; a major teaching hospital, whose most complex care the case mix may not capture" : "") + (bh.notes.includes("public") ? "; publicly owned, and public hospitals often report costs differently" : "") + (bh.notes.includes("few_medicare") ? "; few traditional Medicare patients" : "")
        : bh.s > bench.summary.supply_level ? "high on the supply lines only, so partly how costs are booked" : `against hospitals with its service mix, size, teaching, programs, 340B status and state, ${bench.summary.year}`]);
    if (r.gp != null) look.push(["Supplies and drugs against its 25 closest peers", r.gp > 0 ? money(r.gp) : "none",
      r.sp == null ? signedPct(r.gap_pct) : `${signedPct(r.gap_pct)} combined: supplies ${signedPct(r.sp)} (${money(r.sg)}), drugs ${signedPct(r.dp)} (${money(r.dg)})`]);
    if (r.gs != null) look.push([`To the leanest quarter of ${orgName(r.sys_name)}`, money(r.gs), sys ? `system leanest quarter ${signedPct(sys.q25)} against peers` : ""]);
    if (ownDays != null) look.push(["Inventory on hand", `${Math.round(ownDays)} days`,
      `of its own supply and drug spend, against a median of ${C ? C.reference_days : "n/a"}`]);
    if (svcAbove.length) look.push(["Support services above hospitals its size, at its local wages", "per day",
      svcAbove.slice(0, 2).map(([k, v]) => `${SVC[k]} ${unitMoney(v[0])} against ${unitMoney(v[1])} (${MODE[v[3]]})`).join("; ")]);

    const pts = (v) => `${(v * 100).toFixed(1)}`;
    const g = d.revenue_growth || 0;
    const shock = [["Supply prices and tariffs, above revenue growth", r.s * (d.supply_price + d.tariff_supply - g)], ["Drug prices, above revenue growth", r.d * (d.drug_price - g)], ["Medicaid cut", r.m * d.medicaid_cut]];
    if (d.opps_340b && r.o340) shock.push([r.o340 > 0 ? "Medicare's 2027 outpatient rule" : "Medicare's 2027 outpatient rule (a gain)", r.o340 * d.opps_340b]);

    // Questions only the hospital can answer, chosen by what its figures show.
    const ask = [];
    if (r.mixed) ask.push("Supplies and drugs point in opposite directions against peers. Is some cost booked on the other line, or in a related entity?");
    if (r.sp != null && r.sp >= 0.15) ask.push(`Supplies and implants run ${signedPct(r.sp)} above peers. Which procedures and implant families drive it, and how much is price rather than volume or mix?`);
    if (r.dp != null && r.dp >= 0.15) ask.push(`Drugs run ${signedPct(r.dp)} above ${r.b340 ? "other 340B hospitals" : "peers"}. How much is outpatient infusion and oncology volume booked on the drug line?`);
    if (stockAbove && ownDays > 2 * C.reference_days) ask.push(`It holds ${Math.round(ownDays)} days of stock. Is part of it held for other sites or as a shortage buffer, and are supplies expensed on receipt or carried as inventory?`);
    const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
    if (svcAbove.length) { const [k, v] = svcAbove[0]; ask.push(`${cap(SVC[k])} runs ${unitMoney(v[0])} a patient day against ${unitMoney(v[1])} for hospitals its size and is ${MODE[v[3]]}. ${v[3] === "in-house" ? "Has it been put out to bid" : "When does the contract renew, and who sponsors it"}?`); }
    if (r.o340 != null && r.o340 > 0) ask.push(`Medicare's 2027 outpatient rule takes about ${money(r.o340)} a year by CMS's estimate. Is that in the 2027 budget?`);
    if (r.sister) ask.push(`${titleCase(r.sister.name)}, in the same system, sits at ${signedPct(r.sister.gap_pct)} against its peers. What does it buy, or use, differently?`);
    if (r.oi != null && r.oi < 0) ask.push("It is already below zero on patient care. Which service lines carry the loss, and what other income covers it?");


    const tbl = (head, rows) => el("div", { class: "tablewrap" }, el("table", { class: "sq-table brief-t" },
      el("thead", {}, el("tr", {}, ...head.map(([h, num]) => el("th", { class: num ? "num" : null }, h)))),
      el("tbody", {}, ...rows)));

    app.replaceChildren(
      el("div", { class: "brief" },
        el("div", { class: "brief-bar noprint" }, el("a", { href: `#/${ccn}` }, "← Full card"),
          el("button", { type: "button", class: "pill", onclick: () => window.print() }, "Print or save as PDF")),
        el("p", { class: "eyebrow" }, `Brief · ${r.year} Medicare cost report · provider ${ccn}`),
        el("h1", {}, titleCase(r.name)),
        el("p", { class: "facts" }, `${titleCase(r.city || "")}, ${r.state} · ${r.beds ? Math.round(r.beds) + " beds" : "beds n/a"}`,
          r.cmi ? ` · case mix ${r.cmi.toFixed(2)}` : "", r.sys_name ? ` · ${orgName(r.sys_name)}` : " · no home office on the cost report",
          ` · net patient revenue ${money(r.npr)} · margin on patient care ${r.npr ? pct(r.oi / r.npr, 1) : "n/a"}`),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "prepare for a first conversation: what the public record shows, and what to ask."),
        r.npr && r.oi / r.npr < -0.5 ? el("p", { class: "notice" }, `Read with care: the cost report shows a margin on patient care of ${minus(pct(r.oi / r.npr))}. Hospitals run by a county, a state or a university often book public funding outside patient revenue, and some reports are filed in unusual ways. Ask how the hospital is funded and how the report was prepared before relying on the rest.`) : null,

        el("h2", {}, "Where to look"),
        look.length ? tbl([["Measure"], ["A year", 1], ["Detail"]], look.map(([a, b, c]) => el("tr", {}, el("td", {}, a), el("td", { class: "num strong" }, b), el("td", { class: "small" }, c))))
          : el("p", {}, "Its spending could not be benchmarked this year."),
        el("p", { class: "muted small" }, "Each row is measured a different way and they overlap, so they are not added together. Gaps are where to look, not proof of waste."),

        el("h2", {}, "One year of these pressures, at the default assumptions (the Medicaid cut is illustrative)"),
        x.v === "incomplete" ? el("p", {}, "Missing figures; the stress test cannot be sized.") :
          el("div", {},
            tbl([["Pressure"], ["A year", 1], ["Margin points", 1]], [
              ...shock.map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", { class: "num" }, money(-v)), el("td", { class: "num" }, pts(-v / r.npr)))),
              el("tr", { class: "strong" }, el("td", {}, d.other_income ? "Total margin, as filed to after" : "Margin on patient care, as filed to after"), el("td", { class: "num" }, `${money(x.base)} to ${money(x.after)}`),
                el("td", { class: "num" }, `${pts(x.base / r.npr)} to ${pts(x.after / r.npr)}`)),
              r.dc != null ? el("tr", {}, el("td", {}, "Cash on hand"), el("td", { class: "num" }, `${r.dc} days`), el("td", {}, "")) : null]),
            el("p", {}, el("strong", {}, VERDICTS[x.v].label), ". ", )),
        r.b340 ? el("p", { class: "small" }, `In 340B as ${entity340b(r.b340t)}${r.b340y ? ` since ${r.b340y}` : ""}, ${r.cp} contract pharmacies${r.cpp != null && r.cp ? `, ${pct(r.cpp)} owned by an insurer or its PBM` : ""}.`) : null,

        el("h2", {}, "Questions the cost report cannot answer"),
        ask.length ? el("ol", { class: "brief-q" }, ...ask.map((q) => el("li", {}, q))) : el("p", {}, "Nothing in its figures stands out against peers."),

        r.sister ? el("h2", {}, "A sister hospital to compare with") : null,
        r.sister ? el("p", {}, `${titleCase(r.sister.name)}, the hospital in ${orgName(r.sys_name)} nearest its leanest quarter (${signedPct(r.sister.gap_pct)} against peers). Its cost report may book supplies differently, so compare how before comparing how much.`) : null,

        el("p", { class: "muted small brief-foot" },
          `Figures as filed on the hospital's ${r.year} Medicare cost report (CMS form 2552-10), with HRSA 340B data and CMS's 2027 outpatient rule impact file. `,
          `Assumptions: supply prices +${pct(d.supply_price)}, drug prices +${pct(d.drug_price)}, Medicaid ${pct(-d.medicaid_cut)}, tariffs ${pct(d.tariff_supply)}. A stress test, not a forecast. `,
          `Hospital Supply Spending, nakhg.github.io/hospital-cards/#/brief/${ccn}`)));
  },
};
