// Section registry. Each domain adds one import and one entry here and a module beside it.
// A section module exports default: { path, nav, render(app, params) }.
//   path    first hash segment it owns, e.g. "transplant" for #/transplant/...
//   nav     unused now; the header menus and page links come from site/nav.js (add every new page there)
//   render  draws into the <main> element; params are the remaining hash segments
// Hospital cards (#/<provider number>) and the home page live in app.js.
import inputs from "./inputs.js";
import hospitals from "./hospitals.js";
import screen from "./screen.js";
import systems from "./systems.js";
import buyers from "./buyers.js";
import transplant from "./transplant.js";
import makers from "./makers.js";
import build from "./build.js";
import brief from "./brief.js";
import memo from "./memo.js";
import implants from "./implants.js";
import pricefiles from "./pricefiles.js";
import siteofcare from "./siteofcare.js";
import bundles from "./bundles.js";
import equipment from "./equipment.js";
import spending from "./spending.js";
import dollar from "./dollar.js";
import playbook from "./playbook.js";

// Header menus, the topic line and previous/next links are defined in site/nav.js.
export default [
  inputs,
  hospitals,
  systems,
  buyers,
  makers,
  dollar,
  build,
  brief,
  memo,
  implants,
  pricefiles,
  siteofcare,
  bundles,
  equipment,
  spending,
  playbook,
  screen,
  transplant,
];
