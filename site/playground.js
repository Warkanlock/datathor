"use strict";

(() => {
  const lab = document.querySelector(".seed-lab");
  const data = window.datathorPages;
  if (!lab || !data) return;

  const find = (selector) => lab.querySelector(selector);
  const seeds = [...lab.querySelectorAll('input[name="seed"]')];
  const collection = find("#collection");
  const formats = lab.querySelectorAll("[aria-pressed]");
  const table = find("#sample-table");
  const json = find("#sample-json");
  const preview = find("pre");
  const copy = find("#copy-page");
  const fail = find("#fail-page");
  const previous = find("#prev-page");
  const next = find("#next-page");

  // Keep the three HTML samples if a deployment serves incompatible assets.
  const fields = { tasks: ["taskId", "projectId", "priority"], projects: ["id", "region", "status"] };
  function complete(route) {
    const baseline = data[route]?.["42"];
    if (!Array.isArray(baseline) || !baseline.length || !fields[route]) return false;
    return seeds.every(({ value }) => {
      const pages = data[route][value];
      return Array.isArray(pages) && pages.length === baseline.length && pages.every((page, index) =>
        Array.isArray(page?.items) && page.items.length > 0 && page.items.length === baseline[index].items.length &&
        page.items.every(row => fields[route].every(field => row?.[field] != null)) &&
        (index === pages.length - 1 ? page.pageInfo?.nextPageCursor === null : !!page.pageInfo?.nextPageCursor)
      );
    });
  }
  if (!collection || !seeds.length || ![...collection.options].every(option => complete(option.value))) return;

  let seed = find("input:checked").value;
  let index = 0;
  let limited = false;
  let retryTimer;
  let copyTimer;

  function renderJSON(response) {
    const source = JSON.stringify(response, null, 2);
    const tokens = document.createDocumentFragment();
    let offset = 0;
    for (const match of source.matchAll(/"(?:\\.|[^"\\])*"|-?\d+|null/g)) {
      const value = match[0];
      const span = document.createElement("span");
      span.className = source[match.index + value.length] === ":" ? "property" : value.startsWith('"') ? "string" : "literal";
      span.textContent = value;
      tokens.append(source.slice(offset, match.index), span);
      offset = match.index + value.length;
    }
    tokens.append(source.slice(offset));
    preview.replaceChildren(tokens);
    preview.scrollTop = 0;
    clearTimeout(copyTimer);
    copy.querySelector("span").textContent = "Copy JSON";
  }

  function renderRows(columns, items, original) {
    let changes = 0;
    const body = document.createElement("tbody");
    items.forEach((item, i) => {
      const row = body.insertRow();
      for (const field of columns) {
        const value = document.createElement("span");
        value.textContent = item[field];
        if (item[field] !== original[i][field]) {
          value.className = "changed";
          changes++;
        }
        row.insertCell().append(value);
      }
    });
    columns.forEach((field, i) => { table.tHead.rows[0].cells[i].textContent = field; });
    table.replaceChildren(table.caption, table.tHead, body);
    return changes;
  }

  function render(message) {
    const route = collection.value;
    const pages = data[route][seed];
    const page = pages[index];
    const first = index * pages[0].items.length + 1;
    const total = pages.reduce((count, page) => count + page.items.length, 0);
    const end = !page.pageInfo.nextPageCursor;
    const changes = renderRows(fields[route], page.items, data[route]["42"][index].items);
    const comparison = changes === 1 ? "1 value changed" : `${changes} values changed`;
    lab.classList.toggle("limited", limited);
    find(".sample-status").textContent = limited ? "429" : "200 OK";
    const requested = limited ? index + 1 : index;
    const cursor = requested && pages[requested - 1].pageInfo.nextPageCursor;
    find("#sample-page").textContent = `Page ${requested + 1} of ${pages.length}`;
    find("#sample-param").textContent = cursor ? `page-cursor=${cursor}` : `page-size=${pages[0].items.length}`;
    const range = `${first}–${first + page.items.length - 1} of ${total} ${route}`;
    find("#sample-range").textContent = limited ? `Last success · ${range}` : range;
    find("#sample-update").textContent = limited ? `Page ${requested + 1} failed · Retry-After: 1s` : message || (seed === "42" ? "Seed 42" : comparison);
    table.caption.textContent = limited ? `Last successful page of ${route}` : `Page ${index + 1} of ${route}`;
    find(".json-tools > span").textContent = limited ? "Rate limit" : "Selected fields";
    renderJSON(limited ? { error: "fault", message: "datathor fault returned status 429" } : page);

    previous.disabled = !index || limited;
    fail.disabled = end;
    fail.querySelector("span").textContent = limited ? "Cancel" : end ? "Last page" : `Fail page ${index + 2}`;
    next.querySelector("span").textContent = limited ? `Retry page ${index + 2}` : end ? "First page" : "Next page";
    next.querySelector("use").setAttribute("href", "./icons.svg#" + (limited || end ? "arrow-clockwise" : "arrow-right"));
    next.disabled = limited;
    if (limited) {
      retryTimer = setTimeout(() => {
        next.disabled = false;
        find("#sample-update").textContent = `Page ${index + 2} ready to retry`;
      }, 1000);
    }
  }

  function showPage(number, message) {
    clearTimeout(retryTimer);
    limited = false;
    index = number;
    render(message);
  }

  for (const input of seeds) {
    input.addEventListener("click", () => {
      const replay = seed === input.value;
      seed = input.value;
      showPage(index, replay ? `Seed ${seed} replayed` : seed === "42" ? "Seed 42 restored" : "");
    });
  }
  collection.addEventListener("change", () => showPage(0));
  previous.addEventListener("click", () => showPage(index - 1));
  next.addEventListener("click", () => {
    const page = data[collection.value][seed][index];
    showPage(page.pageInfo.nextPageCursor ? index + 1 : 0, limited ? `Page ${index + 2} recovered` : "");
  });
  fail.addEventListener("click", () => {
    if (limited) return showPage(index);
    limited = true;
    render();
  });

  for (const button of formats) {
    button.addEventListener("click", () => {
      for (const other of formats) other.setAttribute("aria-pressed", String(other === button));
      table.hidden = button.getAttribute("aria-controls") !== table.id;
      json.hidden = !table.hidden;
    });
  }
  copy.addEventListener("click", async () => {
    const source = preview.textContent;
    const label = copy.querySelector("span");
    clearTimeout(copyTimer);
    try {
      await navigator.clipboard.writeText(source);
      if (source !== preview.textContent) return;
      label.textContent = "Copied";
    } catch {
      if (source !== preview.textContent) return;
      window.getSelection().selectAllChildren(preview);
      label.textContent = "Selected";
    }
    copyTimer = setTimeout(() => { label.textContent = "Copy JSON"; }, 2000);
  });

  render();
  find("#sample-route").hidden = true;
  document.querySelectorAll("#playground [data-enhanced]").forEach(el => { el.hidden = false; });
})();
