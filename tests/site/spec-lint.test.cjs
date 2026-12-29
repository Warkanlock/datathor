"use strict";

const assert = require("node:assert/strict");
const {readFileSync, readdirSync} = require("node:fs");
const {resolve} = require("node:path");
const {test} = require("node:test");
const {runInNewContext} = require("node:vm");

const root = resolve(__dirname, "../..");
const window = {};
runInNewContext(readFileSync(resolve(root, "src/datathor/server/ui/static/spec-lint.js"), "utf8"), {window});
const {lintSpec} = window;
const spec = {name: "demo", entities: [{name: "task", fields: {id: "string"}}]};
const lint = value => lintSpec(JSON.stringify(value, null, 2));
const paths = (result, level = "error") => Array.from(result.issues.filter(issue => issue.level === level), issue => issue.path);

test("accepts every complete example, including all seven pagination styles", () => {
  const examples = resolve(root, "examples");
  for (const file of readdirSync(examples, {recursive: true})) {
    if (!file.endsWith(".json") || file.endsWith("-entities.json")) continue;
    const text = readFileSync(resolve(examples, file), "utf8");
    const result = lintSpec(text);
    assert.equal(result.issues.length, 0, `${file} ${JSON.stringify(result.issues)}`);
    assert.equal(JSON.stringify(result.value), JSON.stringify(JSON.parse(text)));
  }
});

test("points to the syntax error, including a trailing comma on the previous line", () => {
  for (const [text, line, column] of [
    ['{\n  "name": "x",\n}', 2, 14],
    ['{"entities": [1,]}', 1, 16],
    ['{\r\n  "name": invalid\r\n}', 2, 11],
    ['{"name" "x"}', 1, 9],
    ['{"name":', 1, 9],
    ["", 1, 1],
  ]) {
    const result = lintSpec(text);
    assert.equal(result.value, null);
    const [issue] = result.issues;
    assert.equal(issue.level, "error");
    assert.equal(issue.line, line, text);
    assert.equal(issue.column, column, text);
  }
});

test("warns on repeated keys in the same object and preserves the last value", () => {
  const result = lintSpec('{"name":"demo","entities":[{"name":"task","fields":{\n  "id":"string",\n  "\\u0069d":"uuid"}}]}');
  assert.deepEqual(paths(result, "warning"), ["entities.0.fields.id"]);
  assert.equal(result.issues[0].line, 3);
  assert.equal(result.issues[0].column, 3);
  assert.equal(result.value.entities[0].fields.id, "uuid");
});

test("checks root keys, entity names and the default ID field", () => {
  assert.deepEqual(paths(lint([])), ["$"]);
  assert.deepEqual(paths(lint({})), ["name", "entities"]);
  const result = lint({...spec, entities: [...spec.entities, {name: "task", fields: {other: "uuid"}}]});
  assert.deepEqual(paths(result), ["entities.1.name", "entities.1.fields"]);
  assert.equal(result.value.name, "demo");
});

test("resolves forward references and reports broken nested fields", () => {
  const fields = {id: "uuid", owner: {ref: "task.id"}, details: {fields: {bad: {ref: "task.missing"}}}, status: {enum: []}};
  const result = lint({...spec, entities: [{name: "project", fields}, ...spec.entities]});
  assert.deepEqual(paths(result), ["entities.0.fields.details.fields.bad.ref", "entities.0.fields.status.enum"]);
  assert.deepEqual(paths(lint({...spec, entities: [{name: "task", fields: {id: "int"}}]})), ["entities.0.fields.id"]);
});

test("warns when an enum has no source and rejects contradictory provenance", () => {
  const status = {enum: ["OPEN", "DONE"]};
  const draft = {...spec, entities: [{name: "task", fields: {id: "uuid", status}}]};
  assert.deepEqual(paths(lint(draft), "warning"), ["entities.0.fields.status"]);
  status.unconfirmed = true;
  assert.equal(lint(draft).issues.length, 0);
  status.source = "Task API";
  assert.deepEqual(paths(lint(draft)), ["entities.0.fields.status"]);
});

test("checks routes, page limits, styles and missing continuation signals", () => {
  const result = lint({...spec, endpoints: [
    {path: "tasks", entity: "missing", pagination: {style: "bad"}},
    {path: "/tasks", entity: "task", pagination: {style: "cursor", default_size: 20, max_size: 10}},
  ]});
  assert.deepEqual(paths(result), ["endpoints.0.path", "endpoints.0.entity", "endpoints.0.pagination.style", "endpoints.1.pagination"]);
  assert.deepEqual(paths(result, "warning"), ["endpoints.1.envelope"]);
});

test("checks path parameters and filter targets on the endpoint entity", () => {
  const result = lint({...spec, endpoints: [
    {path: "/tasks/{missing}", entity: "task", filters: {q: "name:contains", after: "id:gt"}},
    {path: "/tasks/{id}", entity: "task", filters: {bad: "id:nope"}},
    {path: "/tasks/{}", entity: "task", single: true},
  ]});
  assert.deepEqual(paths(result), ["endpoints.0.path", "endpoints.0.filters.q", "endpoints.1.filters.bad", "endpoints.2.path"]);
});

test("resolves embedded paths against the parent and child, and filters against the child", () => {
  const entities = [
    {name: "task", fields: {id: "uuid", comments: {embed: "comment"}}},
    {name: "comment", embedded_only: true, fields: {key: "uuid", body: "sentence"}},
  ];
  const route = {entity: "comment", from_embed: "task.comments", path: "/tasks/{id}/comments"};
  const result = lint({...spec, entities, endpoints: [
    {...route, filters: {q: "body:contains"}},
    {...route, single: true, path: route.path + "/{key}"},
    {...route, single: true},
    {...route, single: true, path: route.path + "/{id}"},
    {...route, path: "/tasks/{key}/comments", filters: {q: "id"}},
    {...route, from_embed: "task.id"},
  ]});
  assert.deepEqual(paths(result), ["endpoints.2.path", "endpoints.3.path", "endpoints.4.path", "endpoints.4.filters.q", "endpoints.5.from_embed"]);
});

test("allows the configured next_route token only on continuation routes", () => {
  const route = {entity: "task", path: "/next/{token}", envelope: {cursor: "next"}};
  const pagination = {style: "next_route", next_route: route.path};
  const result = lint({...spec, endpoints: [
    {...route, pagination: {...pagination, param: "token"}},
    {...route, pagination},
    {...route, pagination: {style: "cursor", param: "token"}},
  ]});
  assert.deepEqual(paths(result), ["endpoints.1.path", "endpoints.2.path"]);
});

test("reports malformed input without invoking user-supplied property names", () => {
  const pagination = {style: "__proto__", default_size: {toString: null}};
  const result = lint({...spec, endpoints: [{path: "/tasks", entity: "task", pagination}]});
  assert.deepEqual(paths(result), ["endpoints.0.pagination.style", "endpoints.0.pagination.default_size"]);
});

test("accepts all editable examples in the documentation", () => {
  const wiki = resolve(root, "wiki");
  const checked = [];
  for (const file of readdirSync(wiki).filter(name => name.endsWith(".md"))) {
    const text = readFileSync(resolve(wiki, file), "utf8");
    for (const [, source] of text.matchAll(/```json\n([\s\S]*?)\n```/g)) {
      const value = JSON.parse(source);
      if (!value?.name || !Array.isArray(value.entities)) continue;
      const result = lintSpec(source);
      assert.equal(result.issues.length, 0, file + " " + JSON.stringify(result.issues));
      checked.push(file);
    }
  }
  for (const file of ["Home.md", "Write-a-Spec.md", "Import-an-Artifact.md"]) assert.ok(checked.includes(file), file);
});
