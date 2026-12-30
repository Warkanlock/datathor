import { control } from "./api.js";
import { $, copy, displayCode, element, problem } from "./views.js";
import { specLibrary } from "./spec-library.js";
import "./response-builder.js";

export function specEditor(activate) {
  const draft = $("spec-in");
  const output = $("spec-out");
  const save = $("save-draft");
  const modes = [...document.querySelectorAll(".spec-modes button")];
  const fromJSON = $("spec-builder-mode");
  const saved = $("spec-saved-mode");
  const saveEditor = $("save-editor");
  const run = $("run-spec");
  const runDraft = $("run-draft");
  const restore = $("restore-spec");
  let initialized = false;
  let editing, signal;

  async function switchMock(button, revision, path, body) {
    $("problem").hidden = true;
    $("tab-spec").inert = true;
    restore.disabled = button.disabled = true;
    button.setAttribute("aria-busy", "true");
    try {
      const summary = await control(path, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Datathor-Revision": String(revision) },
        body,
      });
      activate(summary);
    } catch (error) {
      problem(error);
      $("problem").scrollIntoView({ block: "nearest" });
    } finally {
      $("tab-spec").inert = false;
      restore.disabled = button.disabled = false;
      button.removeAttribute("aria-busy");
    }
  }

  function selectMode(name) {
    $("problem").hidden = true;
    for (const button of modes) {
      const panel = $(button.getAttribute("aria-controls"));
      panel.hidden = panel.id !== "spec-" + name;
      button.setAttribute("aria-pressed", String(!panel.hidden));
    }
  }

  function openDraft(text, source, entry) {
    if (draft.value.trim() && draft.value !== text && !confirm(`Replace your draft with the ${source} spec?`)) return;
    editing = entry;
    draft.value = text;
    draft.dispatchEvent(new Event("input"));
    selectMode("editor");
    draft.setSelectionRange(0, 0);
    draft.focus();
    draft.scrollTop = 0;
  }

  $("spec-editor-mode").onclick = () => selectMode("editor");
  fromJSON.onclick = async () => {
    if (!initialized) {
      fromJSON.disabled = true;
      try {
        await Promise.all([import("./response-spec.js"), import("./spec-lint.js")]);
        window.datathorBuilder.bind({
          showJSON: displayCode,
          bindClipboard(button, current) { button.onclick = () => copy(current().textContent); },
          editSpec: text => openDraft(text, "generated"),
        });
        initialized = true;
      } catch (error) {
        problem(error);
        return;
      } finally {
        fromJSON.disabled = false;
      }
    }
    selectMode("builder");
  };

  save.onclick = () => window.datathorBuilder.download(draft.value.trimEnd());
  $("tab-spec").oninput = () => { $("problem").hidden = true; };
  draft.oninput = () => {
    saveEditor.disabled = runDraft.disabled = !draft.value.trim();
    if (saveEditor.disabled) editing = undefined;
    save.hidden = true;
    output.replaceChildren();
  };
  $("spec-load-current").onclick = async () => {
    const previous = draft.value;
    try {
      const spec = await control("/spec", { signal });
      if (draft.value !== previous) return;
      openDraft(JSON.stringify(spec, null, 2), "running");
    } catch (error) { if (error.name !== "AbortError") problem(error); }
  };
  $("spec-check").onclick = async () => {
    const body = draft.value;
    try {
      const result = await control("/validate", { method: "POST", body, signal });
      if (draft.value !== body) return;
      output.replaceChildren();
      save.hidden = !result.ok;
      if (result.ok) {
        const counts = Object.entries({ entity: result.entities, endpoint: result.endpoints, reference: result.references })
          .map(([label, count]) => count + " " + (count === 1 ? label : label === "entity" ? "entities" : label + "s"));
        output.append(element("strong", "Valid spec. " + counts.join(", "), "valid"));
        for (const warning of result.warnings) output.append(element("p", warning, "warning"));
      } else {
        for (const issue of result.problems) output.append(element("p", issue.path + "  " + issue.message, "warning"));
      }
    } catch (error) { if (error.name !== "AbortError") problem(error); }
  };

  return (summary, activeSignal) => {
    signal = activeSignal;
    const { name, runtime } = summary;
    if (!runtime) return;
    $("run-command").hidden = true;
    $("run-hint").hidden = run.hidden = runDraft.hidden = false;
    const hint = runtime.modified
      ? `Run replaces ${name}. You can restore ${runtime.original}.`
      : `Run temporarily replaces ${name} on this port.`;
    $("draft-hint").textContent = $("run-hint").textContent = $("saved-hint").textContent = hint;
    for (const button of [$("spec-check"), $("download-spec")]) {
      button.classList.replace("primary", "outline");
    }
    restore.hidden = !runtime.modified;
    restore.querySelector("span").textContent = "Restore " + runtime.original;
    restore.title = "Restore " + runtime.original;
    restore.onclick = () => switchMock(restore, runtime.revision, "/restore", "{}");
    run.onclick = () => switchMock(run, runtime.revision, "/run", $("spec-preview").textContent);
    runDraft.onclick = () => switchMock(runDraft, runtime.revision, "/run", draft.value);

    const library = specLibrary(summary, signal, {
      edit: entry => openDraft(entry.spec, "saved", entry),
      run: (button, entry) => switchMock(button, runtime.revision, "/specs/" + entry.id + "/run", JSON.stringify({ version: entry.version })),
      show: () => saved.click(),
    });
    saved.hidden = saveEditor.hidden = $("save-preview").hidden = false;
    saveEditor.onclick = () => library.save(draft.value, editing, entry => { editing = entry; });
    $("save-preview").onclick = () => library.save($("spec-preview").textContent);
    $("save-current").onclick = () => library.save(undefined, runtime.saved);
    saved.onclick = () => {
      selectMode("saved");
      library.refresh();
    };
    return () => { if (!$("spec-saved").hidden) library.refresh(); };
  };
}
