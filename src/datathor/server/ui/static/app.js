import { control } from "./api.js";
import { specEditor } from "./spec-editor.js";
import { explorer } from "./explorer.js";
import { $, copy, dashboardViews, problem } from "./views.js";

async function start() {
  const tabs = [...document.querySelectorAll("[data-tab]")];
  const updateEditor = specEditor(summary => {
    activate(summary);
    tabs[0].click();
    tabs[0].focus({ preventScroll: true });
    window.scrollTo(0, 0);
  });
  let session, views;

  function activate(summary) {
    // Keep the editor mounted. Stop pending reads before replacing the other panels.
    session?.abort();
    session = new AbortController();
    document.title = summary.name + " | Datathor";
    $("mock").textContent = summary.name;
    $("seed").textContent = summary.seed;
    $("base-url").textContent = location.origin + summary.base_path;
    $("signal").classList.add("ready");
    views = dashboardViews(summary, session.signal);
    views.spec = updateEditor(summary, session.signal);
    explorer(summary, views.faults, session.signal);
  }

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
  activate(await control("/summary"));
  $("copy-url").onclick = () => copy($("base-url").textContent);
  for (const tab of tabs) tab.onclick = () => {
    if (location.hash !== "#" + tab.dataset.tab) history.pushState(null, "", "#" + tab.dataset.tab);
    navigate();
  };
  window.addEventListener("hashchange", navigate);
  navigate();
}

start().catch(problem);
