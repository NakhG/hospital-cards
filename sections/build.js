// How it's built: the pipeline behind every number on the site, and a design for the same
// architecture run on private supply chain data. Counts are of the repository as published.
import { el } from "../lib.js";

const REPO = "https://github.com/NakhG/hospital-cards";

const STAGES = [
  ["Sources", "70 federal files, 3.9 GB, each logged with its URL, retrieval date and SHA-256 hash. A registry records every dataset's review status and what it cannot tell you.", "sources/"],
  ["Ingest", "Seven fetch scripts: Medicare cost reports 2011 to 2024, Medicare inpatient and outpatient files, Provider of Services, HRSA 340B, AHRQ systems, organ procurement cost reports, FDA recalls, and CMS's hospital-level estimates for the 2027 outpatient rule.", "ingest/"],
  ["Warehouse", "DuckDB on a laptop, modelled in one dbt project: 40 models and 82 tests. Which cost report cell feeds which field is data in a seed file (worksheet, line, column), never code.", "dbt/"],
  ["Metrics", "Card metrics defined once in Apache Ossie YAML and compiled into a dbt model, so a definition and its SQL cannot drift apart.", "metrics/"],
  ["Benchmark", "Nearest-neighbour peers for every hospital and year: the 25 most alike on structure, case mix and specialty programs, never on the spending being compared.", "export/benchmark.py"],
  ["Probes", "Sixteen analysis scripts, one behind each headline claim, including random-regrouping tests for the system finding and checks that the peer match leaves no structure behind.", "probes/"],
  ["Export", "Five scripts write the JSON the site reads. The stress test math exists twice, in Python and in the browser, and every page load checks they agree count for count.", "export/"],
  ["Site", "Static HTML and ES modules with ECharts, no build step, published from a script to GitHub Pages.", "site/"],
];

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

// One-line key figure under each stage of the public pipeline.
const KEY = { Sources: "70 files, hashed", Ingest: "7 fetch scripts", Warehouse: "40 models, 82 tests", Metrics: "one YAML definition each",
  Benchmark: "service-mix model and 25 look-alikes", Probes: "16, one per claim", Export: "checked in the browser", Site: "static, no build step" };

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

export default {
  path: "build",
  nav: "How it's built",
  render(app) {
    app.replaceChildren(
      el("section", { class: "intro" },
        el("p", { class: "eyebrow" }, "How it's built"),
        el("h1", {}, "One pipeline from federal files to every number on this site"),
        el("p", { class: "use" }, el("strong", {}, "Use this to "), "judge whether the numbers here can be trusted, and what the same build would do with a health system's own data."),
        el("p", { class: "deck" },
          "Everything here is built from public data on a laptop, in code anyone can rerun. Each stage below is a folder in the ",
          el("a", { href: REPO, target: "_blank", rel: "noopener" }, "repository"),
          ". The second half of the page is a design for the same architecture run on a health system's own supply chain data.")),
      el("h2", {}, "The pipeline"),
      chain(STAGES.map(([name, , path]) => [name, KEY[name]])),
      el("ol", { class: "flow" }, ...STAGES.map(([name, text, path]) => el("li", { class: "panel" },
        el("p", { class: "eyebrow" }, name),
        el("p", {}, text),
        el("p", { class: "meta" }, el("a", { href: `${REPO}/tree/main/${path}`, target: "_blank", rel: "noopener" }, path))))),
      el("h2", {}, "Rules that keep the numbers honest"),
      el("ul", { class: "rules" }, ...RULES.map((r) => el("li", {}, r))),
      el("p", { class: "muted small" }, "The settled rules, one per decision, are in HANDOFF.md; each finding's numbers and the probe behind it are in SCOPING.md."),
      el("h2", {}, "With a health system's own data: a design"),
      el("p", { class: "notice small" }, "Not built. Public data stops at what each hospital spends per line of its cost report. This is what the same architecture would do with item-level data, layer by layer, and which piece of the public build each layer extends."),
      chain([["Item-level data", "POs, invoices, contracts, stock, cases"], ["One metric layer", "governed definitions"], ["Nightly monitoring", "peer bands, leakage, shortages"],
        ["Root cause agents", "read-only, fixed order of tests"], ["Deterministic re-check", "every number re-run"], ["A person decides", "category manager, CFO"]], true),
      el("div", { class: "layers" }, ...LAYERS.map(([name, text, from]) => el("section", { class: "panel case" },
        el("p", { class: "eyebrow" }, name),
        el("p", {}, text),
        el("p", { class: "muted small" }, "Extends: ", from)))),
      el("p", {}, "The point of the design is the order of trust. Deterministic pipelines and tests establish the facts, monitoring decides where to look, agents do the open-ended work of explaining a change, and every claim an agent makes is checked by the same deterministic layer before a person acts on it."));
  },
};
