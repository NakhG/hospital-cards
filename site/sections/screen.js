// Screen: every current general acute hospital under the squeeze scenario, filterable, with CSV.
// Data: site/data/squeeze/{hospitals,summary}.json from export/export_squeeze.py.
import { el, money, pct, signedPct, titleCase, orgName, scenario } from "../lib.js";
import { loadSqueeze, sliders, PRESSURES } from "./squeeze-ui.js";
import { verdict, VERDICTS } from "./squeeze-math.js";

const SHOW = 150;
// Starting lists, each a set of filters. #/screen/<key> opens one.
const PRESETS = {
  below_gap: { label: "Below zero already, flagged on supplies", f: { v: "below_gap", sort: "gap" } },
  covers: { label: "Flagged on supplies, where closing part of it would cover the hit", f: { v: "covers", sort: "gap" } },
  drugs340: { label: "In 340B, costliest quarter on drugs two years running", f: { b340: "y", df: "y", sort: "gap" } },
};
const SORTS = {
  exposure: ["Exposure, dollars", (o) => o.x.shock ?? -Infinity],
  points: ["Exposure, margin points", (o) => (o.x.shock == null ? -Infinity : o.x.shock / o.r.npr)],
  gap: ["Gap above peers", (o) => o.r.gp ?? -Infinity],
  sys: ["Gap to system leanest quarter", (o) => o.r.gs ?? -Infinity],
  after: ["Margin after, lowest first", (o) => (o.x.after == null ? -Infinity : -o.x.after / o.r.npr)],
};

export default {
  path: "screen",
  nav: null,
  async render(app, params = []) {
    const { summary, rows } = await loadSqueeze();
    const states = [...new Set(rows.map((r) => r.state))].sort();
    const preset = PRESETS[params[0]];
    const f = { state: "", own: "", b340: "", cpb: "", beds: 0, mcd: 0, v: "", smin: 0, dmin: 0, oth: "", sort: "exposure", ...(preset ? preset.f : {}) };
    const sel = (key, opts, label) => el("label", { class: "fl" }, el("span", {}, label),
      el("select", { onchange: (e) => { f[key] = e.target.value; paint(); } },
        ...opts.map(([v, t]) => el("option", { value: v, selected: String(f[key]) === String(v) || null }, t))));
    const filters = el("div", { class: "filters panel" },
      sel("state", [["", "All states"], ...states.map((s) => [s, s])], "State"),
      sel("own", [["", "All"], ["sys", "In a system"], ["alone", "Standalone"]], "Ownership"),
      sel("b340", [["", "All"], ["y", "In 340B"], ["n", "Not in 340B"]], "340B"),
      sel("cpb", [["", "Any"], ["0", "None"], ["1", "1 to 9"], ["10", "10 or more"]], "340B contract pharmacies"),
      sel("beds", [[0, "Any"], [100, "100+"], [250, "250+"], [500, "500+"]], "Beds"),
      sel("mcd", [[0, "Any"], [0.1, "10%+"], [0.2, "20%+"]], "Medicaid share of revenue"),
      sel("smin", [[0, "Any"], [0.15, "15%+ above"], [0.3, "30%+ above"]], "Supplies against peers"),
      sel("dmin", [[0, "Any"], [0.15, "15%+ above"], [0.3, "30%+ above"]], "Drugs against peers"),
      sel("oth", [["", "Any"], ["neg", "Below zero even with it"]], "Other income"),
      sel("v", [["", "All"], ...Object.entries(VERDICTS).map(([k, x]) => [k, x.label])], "Verdict"),
      sel("sort", Object.entries(SORTS).map(([k, x]) => [k, x[0]]), "Sort by"));
    const count = el("p", { class: "muted small" });
    const body = el("tbody");
    let current = [];
    const csv = el("button", { type: "button", class: "pill", onclick: () => download(current) }, "Download CSV");

    function paint() {
      const a = scenario.values;
      current = rows.map((r) => ({ r, x: verdict(r, a) })).filter(({ r, x }) =>
        (!f.state || r.state === f.state) &&
        (!f.own || (f.own === "sys") === !!r.sys) &&
        (!f.b340 || (f.b340 === "y") === r.b340) &&
        (!f.cpb || (r.cp != null && (f.cpb === "0" ? r.cp === 0 : f.cpb === "1" ? r.cp >= 1 && r.cp <= 9 : r.cp >= 10))) &&
        (!+f.beds || (r.beds || 0) >= +f.beds) &&
        (!+f.mcd || (r.m != null && r.npr > 0 && r.m / r.npr >= +f.mcd)) &&
        (!+f.smin || (r.sp != null && r.sp >= +f.smin)) &&
        (!+f.dmin || (r.dp != null && r.dp >= +f.dmin)) &&
        (!f.df || r.df) &&
        (!f.oth || (r.oi != null && r.ot != null && r.oi + r.ot < 0)) &&
        (!f.v || x.v === f.v));
      const key = SORTS[f.sort][1];
      current.sort((p, q) => key(q) - key(p) || p.r.ccn.localeCompare(q.r.ccn));
      count.textContent = `${current.length.toLocaleString()} hospitals match${current.length > SHOW ? `; showing the first ${SHOW}. The CSV has all of them.` : "."}`;
      body.replaceChildren(...current.slice(0, SHOW).map(({ r, x }) => el("tr", {},
        el("td", {}, el("a", { href: `#/${r.ccn}` }, titleCase(r.name)), " ", el("a", { class: "meta", href: `#/brief/${r.ccn}`, title: "One-page brief" }, "brief"), el("div", { class: "meta" },
          `${titleCase(r.city || "")}, ${r.state} · ${r.beds ?? "?"} beds${r.b340 ? ` · 340B (${r.b340t}), ${r.cp} contract pharmacies${r.cpp != null && r.cp ? `, ${Math.round(r.cpp * 100)}% insurer or PBM owned` : ""}` : ""}`,
          r.sys ? [" · ", el("a", { href: `#/systems/${r.sys}` }, orgName(r.sys_name))] : "")),
        el("td", { class: "num" }, r.m == null || !r.npr ? "n/a" : pct(r.m / r.npr)),
        el("td", { class: "num" }, x.shock == null ? "n/a" : money(x.shock)),
        el("td", { class: "num" }, x.after == null ? "n/a" : `${pct(r.oi / r.npr, 1)} to ${pct(x.after / r.npr, 1)}`),
        el("td", { class: "num strong" }, r.gp == null ? "n/a" : money(r.gp),
          r.sp == null ? null : el("div", { class: "meta" }, `supplies ${signedPct(r.sp)}, drugs ${signedPct(r.dp)}`)),
        el("td", { class: "num" }, r.gs == null ? "n/a" : money(r.gs)),
        el("td", {}, el("span", { class: "vtag " + x.v }, VERDICTS[x.v].label)))));
    }

    function download(list) {
      const a = scenario.values;
      const cols = ["ccn", "name", "city", "state", "beds", "system", "in_340b", "entity_type_340b", "contract_pharmacies_340b", "contract_pharmacies_insurer_pbm_share", "net_patient_revenue", "operating_income",
        "medicaid_net_revenue", "exposure", "operating_income_after", "gap_above_peers", "gap_pct_vs_peers", "gap_to_system_best_quartile", "verdict"];
      const q = (v) => (v == null ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
      const lines = [cols.join(","), ...list.map(({ r, x }) => [r.ccn, r.name, r.city, r.state, r.beds, r.sys_name, r.b340, r.b340t, r.cp, r.cpp, r.npr, r.oi, r.m,
        x.shock == null ? null : Math.round(x.shock), x.after == null ? null : Math.round(x.after), r.gp, r.gap_pct, r.gs, VERDICTS[x.v].label].map(q).join(","))];
      const note = `# Assumptions: ${Object.entries(a).map(([k, v]) => `${k}=${v}`).join("; ")}. ${summary.data_year} cost reports, as filed. Stress test, not a forecast.`;
      const blob = new Blob([note + "\n" + lines.join("\n") + "\n"], { type: "text/csv" });
      const link = el("a", { href: URL.createObjectURL(blob), download: "hospital-squeeze-screen.csv" });
      document.body.append(link); link.click(); link.remove();
    }

    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, el("a", { href: "#/hospitals" }, "Hospitals"), " · Screen"),
        el("h1", {}, preset ? preset.label : "Every general acute hospital, ranked by how much rising supply costs and Medicaid cuts would take from its margin"),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "build a target list: filter by state, ownership, 340B, size or Medicaid share, sort by exposure or gap, and download it."),
        el("p", { class: "lede" }, `${PRESSURES} Exposure is what those pressures, at the sizes set below, would take out of each hospital's margin (total margin unless switched to patient care) on its ${summary.data_year} cost report, beyond revenue growth. `,
          "Gap above peers is supply and drug spend above the 25 most comparable hospitals, split into supplies and drugs underneath; gap to system leanest quarter is the same against its own sister hospitals. The two overlap. Gaps are where to look, not proof of waste.")),
      el("div", { class: "presets" }, el("span", { class: "muted small" }, "Start from: "),
        ...Object.entries(PRESETS).map(([k, x]) => el("a", { class: "pill" + (params[0] === k ? " on" : ""), href: `#/screen/${k}` }, x.label)),
        params[0] ? el("a", { class: "pill", href: "#/screen" }, "Clear") : null),
      sliders(summary, paint, { compact: true }),
      filters,
      el("div", { class: "screenbar" }, count, csv),
      el("div", { class: "tablewrap panel" }, el("table", { class: "sq-table" },
        el("thead", {}, el("tr", {}, el("th", {}, "Hospital"), el("th", { class: "num" }, "Medicaid share"), el("th", { class: "num" }, "Exposure, a year"),
          el("th", { class: "num" }, "Margin before to after"), el("th", { class: "num" }, "Gap above peers"), el("th", { class: "num" }, "To system leanest quarter"), el("th", {}, "Verdict"))),
        body)),
      el("p", { class: "muted small" }, "340B participation, entity type and active contract pharmacies come from HRSA's covered entity daily export. Gaps are where to look, not proof of waste."));
    paint();
  },
};
