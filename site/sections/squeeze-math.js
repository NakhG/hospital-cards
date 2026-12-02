// Margin squeeze scenario math. Mirrors export/export_squeeze.py (see its docstring);
// change both together. h is a hospital row from data/squeeze/hospitals.json as an
// object; a holds the assumptions keyed as in dbt/seeds/squeeze_assumptions.csv.

export const ABOVE = 0.15;

// Display order. Labels state a fact about the hospital under the current assumptions.
export const VERDICTS = {
  absorbs: { label: "Stays above zero", note: "Margin stays at or above zero after the pressures." },
  covers: { label: "Goes below zero; closing part of its supply gap would cover it", note: "Goes below zero, and closing the chosen share of its supply spend above peers brings it back to zero or better. A gap is where to look, not a saving it can count on." },
  short: { label: "Goes below zero; its supply gap is too small to cover it", note: "Goes below zero, and closing the chosen share of its supply spend above peers is not enough." },
  lean: { label: "Goes below zero; already at or below peers", note: "Goes below zero, and its supply spend is already at or below comparable hospitals, so there is no gap to close." },
  nogap: { label: "Goes below zero; spend not benchmarked", note: "Goes below zero; its supply and drug spend could not be benchmarked against peers." },
  below_gap: { label: "Below zero already, 15%+ above peers", note: "Margin was below zero before the pressures, and supply and drug spend is 15% or more above comparable hospitals." },
  losing: { label: "Below zero already", note: "Margin was below zero before the pressures." },
  incomplete: { label: "Not enough data", note: "Missing revenue, operating income, supply, drug or Medicaid figures." },
};
export const TURNS = ["covers", "short", "lean", "nogap"];
export const turnsNegative = (v) => TURNS.includes(v);

export function verdict(h, a) {
  const { npr, oi, s, d, m, gp } = h;
  if (npr == null || oi == null || s == null || d == null || m == null || npr <= 0)
    return { v: "incomplete", shock: null, after: null, offset: null, base: null };
  const g = a.revenue_growth || 0;
  const base = oi + (a.other_income || 0) * (h.ot || 0);
  const shock = s * (a.supply_price + a.tariff_supply - g) + d * (a.drug_price - g) + m * a.medicaid_cut
    + (a.opps_340b || 0) * (h.o340 || 0);
  const after = base - shock;
  const gap = gp == null ? null : a.gap_drugs ? gp : Math.max(0, h.sg || 0);
  const offset = gap == null ? null : a.gap_close * gap;
  let v;
  if (base < 0) v = h.gap_pct != null && h.gap_pct >= ABOVE ? "below_gap" : "losing";
  else if (after >= 0) v = "absorbs";
  else if (gap != null && gap > 0 && after + offset >= 0) v = "covers";
  else if (gp == null) v = "nogap";
  else if (h.gap_pct <= 0) v = "lean";
  else v = "short";
  return { v, shock, after, offset, base };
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
    covered_by_gap_close: c("covers"),
    turn_negative_with_gap_measured: c("covers") + c("lean") + c("short"),
  };
}

export function curve(rows, a) {
  const out = [];
  for (let step = 0; step <= 20; step++) {
    const x = step / 100;
    const hh = headline(rows, { ...a, supply_price: x, drug_price: x, tariff_supply: 0 });
    out.push({ price: x, turn_negative: hh.turn_negative, covered: hh.covered_by_gap_close });
  }
  return out;
}

export function rowsOf(table) {
  return table.rows.map((r) => Object.fromEntries(table.columns.map((c, i) => [c, r[i]])));
}
