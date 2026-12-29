import { control } from "./api.js";

export const $ = id => document.getElementById(id);

export function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
}

export function problem(error) {
  $("problem").hidden = false;
  $("problem").textContent = error instanceof TypeError ? "Could not reach the mock. Check the server and reload this page." : error.message;
}

let notification;
export async function copy(value) {
  try {
    await navigator.clipboard.writeText(value);
    $("notice").textContent = "Copied";
  } catch {
    $("notice").textContent = "Clipboard unavailable. Select and copy the text.";
  }
  clearTimeout(notification);
  notification = setTimeout(() => { $("notice").textContent = ""; }, 2300);
}

// Leave large replies as one text node so the browser can scroll them smoothly.
export function displayCode(node, text) {
  if (text.length > 100000) {
    node.textContent = text;
  } else {
    const content = document.createDocumentFragment();
    let offset = 0;
    for (const token of text.matchAll(/"(?:\\.|[^"\\])*"|'[^']*'|\b(?:true|false|null|curl|jq|TOKEN)\b|-?\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b/g)) {
      const word = token[0];
      const end = token.index + word.length;
      const kind = text[end] === ":" ? "field" : /^['"]/.test(word) ? "string" : "value";
      content.append(text.slice(offset, token.index), element("span", word, kind));
      offset = end;
    }
    content.append(text.slice(offset));
    node.replaceChildren(content);
  }
  node.scrollTop = 0;
}

function table(columns, rows) {
  const area = element("div", null, "scroll");
  area.tabIndex = 0;
  const grid = element("table");
  const top = grid.createTHead().insertRow();
  for (const column of columns) top.append(element("th", column));
  const body = grid.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      cell.textContent = typeof value === "object" ? JSON.stringify(value) : value ?? "";
    }
  }
  area.append(grid);
  return area;
}

export const authLabel = kind => ({
  none: "No authentication", client_credentials: "Client credentials", api_key: "API key", basic: "Basic", bearer_static: "Bearer token",
})[kind] || kind;

function overview(summary) {
  const entities = summary.entities.map(e => [
    e.name + (e.embedded_only ? " (embedded)" : ""), e.rows, e.id_field, e.depends_on.join(", ") || "None", e.fields.join(", "),
  ]);
  $("entities").replaceChildren(table(["Entity", "Rows", "ID field", "Depends on", "Fields"], entities));
  for (const warning of summary.warnings) $("warnings").append(element("p", warning, "warning"));
  const auth = summary.auth;
  const details = { Method: authLabel(auth.kind) };
  if (auth.kind !== "none") Object.assign(details, { "Token path": auth.token_path, Header: auth.header, "Query parameter": auth.query_param });
  if (auth.token_path) details["Expiry"] = auth.expires_in + " seconds";
  for (const [name, value] of Object.entries(details)) {
    if (value) $("auth").append(element("dt", name), element("dd", value));
  }
}

function records(summary) {
  const pick = $("entity-pick");
  const limit = 25;
  let data;
  let active;
  for (const entity of summary.entities) pick.add(new Option(`${entity.name} (${entity.rows})`, entity.name));

  function render() {
    const result = $("records-out");
    const { offset, rows, total } = data;
    const end = offset + rows.length;
    $("records-meta").textContent = rows.length ? `${offset + 1}–${end} of ${total} records` : "No records in this entity.";
    $("records-prev").disabled = offset === 0;
    $("records-next").disabled = end >= total;
    const asTable = $("show-table").getAttribute("aria-pressed") === "true";
    if (asTable && rows.length) {
      const columns = [...new Set(rows.flatMap(row => Object.keys(row)))];
      result.replaceChildren(table(columns, rows.map(row => columns.map(key => Object.hasOwn(row, key) ? row[key] : ""))));
    } else {
      const preview = element("pre", null, "json");
      preview.tabIndex = 0;
      displayCode(preview, JSON.stringify(rows, null, 2));
      result.replaceChildren(preview);
    }
  }

  async function load(offset = 0) {
    if (!pick.value) return;
    active?.abort();
    active = new AbortController();
    $("records-out").setAttribute("aria-busy", "true");
    $("records-prev").disabled = $("records-next").disabled = $("copy-records").disabled = true;
    try {
      data = await control(`/records/${encodeURIComponent(pick.value)}?offset=${offset}&limit=${limit}`, { signal: active.signal });
      render();
      $("copy-records").disabled = false;
    } catch (error) {
      if (error.name === "AbortError") return;
      data = null;
      $("records-out").replaceChildren();
      $("records-meta").textContent = "Could not load these records.";
      problem(error);
    }
    $("records-out").removeAttribute("aria-busy");
  }

  pick.onchange = () => load();
  $("records-reload").onclick = () => load(data?.offset);
  $("records-prev").onclick = () => load(Math.max(0, data.offset - limit));
  $("records-next").onclick = () => load(data.offset + limit);
  $("copy-records").onclick = () => copy(JSON.stringify(data.rows, null, 2));
  for (const button of [$("show-table"), $("show-json")]) button.onclick = () => {
    $("show-table").setAttribute("aria-pressed", String(button === $("show-table")));
    $("show-json").setAttribute("aria-pressed", String(button === $("show-json")));
    if (data) render();
  };
  return () => { if (!data) load(); };
}

function faults(summary) {
  const form = $("fault-form");
  const mode = $("f-mode");
  const paths = new Set(summary.endpoints.map(e => e.url.slice(summary.base_path.length)));
  for (const path of paths) $("f-path").add(new Option(path, path));
  if (paths.size) $("f-path").selectedIndex = 1;
  const number = id => $("f-" + id).value === "" ? null : $("f-" + id).valueAsNumber;

  function describe() {
    const target = $("f-path").value;
    const collection = summary.endpoints.some(e => !e.single && (target === "*" || e.url === summary.base_path + target));
    mode.querySelector('[value="truncate"]').disabled = !collection;
    if (!collection && mode.value === "truncate") mode.value = "status";
    for (const label of form.querySelectorAll("[data-mode]")) {
      label.hidden = label.dataset.mode !== mode.value;
      label.querySelector("input").disabled = label.hidden;
    }
    const count = number("times");
    const skipped = number("after");
    const skip = skipped ? `Skip ${skipped} matching request${skipped > 1 ? "s" : ""}. ` : "";
    const scope = count > 1 ? `the next ${count} requests` : "the next request";
    const path = target === "*" ? " to any endpoint" : " to " + target;
    $("rule-text").textContent = skip + "Apply this fault to " + scope + path + ".";
  }
  form.oninput = describe;
  describe();

  let refresh = 0;
  async function load() {
    const id = ++refresh;
    try {
      const { faults } = await control("/faults");
      if (id !== refresh) return;
      $("pending").hidden = $("f-clear").hidden = !faults.length;
      $("pending").textContent = faults.length;
      const output = $("faults-out");
      output.replaceChildren();
      if (!faults.length) output.append(element("p", "No pending faults. Requests use the responses in your spec."));
      for (const rule of faults) {
        const item = element("article", null, "rule");
        const title = { status: `HTTP ${rule.status ?? 500}`, slow: `Delay ${rule.delay_ms} ms`, close: "Drop connection", truncate: `Keep ${rule.truncate_to} rows` };
        item.append(element("strong", title[rule.mode]), element("code", rule.path));
        const retry = rule.retry_after == null ? "" : ` · Retry-After: ${rule.retry_after}s`;
        item.append(element("p", `Skip ${rule.after} · ${rule.times} remaining${retry}`));
        output.append(item);
      }
    } catch (error) { problem(error); }
  }

  async function update(options) {
    $("f-add").disabled = $("f-clear").disabled = true;
    $("problem").hidden = true;
    try {
      await control("/faults", options);
      await load();
    } catch (error) { problem(error); }
    $("f-add").disabled = $("f-clear").disabled = false;
  }

  form.onsubmit = event => {
    event.preventDefault();
    const rule = { path: $("f-path").value, mode: mode.value, times: number("times"), after: number("after") };
    if (rule.mode === "status") Object.assign(rule, { status: number("status"), retry_after: number("retry") });
    if (rule.mode === "truncate") rule.truncate_to = number("rows");
    if (rule.mode === "slow") rule.delay_ms = number("delay");
    update({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(rule) });
  };
  $("f-clear").onclick = () => update({ method: "DELETE" });
  $("refresh-faults").onclick = load;
  return load;
}

function specEditor() {
  const draft = $("spec-in");
  const output = $("spec-out");
  draft.oninput = () => output.replaceChildren();
  $("spec-load-current").onclick = async () => {
    const previous = draft.value;
    try {
      const spec = await control("/spec");
      if (draft.value !== previous) return;
      if (previous.trim() && !confirm("Replace your draft with the running spec?")) return;
      draft.value = JSON.stringify(spec, null, 2);
      output.replaceChildren();
    } catch (error) { problem(error); }
  };
  $("spec-check").onclick = async () => {
    const body = draft.value;
    try {
      const result = await control("/validate", { method: "POST", body });
      if (draft.value !== body) return;
      output.replaceChildren();
      if (result.ok) {
        const counts = Object.entries({ entity: result.entities, endpoint: result.endpoints, reference: result.references })
          .map(([label, count]) => count + " " + (count === 1 ? label : label === "entity" ? "entities" : label + "s"));
        output.append(element("strong", "Valid spec. " + counts.join(", "), "valid"));
        for (const warning of result.warnings) output.append(element("p", warning, "warning"));
      } else {
        for (const issue of result.problems) output.append(element("p", issue.path + "  " + issue.message, "warning"));
      }
    } catch (error) { problem(error); }
  };
}

export function dashboardViews(summary) {
  overview(summary);
  specEditor();
  return { records: records(summary), faults: faults(summary) };
}
