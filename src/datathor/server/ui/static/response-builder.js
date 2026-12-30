"use strict";

function bindResponseBuilder({showJSON, bindClipboard, editSpec, summarize}) {
  const byId = id => document.getElementById(id);
  const api = window.datathorResponse;
  const builder = byId("spec-builder");
  const sample = byId("sample-response");
  const path = byId("mock-path");
  const count = byId("mock-count");
  const source = byId("record-path");
  const reset = byId("reset-response");
  const format = byId("format-response");
  const preview = byId("spec-preview");
  const copy = byId("copy-spec");
  const download = byId("download-spec");
  const edit = byId("edit-spec");
  const actions = [copy, download, edit, byId("run-spec"), byId("save-preview")].filter(Boolean);
  const summary = byId("spec-summary");
  const error = byId("builder-error");
  const notes = byId("spec-notes");
  const placeholder = byId("preview-placeholder");
  const limit = 100000;
  let parsed;

  function readSample() {
    if (sample.value.length > limit) throw new Error("Paste a shorter response with up to 100,000 characters.");
    const {value, issues} = window.parseSampleJSON(sample.value);
    const issue = issues[0];
    if (issue) {
      const message = issue.level === "warning" ? "Remove the duplicate field name." : issue.message;
      throw new Error(`Line ${issue.line}, column ${issue.column}. ${message}`);
    }
    return value;
  }

  function showCollections() {
    const paths = api.collectionPaths(parsed);
    const selected = api.defaultCollection(parsed, paths);
    source.replaceChildren(...paths.map(key => new Option(key + "[]", key)), new Option("Whole object", ""));
    source.value = selected;
    byId("record-source").hidden = paths.length === 0;
  }

  function render(readInput = true) {
    const empty = !sample.value.trim();
    reset.textContent = empty ? "Use example" : "Clear";
    format.disabled = true;
    for (const button of actions) button.disabled = true;
    preview.hidden = true;
    preview.replaceChildren();
    placeholder.hidden = false;
    placeholder.textContent = empty ? "Paste a response to see the spec." : "Fix the input to preview your spec.";
    error.hidden = notes.hidden = true;
    error.textContent = summary.textContent = "";
    notes.replaceChildren();
    for (const control of [sample, count, path]) control.removeAttribute("aria-invalid");
    if (readInput) parsed = undefined;
    if (empty) {
      byId("record-source").hidden = true;
      return;
    }
    let control = sample;
    try {
      if (parsed === undefined) {
        parsed = readSample();
        showCollections();
      }
      format.disabled = false;
      control = path;
      api.checkPath(path.value);
      control = count;
      if (!count.checkValidity() || !count.value) throw new Error("Choose a whole number from 1 to 1,000 records.");
      control = sample;
      const {spec, warnings, fieldsFound} = api.inferSpec(parsed, {path: path.value, count: count.valueAsNumber, collection: source.value});
      const text = JSON.stringify(spec, null, 2);
      const issue = window.lintSpec(text).issues[0];
      if (issue) throw new Error(issue.message);
      const code = document.createElement("code");
      code.className = "language-json";
      showJSON(code, text);
      preview.replaceChildren(code);
      preview.scrollTop = 0;
      preview.hidden = false;
      placeholder.hidden = true;
      const fields = Object.keys(spec.entities[0].fields).length;
      summary.textContent = summarize ? summarize(fieldsFound)
        : `${fields} field${fields === 1 ? "" : "s"} · ` + spec.endpoints.map(route => "GET " + route.path).join(" · ");
      for (const message of warnings) {
        const note = document.createElement("li");
        note.textContent = message;
        notes.append(note);
      }
      notes.hidden = warnings.length === 0;
      for (const button of actions) button.disabled = false;
    } catch (problem) {
      if (format.disabled) byId("record-source").hidden = true;
      control.setAttribute("aria-invalid", "true");
      error.textContent = problem.message;
      error.hidden = false;
    }
  }

  reset.addEventListener("click", () => {
    const restore = !sample.value.trim();
    sample.value = restore ? sample.defaultValue : "";
    if (restore) {
      path.value = path.defaultValue;
      count.value = count.defaultValue;
    }
    sample.dispatchEvent(new Event("input", {bubbles: true}));
    sample.focus();
  });
  sample.addEventListener("focus", () => {
    if (sample.value === sample.defaultValue) sample.select();
  });
  format.addEventListener("click", () => {
    sample.value = JSON.stringify(parsed, null, 2);
    render(false);
  });
  builder.addEventListener("input", event => {
    render(event.target === sample);
  });
  download.addEventListener("click", () => downloadSpec(preview.textContent));
  if (edit) edit.addEventListener("click", () => editSpec(preview.textContent));
  bindClipboard(copy, () => preview.querySelector("code"));
  const copyRun = byId("copy-run");
  if (copyRun) bindClipboard(copyRun, () => byId("run-code").querySelector("code"));
  render();
  builder.hidden = false;
}

function downloadSpec(text) {
  const file = new Blob([text, "\n"], {type: "application/json"});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "spec.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

window.datathorBuilder = {bind: bindResponseBuilder, download: downloadSpec};
