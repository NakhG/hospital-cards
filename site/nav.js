// Site map: every page belongs to one topic. The header shows the topics as menus, and each page gets a
// "topic › page" line on top and previous/next links at the bottom, so readers can move through a topic in order.
import { el } from "./lib.js";

export const GROUPS = [
  { label: "Follow the dollar", pages: [
    ["dollar/ablation", "Heart ablation", "Device costs outran Medicare's rate"],
    ["dollar/joint", "Knee replacement", "The implant against what a surgery center is paid"],
    ["dollar", "Keytruda and 340B", "What changes for 340B hospitals in 2027"],
    ["site-of-care", "Surgery leaving the hospital", "What moves when Medicare lets surgery go outpatient"],
    ["bundles", "Implants in Medicare bundles", "Implant dollars inside episodes with a target price"],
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

// Top line and bottom links for a page.
export function decorate(app, hash) {
  const hit = locate(hash);
  if (!hit || app.querySelector(".crumbs")) return;
  const { group, page, i } = hit;
  const pages = group.pages;
  app.prepend(el("p", { class: "crumbs" }, el("span", {}, group.label), " › ", el("span", {}, page[1])));
  const prev = pages[i - 1], next = pages[i + 1];
  const link = (p, dir) => el("a", { class: `pn ${dir}`, href: href(p[0]), ...ext(p[0]) },
    el("span", { class: "muted small" }, dir === "prev" ? "← Previous" : "Next →"), el("strong", {}, p[1]));
  app.append(el("nav", { class: "pagenav", "aria-label": `More in ${group.label}` },
    el("p", { class: "eyebrow" }, `More in ${group.label}`),
    el("div", { class: "pn-row" }, prev ? link(prev, "prev") : el("span"), next ? link(next, "next") : el("span")),
    el("div", { class: "pn-all" }, ...pages.filter((p) => p !== page).map((p) => el("a", { href: href(p[0]), ...ext(p[0]) }, p[1]))),
    el("p", { class: "muted small" }, el("a", { href: "#/" }, "← Home"))));
}
