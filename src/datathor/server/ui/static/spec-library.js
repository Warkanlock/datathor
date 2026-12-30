import { control } from "./api.js";
import { $, problem } from "./views.js";

export function specLibrary({ name, seed, runtime }, signal, { edit, run, show }) {
  const list = $("saved-list");
  const dialog = $("save-spec-dialog");
  const input = $("saved-name");
  const submit = $("confirm-save");
  const cancel = $("cancel-save");
  const error = $("save-error");
  let date;
  let latest = 0;

  function request(path = "", method = "GET", body) {
    const headers = { "X-Datathor-Revision": String(runtime.revision) };
    if (body) headers["Content-Type"] = "application/json";
    return control("/specs" + path, { method, headers, signal, body: JSON.stringify(body) });
  }

  function row(entry) {
    const item = $("saved-row").content.firstElementChild.cloneNode(true);
    const { id, name, endpoints, seed, updated, version } = entry;
    const active = runtime.saved?.id === id && runtime.saved.version === version;
    item.dataset.savedId = id;
    item.querySelector("strong").textContent = name;
    item.querySelector(".valid").hidden = !active;
    date ??= new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
    const count = `${endpoints} endpoint${endpoints === 1 ? "" : "s"}`;
    item.querySelector("p").textContent = `${count} · Seed ${seed} · ${date.format(new Date(updated))}`;
    item.querySelector("[role=group]").setAttribute("aria-label", name);
    item.querySelector("[data-action=run]").onclick = event => run(event.currentTarget, entry);
    item.querySelector("[data-action=edit]").onclick = async () => {
      try {
        const saved = await request("/" + id);
        if (!dialog.open && !$("spec-saved").hidden && !$("tab-spec").hidden) edit(saved);
      } catch (err) { if (!signal.aborted) problem(err); }
    };
    item.querySelector("[data-action=delete]").onclick = async () => {
      if (!confirm(`Delete “${name}” from saved specs?` + (active ? " The mock keeps running." : ""))) return;
      item.inert = true;
      try {
        await request("/" + id, "DELETE", { version });
        await refresh();
      } catch (err) { if (!signal.aborted) problem(err); }
      finally { item.inert = false; }
    };
    return item;
  }

  async function refresh() {
    const loading = ++latest;
    $("problem").hidden = $("saved-empty").hidden = true;
    list.inert = true;
    list.setAttribute("aria-busy", "true");
    try {
      const { specs } = await request();
      if (loading !== latest) return;
      list.replaceChildren(...specs.map(row));
      $("saved-empty").hidden = !!specs.length;
      $("saved-hint").hidden = !specs.length;
    } catch (err) {
      if (!signal.aborted && loading === latest) {
        list.replaceChildren();
        problem(err);
      }
    } finally {
      if (loading === latest) {
        list.inert = false;
        list.removeAttribute("aria-busy");
      }
    }
  }

  async function store(label, spec, source) {
    if (!label || [...label].length > 80) throw new Error("Use a name with 1 to 80 characters.");
    const key = label.toLowerCase();
    const previous = (await request()).specs.find(entry => entry.name.toLowerCase() === key);
    if (!previous) return request("", "POST", { name: label, spec });
    if (!confirm(`Replace “${previous.name}” with this spec and seed ${seed}?`)) return;
    // Use the version the user opened, even if another tab saved a newer one.
    const version = source?.id === previous.id ? source.version : previous.version;
    return request("/" + previous.id, "PUT", { name: label, spec, version });
  }

  function save(spec, source, onSaved) {
    $("problem").hidden = error.hidden = true;
    let suggested = name;
    if (spec !== undefined) {
      try {
        suggested = JSON.parse(spec)?.name;
      } catch (err) {
        problem(new Error("Fix the JSON before saving. " + err.message));
        $("problem").scrollIntoView({ block: "nearest" });
        return;
      }
    }
    input.value = source?.name ?? (typeof suggested === "string" ? suggested : "");
    $("save-hint").textContent = `Stored locally with seed ${seed}.`;
    $("save-spec-form").onsubmit = async event => {
      event.preventDefault();
      error.hidden = true;
      submit.disabled = cancel.disabled = input.readOnly = true;
      try {
        const saved = await store(input.value.trim().normalize("NFC"), spec, source);
        if (!saved) return;
        onSaved?.(saved);
        dialog.close();
        show();
        $("spec-saved-mode").focus();
      } catch (err) {
        error.textContent = err instanceof TypeError ? "Cannot reach the mock. Check the server." : err.message;
        error.hidden = false;
      } finally {
        submit.disabled = cancel.disabled = input.readOnly = false;
      }
    };
    dialog.showModal();
    input.select();
  }

  cancel.onclick = () => dialog.close();
  dialog.oncancel = event => { if (submit.disabled) event.preventDefault(); };
  return { refresh, save };
}
