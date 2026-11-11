// Margin squeeze scenario math. Mirrors export/export_squeeze.py (see its docstring);
// change both together. h is a hospital row from data/squeeze/hospitals.json as an
// object; a holds the assumptions keyed as in dbt/seeds/squeeze_assumptions.csv.

export const VERDICTS = {
  absorbs: { label: "Absorbs it", note: "Patient services margin stays at or above zero after the shock." },
  covers: { label: "Gap close covers it", note: "Turns negative, but closing the chosen share of its supply and drug gap against peers brings it back to zero or better." },
  short: { label: "Gap too small to cover it", note: "Turns negative, and closing the chosen share of its gap against peers is not enough." },
  nogap: { label: "Turns negative, gap not measured", note: "Turns negative; its supply and drug spend could not be benchmarked against peers." },
  losing: { label: "Below zero on patient care already", note: "Patient services margin was below zero before any shock. Other income (investments, donations, cafeteria and parking, grants) can still put the hospital in the black overall." },
  incomplete: { label: "Not enough data", note: "Missing revenue, operating income, supply, drug or Medicaid figures." },
};

export function verdict(h, a) {
  const { npr, oi, s, d, m, gp } = h;
  if (npr == null || oi == null || s == null || d == null || m == null || npr <= 0)
    return { v: "incomplete", shock: null, after: null, offset: null };
  const shock = s * (a.supply_price + a.tariff_supply) + d * a.drug_price + m * a.medicaid_cut;
  const after = oi - shock;
  const offset = gp == null ? null : a.gap_close * gp;
  let v;
  if (oi < 0) v = "losing";
  else if (after >= 0) v = "absorbs";
  else if (gp != null && after + offset >= 0) v = "covers";
  else if (gp == null) v = "nogap";
  else v = "short";
  return { v, shock, after, offset };
}

export function headline(rows, a) {
  const counts = {};
  for (const h of rows) { const v = verdict(h, a).v; counts[v] = (counts[v] || 0) + 1; }
  const c = (k) => counts[k] || 0;
  return {
    counts,
    positive_before: c("absorbs") + c("covers") + c("nogap") + c("short"),
    turn_negative: c("covers") + c("nogap") + c("short"),
    covered_by_gap_close: c("covers"),
    turn_negative_with_gap_measured: c("covers") + c("short"),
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
