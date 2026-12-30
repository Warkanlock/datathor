function localURL(path) {
  const url = new URL(path, location.origin);
  if (url.origin !== location.origin || url.username || url.password) {
    throw new Error("Use a route on this mock server.");
  }
  return url;
}

const local = { mode: "same-origin", redirect: "error", cache: "no-store" };

export async function control(path, options = {}) {
  const response = await fetch("/_datathor/api" + path, { ...local, ...options });
  const data = await response.json();
  if (response.ok || (path === "/validate" && data.problems)) return data;
  const problems = data.problems?.map(p => `${p.path ?? p.field}: ${p.message}`).join("\n");
  throw new Error(problems || data.error || data.detail || `HTTP ${response.status}`);
}

function authHeaders(auth, url, token) {
  if (auth.kind === "none") return {};
  if (auth.kind === "api_key") {
    if (auth.header) return { [auth.header]: "local-test" };
    url.searchParams.set(auth.query_param, "local-test");
    return {};
  }
  if (auth.kind === "basic") return { [auth.header]: "Basic " + btoa("local:test") };
  return { [auth.header]: auth.scheme + " " + token };
}

export function mockClient(auth) {
  let bearer;
  return async (path, method, signal) => {
    const url = localURL(path);
    if (auth.kind === "client_credentials" && !bearer) {
      const login = await fetch(localURL(auth.token_path), {
        ...local, signal, method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ grant_type: "client_credentials" }),
      });
      if (!login.ok) throw new Error(`Token request failed with HTTP ${login.status}.`);
      bearer = (await login.json())[auth.token_field];
      if (!bearer) throw new Error(`Token response has no ${auth.token_field} field.`);
    }
    const headers = authHeaders(auth, url, bearer || "local-test");
    const response = await fetch(url, { ...local, signal, method, headers });
    if (response.status === 401 || response.status === auth.unauthorized_status) bearer = null;
    const text = await response.text();
    let body;
    try { body = JSON.parse(text); } catch { body = text; }
    return { status: response.status, ok: response.ok, reason: response.statusText, retry: response.headers.get("Retry-After"), body };
  };
}

const quote = value => "'" + value.replaceAll("'", "'\\''") + "'";

export function curlRequest(auth, method, path) {
  const url = localURL(path);
  const login = auth.kind === "client_credentials";
  const headers = authHeaders(auth, url, login ? "" : "local-test");
  const lines = [];
  if (login) {
    const filter = /^[a-zA-Z_][a-zA-Z_0-9]*$/.test(auth.token_field)
      ? "." + auth.token_field : `.[${JSON.stringify(auth.token_field)}]`;
    lines.push(`TOKEN=$(curl -fsS -X POST ${quote(localURL(auth.token_path).href)} \\`,
      `  | jq -er ${quote(filter)})`, "");
  }
  const flags = method === "HEAD" ? "-I" : method === "GET" ? "-i" : "-i -X " + quote(method);
  const args = [`curl ${flags} ${quote(url.href)}`];
  for (const [name, value] of Object.entries(headers)) {
    const header = name + ": " + value;
    const arg = login ? '"' + header.replace(/["\\$`]/g, "\\$&") + '$TOKEN"' : quote(header);
    args.push(`  -H ${arg}`);
  }
  return [...lines, args.join(" \\\n")].join("\n");
}

function readPath(body, path) {
  return path?.split(".").reduce((obj, key) => obj?.[key], body);
}

export function nextPage(route, path, body) {
  if (route.single || route.style === "none") return null;
  const url = localURL(path);
  const rows = Array.isArray(body) ? body : readPath(body, route.items_path);
  const continuation = readPath(body, route.continuation_path);
  const param = route.page_param;
  switch (route.style) {
    case "cursor":
      if (!continuation) return null;
      url.searchParams.set(param, continuation);
      break;
    case "next_route":
    case "next_url": {
      if (!continuation) return null;
      const next = localURL(continuation);
      if (route.style === "next_route") next.search = url.search;
      return next.href;
    }
    case "last_item_id": {
      const last = rows?.at(-1)?.[route.id_field];
      if (!continuation || last == null) return null;
      url.searchParams.set(param, last);
      break;
    }
    case "page":
    case "offset": {
      const asked = route.size_param && Number(url.searchParams.get(route.size_param));
      const size = Math.min(asked > 0 ? asked : route.default_size, route.max_size);
      if (!Array.isArray(rows) || rows.length < size) return null;
      const raw = url.searchParams.getAll(param).at(-1)?.trim() || "";
      const start = /^[+-]?\d+$/.test(raw) ? Math.max(Number(raw), route.page_base) : route.page_base;
      url.searchParams.set(param, start + (route.style === "page" ? 1 : size));
      break;
    }
    default: return null;
  }
  return url.href;
}
