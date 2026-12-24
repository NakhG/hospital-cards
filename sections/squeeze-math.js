// Margin squeeze scenario math. Mirrors export/export_squeeze.py (see its docstring);
// change both together. h is a hospital row from data/squeeze/hospitals.json as an
// object; a holds the assumptions keyed as in dbt/seeds/squeeze_assumptions.csv.

export const ABOVE = 0.15;

// Display order. Labels state a fact about the hospital under the current assumptions.
export const VERDICTS = {
  absorbs: { label: "Stays above zero", note: "Margin stays at or above zero after the pressures." },
  short: { label: "Goes below zero; supply cost also high for what it treats", note: "Goes below zero, and its supply cost has been in the costliest quarter for what it treats two years running: the first place to look." },
  lean: { label: "Goes below zero; supply cost not unusually high", note: "Goes below zero, and its supply cost is not in the costliest quarter for what it treats, so the pressure has to be met elsewhere." },
  nogap: { label: "Goes below zero; spend not benchmarked", note: "Goes below zero; its supply and drug spend could not be benchmarked against peers." },
  below_gap: { label: "Below zero already, flagged on supplies", note: "Margin was below zero before the pressures, and supply cost is in the costliest quarter for what it treats, two years running." },
  losing: { label: "Below zero already", note: "Margin was below zero before the pressures." },
  incomplete: { label: "Not enough data", note: "Missing revenue, operating income, supply, drug or Medicaid figures." },
};
export const TURNS = ["short", "lean", "nogap"];
export const turnsNegative = (v) => TURNS.includes(v);

// The same calculation as the Python export, repeated here so the sliders respond at once. The
// Hospitals page recomputes the published result as a check that the two still agree.
export function verdict(h, a) {
  const { npr, oi, s, d, m, gp } = h;
  if (npr == null || oi == null || s == null || d == null || m == null || npr <= 0)
    return { v: "incomplete", shock: null, after: null, offset: null, base: null };
  const g = a.revenue_growth || 0;
  const base = oi + (a.other_income || 0) * (h.ot || 0);
  const shock = s * (a.supply_price + a.tariff_supply - g) + d * (a.drug_price - g) + m * a.medicaid_cut * (h.mf ?? 1)
    + (a.opps_340b || 0) * (h.o340 || 0);
  const after = base - shock;
  let v;
  if (base < 0) v = h.sf ? "below_gap" : "losing";
  else if (after >= 0) v = "absorbs";
  else if (!h.bm) v = "nogap";
  else if (h.sf) v = "short";
  else v = "lean";
  return { v, shock, after, offset: null, base };
}

export function headline(rows, a) {
  const counts = {};
  let thin = 0;
  for (const h of rows) {
    const v = verdict(h, a).v; counts[v] = (counts[v] || 0) + 1;
    if (TURNS.includes(v) && h.dc != null && h.dc < 90) thin++;
  }
  const c = (k) => counts[k] || 0;
  const turn = TURNS.reduce((t, k) => t + c(k), 0);
  return {
    counts,
    thin_cash: thin,
    positive_before: c("absorbs") + turn,
    turn_negative: turn,
    turn_negative_flagged: c("short"),
    turn_negative_with_gap_measured: c("lean") + c("short"),
  };
}

export function curve(rows, a) {
  const out = [];
  for (let step = 0; step <= 20; step++) {
    const x = step / 100;
    const hh = headline(rows, { ...a, supply_price: x, drug_price: x, tariff_supply: 0 });
    out.push({ price: x, turn_negative: hh.turn_negative });
  }
  return out;
}

export function rowsOf(table) {
  return table.rows.map((r) => Object.fromEntries(table.columns.map((c, i) => [c, r[i]])));
}

// Health systems (AHRQ Compendium) under the current assumptions: what the pressures take from the
// combined margin of each system's hospitals, as cost reports show it (hospital books, not company accounts).
// Add up dollars across a system's hospitals before dividing. Averaging each hospital's percentage
// would give a small hospital the same weight as a large one.
export function operators(rows, a, names) {
  const by = new Map();
  for (const h of rows) {
    if (!h.asys) continue;
    const x = verdict(h, a);
    if (x.v === "incomplete") continue;
    const g = by.get(h.asys) || { id: h.asys, name: names[h.asys]?.[0] || h.asys, own: names[h.asys]?.[1] || "", n: 0, npr: 0, base: 0, shock: 0, sd: 0, neg: 0 };
    g.n++; g.npr += h.npr; g.base += x.base; g.shock += x.shock; g.sd += h.s + h.d;
    if (TURNS.includes(x.v)) g.neg++;
    by.set(h.asys, g);
  }
  return [...by.values()].map((g) => ({ ...g, before: g.base / g.npr, after: (g.base - g.shock) / g.npr, pts: g.shock / g.npr }));
}
export function byOwnership(ops) {
  const out = {};
  for (const g of ops) {
    const k = /investor/i.test(g.own) ? "Investor-owned" : /public/i.test(g.own) ? "Public" : "Nonprofit";
    const o = out[k] || (out[k] = { npr: 0, base: 0, shock: 0, sd: 0, n: 0 });
    o.npr += g.npr; o.base += g.base; o.shock += g.shock; o.sd += g.sd; o.n += g.n;
  }
  for (const o of Object.values(out)) { o.before = o.base / o.npr; o.pts = o.shock / o.npr; }
  return out;
}
