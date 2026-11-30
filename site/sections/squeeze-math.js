// Margin squeeze scenario math. Mirrors export/export_squeeze.py (see its docstring);
// change both together. h is a hospital row from data/squeeze/hospitals.json as an
// object; a holds the assumptions keyed as in dbt/seeds/squeeze_assumptions.csv.

export const ABOVE = 0.15;

// Display order. Labels state a fact about the hospital under the current assumptions.
export const VERDICTS = {
  absorbs: { label: "Absorbs the hit", note: "Patient services margin stays at or above zero after the shock." },
  covers: { label: "Supply gap covers the hit", note: "Goes below zero, and closing the chosen share of its supply and drug gap against peers brings it back to zero or better." },
  short: { label: "Supply gap too small to cover it", note: "Goes below zero, and closing the chosen share of its supply and drug gap is not enough." },
  lean: { label: "Goes below zero, already at or below peers", note: "Goes below zero, and its supply and drug spend is already at or below comparable hospitals, so there is no gap to close." },
  nogap: { label: "Goes below zero, spend not benchmarked", note: "Goes below zero; its supply and drug spend could not be benchmarked against peers." },
  below_gap: { label: "Below zero on patient care, 15%+ above peers", note: "Patient services margin was below zero before any shock, and supply and drug spend is 15% or more above comparable hospitals." },
  losing: { label: "Below zero on patient care already", note: "Patient services margin was below zero before any shock. Other income (investments, donations, grants, cafeteria and parking) can still put a hospital in the black overall." },
  incomplete: { label: "Not enough data", note: "Missing revenue, operating income, supply, drug or Medicaid figures." },
};
export const TURNS = ["covers", "short", "lean", "nogap"];
export const turnsNegative = (v) => TURNS.includes(v);

export function verdict(h, a) {
  const { npr, oi, s, d, m, gp } = h;
  if (npr == null || oi == null || s == null || d == null || m == null || npr <= 0)
    return { v: "incomplete", shock: null, after: null, offset: null };
  const shock = s * (a.supply_price + a.tariff_supply) + d * a.drug_price + m * a.medicaid_cut
    + (a.opps_340b || 0) * (h.o340 || 0);
  const after = oi - shock;
  const offset = gp == null ? null : a.gap_close * gp;
  let v;
  if (oi < 0) v = h.gap_pct != null && h.gap_pct >= ABOVE ? "below_gap" : "losing";
  else if (after >= 0) v = "absorbs";
  else if (gp != null && after + offset >= 0) v = "covers";
  else if (gp == null) v = "nogap";
  else if (h.gap_pct <= 0) v = "lean";
  else v = "short";
  return { v, shock, after, offset };
}

export function headline(rows, a) {
  const counts = {};
  for (const h of rows) { const v = verdict(h, a).v; counts[v] = (counts[v] || 0) + 1; }
  const c = (k) => counts[k] || 0;
  const turn = TURNS.reduce((t, k) => t + c(k), 0);
  return {
    counts,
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
