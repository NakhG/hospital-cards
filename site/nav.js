// Site map: every page belongs to one topic. The header shows the topics as menus, and each page gets a
// "topic › page" line on top and previous/next links at the bottom, so readers can move through a topic in order.
import { el } from "./lib.js";

export const GROUPS = [
  { label: "Follow the dollar", pages: [
    ["dollar/ablation", "Heart ablation", "Device costs outran Medicare's rate"],
    ["dollar/joint", "Knee replacement", "The implant against what a surgery center is paid"],
    ["site-of-care", "Surgery leaving the hospital", "What moves when Medicare lets surgery go outpatient"],
    ["bundles", "Implants in Medicare bundles", "Implant dollars inside episodes with a target price"],
    ["dollar", "Keytruda and 340B", "What changes for 340B hospitals in 2027"],
  ]},
  { label: "Supplies and suppliers", pages: [
    ["inputs", "Supplies and services", "Hospitals that spend most for the patients they treat"],
    ["implants", "Implant cost in health systems", "Where a system's hospitals pay above its own best"],
    ["spending", "Where the spending goes", "Supplies, drugs, equipment and services over time"],
    ["equipment", "Equipment purchases", "What hospitals buy and how it has moved"],
    ["makers", "Suppliers", "Generic injectables and the makers behind them"],
    ["transplant", "Transplant organ costs", "What programs spend to acquire each kidney"],
  ]},
  { label: "Hospitals and systems", pages: [
    ["hospitals", "Stress test", "Which hospitals a Medicaid cut and rising costs push into losses"],
    ["memo", "Stress-test memo", "Why the chains are insulated, and what it means for suppliers"],
    ["systems", "Health systems", "How alike hospitals in the same system are"],
    ["buyers", "Hospitals that get sold", "What the books looked like before a sale"],
    ["screen", "Hospital screen", "Every general acute hospital, ranked"],
    ["pricefiles", "Reading price files", "A field guide to hospital price transparency files"],
  ]},
  { label: "Tools and method", pages: [
    ["playbook", "Playbook", "The yearly routine for getting supply money back"],
    ["https://nakhg.github.io/supply-chain-game/", "Game ↗", "Play a hospital, a GPO or a distributor"],
    ["build", "How it's built", "One pipeline from federal files to every number"],
  ]},
];

const href = (p) => (p.startsWith("http") ? p : `#/${p}`);
const ext = (p) => (p.startsWith("http") ? { target: "_blank", rel: "noopener" } : {});

// Find the page for a hash like "#/dollar/joint" or "#/makers/xyz": longest matching path wins.
export function locate(hash) {
  const h = hash.replace(/^#\//, "");
  let hit = null;
  GROUPS.forEach((g) => g.pages.forEach((p, i) => {
    if (p[0].startsWith("http")) return;
    if ((h === p[0] || h.startsWith(p[0] + "/")) && (!hit || p[0].length > hit.page[0].length)) hit = { group: g, page: p, i };
  }));
  return hit;
}

export function renderNav(nav) {
  const closeAll = (except) => nav.querySelectorAll("details").forEach((d) => { if (d !== except) d.open = false; });
  nav.replaceChildren(...GROUPS.map((g) => {
    const d = el("details", { class: "navgroup" },
      el("summary", {}, g.label),
      el("div", { class: "navmenu" }, ...g.pages.map(([p, name, blurb]) =>
        el("a", { href: href(p), ...ext(p), onclick: () => closeAll() }, el("strong", {}, name), el("span", {}, blurb)))));
    d.addEventListener("toggle", () => d.open && closeAll(d));
    return d;
  }));
  document.addEventListener("click", (e) => { if (!nav.contains(e.target)) closeAll(); });
  const mark = () => {
    const hit = locate(location.hash);
    nav.querySelectorAll("summary").forEach((s, k) => s.classList.toggle("on", !!hit && GROUPS[k] === hit.group));
  };
  window.addEventListener("hashchange", () => { closeAll(); mark(); });
  mark();
}

// Chips that jump to each section of a long page. The URL hash is the route, so these scroll rather than link.
function onThisPage(app) {
  const hs = [...app.querySelectorAll("h2")].filter((h) => h.textContent.trim() && !h.closest(".pagenav"));
  if (hs.length < 4) return null;
  return el("nav", { class: "otp", "aria-label": "On this page" }, el("span", { class: "muted small" }, "On this page:"),
    ...hs.map((h) => el("button", { type: "button", onclick: () => h.scrollIntoView({ behavior: "smooth", block: "start" }) },
      h.textContent.trim().split(/[:.,]/)[0].slice(0, 48))));
}

// Pages outside the topics (hospital cards, briefs) still get a way onward.
function fallback(app) {
  app.append(el("nav", { class: "pagenav", "aria-label": "Where next" },
    el("p", { class: "eyebrow" }, "Where next"),
    el("div", { class: "pn-all" },
      el("a", { href: "#/screen" }, "Every hospital, ranked"),
      el("a", { href: "#/hospitals" }, "The stress test"),
      el("a", { href: "#/systems" }, "Health systems"),
      el("a", { href: "#/" }, "Home"))));
}

// Top line and bottom links for a page.
export function decorate(app, hash) {
  if (app.querySelector(".crumbs, .pagenav")) return;
  const hit = locate(hash);
  if (!hit) { fallback(app); return; }
  const { group, page, i } = hit;
  const pages = group.pages;
  app.prepend(el("p", { class: "crumbs" }, el("span", {}, group.label), " › ", el("span", {}, page[1])));
  const otp = onThisPage(app);
  if (otp) {
    // Right after the headline and the short paragraphs that introduce it.
    let after = app.querySelector("h1");
    while (after && after.nextElementSibling && after.nextElementSibling.matches("p.deck, p.use, p.lede, p.byline")) after = after.nextElementSibling;
    (after || app.querySelector(".crumbs")).after(otp);
  }
  const gi = GROUPS.indexOf(group), nextGroup = GROUPS[gi + 1];
  const prev = pages[i - 1];
  const next = pages[i + 1] || (nextGroup && [...nextGroup.pages[0].slice(0, 1), `Next topic: ${nextGroup.label}`]);
  const link = (p, dir) => el("a", { class: `pn ${dir}`, href: href(p[0]), ...ext(p[0]) },
    el("span", { class: "muted small" }, dir === "prev" ? "← Previous" : "Next →"), el("strong", {}, p[1]));
  app.append(el("nav", { class: "pagenav", "aria-label": `More in ${group.label}` },
    el("p", { class: "eyebrow" }, `More in ${group.label}`),
    el("div", { class: "pn-row" }, prev ? link(prev, "prev") : el("span"), next ? link(next, "next") : el("span")),
    el("div", { class: "pn-all" }, ...pages.filter((p) => p !== page).map((p) => el("a", { href: href(p[0]), ...ext(p[0]) }, p[1]))),
    el("p", { class: "muted small" }, el("a", { href: "#/" }, "← Home"))));
}
