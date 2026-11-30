// Shared helpers for every section of the site. Import from here; do not copy.

export const $ = (sel, root = document) => root.querySelector(sel);

export const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "html") n.innerHTML = v;
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid);
  return n;
};

const jsonCache = new Map();
export const getJSON = (path) => {
  if (!jsonCache.has(path)) {
    jsonCache.set(path, fetch(path).then((r) => {
      if (!r.ok) throw new Error(`${path}: ${r.status}`);
      return r.json();
    }));
  }
  return jsonCache.get(path);
};

// Names in federal files are often in capitals. Title-case them for reading.
const SMALL = new Set(["of", "the", "and", "at", "for", "in", "de", "la"]);
// Acronyms common in hospital and system names that contain a vowel, so the rule below misses them.
const ACRONYMS = new Set(["uc", "ucsf", "uci", "ucla", "ucsd", "ou", "nyu", "osu", "uab", "uva", "unc", "upmc", "musc", "ut", "utmb", "uams", "ohsu", "usc", "lsu", "osf", "hca", "uf", "ui", "uw", "ucf", "nyc", "ccf", "suny", "va"]);
export function titleCase(s) {
  if (!s) return "";
  return s.toLowerCase().split(/(\s+|-)/).map((w, i) => {
    if (/^\s+$|^-$/.test(w)) return w;
    if (ACRONYMS.has(w.replace(/[^a-z]/g, ""))) return w.toUpperCase();
    if (i > 0 && SMALL.has(w)) return w;
    if (/^(st|mt|dr)\.?$/.test(w)) return w[0].toUpperCase() + w.slice(1);
    if (/^[a-z]{2,4}$/.test(w) && !/[aeiouy]/.test(w)) return w.toUpperCase();
    return w.charAt(0).toUpperCase() + w.slice(1);
  }).join("");
}

export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const money = (v, digits) => {
  if (v === null || v === undefined || !isFinite(v)) return "n/a";
  const a = Math.abs(v), s = v < 0 ? "-" : "";
  if (a >= 1e9) return `${s}$${(a / 1e9).toFixed(digits ?? 1)}B`;
  if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(digits ?? 1)}M`;
  if (a >= 1e3) return `${s}$${Math.round(a / 1e3).toLocaleString()}K`;
  return `${s}$${Math.round(a).toLocaleString()}`;
};
export const unitMoney = (v) => (v === null || v === undefined || !isFinite(v) ? "n/a"
  : v >= 100 ? `$${Math.round(v).toLocaleString()}` : `$${v.toFixed(2)}`);
export const pct = (v, d = 0) => (v === null || v === undefined || !isFinite(v) ? "n/a" : `${(v * 100).toFixed(d)}%`);
// Width for a chart's category labels: what they need, but never more than about a third of the chart.
export const labelWidth = (node, want) => Math.min(want, Math.round(node.clientWidth * 0.36));
// Chart labels: canvas text shows a true minus sign more legibly than a hyphen.
export const minus = (s) => String(s).replace(/^-/, "−");
export const signedPct = (v) => (v === null || v === undefined || !isFinite(v) ? "n/a" : `${v > 0 ? "+" : ""}${Math.round(v * 100)}%`);

// Charts created by the current view; disposed on every route change.
export const charts = [];
export const disposeCharts = () => { charts.splice(0).forEach((c) => c.dispose()); };
// Charts use the site's text face, which carries a true minus sign.
export const chart = (node) => {
  const c = echarts.init(node);
  c.setOption({ textStyle: { fontFamily: '"IBM Plex Sans", "Segoe UI", system-ui, sans-serif' } });
  charts.push(c);
  return c;
};

// Scenario assumptions for the margin squeeze, shared by the home page, hospital
// cards, systems and the screen. Defaults come from data/squeeze/summary.json;
// the reader's last setting is remembered in this browser when storage allows.
const SCENARIO_KEY = "squeeze-scenario-v1";
export const scenario = { values: null, defaults: null };
export function initScenario(defaults) {
  if (scenario.defaults) return scenario.values;
  scenario.defaults = { ...defaults };
  scenario.values = { ...defaults };
  try {
    const saved = JSON.parse(localStorage.getItem(SCENARIO_KEY) || "null");
    if (saved) for (const k of Object.keys(defaults)) if (typeof saved[k] === "number") scenario.values[k] = saved[k];
  } catch { /* storage unavailable: defaults only */ }
  return scenario.values;
}
export function setScenario(patch) {
  Object.assign(scenario.values, patch);
  try { localStorage.setItem(SCENARIO_KEY, JSON.stringify(scenario.values)); } catch { /* ignore */ }
  return scenario.values;
}
export const isDefaultScenario = () =>
  Object.keys(scenario.defaults || {}).every((k) => Math.abs(scenario.values[k] - scenario.defaults[k]) < 1e-9);

// Organization names: keep short all-capital acronyms (HCA, BJC) as filed, title-case the rest.
export const orgName = (s) => (s && /^[A-Z&]{2,5}$/.test(s.trim()) ? s.trim() : titleCase(s));
