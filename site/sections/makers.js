// Device makers: how often a maker's products are recalled against peers selling similar devices.
// Data: site/data/devices/{makers,insights}.json from export/export_devices.py.
import { $, el, getJSON, css, money, pct, chart } from "../lib.js";

const load = () => Promise.all([getJSON("data/devices/makers.json"), getJSON("data/devices/insights.json")]);
const x = (v) => (v === null || v === undefined || !isFinite(v) ? "n/a" : `${v >= 10 ? Math.round(v) : v.toFixed(1)}×`);
const span = (w) => `${w[0]}–${w[1]}`;
const num = (v) => Math.round(v).toLocaleString();
// FDA spellings are in capitals; keep short tokens (BD, 3M, IBA) as they are
const SMALLW = new Set(["AND", "OF", "THE"]);
const show = (name) => (name !== name.toUpperCase() ? name : name.split(" ").map((w) => (SMALLW.has(w) ? w.toLowerCase()
  : w.length <= 3 ? w : w.charAt(0) + w.slice(1).toLowerCase())).join(" "));
const BADGE = { worse: ["worse", "Worse than peers' trend"], better: ["better", "Better than peers' trend"], "no clear change": ["flat", "No clear change"] };

export default {
  path: "makers",
  nav: "Suppliers",
  async render(app, params) {
    const [makers, ins] = await load();
    if (params[0]) return renderMaker(app, makers, ins, decodeURIComponent(params[0]));
    return renderLanding(app, makers, ins);
  },
};

function axis(extra = {}) {
  return { axisLabel: { color: css("--muted") }, axisLine: { lineStyle: { color: css("--line") } }, splitLine: { lineStyle: { color: css("--line") } }, ...extra };
}

function makerRow(m, right, meta) {
  return el("a", { class: "mk-row", href: `#/makers/${m.slug}` },
    el("div", { class: "grow" }, el("strong", {}, show(m.name)), el("div", { class: "meta" }, meta)),
    el("div", { class: "mk-fig" }, right));
}

function renderLanding(app, makers, ins) {
  const ind = ins.industry;
  const first = ind[0], last = ind[ind.length - 1];
  const sh = (d) => d.class1 / d.events;
  const late = span(ins.late), early = span(ins.early);
  const top = ins.panels.filter((p) => p.change > 0).slice(0, 4);

  const filter = el("input", { type: "search", class: "mk-filter", placeholder: "Filter makers by name", "aria-label": "Filter makers by name" });
  const list = el("div", { class: "panel mk-index" });
  const paint = () => {
    const f = filter.value.trim().toLowerCase();
    list.replaceChildren(...ins.index.filter((m) => !f || m.name.toLowerCase().includes(f)).map((m) => {
      const b = m.direction && BADGE[m.direction];
      return el("a", { class: "mk-irow", href: `#/makers/${m.slug}` },
        el("span", { class: "mk-iname" }, show(m.name)),
        el("span", { class: "mk-inum" }, `${m.events}`, el("span", { class: "basis" }, " recalls")),
        el("span", { class: "mk-inum" }, m.ratio !== null && m.ratio !== undefined ? x(m.ratio) : "–", el("span", { class: "basis" }, " vs peers")),
        b ? el("span", { class: `badge ${b[0]}` }, b[1]) : el("span", { class: "badge flat" }, "Not tested"));
    }));
  };
  filter.addEventListener("input", paint);
  paint();

  app.replaceChildren(el("section", { class: "intro" },
    el("p", { class: "eyebrow" }, "Device makers"),
    el("h1", {}, `Class I recalls went from ${pct(sh(first))} of device recalls in ${first.year} to ${pct(sh(last))} in ${last.year}`),
    el("p", { class: "use" }, el("strong", {}, "Use this to "), "check a device maker's recall record against makers of similar devices before signing or renewing a contract."),
    el("p", { class: "lede" },
      `FDA uses class I when a product could cause serious injury or death. There were ${last.class1} class I recall events in ${last.year}, against ${first.class1} in ${first.year}, while recalls overall fell from ${num(first.events)} to ${num(last.events)}. `,
      "Part of that rise may be how FDA classifies, so every comparison below is against other makers in the same years."),
    el("p", { class: "lede" },
      `Each maker card answers one question for a value analysis committee or a contract renewal: does this company recall its products more often than companies selling similar devices, and is that getting better or worse? `,
      `Recalls are counted per 100 product lines, meaning FDA clearances and approvals from the prior ten years, and set against the 10 makers closest in specialty mix and size.`)),
    el("div", { id: "mk-ind", class: "panel chart" }),
    el("p", { class: "muted small" }, "Recall events by the year they began, every maker. Class is published from 2013."),

    el("h2", {}, `Makers whose recalls rose against their peers, ${early} to ${late}`),
    el("p", { class: "context" }, `${ins.tested} makers had enough recalls to test. ${ins.worse.length} moved further above their peers and ${ins.better.length} came closer to them or below, by more than chance would explain, `,
      "counting the uncertainty in the peers' own recalls and holding when each maker's largest peer is left out. ",
      "The figure is recalls against the number expected at the peers' rate. Counts are recalls of products that need an FDA clearance, the ones set against product lines."),
    el("div", { class: "panel" }, ...ins.worse.map((m) => makerRow(m, el("span", { class: "mk-up" }, `${x(m.ratio_early)} → ${x(m.ratio)}`),
      `${m.o1} counted recall events in ${early}, ${m.o2} in ${late} (${m.all_late} in all)`))),
    el("h2", {}, "Makers that improved against their peers"),
    el("div", { class: "panel" }, ...ins.better.map((m) => makerRow(m, el("span", { class: "mk-down" }, `${x(m.ratio_early)} → ${x(m.ratio)}`),
      `${m.o1} counted recall events in ${early}, ${m.o2} in ${late} (${m.all_late} in all)`))),
    el("p", { class: "muted small" }, "Changes from one three-year window to the next partly reverse in the window after (correlation " +
      `${ins.checks.persistence.change_r.toFixed(2)}), so these describe what happened, not what comes next. A maker's level against its peers is steadier (correlation ${ins.checks.persistence.level_r_latest.toFixed(2)} between windows).`),

    el("h2", {}, "Specialties where recalls rose"),
    el("p", { class: "context" }, `Specialties with more recall events in ${late} than in ${span(ins.panel_from)} and a higher rate per 100 product lines, among the ${ins.established} established makers.`),
    el("div", { class: "panel" }, ...top.map((p) => el("div", { class: "mk-row" },
      el("div", { class: "grow" }, el("strong", {}, p.panel), el("div", { class: "meta" }, `${p.events_from} recall events in ${span(ins.panel_from)}, ${p.events_to} in ${late}`)),
      el("div", { class: "mk-fig" }, el("span", { class: "mk-up" }, `${p.rate_from.toFixed(1)} → ${p.rate_to.toFixed(1)}`), el("div", { class: "basis" }, "per 100 product lines"))))),

    el("h2", {}, `Most class I recalls, ${late}`),
    el("div", { class: "panel" }, ...ins.class1_leaders.map((m) => {
      const fig = el("span", {}, `${m.n}`, el("div", { class: "basis" }, "class I events"));
      const meta = `${m.events} recall events in all`;
      if (m.slug) return makerRow(m, fig, meta);
      return el("div", { class: "mk-row" }, el("div", { class: "grow" }, el("strong", {}, show(m.name)), el("div", { class: "meta" }, meta)), el("div", { class: "mk-fig" }, fig));
    })),

    el("h2", {}, `All ${ins.makers} makers with ${ins.method.min_events_card} or more recalls since ${ins.last_year - 9}`),
    filter, list,

    el("h2", {}, "How to read this"),
    el("p", { class: "context" }, "A recall is counted once per event, however many products it covers. Recall counts partly reflect how much a company sells: across makers, recalls grow faster than product lines, which is why peers are matched on size as well as specialty. A higher rate is a reason to ask a vendor about its quality system. On its own it does not show that the products are less safe."),
    el("p", { class: "context" }, "Recalls cannot be tied to a hospital. FDA publishes where a recalled product was distributed, not who bought it, so these cards say nothing about any one hospital's exposure."),
    el("p", { class: "context" }, ins.seed_from_memory ? `Companies are grouped under today's owner from a curated list. ${ins.seed_from_memory} of these makers rest on ownership rows not yet checked against a source; each card says so.` : "Companies are grouped under today's owner from a curated list; each card links the source for its grouping."),
    el("p", { class: "context" }, `${ins.holder_suppressed.length} makers get no ratio because fewer than half of their recalled products that cite a clearance were cleared under a name matched to them, usually private-label or acquired products. Their product lines would be undercounted and their rate overstated.`));

  chart($("#mk-ind")).setOption({
    grid: { left: 52, right: 52, top: 30, bottom: 24 },
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 } },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: ind.map((d) => d.year), ...axis({ splitLine: { show: false } }) },
    yAxis: [{ type: "value", name: "", ...axis() }, { type: "value", ...axis({ splitLine: { show: false }, axisLabel: { color: css("--muted"), formatter: (v) => `${Math.round(v * 100)}%` } }) }],
    series: [
      { type: "bar", name: "Recall events", data: ind.map((d) => d.events), itemStyle: { color: css("--track") }, barWidth: "55%" },
      { type: "line", name: "Class I share", yAxisIndex: 1, data: ind.map((d) => d.class1 / d.events), symbolSize: 5,
        lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") }, tooltip: { valueFormatter: (v) => pct(v, 1) } },
    ],
  });
}

function renderMaker(app, makers, ins, key) {
  const m = makers[key];
  if (!m) { app.replaceChildren(el("p", {}, "No device maker card with that name. ", el("a", { href: "#/makers" }, "See all makers"), ".")); return; }
  const b = m.bench;
  const late = span(ins.late), early = span(ins.early);
  const name = show(m.name);

  const holderPct = m.holder.share === null ? null : pct(m.holder.share);
  const showRoll = Boolean(m.rolling && b && b.holder_ok);
  let summary;
  if (!b) {
    summary = el("p", { class: "context" }, `${name} has fewer than ${ins.method.established} FDA clearances and approvals under the names matched here from the last ten years, so its recalls cannot be set against the products it sells. `,
      `It had ${m.recent_n} recall events from ${ins.last_year - 9} to ${ins.last_year}, ${m.class1_n} of them class I.`);
  } else if (!b.holder_ok) {
    summary = el("p", { class: "context" }, `Only ${holderPct} of ${name}'s recalled products that cite a 510(k) were cleared under a name matched to it, usually because they are private-label or acquired products. `,
      `Its product lines are undercounted here, so no rate against peers is shown. It had ${b.all_late} recall events in ${late}.`);
  } else if (b.ratio === null) {
    summary = el("p", { class: "context" }, `Its peers' rate predicts fewer than ${ins.method.min_expected} counted recalls for ${name} in ${late}, too few to compare. It had ${b.o2}.`);
  } else {
    const dir = b.direction ? BADGE[b.direction] : null;
    const why = b.direction === "no clear change" ? " The change is within what chance would produce once the peers' own counts are allowed to vary."
      : b.direction ? ` The change holds with its largest peer, ${show(b.largest_peer)}, left out.` : "";
    summary = el("div", { class: "summary" },
      el("p", { class: "headline" }, b.ratio >= 1.15 ? `Recalled ${x(b.ratio)} as often as its 10 closest peers in ${late}.`
        : b.ratio <= 0.87 ? `Recalled ${Math.round((1 - b.ratio) * 100)}% less often than its 10 closest peers in ${late}.`
          : `Recalled about as often as its 10 closest peers in ${late}.`),
      el("p", {}, `${b.o2} recall events of products that need a clearance (of ${b.all_late} in all), against ${b.e2.toFixed(1)} expected at the peers' rate. `,
        `That is ${b.rate.toFixed(1)} per 100 product lines a year against ${b.peer_rate.toFixed(1)} for the peers.`),
      b.ratio_early !== null ? el("p", {}, `In ${early} it was at ${x(b.ratio_early)} its peers' rate (${b.o1} counted events). `,
        dir ? el("span", { class: `badge ${dir[0]}` }, dir[1]) : "Too few events to test the change.",
        why ? el("span", { class: "muted small" }, why) : null) : null,
      m.holder.share !== null && m.holder.share < 0.7 ? el("p", { class: "muted small" },
        `${holderPct} of its recalled products that cite a 510(k) were cleared under a name matched to it. The rest may be products whose clearances sit under other names, which would overstate its rate.`) : null);
  }

  const memory = m.seed && m.seed.status === "from memory"
    ? el("p", { class: "notice" }, `Grouping under ${name} (${m.seed.basis}) was written from memory and has not yet been checked against a source.`)
    : m.seed && m.seed.source ? el("p", { class: "muted small" }, `Grouped under ${name}: ${m.seed.basis}. Source: `,
      ...m.seed.source.split("; ").flatMap((u, i) => [i ? ", " : "", el("a", { href: u, target: "_blank", rel: "noopener" }, new URL(u).hostname.replace(/^www\./, ""))]), ".") : null;

  const cmp = (a, ref, more, less) => (a === null || ref === null ? "" : a > ref * 1.15 ? more : a < ref * 0.87 ? less : "about the same as");
  const sev = el("div", { class: "context" },
    m.class1_share !== null ? el("p", {}, `${pct(m.class1_share)} of its recall events since ${ins.last_year - 9} were class I (${m.class1_n} events), `,
      `${cmp(m.class1_share, m.class1_share_expected, "above", "below")} the ${pct(m.class1_share_expected)} for all established makers in the same years.`) : null,
    m.closed_2y !== null ? el("p", {}, `FDA closed ${pct(m.closed_2y)} of its recall events within two years of their start, `,
      `${cmp(m.closed_2y, m.closed_2y_all, "more than", "less than")} the ${pct(m.closed_2y_all)} for all established makers. `,
      `${m.open_old} of the ${m.closed_2y_n} events begun at least two years ago are still open or closed later.`) : null);

  const causes = el("div", { class: "panel" }, ...m.causes.map((c) => el("div", { class: "mk-cause" },
    el("span", { class: "grow" }, c.cause), el("span", { class: "mk-bar" }, el("i", { style: `width:${Math.round(c.share * 100)}%` }), el("b", { style: `left:${Math.round(c.all * 100)}%` })),
    el("span", { class: "mk-num" }, pct(c.share)), el("span", { class: "basis mk-num" }, `${pct(c.all)} all`))));

  const c1 = m.class1_events.length ? el("section", {}, el("h2", {}, "Latest class I recalls"),
    el("div", { class: "panel" }, ...m.class1_events.map((e) => el("div", { class: "twin" },
      el("div", { class: "grow" }, el("strong", {}, e.device || "Device not named"),
        el("div", { class: "meta" }, `${e.date} · ${e.cause} · ${e.status} · FDA recall event ${e.id}`)))))) : null;

  const peers = m.peers ? el("section", {}, el("h2", {}, "The peers"),
    el("p", { class: "context" }, `The 10 established makers closest to ${name} in specialty mix and number of product lines. Matched on what they sell; recalls play no part in the match.`),
    el("div", { class: "panel" }, ...m.peers.map((q) => el("div", { class: "twin" },
      el("div", { class: "grow" }, q.slug ? el("a", { href: `#/makers/${q.slug}` }, show(q.name)) : el("span", {}, show(q.name)),
        el("div", { class: "meta" }, `${q.lines} product lines · mostly ${q.top_panel.toLowerCase()} · ${q.rate === null ? "n/a" : q.rate.toFixed(1)} recalls per 100 lines a year, ${late}`)))))) : null;

  const payYears = Object.keys(m.payments);
  const pay = el("section", {}, el("h2", {}, "Payments to physicians and teaching hospitals"),
    payYears.length ? el("p", { class: "context" }, `${name}'s reporting entities paid ${money(m.payments[payYears.at(-1)].general)} in general payments (consulting, royalties, meals, travel) and ${money(m.payments[payYears.at(-1)].research)} for research in ${payYears.at(-1)}, from Open Payments. `,
      "Worth knowing before a contract or a conflict-of-interest review, and no indication of product quality.") : el("p", { class: "context muted" }, "No Open Payments reporting entity was matched to this company."),
    payYears.length ? el("div", { id: "mk-pay", class: "panel chart mk-short" }) : null,
    m.payers.length ? el("p", { class: "muted small" }, `Matched entities: ${m.payers.map(show).join("; ")}${m.n_payers > m.payers.length ? " and others" : ""}. Companies that also sell drugs report those payments under the same entity.`) : null);

  app.replaceChildren(
    el("p", { class: "eyebrow" }, el("a", { href: "#/makers" }, "Device makers")),
    el("h1", {}, name),
    el("p", { class: "facts" }, m.product_lines ? `${m.product_lines} product lines cleared or approved in the last ten years · mostly ${m.mix.map((p) => `${p.panel.toLowerCase()} ${pct(p.share)}`).join(", ")}` : "Few product lines under the names matched",
      ` · recalls filed under ${m.n_spellings} firm spelling${m.n_spellings === 1 ? "" : "s"}`),
    memory || "",
    el("section", {}, el("h2", {}, "Recalls against peers"), summary,
      showRoll ? el("div", { id: "mk-roll", class: "panel chart" }) : null,
      showRoll ? el("p", { class: "muted small" }, "Recall events per 100 product lines a year, over the three years ending each year. Product lines are clearances and approvals from the ten years before.") : null),
    el("section", {}, el("h2", {}, "How serious, and how long they stay open"), sev),
    el("section", {}, el("h2", {}, "Why recalls happened"),
      el("p", { class: "context" }, `FDA's root cause for each recall event since ${ins.last_year - 9}. The marker shows the share for all established makers.`), causes),
    c1 || "", peers || "", pay,
    el("p", { class: "muted small" }, `Firm spellings matched: ${m.spellings.map(show).join("; ")}${m.n_spellings > m.spellings.length ? " and others" : ""}.`));

  if (showRoll) {
    chart($("#mk-roll")).setOption({
      grid: { left: 44, right: 12, top: 30, bottom: 24 },
      legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: (v) => (v === null || v === undefined ? "n/a" : v.toFixed(1)) },
      xAxis: { type: "category", data: m.rolling.map((d) => d.year), ...axis({ splitLine: { show: false } }) },
      yAxis: { type: "value", ...axis() },
      series: [
        { type: "line", name: name, data: m.rolling.map((d) => d.rate), symbolSize: 6, lineStyle: { color: css("--accent"), width: 2.5 }, itemStyle: { color: css("--accent") } },
        { type: "line", name: "Peers", data: m.rolling.map((d) => d.peer), symbolSize: 4, lineStyle: { color: css("--twin"), width: 2, type: "dashed" }, itemStyle: { color: css("--twin") } },
      ],
    });
  }
  if (payYears.length) {
    chart($("#mk-pay")).setOption({
      grid: { left: 56, right: 12, top: 30, bottom: 24 },
      legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { color: css("--muted"), fontSize: 11 } },
      tooltip: { trigger: "axis", valueFormatter: (v) => money(v) },
      xAxis: { type: "category", data: payYears, ...axis({ splitLine: { show: false } }) },
      yAxis: { type: "value", ...axis({ axisLabel: { color: css("--muted"), formatter: (v) => money(v, 0) } }) },
      series: [
        { type: "bar", name: "General", stack: "p", data: payYears.map((y) => m.payments[y].general), itemStyle: { color: css("--accent") } },
        { type: "bar", name: "Research", stack: "p", data: payYears.map((y) => m.payments[y].research), itemStyle: { color: css("--twin") } },
      ],
    });
  }
}
