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
export function titleCase(s) {
  if (!s) return "";
  return s.toLowerCase().split(/(\s+|-)/).map((w, i) => {
    if (/^\s+$|^-$/.test(w)) return w;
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
export const signedPct = (v) => (v === null || v === undefined || !isFinite(v) ? "n/a" : `${v > 0 ? "+" : ""}${Math.round(v * 100)}%`);

// Charts created by the current view; disposed on every route change.
export const charts = [];
export const disposeCharts = () => { charts.splice(0).forEach((c) => c.dispose()); };
export const chart = (node) => { const c = echarts.init(node); charts.push(c); return c; };
