"use strict";

(() => {
  const lab = document.querySelector(".api-lab");
  const data = window.datathorPages;
  if (!lab || !data) return;

  const find = (selector) => lab.querySelector(selector);
  const collections = [...lab.querySelectorAll('input[name="collection"]')];
  const tasks = find('[value="tasks"]');
  const projects = find('[value="projects"]');
  const back = find("#return-task");
  const formats = lab.querySelectorAll("[aria-pressed]");
  const table = find("#sample-table");
  const json = find("#sample-json");
  const preview = find("pre");
  const copy = find("#copy-page");
  const fail = find("#fail-page");
  const previous = find("#prev-page");
  const next = find("#next-page");

  // Keep both first pages usable if the saved responses fail to load.
  const fields = { tasks: ["taskId", "projectId", "priority"], projects: ["id", "region", "status"] };
  function complete(route) {
    const pages = data[route];
    return Array.isArray(pages) && pages.length && pages.every((page, index) =>
      Array.isArray(page?.items) && page.items.length &&
      page.items.every(row => fields[route].every(field => row?.[field] != null)) &&
      (index === pages.length - 1 ? page.pageInfo?.nextPageCursor === null : !!page.pageInfo?.nextPageCursor)
    );
  }
  if (!Object.keys(fields).every(complete)) return;

  const projectPages = new Map();
  data.projects.forEach((page, number) => {
    for (const row of page.items) projectPages.set(row.id, number);
  });
  let origin;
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

  function followProject(task) {
    origin = { task, index };
    projects.checked = true;
    showPage(projectPages.get(task.projectId));
    back.focus({ preventScroll: true });
  }

  function renderRows(route, items) {
    const body = find(`tbody[data-collection="${route}"]`);
    body.replaceChildren();
    for (const item of items) {
      const row = body.insertRow();
      if (origin && item.id === origin.task.projectId) {
        row.className = "related";
        row.setAttribute("aria-current", "true");
      }
      for (const field of fields[route]) {
        const cell = row.insertCell();
        if (field === "projectId" && projectPages.has(item.projectId) && !limited) {
          const link = document.createElement("button");
          link.type = "button";
          link.textContent = item.projectId;
          link.title = "Show the project for " + item.taskId;
          link.addEventListener("click", () => followProject(item));
          cell.append(link);
        } else {
          cell.textContent = item[field];
        }
      }
    }
  }

  function render(message) {
    const route = tasks.checked ? "tasks" : "projects";
    const pages = data[route];
    const page = pages[index];
    const first = index * pages[0].items.length + 1;
    const total = pages.reduce((count, page) => count + page.items.length, 0);
    const end = !page.pageInfo.nextPageCursor;
    renderRows(route, page.items);
    back.hidden = !origin || limited;
    if (origin) back.textContent = "Back to " + origin.task.taskId;
    lab.classList.toggle("limited", limited);
    find(".sample-status").textContent = limited ? "429" : "200 OK";
    const requested = limited ? index + 1 : index;
    const cursor = requested && pages[requested - 1].pageInfo.nextPageCursor;
    find("#sample-page").textContent = `Page ${requested + 1} of ${pages.length}`;
    find("#sample-param").textContent = cursor ? `page-cursor=${cursor}` : `page-size=${pages[0].items.length}`;
    const range = `${first}–${first + page.items.length - 1} of ${total} ${route}`;
    find("#sample-range").textContent = limited ? `Last success · ${range}` : range;
    find("#sample-update").textContent = limited ? `Page ${requested + 1} failed · Retry-After: 1s` : message || "";
    table.caption.textContent = limited ? `Last successful page of ${route}` : `Page ${index + 1} of ${route}`;
    find(".json-tools > span").textContent = limited ? "Rate limit" : "Selected fields";
    renderJSON(limited ? { error: "fault", message: "datathor fault returned status 429" } : page);

    previous.disabled = !index || limited;
    fail.disabled = end;
    fail.querySelector("span").textContent = limited ? "Cancel" : "Hit rate limit";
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

  for (const input of collections) {
    input.addEventListener("change", () => {
      origin = null;
      showPage(0);
    });
  }
  back.addEventListener("click", () => {
    const source = origin;
    origin = null;
    tasks.checked = true;
    showPage(source.index);
    const row = data.tasks[source.index].items.indexOf(source.task);
    const target = table.hidden ? tasks : find('tbody[data-collection="tasks"]').rows[row].querySelector("button");
    target.focus({ preventScroll: true });
  });
  previous.addEventListener("click", () => showPage(index - 1));
  next.addEventListener("click", () => {
    const page = data[tasks.checked ? "tasks" : "projects"][index];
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
  document.querySelector("#playground [data-fallback]").hidden = true;
  document.querySelectorAll("#playground [data-enhanced]").forEach(el => { el.hidden = false; });
})();
