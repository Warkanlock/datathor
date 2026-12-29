import { control } from "./api.js";
import { specEditor } from "./spec-editor.js";
import { explorer } from "./explorer.js";
import { $, copy, dashboardViews, problem } from "./views.js";

async function start() {
  const summary = await control("/summary");
  document.title = summary.name + " | Datathor";
  $("mock").textContent = summary.name;
  $("seed").textContent = summary.seed;
  $("base-url").textContent = location.origin + summary.base_path;
  $("signal").classList.add("ready");
  $("copy-url").onclick = () => copy($("base-url").textContent);

  const tabs = [...document.querySelectorAll("[data-tab]")];
  const views = dashboardViews(summary);
  specEditor();
  explorer(summary, () => views.faults());
  function navigate() {
    const name = location.hash.slice(1);
    const current = tabs.find(button => button.dataset.tab === name) || tabs[0];
    for (const tab of tabs) {
      const active = tab === current;
      $("tab-" + tab.dataset.tab).hidden = !active;
      if (active) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
    $("problem").hidden = true;
    current.scrollIntoView({ block: "nearest", inline: "nearest" });
    views[current.dataset.tab]?.();
  }
  for (const tab of tabs) tab.onclick = () => {
    if (location.hash !== "#" + tab.dataset.tab) history.pushState(null, "", "#" + tab.dataset.tab);
    navigate();
  };
  window.addEventListener("hashchange", navigate);
  navigate();
}

start().catch(problem);
