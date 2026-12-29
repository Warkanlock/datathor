"use strict";

(() => {
  const scalars = new Set([
    "string", "integer", "number", "boolean", "email", "uuid", "slug", "word", "sentence", "url", "phone",
    "iso_date", "iso_datetime", "unix_timestamp", "currency_code", "country_code", "language_code", "company_name",
    "person_name", "first_name", "last_name", "job_title", "city", "street_address", "postal_code", "iban", "bic",
  ]);
  const signals = {
    cursor: ["cursor"], next_route: ["cursor", "next_url"], next_url: ["next_url"], last_item_id: ["has_more"],
    page: [], offset: [], none: [],
  };
  const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const isName = value => typeof value === "string" && value.length > 0;
  const isLocalPath = value => isName(value) && value.startsWith("/") && !value.startsWith("//") && !value.includes("\\");
  const child = (path, key) => path === "$" ? key : `${path}.${key}`;

  // JSON.parse drops duplicate keys and source locations. Index the original tokens before checking the spec.
  function indexSource(text, offsets, report) {
    const tokens = /"(?:\\.|[^"\\])*"|[{}\[\],:]|[^ \n\r\t{}\[\],:"]+|"/g;
    let token = tokens.exec(text);
    function take() {
      const current = token[0];
      token = tokens.exec(text);
      return current;
    }
    function fail(path, message, offset = token?.index ?? text.length) {
      report(path, message, "error", offset);
      throw new SyntaxError();
    }

    function visit(path, depth) {
      if (depth > 128) fail(path, "Reduce the nesting depth to 128 levels for this preview.");
      if (!token) fail(path, "Enter a JSON value.");
      const start = token.index;
      const first = take();
      if (first !== "{" && first !== "[") {
        try { JSON.parse(first); }
        catch { fail(path, "Enter a valid JSON value. Use double quotes for strings.", start); }
        return;
      }

      const keys = new Set();
      const end = first === "{" ? "}" : "]";
      let index = 0;
      while (token?.[0] !== end) {
        if (!token) fail(path, `Close this value with ${end}.`);
        const offset = token.index;
        let key = String(index++);
        if (first === "{") {
          if (!token[0].startsWith('"')) fail(path, "Use double quotes for each property name.");
          try { key = JSON.parse(take()); }
          catch { fail(path, "Enter a valid JSON property name.", offset); }
          if (keys.has(key)) report(child(path, key), "Duplicate key. Only the last value takes effect.", "warning", offset);
          keys.add(key);
          if (token?.[0] !== ":") fail(child(path, key), "Add a colon after the property name.");
          take();
        }
        const target = child(path, key);
        offsets.set(target, offset);
        visit(target, depth + 1);
        if (token?.[0] === end) break;
        if (token?.[0] !== ",") fail(path, `Add a comma or close this value with ${end}.`);
        const comma = token.index;
        take();
        if (token?.[0] === end) fail(path, "Remove the trailing comma.", comma);
      }
      take();
    }
    offsets.set("$", token?.index ?? 0);
    visit("$", 0);
    if (token) fail("$", "Keep one JSON value in this editor.");
  }

  function checkFields(fields, path, entities, report) {
    if (!isObject(fields)) return report(path, "Define fields as an object.");
    for (const [key, field] of Object.entries(fields)) {
      const at = child(path, key);
      if (typeof field === "string") {
        if (!scalars.has(field)) report(at, "Use a known scalar type or a field object.");
        continue;
      }
      if (!isObject(field)) {
        report(at, "Enter a scalar type or a field object.");
        continue;
      }
      if ("enum" in field || field.kind === "enum") {
        if (!Array.isArray(field.enum) || !field.enum.length) report(at + ".enum", "Give enum at least one value in an array.");
        else if (field.source && field.unconfirmed) report(at, "Remove unconfirmed when you give a source.");
        else if (!field.source && !field.unconfirmed) report(at, "Give the enum a source or set unconfirmed to true.", "warning");
      } else if ("ref" in field || field.kind === "ref") {
        const pair = isName(field.ref) ? field.ref.split(".") : [];
        if (pair.length !== 2 || !pair.every(isName)) report(at + ".ref", "Use entity.field for a reference.");
        else if (!Object.hasOwn(entities.get(pair[0])?.fields ?? {}, pair[1])) report(at + ".ref", "Reference an existing entity and field.");
      } else if ("embed" in field || field.kind === "embed") {
        if (!entities.has(field.embed)) report(at + ".embed", "Embed an existing entity.");
      } else if ("fields" in field || field.kind === "object") {
        checkFields(field.fields, at + ".fields", entities, report);
      } else if ("list" in field || field.kind === "list") {
        if (!scalars.has(field.list)) report(at + ".list", "Use a scalar type for the list entries.");
      } else if ("type" in field || field.kind === "scalar") {
        if (!scalars.has(field.type)) report(at + ".type", "Use a known scalar type.");
      } else if (!("decimal" in field || field.integer === true || ["decimal", "integer_range"].includes(field.kind))) {
        report(at, "Define a field type, enum, reference or nested field.");
      }
    }
  }

  function checkRouteFields(route, path, entities, report) {
    const entity = entities.get(route.entity);
    if (!isObject(entity?.fields)) return;
    const params = Array.from(route.path.matchAll(/\{([^{}]+)/g), match => match[1]);
    let owner = entity;
    if (route.from_embed != null) {
      const pair = isName(route.from_embed) ? route.from_embed.split(".", 3) : [];
      owner = entities.get(pair[0]);
      if (pair.length !== 2 || !pair.every(isName) || owner?.fields?.[pair[1]]?.embed !== route.entity) {
        return report(path + ".from_embed", "Use parent.field for a field that embeds this entity.");
      }
      if (route.single && params.length !== 2) return report(path + ".path", "Add separate parent and child path parameters.");
    }
    if (!params.length && (route.single || route.from_embed)) report(path + ".path", "Add a path parameter such as {id}.");
    const cursor = route.pagination?.style === "next_route" ? route.pagination.param ?? "cursor" : null;
    for (const [index, param] of params.entries()) {
      const target = route.single && index === 1 ? entity : owner;
      if (param !== cursor && !Object.hasOwn(target.fields, param)) {
        report(path + ".path", `Use a field on ${target.name} in place of {${param}}.`);
        break;
      }
    }
    if (!("filters" in route)) return;
    if (!isObject(route.filters)) return report(path + ".filters", "Define filters as an object.");
    for (const [key, filter] of Object.entries(route.filters)) {
      const [field, op, extra] = typeof filter === "string" ? filter.split(":", 3) : [];
      const at = child(path + ".filters", key);
      if (field === undefined || !Object.hasOwn(entity.fields, field)) report(at, `Use a field on ${entity.name} for this filter.`);
      else if (extra !== undefined || (op && !["eq", "ne", "gt", "gte", "lt", "lte", "contains"].includes(op))) {
        report(at, "Use eq, ne, gt, gte, lt, lte or contains.");
      }
    }
  }

  function checkEndpoint(route, path, entities, report) {
    if (!isObject(route)) return report(path, "Define the endpoint as an object.");
    if (!isLocalPath(route.path)) report(path + ".path", "Use a local path that starts with /.");
    else checkRouteFields(route, path, entities, report);
    if (!entities.has(route.entity)) report(path + ".entity", "Use the name of an existing entity.");
    if ("method" in route && !(isName(route.method) && /^(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)$/i.test(route.method))) {
      report(path + ".method", "Use GET, POST, PUT, PATCH, DELETE, HEAD or OPTIONS.");
    }
    if ("envelope" in route && !isObject(route.envelope)) report(path + ".envelope", "Define the envelope as an object.");
    if (!("pagination" in route)) return;
    const at = path + ".pagination";
    if (!isObject(route.pagination)) return report(at, "Define pagination as an object.");
    const {style = "none", default_size = 100, max_size = 1000, page_base = 1, next_route} = route.pagination;
    if (!isName(style) || !Object.hasOwn(signals, style)) {
      report(at + ".style", `Use one of ${Object.keys(signals).join(", ")}.`);
    } else {
      if (style === "next_route" && !isName(next_route)) report(at + ".next_route", "Give next_route a continuation path.");
      const keys = signals[style];
      if (!route.single && keys.length && (route.envelope?.items === "" || !keys.some(key => route.envelope?.[key]))) {
        report(path + ".envelope", `Set an items path and ${keys.join(" or ")} so clients can request the next page.`, "warning");
      }
    }
    for (const [key, size] of Object.entries({default_size, max_size})) {
      if (!Number.isInteger(size) || size < 1 || size > 1000) report(child(at, key), "Use an integer from 1 to 1000.");
    }
    if (Number.isInteger(default_size) && Number.isInteger(max_size) && default_size > max_size) report(at, "Keep default_size at or below max_size.");
    if (![0, 1].includes(page_base)) report(at + ".page_base", "Use 0 or 1 for page_base.");
  }

  function checkSpec(spec, report) {
    if (!isObject(spec)) return report("$", "Start the spec with a JSON object.");
    for (const key of Object.keys(spec)) {
      if (!["datathor", "name", "base_path", "auth", "entities", "endpoints"].includes(key)) report(key, "Remove this unknown spec key.");
    }
    if ("datathor" in spec && spec.datathor !== "1") report("datathor", 'Use the spec version "1".');
    if (!isName(spec.name)) report("name", "Give the spec a name.");
    if ("base_path" in spec && spec.base_path !== "" && !isLocalPath(spec.base_path)) report("base_path", "Use a local path that starts with /.");
    if ("auth" in spec) {
      const methods = ["none", "client_credentials", "api_key", "bearer_static", "basic"];
      if (!isObject(spec.auth)) report("auth", "Define auth as an object.");
      else if ("kind" in spec.auth && !methods.includes(spec.auth.kind)) report("auth.kind", `Use one of ${methods.join(", ")}.`);
      else if (spec.auth.kind === "client_credentials" && !isLocalPath(spec.auth.token_path)) report("auth.token_path", "Give the token endpoint a local path.");
    }
    if (!Array.isArray(spec.entities) || !spec.entities.length) return report("entities", "Add at least one entity in an array.");
    const entities = new Map();
    spec.entities.forEach((entity, i) => {
      const at = `entities.${i}`;
      if (!isObject(entity)) return report(at, "Define the entity as an object.");
      if (!isName(entity.name)) report(at + ".name", "Give the entity a name.");
      else if (entities.has(entity.name)) report(at + ".name", "Give each entity a different name.");
      else entities.set(entity.name, entity);
      if ("count" in entity && (!Number.isInteger(entity.count) || entity.count < 0)) report(at + ".count", "Use a nonnegative integer.");
      if (!isObject(entity.fields) || !Object.keys(entity.fields).length) return report(at + ".fields", "Add at least one field in an object.");
      const id = entity.id_field ?? "id";
      if (!entity.embedded_only && (!isName(id) || !Object.hasOwn(entity.fields, id))) report(at + ".fields", "Declare the ID field or set id_field to an existing field.");
    });
    spec.entities.forEach((entity, i) => {
      if (isObject(entity?.fields)) checkFields(entity.fields, `entities.${i}.fields`, entities, report);
    });
    if ("endpoints" in spec && !Array.isArray(spec.endpoints)) return report("endpoints", "Define endpoints as an array.");
    spec.endpoints?.forEach((route, i) => checkEndpoint(route, `endpoints.${i}`, entities, report));
  }

  function readJSON(text, validate) {
    const issues = [];
    const offsets = new Map();
    const lines = [0, ...Array.from(text.matchAll(/\r\n?|\n/g), match => match.index + match[0].length)];
    function report(path, message, level = "error", offset = offsets.get(path)) {
      const parent = path.includes(".") ? path.slice(0, path.lastIndexOf(".")) : "$";
      const position = offset ?? offsets.get(parent) ?? offsets.get("$") ?? 0;
      let low = 0;
      let high = lines.length;
      while (high - low > 1) {
        const mid = Math.floor((high + low) / 2);
        if (lines[mid] <= position) low = mid;
        else high = mid;
      }
      issues.push({level, path, message, line: low + 1, column: position - lines[low] + 1});
    }
    try {
      indexSource(text, offsets, report);
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
    let value;
    try {
      value = JSON.parse(text);
    } catch {
      if (!issues.some(issue => issue.level === "error")) report("$", "Enter valid JSON.");
      return {value: null, issues};
    }
    if (issues.some(issue => issue.level === "error")) return {value, issues};
    if (validate) validate(value, report);
    return {value, issues};
  }

  window.parseSampleJSON = text => readJSON(text);
  window.lintSpec = text => readJSON(text, checkSpec);
})();
