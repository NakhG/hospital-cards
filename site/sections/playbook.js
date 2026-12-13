// Playbook: the yearly routine for getting money back on hospital inputs, and for narrowing physician preference items.
// Practice, not data: links point to the pages whose public data supports an item.
import { el } from "../lib.js";

const item = (title, body, who) => el("li", {}, el("strong", {}, title + " "), body, who ? [" ", el("span", { class: "muted" }, who)] : null);
const link = (href, text) => el("a", { href }, text);

export default {
  path: "playbook",
  nav: null,
  async render(app) {
    app.replaceChildren(el("article", { class: "memo" },
      el("p", { class: "eyebrow" }, "Playbook · for supply chain, value analysis and finance leaders"),
      el("h1", {}, "Most hospitals leave money with their suppliers every year. A yearly routine gets it back, and narrowing surgeons' implant choices saves more"),
      el("p", { class: "deck" }, "Hospitals buy through three kinds of middlemen: a group purchasing organization (GPO), which negotiates contracts for many hospitals at once and is paid fees by suppliers; a distributor, which buys from manufacturers and delivers; and sometimes a third-party logistics firm (3PL), which runs warehousing and delivery for the hospital. Each contract leaves money that is owed back but has to be claimed, checked or negotiated. The biggest single item is the implants and devices surgeons choose by brand, known as physician preference items."),
      el("p", { class: "muted small" }, "This page summarizes common practice among hospital supply chain teams. It is not drawn from this site's data except where a link says so. Any arrangement that shares savings with physicians, or changes what is reported to Medicare, needs legal review."),

      el("h2", {}, "Part 1. Money owed back"),
      el("h3", {}, "Your own invoices"),
      el("ol", { class: "memo-points" },
        item("Check every invoice line against the contract price.", "Suppliers and distributors bill off-contract prices, expired price tiers and the wrong unit (a box billed as each) all the time. Many hospitals pay a recovery firm a share of what it finds; the errors recur, so the money recurs.", "Supply chain or accounts payable, every quarter."),
        item("Collect duplicate payments and unapplied credits.", "Look for invoices paid twice, credit memos never applied and returns never credited.", "Accounts payable, every quarter."),
        item("Confirm you are on the price tier you earned.", "Many contracts lower the price once a hospital reaches a volume or share-of-spend tier. Suppliers rarely say when you qualify.", "Contracting, every quarter.")),
      el("h3", {}, "Suppliers and device makers"),
      el("ol", { class: "memo-points" },
        item("Claim every rebate.", "Volume, market-share and conversion rebates are often paid quarterly, only on a claim, and lapse if no one files.", "Contracting, every quarter."),
        item("Write price protection into contracts.", "Caps on yearly price increases, most-favored pricing, and the right to a lower price offered to others in the region.", "Contracting, at each renewal."),
        item("Claim recall and warranty credits.", "When an implant such as a pacemaker, defibrillator or hip is recalled or fails under warranty, the maker owes a credit. Hospitals often never claim it. Medicare also requires hospitals to report large device credits on the claim, so this is a compliance item as well as money.", "Supply chain with revenue cycle, as recalls occur."),
        item("Price the equipment hidden in disposables.", "Generators, robots and pumps are often placed free in return for buying the maker's disposables. Work out the capital cost built into the disposable price, then negotiate both halves.", "Value analysis and finance, before signing."),
        item("Cap implant prices by case or category.", "A fixed price per construct (a primary knee, a one-level spine fusion) or a ceiling per category. For bill-only implants, which a rep brings to the operating room and the hospital is billed for afterward, audit every bill against the cap.", "Contracting and perioperative services, every case."),
        item("Use reprocessed single-use devices.", "Approved reprocessors clean and resterilize devices such as mapping catheters and compression sleeves, sell them back for less, and credit hospitals for used devices sent in.", "Value analysis, once a year.")),
      el("h3", {}, "Your GPO"),
      el("ol", { class: "memo-points" },
        item("Know your share of the fees.", "Suppliers pay GPOs administrative fees, commonly 3% or less of what members buy. Members negotiate part of that back as a share-back or a dividend. Benchmark your rate.", "Supply chain leadership, every year."),
        item("Weigh the committed tiers.", "GPOs pay better prices to members that commit to buying a set share through their contracts. Take the tier only if the discount is worth the lost flexibility.", "Supply chain leadership, every year."),
        item("Contract locally where you can beat the GPO.", "Implants and other physician preference items often price better in a direct or regional deal; keep the GPO for commodities.", "Contracting, at each renewal."),
        item("Re-bid the GPO itself.", "The threat of switching is the leverage.", "Executive team, every three to five years.")),
      el("h3", {}, "Distributors and 3PLs"),
      el("ol", { class: "memo-points" },
        item("Audit the cost in cost-plus.", "Distributors charge cost plus a markup. Check whether that cost is net of the rebates the distributor collects from manufacturers.", "Supply chain finance, every year."),
        item("Check the fees.", "Fuel surcharges, minimum-order, rush and small-quantity fees against what the contract allows.", "Accounts payable, every quarter."),
        item("Enforce service levels.", "Fill rates and backorders against the penalties written into the contract, which often go unenforced.", "Supply chain operations, every quarter."),
        item("Compare private label on cost per use.", "A distributor's own-brand products can save money; compare what each use costs, not the unit price.", "Value analysis, at each conversion.")),
      el("h3", {}, "Services and equipment upkeep"),
      el("ol", { class: "memo-points" },
        item("Re-bid service contracts.", "Imaging, sterilization and biomedical equipment service can go to an independent service firm or come in-house.", "Clinical engineering, as contracts end."),
        item("Audit purchased services against volume.", ["Laundry, housekeeping and patient transport. On this site's cost-report data, ", link("#/inputs", "hospitals that contracted out housekeeping saw its cost rise about 4% more than peers did"), "."], "Operations finance, every year.")),

      el("h2", {}, "Part 2. Narrowing the implant choices that cost the most"),
      el("p", {}, "Surgeons choose implants, spine hardware, heart rhythm devices, stents and stimulators by brand, often out of training or loyalty to a rep, and the hospital pays whatever that brand charges. Standardizing them is among the largest savings in supply chain and the hardest politically: surgeons control the choice, reps provide real support in the operating room, and outcome evidence is often thin enough for each side to claim its device is better."),
      el("ol", { class: "memo-points" },
        item("Show surgeons their own cost first.", "Each surgeon's implant cost per case beside their peers' for the same procedure, with outcomes alongside. Many have never seen it, and some change on that alone."),
        item("Let surgeons lead.", "A value analysis committee chaired by a respected surgeon, with supply chain doing the analysis. Decisions come from peers, not purchasing."),
        item("Cap the price per category, not the brand.", "Set what the hospital will pay for each category of implant or construct and let surgeons choose any vendor who meets it. This keeps choice and removes most of the price spread, and is often easier to win than cutting vendors."),
        item("Narrow vendors where devices perform alike.", "Two or three vendors per category instead of six, with committed volume in return for a lower price. Joint and device registries help show where outcomes are equivalent."),
        item("Write down how exceptions work.", "A surgeon can still use an off-list device for a documented clinical reason, research or teaching. Without a clear route, surgeons fight the whole program."),
        item("Bring new technology in through one door.", "New devices enter only through value analysis, with a trial period and a price agreed in advance, so a free trial does not become a standing purchase at list price."),
        item("Set rules for reps.", "Credentialing, which cases reps attend, no off-contract device opened in the room, and audits of bill-only invoices against the cap."),
        item("Share savings only within the law.", "Agreements that share part of the savings with surgeons, such as co-management or quality incentive programs, must meet federal rules on payments to physicians."),
        item("Review it every year.", "Compliance by surgeon, re-bid categories, and lower the caps as prices fall.")),

      el("h2", {}, "The yearly calendar"),
      el("ul", { class: "memo-points" },
        el("li", {}, el("strong", {}, "Every quarter: "), "claim rebates, run invoice recovery, claim recall and warranty credits, check fees and service levels."),
        el("li", {}, el("strong", {}, "Before budget season: "), "list contracts up for renewal and set a price-increase target for each."),
        el("li", {}, el("strong", {}, "Each fall, when Medicare's rules come out: "), "compare what you pay for devices with what Medicare's rates assume, procedure by procedure, to find where you pay above it."),
        el("li", {}, el("strong", {}, "Every year: "), "review physician preference categories and the caps."),
        el("li", {}, el("strong", {}, "Every three to five years: "), "re-bid the GPO and the main distributor.")),

      el("h2", {}, "Where this site's data helps"),
      el("ul", { class: "memo-points" },
        el("li", {}, link("#/implants", "Implant cost inside health systems"), ": where a system's hospitals sit above what its own lowest-cost hospitals already reach, year after year. That is where standardization pays first."),
        el("li", {}, link("#/dollar/joint", "Knee replacement"), " and ", link("#/dollar/ablation", "heart ablation"), ": what Medicare assumes the devices cost, the public reference for the fall comparison."),
        el("li", {}, link("#/bundles", "Implants inside Medicare's surgical bundles"), ": where the hospital now answers for implant cost across a whole episode of care."),
        el("li", {}, link("#/inputs", "Supplies and services"), ": hospitals that spend most on supplies for the patients they treat, year after year.")),
      el("p", { class: "muted small" }, "Contract prices, rebates and surgeon-level choices are not public. They come from a hospital's own invoices, contracts and case-costing system, which is where this routine runs.")));
  },
};
