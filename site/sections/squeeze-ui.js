// Shared pieces for the margin squeeze views: data loading and the assumption sliders.
import { el, getJSON, pct, initScenario, setScenario, scenario, isDefaultScenario } from "../lib.js";
import { rowsOf } from "./squeeze-math.js";

// The pressures, stated before any page uses a word for them.
export const PRESSURES = "From 2026 to 2028 hospitals face three pressures at once: supply and drug prices rising faster than inflation, possible tariffs on imported supplies, and Medicaid cuts under the 2025 reconciliation law. Medicare's 2027 340B drug rule also moves outpatient payments between hospitals.";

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
      for (const [k, inp] of inputs) { inp.value = scenario.values[k]; outputs.get(k).textContent = fmtVal(scenario.values[k]); }
      reset.hidden = true;
      onChange(scenario.values);
    } }, "Reset to sourced defaults");
  const rows = summary.assumptions.map((a) => {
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
    el("p", { class: "muted small" }, "A stress test on each hospital's 2024 cost report: revenue, volume and costs held as filed, these shocks applied. Not a forecast. ", reset));
}
