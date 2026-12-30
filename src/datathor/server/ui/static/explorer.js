import { curlRequest, mockClient, nextPage } from "./api.js";
import { $, authLabel, copy, displayCode, element } from "./views.js";

function listRoutes(routes, select) {
  $("route-count").textContent = routes.length;
  $("endpoints").replaceChildren();
  $("search-routes").value = "";
  $("search-routes").disabled = !routes.length;
  $("request").hidden = !routes.length;
  $("not-found").hidden = !!routes.length;
  $("not-found").textContent = routes.length ? "No matches. Try another path or entity." : "No endpoints in this spec. View data in Records.";
  const buttons = routes.map((route, index) => {
    const button = element("button");
    button.dataset.hit = index;
    button.append(element("span", route.method, "method"), element("code", route.url));
    button.onclick = () => {
      for (const other of buttons) other.setAttribute("aria-pressed", String(other === button));
      select(route);
    };
    $("endpoints").append(button);
    return button;
  });
  $("search-routes").oninput = event => {
    const query = event.target.value.trim().toLowerCase();
    routes.forEach(({ url, entity, method }, index) => {
      buttons[index].hidden = ![url, entity, method].join(" ").toLowerCase().includes(query);
    });
    $("not-found").hidden = buttons.some(button => !button.hidden);
  };
  return buttons;
}

export function explorer(summary, refreshFaults, signal) {
  const { auth, endpoints, entities } = summary;
  const compose = $("composer");
  const size = $("page-size");
  const query = $("query");
  const output = $("endpoint-out");
  const status = $("result-status");
  const call = mockClient(auth);
  let route, page, response, request;
  let previous = [];
  const fields = new Map();
  signal.addEventListener("abort", () => request?.abort(), { once: true });

  function preview(showResponse) {
    $("response-tab").disabled = response == null;
    $("response-tab").setAttribute("aria-pressed", String(showResponse));
    $("curl-tab").setAttribute("aria-pressed", String(!showResponse));
    output.setAttribute("aria-label", showResponse ? "Response body" : "cURL command");
    $("copy-call").title = showResponse ? "Copy response body" : "Copy cURL command";
    displayCode(output, showResponse ? response : curlRequest(auth, page.endpoint.method, page.url));
  }

  function prepare(target, history) {
    request?.abort();
    request = null;
    page = target;
    $("verb").textContent = page.endpoint.method;
    previous = history;
    response = null;
    $("problem").hidden = true;
    $("path").textContent = page.url.slice(location.origin.length);
    $("prev-page").hidden = !previous.length;
    $("next-page").hidden = true;
    $("elapsed").textContent = "";
    $("page-number").textContent = previous.length ? "Page " + (previous.length + 1) : "";
    $("send").disabled = false;
    status.textContent = "";
    status.className = "";
    preview(false);
  }

  function edit() {
    const raw = route.url.replace(/\{([^}]+)\}/g, (match, key) => {
      const input = fields.get(key);
      const value = input.value;
      const invalid = value === "." || value === "..";
      input.setCustomValidity(invalid ? "Enter a record ID." : "");
      return value && !invalid ? encodeURIComponent(value) : match;
    });
    const params = new URLSearchParams(query.value.trim());
    if (!size.disabled && size.value) params.set(route.size_param, size.value);
    const path = location.origin + raw + (params.size ? "?" + params : "");
    prepare({ url: path, endpoint: route }, []);
  }

  function select(endpoint) {
    route = endpoint;
    fields.clear();
    $("variables").replaceChildren();
    for (const [, key] of route.url.matchAll(/\{([^}]+)\}/g)) {
      if (fields.has(key)) continue;
      const label = element("label", key);
      const input = element("input");
      input.required = true;
      input.spellcheck = false;
      input.placeholder = "Record ID";
      label.append(input);
      fields.set(key, input);
      $("variables").append(label);
    }
    const paged = !route.single && route.style !== "none";
    size.disabled = $("size-field").hidden = !paged || !route.size_param;
    size.max = route.max_size;
    size.value = Math.min(3, route.default_size, route.max_size);
    query.value = "";
    query.placeholder = route.filters.length ? route.filters[0] + "=…" : "key=value";
    const details = [];
    if (paged) {
      const style = route.style.replaceAll("_", " ");
      details.push(style[0].toUpperCase() + style.slice(1) + " pagination");
    }
    if (route.continuation_path) details.push("Next: " + route.continuation_path);
    if (route.filters.length) details.push("Filters: " + route.filters.join(", "));
    $("contract").textContent = details.join("   ·   ");
    edit();
  }

  async function send(target, history) {
    prepare(target, history);
    const { url, endpoint } = target;
    const controller = new AbortController();
    request = controller;
    $("send").disabled = true;
    status.textContent = "Sending…";
    const start = performance.now();
    try {
      const result = await call(url, endpoint.method, controller.signal);
      if (controller.signal.aborted) return;
      $("elapsed").textContent = Math.round(performance.now() - start) + " ms";
      response = typeof result.body === "string" ? result.body : JSON.stringify(result.body, null, 2);
      preview(true);
      status.className = result.ok ? "ok" : "error";
      status.textContent = [result.status, result.reason].join(" ").trim();
      if (result.retry) status.append(element("span", "Retry-After: " + result.retry + "s"));
      if (result.ok) {
        const next = nextPage(endpoint, url, result.body);
        if (next && !previous.length) $("page-number").textContent = "Page 1";
        $("next-page").hidden = !next;
        $("next-page").onclick = () => {
          const continuation = endpoint.style === "next_route"
            ? endpoints.find(item => item.url === summary.base_path + endpoint.next_route)
            : endpoint;
          send({ url: next, endpoint: continuation || endpoint }, [...previous, target]);
        };
      }
      if (!$("tab-endpoints").hidden && matchMedia("(max-width: 800px)").matches) {
        output.closest(".inspector").scrollIntoView({ block: "nearest" });
      }
    } catch (error) {
      if (controller.signal.aborted) return;
      status.className = "error";
      status.textContent = error instanceof TypeError ? "Connection failed. Send again." : error.message;
    } finally {
      if (!controller.signal.aborted) {
        request = null;
        $("send").disabled = false;
        refreshFaults();
      }
    }
  }

  $("auth-kind").textContent = authLabel(auth.kind);
  $("auth-path").textContent = auth.kind === "none" ? "" : auth.token_path || auth.header || auth.query_param || "";
  $("add-rule").onclick = () => {
    $("f-path").value = page.endpoint.url.slice(summary.base_path.length);
    $("f-path").dispatchEvent(new Event("input", { bubbles: true }));
    location.hash = "faults";
  };
  $("prev-page").onclick = () => send(previous.at(-1), previous.slice(0, -1));
  $("curl-tab").onclick = () => preview(false);
  $("response-tab").onclick = () => preview(true);
  $("copy-call").onclick = () => copy(output.textContent);
  compose.oninput = edit;
  compose.onsubmit = event => {
    event.preventDefault();
    if (!request) send(page, previous);
  };
  document.addEventListener("keydown", event => {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && !$("tab-endpoints").hidden && route) {
      event.preventDefault();
      compose.requestSubmit();
    }
  }, { signal });

  const buttons = listRoutes(endpoints, select);
  if (!buttons.length) return;
  const rows = new Map(entities.map(entity => [entity.name, entity.rows]));
  const score = item => item.single ? -1 : rows.get(item.entity) || 0;
  const first = endpoints.reduce((a, b) => score(b) > score(a) ? b : a);
  buttons[endpoints.indexOf(first)].click();
  refreshFaults();
}
