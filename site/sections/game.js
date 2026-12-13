// The supply chain game: pick a player (health system, GPO or distributor), face five situations drawn from that
// player's bank of 100, and choose a move. Content: site/game/players.json and site/game/bank_*.json
// (rules in site/game/AUTHORING.md, checked by scripts/check_game_bank.py).
import { el } from "../lib.js";

const ROUNDS = 5;
const sign = (v) => (v > 0 ? `+${v}` : `${v}`);
const shuffle = (a) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
const best = (s) => s.options.reduce((b, o, i, a) => (o.margin + o.trust > a[b].margin + a[b].trust ? i : b), 0);

let DATA = null;
async function load() {
  if (DATA) return DATA;
  const get = (f, empty = []) => fetch(`game/${f}`).then((r) => (r.ok ? r.json() : empty)).catch(() => empty);
  const players = await get("players.json");
  const banks = (await Promise.all(players.players.flatMap((p) => [...["a", "b"].map((h) => get(`bank_${p.id}_${h}.json`)), get(`y2032/bank_${p.id}.json`)]))).flat();
  DATA = { ...players, banks, trends: await get("y2032/trends.json", {}) };
  return DATA;
}

// Five situations, each from a different play, in random order.
function deal(D, role, year) {
  const byPlay = {};
  for (const s of shuffle(D.banks.filter((s) => s.role === role && (s.year || 2027) === year))) (byPlay[s.play] ||= []).push(s);
  return shuffle(Object.keys(byPlay)).slice(0, ROUNDS).map((p) => byPlay[p][0]);
}

function meters(st) {
  const m = (label, v) => el("div", { class: "g-meter" }, el("span", {}, label), el("strong", { class: v > 0 ? "up" : v < 0 ? "down" : "" }, sign(v)));
  return el("div", { class: "g-meters" }, m("Money", st.margin), m("Trust", st.trust), el("span", { class: "muted small" }, `Situation ${Math.min(st.i + 1, st.hand.length)} of ${st.hand.length}`));
}

function verdict(st) {
  const max = st.hand.reduce((a, s) => a + s.options[best(s)].margin + s.options[best(s)].trust, 0), got = st.margin + st.trust;
  if (st.trust < 0 && st.margin > 0) return ["You made money and spent trust to do it.", "That usually comes due at the next renewal, audit or surgeon meeting. The best moves in this game gain on both."];
  if (got >= max - 1) return ["You played it like a veteran.", "You found the moves that make money and keep the relationship, which is the whole job."];
  if (got >= max / 2) return ["Solid, with money left on the table.", "Look at the plays below where the best move differed from yours."];
  return ["The other side won this round.", "Each situation below names the play behind it. They are learnable."];
}

export default {
  path: "game",
  nav: "Game",
  async render(app, params) {
    const D = await load();
    const P = Object.fromEntries(D.players.map((p) => [p.id, p]));
    const playName = (role, id) => P[role].plays.find((x) => x.id === id);

    let year = params && params[0] === "2032" ? 2032 : 2027;
    const has2032 = D.banks.some((s) => s.year === 2032);
    const pick = () => app.replaceChildren(el("article", { class: "memo game" },
      el("p", { class: "eyebrow" }, "The supply chain game · three players, one pile of money"),
      el("h1", {}, "A hospital, its purchasing group and its distributor each try to keep more of the same supply dollar. Pick a side and see if you can win without burning the relationship"),
      has2032 ? el("div", { class: "g-years" }, ...[2027, 2032].map((y) => el("button", { class: `g-year${y === year ? " on" : ""}`, onclick: () => { year = y; pick(); } }, y === 2027 ? "Play in 2027" : "Play in 2032"))) : null,
      year === 2032 ? el("p", { class: "g-goal" }, el("strong", {}, "2032 edition. "), "The same game five years on, if today's trends come to pass: surgery and heart procedures keep leaving the hospital, Medicare bundles carry the implant risk, tariffs and nearshoring reshape supply, AI agents do much of the buying, and every implant is tracked. Each situation names the trend behind it. These are projections, not forecasts.") : null,
      el("p", { class: "deck" }, `You get ${ROUNDS} situations drawn at random from the ${year === 2032 ? "2032" : "2027"} set for your player, and choose a move in each. Every move changes two scores.`),
      el("ul", { class: "memo-points" }, el("li", {}, D.meters.margin), el("li", {}, D.meters.trust)),
      el("div", { class: "g-roles" }, ...D.players.map((p) =>
        el("button", { class: "g-role", onclick: () => start(p.id) },
          el("p", { class: "eyebrow" }, `e.g. ${p.example}`),
          el("h3", {}, p.name),
          el("p", {}, p.what),
          el("p", { class: "g-goal" }, el("strong", {}, "Your goal: "), p.goal),
          el("span", { class: "more" }, `Play as ${p.name.split(" (")[0].toLowerCase()} →`)))),
      el("p", { class: "muted small" }, "Situations are illustrative, written from practitioners' experience and reviewed for accuracy; numbers in them are examples, not data. Companies named above are examples of each type, not characters in the game. ",
        el("a", { href: "#/playbook" }, "The playbook behind the game →"))));

    const start = (role) => { play({ role, year, hand: deal(D, role, year), i: 0, margin: 0, trust: 0, log: [] }); window.scrollTo(0, 0); };

    const play = (st) => {
      const s = st.hand[st.i], order = shuffle(s.options.map((_, i) => i));
      const card = el("section", { class: "panel g-sit" },
        el("p", { class: "eyebrow" }, `${P[st.role].name} · ${playName(st.role, s.play).name}`),
        el("h2", {}, s.title), el("p", {}, s.situation),
        el("div", { class: "g-opts" }, ...order.map((i) => el("button", { class: "g-opt", onclick: () => choose(i) }, s.options[i].text))));
      const choose = (i) => {
        const o = s.options[i], b = best(s);
        st.margin += o.margin; st.trust += o.trust; st.log.push({ s, i, b });
        const isBest = i === b, pl = playName(st.role, s.play);
        card.querySelectorAll(".g-opt").forEach((btn, k) => { btn.disabled = true; const idx = order[k]; btn.classList.toggle("chosen", idx === i); btn.classList.toggle("best", idx === b); });
        card.append(el("div", { class: `g-result ${isBest ? "good" : ""}` },
          el("p", {}, el("strong", {}, `${isBest ? "Best move." : "Your move."} Money ${sign(o.margin)}, trust ${sign(o.trust)}. `), o.why),
          isBest ? null : el("p", {}, el("strong", {}, `Best move: ${s.options[b].text} `), s.options[b].why),
          el("p", { class: "muted small" }, el("strong", {}, `The play: ${pl.name}. `), pl.summary),
          s.trend && D.trends[s.trend] ? el("p", { class: "muted small" }, el("strong", {}, "The 2032 trend: "), D.trends[s.trend], ".") : null,
          el("button", { class: "g-next", onclick: () => { st.i++; st.i < st.hand.length ? play(st) : end(st); window.scrollTo(0, 0); } }, st.i + 1 < st.hand.length ? "Next situation →" : "See how you did →")));
        app.querySelector(".g-meters").replaceWith(meters(st));
      };
      app.replaceChildren(el("article", { class: "memo game" },
        el("p", { class: "eyebrow" }, `Playing as ${P[st.role].name} · ${st.year}`),
        el("p", { class: "g-goal" }, el("strong", {}, "Goal: "), P[st.role].goal),
        meters(st), card));
    };

    const end = (st) => {
      const [head, sub] = verdict(st);
      app.replaceChildren(el("article", { class: "memo game" },
        el("p", { class: "eyebrow" }, `${P[st.role].name} · final score`),
        el("h1", {}, head), el("p", { class: "deck" }, sub),
        meters({ ...st, i: st.hand.length - 1 }),
        el("ol", { class: "memo-points" }, ...st.log.map(({ s, i, b }) => {
          const pl = playName(st.role, s.play);
          return el("li", {}, el("strong", {}, `${s.title}. `), i === b ? "You found the best move. " : `Best move: ${s.options[b].text} `,
            el("span", { class: "muted" }, `Play: ${pl.name}. ${pl.summary}`));
        })),
        el("div", { class: "g-again" },
          el("button", { class: "g-next", onclick: () => start(st.role) }, "Play again with new situations"),
          el("button", { class: "g-next alt", onclick: pick }, "Switch player")),
        el("p", { class: "muted small" }, el("a", { href: "#/playbook" }, "Read the playbook behind the game →"))));
    };

    pick();
  },
};
