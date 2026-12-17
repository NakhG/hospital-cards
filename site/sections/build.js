// How it's built: the pipeline behind every number on the site, described from its own build artifacts
// (data/architecture.json, written by export/export_architecture.py from dbt's manifest and run results,
// the Ossie metric files and the source log), and a design for the same architecture on private supply chain data.
import { el, getJSON, chart, css } from "../lib.js";

const REPO = "https://github.com/NakhG/hospital-cards";
const gb = (b) => `${(b / 1e9).toFixed(1)} GB`;

const RULES = [
  "Every figure is as a hospital filed it. Nothing is corrected or imputed; filings outside a plausible range are left out and the page says how many.",
  "Raw worksheet cells are reconciled against the totals CMS publishes before any model uses them.",
  "Peers are matched on what a hospital cannot easily change. The spending being compared never enters the match.",
  "Each claim on the site has a probe that tries to break it, and the result is written up with its numbers before the claim is published.",
  "Two ways of grouping hospitals (cost report home office, AHRQ's independent system list) must give the same answer before a system finding is stated.",
  "Balance-sheet signals count only where no parent books payables for the hospital, and the rule is keyed on an identifier, never a name.",
];

// The private-data design: each layer, and what in the public build it extends.
const LAYERS = [
  ["Data", "Purchase order and invoice lines, the item master, contract price files and tier rules, accounts payable, inventory by par location, case-level supply use from the operating room and cath lab, the charge master, 340B split-billing records and payer remittances.",
    "Cost report lines become items: the same cell-map discipline (every field traced to its source column) applied to an ERP and a materials management system."],
  ["Semantic layer", "One governed definition each for price per unit, use per case by procedure and physician, contract compliance, price leakage (paid against contract), days on hand by location and cash tied up in stock.",
    "The Ossie metric files, at daily grain instead of yearly."],
  ["Monitoring", "Nightly control limits for every hospital, item family and procedure against its peer band. Alerts when a line drifts out of band, a contract tier is missed, an invoice price departs from contract, distributor backorders or FDA shortage notices touch items in use, or a recall matches stock on the shelf by device identifier.",
    "The peer benchmark and the inventory measure, run continuously instead of once a year."],
  ["Root cause agents", "An alert opens an investigation. An agent with read-only tools (SQL on the warehouse, contract documents, recall and shortage feeds, case logs) splits the variance into price, quantity and mix, then tests explanations in a fixed order: contract or tier change, a new physician preference, substitution during a backorder, a booking or coding shift. It writes a short memo with the queries behind each statement and how sure it is, and routes it to the category manager.",
    "The probes: each finding already has a script that tries to break it. The agent drafts; the deterministic checks decide."],
  ["Guardrails", "Every number in an agent's memo is re-run by a deterministic query before anyone sees it, the way the browser re-runs the stress test against the export. Agents read and never write to source systems. Every run is logged with its inputs, so an investigation can be replayed. Confirmed and rejected explanations become test cases that the next version of the agent is scored on.",
    "The parity check, the probe write-ups and the least-privilege rules already in this repository."],
  ["Less deterministic work", "Negotiation preparation (peer price evidence for a supplier meeting), regulatory watch (a new Federal Register rule drafted into a stress test lever, then reviewed), and acquisition diligence (supply gap, cash in stock and post-sale warning signs for a target, assembled in days).",
    "The 340B rule lever, the buyers screen and the inventory cash figure, each built by hand here."],
];


// A left-to-right flow of labelled steps that wraps on narrow screens; loop marks a design whose last step feeds back.
function chain(steps, loop = false) {
  const kids = [];
  steps.forEach(([name, sub], i) => {
    if (i) kids.push(el("span", { class: "arrow", "aria-hidden": "true" }, "→"));
    kids.push(el("div", { class: "node" + (loop ? " design" : "") }, el("strong", {}, name), el("span", {}, sub)));
  });
  return el("div", { class: "chainwrap" }, el("div", { class: "chain", role: "list" }, ...kids),
    loop ? el("p", { class: "muted small" }, "Confirmed and rejected explanations return to the agents as test cases, so the loop improves with use.") : null);
}

const ORDER = ["Raw files", "Seeds", "Staging", "Intermediate", "Marts", "Export", "Site data"];
const LAYER_NOTE = {
  "Raw files": "public downloads by folder, plus price-file rows parsed by a probe", Seeds: "hand-kept lookup tables", Staging: "one cleaned table per file",
  Intermediate: "joins and derived fields", Marts: "tables the site reads", Export: "scripts that write the site's JSON", "Site data": "files the pages load",
};
const short = (id) => id.replace(/^raw\//, "").replace(/^site: /, "").replace(/ \((runs a probe|probe)\)$/, "");

function tile(value, label, sub) {
  return el("div", { class: "ab-tile" }, el("strong", {}, value), el("span", {}, label), sub ? el("em", {}, sub) : null);
}

// Lineage: every raw folder, model, export and site file that feeds a page, as a flow from left to right.
function lineage(a, node, readout, picker) {
  const color = { "Raw files": css("--muted"), Seeds: "#8a94a8", Staging: "#8fa6ff", Intermediate: "#5a7cff", Marts: css("--accent"),
    Export: "#ff9a5f", "Site data": css("--twin") };
  const up = new Map();
  for (const [s, t] of a.graph.edges) { if (!up.has(t)) up.set(t, []); up.get(t).push(s); }
  const ancestors = (n) => { const seen = new Set([n]), st = [n]; while (st.length) for (const p of up.get(st.pop()) || []) if (!seen.has(p)) { seen.add(p); st.push(p); } return seen; };
  // Columns: warehouse nodes by longest path from a source; every export one column right of the deepest table, site files after.
  const layerOf = Object.fromEntries(a.graph.nodes.map((n) => [n.id, n.layer]));
  const depth = {};
  const wh = (n) => !["Export", "Site data"].includes(layerOf[n]);
  const d = (n) => (n in depth ? depth[n] : (depth[n] = Math.max(0, ...(up.get(n) || []).filter(wh).map((p) => d(p) + 1))));
  a.graph.nodes.filter((n) => wh(n.id)).forEach((n) => d(n.id));
  const D = Math.max(...Object.values(depth));
  for (const n of a.graph.nodes) if (!wh(n.id)) depth[n.id] = n.layer === "Export" ? D + 1 : D + 2;
  const c = chart(node);
  const draw = (on) => c.setOption({
    tooltip: { trigger: "item", formatter: (p) => (p.dataType === "edge" ? `${short(p.data.source)} → ${short(p.data.target)}` : `<b>${short(p.name)}</b><br>${p.data.layer}`) },
    series: [{
      type: "sankey", left: 8, right: 140, top: 8, bottom: 8, nodeWidth: 9, nodeGap: 5, draggable: false, layoutIterations: 64,
      emphasis: { focus: "trace" },
      label: { fontSize: 11, color: css("--ink"), formatter: (p) => short(p.name), width: 132, overflow: "truncate" },
      lineStyle: { color: "gradient", curveness: 0.5 },
      data: a.graph.nodes.map((n) => ({ name: n.id, layer: n.layer, depth: depth[n.id], itemStyle: { color: color[n.layer], opacity: !on || on.has(n.id) ? 1 : 0.15 },
        label: { opacity: !on || on.has(n.id) ? 1 : 0.25 } })),
      links: a.graph.edges.map(([s, t]) => ({ source: s, target: t, value: 1, lineStyle: { opacity: !on ? 0.22 : on.has(s) && on.has(t) ? 0.55 : 0.03 } })),
    }],
  }, { replaceMerge: ["series"] });
  const pick = (h) => {
    picker.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.node === (h && h.node))));
    if (!h) { draw(null); readout.replaceChildren(el("p", { class: "muted small" }, "Pick a headline to light up every file and table it is built from.")); return; }
    const on = ancestors(h.node);
    draw(on);
    const models = [...on].filter((n) => ["Staging", "Intermediate", "Marts", "Seeds"].includes(a.graph.nodes.find((x) => x.id === n)?.layer));
    readout.replaceChildren(el("p", {}, el("strong", {}, h.label), ": ",
      models.length ? `${models.length} tables in the warehouse, ` : "no warehouse tables (computed in its export script), ",
      `${h.raw.length} raw source folder${h.raw.length === 1 ? "" : "s"} (${h.raw.map((r) => r.slice(4)).join(", ")}).`));
  };
  picker.append(el("button", { "data-node": "", onclick: () => pick(null) }, "Everything"),
    ...a.headlines.map((h) => el("button", { "data-node": h.node, onclick: () => pick(h) }, h.label.split(":")[0])));
  c.on("click", (p) => { if (p.dataType === "node" && p.data.layer === "Site data") pick(a.headlines.find((h) => h.node === p.name) || { node: p.name, label: short(p.name), raw: [...ancestors(p.name)].filter((x) => x.startsWith("raw/")) }); });
  pick(null);
}

// The pitch: what the same architecture would do with a health system's own data.
const DESIGN = (n) => el("section", { id: "design" },
  el("h2", {}, `${n} · With a health system's own data, AI drafts and queries re-check: a design`),
  el("p", { class: "muted small" }, "Not built. Public data stops at what each hospital spends per line of its cost report. This is what the same architecture would do with item-level data, layer by layer, and which piece of the public build each layer extends."),
  chain([["Item-level data", "POs, invoices, contracts, stock, cases"], ["One metric layer", "governed definitions"], ["Nightly monitoring", "peer bands, leakage, shortages"],
    ["Root cause agents", "read-only, fixed order of tests"], ["Deterministic re-check", "every number re-run"], ["A person decides", "category manager, CFO"]], true),
  el("div", { class: "layers" }, ...LAYERS.map(([name, text, from]) => el("section", { class: "panel case" },
    el("p", { class: "eyebrow" }, name),
    el("p", {}, text),
    el("p", { class: "muted small" }, "Extends: ", from)))),
  el("p", {}, "The point of the design is the order of trust. Deterministic pipelines and tests establish the facts, monitoring decides where to look, agents do the open-ended work of explaining a change, and every claim an agent makes is checked by the same deterministic layer before a person acts on it."),
  el("p", {}, "The tables the data layer needs, from ERP invoice lines to Epic's implant log and distributor chargebacks, and the joins between them, are laid out with sample reports in ",
    el("a", { href: "https://nakhg.github.io/supply-chain-game/#model", target: "_blank", rel: "noopener" }, "the companion game's data model"), "."));

export default {
  path: "build",
  nav: "How it's built",
  async render(app) {
    const a = await getJSON("data/architecture.json");
    const b = a.build, s = a.sources, k = a.counts;
    const ossieMetrics = a.ossie.reduce((t, o) => t + o.metrics, 0);
    const graphNode = el("div", { class: "ab-sankey", role: "img", "aria-label": "Lineage from raw public files through the warehouse to the files each page loads" });
    const readout = el("div", { class: "ab-readout" });
    const picker = el("div", { class: "seg fd-toggle", role: "group", "aria-label": "Trace a headline" });
    const bypass = a.exports.filter((e) => e.in_build && e.models === 0);
    const outside = a.exports.filter((e) => !e.in_build);
    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, `How it's built · last full build ${b.at.slice(0, 10)}`),
        el("h1", {}, "How the numbers here stay trustworthy"),
        el("p", { class: "deck" }, "Two habits do the work here: each metric is defined once, and every claim is attacked before it is published. A design for a health system's own data adds a third: anything an AI drafts is re-checked by plain, repeatable queries before a person acts on it. A health system needs all three before it lets AI near its supply data."),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "judge whether the numbers here can be trusted, and see ",
          el("a", { href: "#design", onclick: (e) => { e.preventDefault(); document.getElementById("design")?.scrollIntoView({ behavior: "smooth" }); } }, "what the same approach would do with a health system's own data"), "."),
        el("p", { class: "byline" }, "Built by ", el("a", { href: "https://nakhg.github.io/", target: "_blank", rel: "noopener" }, "George Nakhleh"), ".")),
      el("h2", {}, "1 · Each number is defined once"),
      el("p", {}, "Every metric is written once, with its unit, plausible range and caveat, and compiled into the SQL that computes it, so the definition and the code cannot drift apart. The same shared definitions are what let an AI assistant query a company's data without inventing its own idea of supply cost per case."),
      el("p", { class: "small" }, `One example: how "${a.example.site ? a.example.site.label : a.example.metric}" on every hospital card is made. The definition is written once; everything after it is generated or checked.`),
      el("ol", { class: "ab-steps" },
        el("li", {}, el("p", { class: "eyebrow" }, "1 · Source cells"), el("p", { class: "small" }, `Which cost-report worksheet, line and column hold supply, implant and operating cost is data in a seed table (hcris_cells), not code. ${a.example.upstream.length} tables sit upstream of the card metrics: ${a.example.upstream.join(", ")}.`)),
        el("li", {}, el("p", { class: "eyebrow" }, "2 · Definition, in Ossie YAML"), el("pre", { class: "ab-code" }, a.example.yaml)),
        el("li", {}, el("p", { class: "eyebrow" }, "3 · SQL generated into the dbt model"), el("pre", { class: "ab-code" }, a.example.sql.join("\n"))),
        el("li", {}, el("p", { class: "eyebrow" }, "4 · Checks"), el("p", { class: "small" }, `Tests on the model: ${a.example.tests.join("; ")}. Values outside the plausible range in the definition (0 to 60%) are flagged: the card shows them with an asterisk and leaves them out of the peer ranking.`)),
        el("li", {}, el("p", { class: "eyebrow" }, "5 · On the card"), el("p", { class: "small" }, a.example.site ? `"${a.example.site.label}", ${a.example.site.basis}, with the caveat: ${a.example.site.caveat}` : ""))),
      el("h2", {}, "2 · Every claim gets a check that tries to break it"),
      el("p", {}, "Before a finding is published, a script tries to break it, and the result is written up with its numbers. The rules below keep comparisons fair, and every trap found in the data so far is written up so it is not fallen into twice."),
      el("ul", { class: "rules" }, ...RULES.map((r) => el("li", {}, r))),
      el("h3", {}, "Known traps in the data"),
      el("p", {}, `Every trap found so far is written up as a general pattern (symptom, mechanism, how to detect it) in `,
        el("a", { href: `${REPO}/blob/main/DATA_QUIRKS.md`, target: "_blank", rel: "noopener" }, "DATA_QUIRKS.md"), `, ${a.quirks.length} sections:`),
      el("ul", { class: "ab-quirks" }, ...a.quirks.map((q) => el("li", {}, q))),
      DESIGN(3),
      el("h2", {}, "The plumbing, for anyone checking"),
      el("p", { class: "small" }, `Public CMS and FDA files, ${s.files_in_used_folders} of them logged and hashed, built with dbt on DuckDB into ${k.models} models. ${b.tests.passed} of ${k.tests} data tests passed in the last build. The counts, test results and lineage below are read from the build's own records each time the site is built; the code is in the `,
        el("a", { href: REPO, target: "_blank", rel: "noopener" }, "repository"), "."),
      el("h3", {}, "Trace a number back to its source"),
      picker, readout,
      el("p", { class: "muted small ab-swipe" }, "The graph is wider than the screen: swipe sideways to follow it."),
      el("div", { class: "ab-scroll" }, graphNode),
      el("div", { class: "fd-key ab-key" }, ...ORDER.map((l) => el("span", {}, el("i", { class: `ab-sw l${ORDER.indexOf(l)}` }), el("b", {}, l), ` ${LAYER_NOTE[l]}`))),
      el("p", { class: "muted small" }, `The graph shows only what feeds a page: ${a.graph.nodes.length} files, tables and scripts, ${a.graph.edges.length} links. Lineage inside the warehouse comes from dbt. Which raw folder or table an export script reads is found by searching its code, so a link can be missed. Which site file each script writes is declared, and the build fails if a declared file is missing, a site file has no writer, or a headline above stops tracing to its table.`),
      el("h3", {}, "What the build checks, and what it does not"),
      el("div", { class: "ab-grid" },
        el("section", { class: "panel" }, el("p", { class: "eyebrow" }, `${k.tests} data tests`),
          el("ul", { class: "ab-list" }, ...Object.entries(k.tests_by_kind).map(([t, n]) => el("li", {}, el("b", {}, String(n)), " ", {
            not_null: "required fields are never blank", unique: "keys are unique, one row per hospital-year or item", accepted_values: "codes are from a known list",
            "custom check": "custom checks, such as cost lines adding to their subtotal" }[t] || t))),
          el("p", { class: "small" }, `${a.coverage.on_graph_tested} of the ${a.coverage.on_graph} tables in the graph have at least one test. Not yet tested: ${a.coverage.untested_on_graph.join(", ")}.`),
          ...b.warns.map((w) => el("p", { class: "muted small" }, el("strong", {}, `Set to warn, ${w.message.match(/\d+/)[0]} rows: `), w.meaning || w.test))),
        el("section", { class: "panel" }, el("p", { class: "eyebrow" }, "Metrics layer (Apache Ossie)"),
          el("ul", { class: "ab-list" }, ...a.ossie.map((o) => el("li", {}, el("b", {}, String(o.metrics)), " ", el("code", {}, o.file), " → ", el("code", {}, o.dbt_model)))),
          el("p", { class: "small" }, "Each metric is written once in YAML, with its unit, plausible range and caveat, validated against the Ossie schema and compiled into a dbt model, so the definition and its SQL cannot drift apart."),
          el("p", { class: "muted small" }, `Covers the hospital cards, device makers and transplant pages. The memos on the Inputs pages compute their figures in their own scripts.`)),
        el("section", { class: "panel" }, el("p", { class: "eyebrow" }, `${s.registry_entries} datasets in the source registry`),
          el("ul", { class: "ab-list" }, ...Object.entries(s.by_status).map(([t, n]) => el("li", {}, el("b", {}, String(n)), " ", {
            verified: "verified: downloaded, loaded and reconciled", loaded: "loaded, review not finished", located: "official address confirmed, file not yet opened", unverified: "believed to exist, address not confirmed" }[t] || t))),
          s.raw_unlogged.length ? el("p", { class: "muted small" }, `Not yet in the download log: ${s.raw_unlogged.join(", ")} (${s.raw_unlogged.length} of ${s.raw_folders_used} raw folders the site uses).`) : null),
        el("section", { class: "panel" }, el("p", { class: "eyebrow" }, `${k.exports} export scripts`),
          el("p", { class: "small" }, `Each writes the JSON for one part of the site. ${k.exports - bypass.length} read the warehouse; ${bypass.length} read raw files directly (${bypass.map((e) => e.script.split("/")[1].replace(/^export_|\.py$/g, "")).join(", ")}).`),
          outside.length ? el("p", { class: "muted small" }, `${outside.length} site files come from analysis scripts run by hand, outside the build: ${outside.map((e) => e.outputs.join(", ")).join("; ")}.`) : null)));
    lineage(a, graphNode, readout, picker);
  },
};
