"use strict";

(() => {
  const isRecord = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const identifier = /^[A-Za-z_][A-Za-z0-9_]*$/;
  const validKey = key => key.trim() && !/[\u0000-\u001f\ud800-\udfff]/u.test(key);
  const collectionKey = /^(items|data|records|results|rows)$/i;

  function checkPath(path) {
    if (!/^\/(?:[a-zA-Z0-9._~-]+\/)*[a-zA-Z0-9._~-]+\/?$/.test(path) || path.split("/").some(part => part === "." || part === "..")) {
      throw new Error("Use a path like /v1/tasks without a host, query or path parameters.");
    }
    if (path.split("/")[1] === "_datathor") throw new Error("The dashboard uses /_datathor. Choose another path.");
  }

  // Also offer the whole object. An array could be a property of one record.
  function collectionPaths(sample) {
    const paths = [];
    function visit(object, prefix, depth) {
      for (const [key, value] of Object.entries(object)) {
        if (!validKey(key) || key.includes(".")) continue;
        const path = prefix + key;
        if (Array.isArray(value) && (value.some(isRecord) || (!value.length && collectionKey.test(key)))) {
          paths.push(path);
        } else if (isRecord(value) && depth < 3) {
          visit(value, path + ".", depth + 1);
        }
      }
    }
    if (isRecord(sample)) visit(sample, "", 0);
    return paths;
  }

  function defaultCollection(sample, paths) {
    if (!paths.length || Object.hasOwn(sample, "id") || Object.hasOwn(sample, "key")) return "";
    return paths.find(path => collectionKey.test(path.split(".").at(-1))) ?? (paths.length === 1 ? paths[0] : "");
  }

  function envelopeFor(sample, path, warnings) {
    const envelope = {items: path};
    let omitted = false;
    function visit(object, prefix, depth) {
      for (const [key, value] of Object.entries(object)) {
        const field = prefix + key;
        if (!validKey(key) || key.includes(".")) omitted = true;
        else if (field === path) continue;
        else if (isRecord(value) && depth < 4) visit(value, field + ".", depth + 1);
        else if (!envelope.total && /^(total|count|total_?count)$/i.test(key) && Number.isInteger(value)) envelope.total = field;
        else if (!envelope.has_more && /^has_?more$/i.test(key) && typeof value === "boolean") envelope.has_more = field;
        else omitted = true;
      }
    }
    visit(sample, "", 0);
    if (omitted) warnings.push("The spec omits extra response metadata. Add pagination or other fields to the envelope if needed.");
    return envelope;
  }

  function scalarType(values, path) {
    if (values.every(value => typeof value === "boolean")) return "boolean";
    if (values.every(Number.isFinite)) return values.every(Number.isInteger) ? "integer" : "number";
    if (!values.every(value => typeof value === "string")) throw new Error(`${path} mixes types. Use one type for this field.`);
    if (values.every(value => /^\d{4}-\d{2}-\d{2}$/.test(value))) return "iso_date";
    if (values.every(value => /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)?$/i.test(value))) return "iso_datetime";
    if (values.every(value => /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i.test(value))) return "uuid";
    if (values.every(value => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value))) return "email";
    if (values.every(value => /^https?:\/\//i.test(value))) return "url";
    return "string";
  }

  function inferSpec(sample, {path, count, collection} = {}) {
    checkPath(path);
    if (!Number.isInteger(count) || count < 1 || count > 1000) throw new Error("Choose a whole number from 1 to 1,000 records.");
    if (!Array.isArray(sample) && !isRecord(sample)) throw new Error("Paste one JSON object or an array of records.");
    const paths = collectionPaths(sample);
    collection ??= defaultCollection(sample, paths);
    if (collection && !paths.includes(collection)) throw new Error("Select a collection from the sample.");
    const single = isRecord(sample) && !collection;
    let rows = single ? [sample] : sample;
    if (collection) rows = collection.split(".").reduce((value, key) => value[key], sample);
    if (!rows.length || !rows.every(isRecord)) throw new Error("Include at least one object and use only objects in the record list.");

    const warnings = [];
    const name = path.split("/").filter(Boolean).at(-1).replace(/[^a-zA-Z0-9_]/g, "_").slice(0, 64);
    const {entities, fieldsFound} = inferEntities(rows, name, count, warnings);
    const envelope = collection ? envelopeFor(sample, collection, warnings) : {items: ""};
    const endpoints = [{path, entity: name, envelope}];
    if (single) endpoints.push({path: path.replace(/\/$/, "") + "/{" + entities[0].id_field + "}", entity: name, single: true});
    return {spec: {datathor: "1", name, entities, endpoints}, warnings, fieldsFound};
  }

  function inferEntities(rows, name, count, warnings) {
    const root = {name, count};
    const entities = [root];
    let fieldCount = 0;
    function fieldsFor(records, prefix, depth) {
      if (depth > 8) throw new Error("Use a sample with at most eight levels of nested fields.");
      const columns = new Map();
      for (const record of records) {
        for (const [key, value] of Object.entries(record)) {
          if (!validKey(key)) throw new Error("Use nonempty field names without control characters.");
          if (!columns.has(key)) {
            if (++fieldCount > 200) throw new Error("Use a smaller sample with at most 200 fields.");
            columns.set(key, []);
          }
          if (value !== null) columns.get(key).push(value);
        }
      }
      return Object.fromEntries(Array.from(columns, ([key, values]) => {
        const label = prefix + key;
        const nullable = values.length < records.length;
        if (!values.length) {
          warnings.push(`${label} only contains nulls. Add a value to infer its type.`);
          return [key, {type: "string", nullable: true, null_rate: 1}];
        }
        if (values.every(isRecord)) {
          const fields = fieldsFor(values, label + ".", depth + 1);
          return [key, nullable ? {fields, nullable: true, null_rate: 0.1} : {fields}];
        }
        if (values.every(Array.isArray)) {
          if (nullable) warnings.push(`${label} can generate an empty list in place of null or missing arrays.`);
          const members = values.flat();
          if (!members.length) {
            warnings.push(`${label} is empty. Add a list item to infer its type.`);
            return [key, {list: "string", count: [0, 0]}];
          }
          const lengths = values.map(list => list.length);
          const high = Math.max(...lengths);
          if (high > 10) warnings.push(`${label} generates at most 10 items per record.`);
          const range = [nullable ? 0 : Math.min(10, ...lengths), Math.min(high, 10)];
          if (members.some(Array.isArray)) throw new Error(`${label} contains nested arrays. Use a list of objects or scalar values.`);
          if (members.some(value => value === null)) throw new Error(`Remove null items from ${label} to infer its list type.`);
          if (members.every(isRecord)) {
            const child = {name: `${name}_child_${entities.length}`, embedded_only: true};
            entities.push(child);
            child.fields = fieldsFor(members, label + "[].", depth + 1);
            if (!Object.keys(child.fields).length) throw new Error(`Add a field to the objects in ${label}.`);
            // The generator replaces an ID with a sequence, even on embedded rows.
            if (Object.hasOwn(child.fields, "id") && !["string", "uuid", "integer"].includes(child.fields.id)) child.id_field = "";
            return [key, {embed: child.name, count: range}];
          }
          return [key, {list: scalarType(members, label + "[]"), count: range}];
        }
        const type = scalarType(values, label);
        return [key, nullable ? {type, nullable: true} : type];
      }));
    }

    const fields = fieldsFor(rows, "", 0);
    const fieldsFound = Object.keys(fields).length;
    if (!fieldsFound) throw new Error("Add a field to the sample record.");
    const keys = Object.keys(fields).filter(key => identifier.test(key) && ["string", "integer", "uuid"].includes(fields[key]));
    let id = keys.find(key => /^id$/i.test(key)) ?? keys.find(key => /^(key|uuid)$/i.test(key)) ?? keys.find(key => /(_id|Id)$/.test(key));
    if (!id) {
      id = "id";
      while (Object.hasOwn(fields, id)) id = "_" + id;
      fields[id] = "integer";
      warnings.push(`Added a numeric ${id} field to identify each record.`);
    }
    root.id_field = id;
    root.fields = fields;
    return {entities, fieldsFound};
  }

  const api = {inferSpec, collectionPaths, defaultCollection, checkPath};
  if (typeof module !== "undefined") module.exports = api;
  else window.datathorResponse = api;
})();
