import { control } from "./api.js";
import { $, copy, displayCode, element, problem } from "./views.js";
import "./response-builder.js";

export function specEditor(activate) {
  const draft = $("spec-in");
  const output = $("spec-out");
  const save = $("save-draft");
  const editor = $("spec-editor");
  const builder = $("spec-builder");
  const fromJSON = $("spec-builder-mode");
  const edit = $("spec-editor-mode");
  const run = $("run-spec");
  const runDraft = $("run-draft");
  const restore = $("restore-spec");
  let initialized = false;
  let signal;

  async function switchMock(button, revision, body) {
    const restoring = button === restore;
    $("problem").hidden = true;
    $("tab-spec").inert = true;
    restore.disabled = button.disabled = true;
    button.setAttribute("aria-busy", "true");
    try {
      const summary = await control(restoring ? "/restore" : "/run", {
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

  function selectBuilder(active) {
    $("problem").hidden = true;
    editor.hidden = active;
    builder.hidden = !active;
    fromJSON.setAttribute("aria-pressed", String(active));
    edit.setAttribute("aria-pressed", String(!active));
  }

  function openDraft(text, source) {
    if (draft.value.trim() && draft.value !== text && !confirm(`Replace your draft with the ${source} spec?`)) return;
    draft.value = text;
    draft.dispatchEvent(new Event("input"));
    selectBuilder(false);
    draft.setSelectionRange(0, 0);
    draft.focus();
    draft.scrollTop = 0;
  }

  edit.onclick = () => selectBuilder(false);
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
    selectBuilder(true);
  };

  save.onclick = () => window.datathorBuilder.download(draft.value.trimEnd());
  $("tab-spec").oninput = () => { $("problem").hidden = true; };
  draft.oninput = () => {
    runDraft.disabled = !draft.value.trim();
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

  return ({ name, runtime }, activeSignal) => {
    signal = activeSignal;
    if (!runtime) return;
    $("run-command").hidden = true;
    $("run-hint").hidden = run.hidden = runDraft.hidden = false;
    const hint = runtime.modified
      ? `Replaces ${name}. You can still restore ${runtime.original}.`
      : `Temporarily replaces ${name} on this port.`;
    $("draft-hint").textContent = $("run-hint").textContent = hint;
    for (const button of [$("spec-check"), $("download-spec")]) {
      button.classList.replace("primary", "outline");
    }
    restore.hidden = !runtime.modified;
    restore.querySelector("span").textContent = "Restore " + runtime.original;
    restore.title = "Restore " + runtime.original;
    restore.onclick = () => switchMock(restore, runtime.revision, "{}");
    run.onclick = () => switchMock(run, runtime.revision, $("spec-preview").textContent);
    runDraft.onclick = () => switchMock(runDraft, runtime.revision, draft.value);
  };
}
