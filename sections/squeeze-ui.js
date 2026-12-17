// Shared pieces for the margin squeeze views: data loading and the assumption sliders.
import { el, getJSON, pct, initScenario, setScenario, scenario, isDefaultScenario } from "../lib.js";
import { rowsOf } from "./squeeze-math.js";

// The pressures, stated before any page uses a word for them.
export const PRESSURES = "Hospitals face Medicaid cuts under the 2025 reconciliation law from 2028, supply and drug prices rising faster than revenue, possible tariffs on imported supplies, and Medicare's 2027 outpatient rule, which pays 340B hospitals less for drugs.";

let cache = null;
export function loadSqueeze() {
  if (!cache) {
    cache = Promise.all([getJSON("data/squeeze/summary.json"), getJSON("data/squeeze/hospitals.json"),
      getJSON("data/squeeze/systems.json")]).then(([summary, table, systems]) => {
      initScenario(summary.defaults);
      const rows = rowsOf(table);
      return { summary, rows, systems, byCcn: new Map(rows.map((r) => [r.ccn, r])) };
    });
  }
  return cache;
}

// "text (https://a; https://b)" -> text with links
function sourceNodes(text) {
  return text.split(/(https?:\/\/[^\s;)]+)/).map((part) =>
    /^https?:\/\//.test(part) ? el("a", { href: part, target: "_blank", rel: "noopener" }, new URL(part).hostname.replace(/^www\./, "")) : part);
}

const fmtVal = (v) => pct(v, Math.round(v * 1000) % 10 ? 1 : 0);

// Sliders for every assumption. onChange(values) runs on each move.
export function sliders(summary, onChange, { compact = false } = {}) {
  const outputs = new Map();
  const inputs = new Map();
  const reset = el("button", { type: "button", class: "linkish", hidden: isDefaultScenario() || undefined,
    onclick: () => {
      setScenario({ ...scenario.defaults });
      for (const [k, inp] of inputs) {
        if (inp.type === "checkbox") inp.checked = !!scenario.values[k];
        else { inp.value = scenario.values[k]; outputs.get(k).textContent = fmtVal(scenario.values[k]); }
      }
      reset.hidden = true;
      onChange(scenario.values);
    } }, "Reset to sourced defaults");
  const rows = summary.assumptions.map((a) => {
    if (a.unit === "on or off") {
      const box = el("input", { type: "checkbox", checked: scenario.values[a.key] ? true : undefined, "aria-label": a.label,
        onchange: (e) => { setScenario({ [a.key]: e.target.checked ? 1 : 0 }); reset.hidden = isDefaultScenario(); onChange(scenario.values); } });
      inputs.set(a.key, box);
      return el("div", { class: "slider toggle" },
        el("label", { class: "slabel" }, box, el("span", {}, a.label)),
        compact ? null : el("details", { class: "src" }, el("summary", {}, `Default ${a.default ? "on" : "off"}`), el("p", {}, ...sourceNodes(a.source))));
    }
    const out = el("output", {}, fmtVal(scenario.values[a.key]));
    const step = a.high - a.low > 0.5 ? 0.05 : 0.005;
    const inp = el("input", { type: "range", min: a.low, max: a.high, step, value: scenario.values[a.key],
      "aria-label": a.label,
      oninput: (e) => {
        setScenario({ [a.key]: +e.target.value });
        out.textContent = fmtVal(+e.target.value);
        reset.hidden = isDefaultScenario();
        onChange(scenario.values);
      } });
    outputs.set(a.key, out);
    inputs.set(a.key, inp);
    return el("div", { class: "slider" },
      el("div", { class: "slabel" }, el("span", {}, a.label), out),
      inp,
      compact ? null : el("details", { class: "src" },
        el("summary", {}, `Default ${fmtVal(a.default)}, ${a.status.split(";")[0]}`),
        el("p", {}, ...sourceNodes(a.source))));
  });
  return el("div", { class: "panel scenario" + (compact ? " compact" : "") },
    el("p", { class: "eyebrow" }, "Assumptions you can change"),
    el("div", { class: "sliders" }, ...rows),
    el("p", { class: "muted small" }, "One year's pressure on each hospital's latest cost report: revenue and other costs grow at the revenue rate, supplies and drugs at their own, Medicaid is cut. Not a forecast. ", reset));
}
