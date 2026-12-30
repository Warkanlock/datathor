"use strict";

const {test} = require("node:test");
const assert = require("node:assert/strict");
const {inferSpec, collectionPaths} = require("../../src/datathor/server/ui/static/response-spec.js");

const options = {path: "/v1/tasks", count: 10};
const infer = (sample, overrides) => inferSpec(sample, {...options, ...overrides});

test("infers formats and missing fields across the whole list without retaining example values", () => {
  const {spec} = infer([
    {id: 81, score: 2, contact: "example@company.test", modified: null},
    {id: 82, score: 1.25, link: "https://example.org/private", modified: "2024-03-04T12:20:00Z"}
  ]);
  assert.deepEqual(spec.entities[0].fields, {
    id: "integer", score: "number", contact: {type: "email", nullable: true},
    modified: {type: "iso_datetime", nullable: true}, link: {type: "url", nullable: true}
  });
  assert.equal(spec.endpoints[0].envelope.items, "");
});

test("counts response fields across rows before adding a generated ID", () => {
  const {spec, fieldsFound} = infer({items: [{name: "Sample"}, {name: "Other", active: true}]});
  assert.equal(fieldsFound, 2);
  assert.equal(spec.entities[0].fields.id, "integer");
  assert.equal(infer({id: 1}).fieldsFound, 1);
});

test("preserves total and has_more paths and warns about omitted metadata", () => {
  const data = {results: [{key: "sample"}], meta: {total: 42, hasMore: true, cursor: "not-for-export"}};
  const result = infer({data});
  assert.deepEqual(result.spec.endpoints[0].envelope, {items: "data.results", total: "data.meta.total", has_more: "data.meta.hasMore"});
  assert.ok(result.warnings.length);
  assert.ok(!JSON.stringify(result).includes("not-for-export"));
});

test("lets users choose a collection or keep embedded records", () => {
  const input = {id: 4, tasks: [{taskId: 99}], projects: [{id: 2, title: "work"}]};
  assert.deepEqual(collectionPaths(input), ["tasks", "projects"]);
  const {spec} = infer(input);
  assert.equal(spec.endpoints[1].path, "/v1/tasks/{id}");
  assert.equal(spec.entities[0].fields.projects.embed, spec.entities[2].name);
  const chosen = infer(input, {collection: "tasks"}).spec;
  assert.equal(chosen.entities[0].id_field, "taskId");
  assert.equal(chosen.endpoints[0].envelope.items, "tasks");
  assert.equal(chosen.entities.length, 1);
});

test("keeps nulls, empty lists and unusual keys without overwriting fields", () => {
  const sample = JSON.parse('[{"id":null,"tags":[],"__proto__":false,"children":[{"id":{"part":1}}]}]');
  const {spec, warnings} = infer(sample, {path: "/child_1"});
  const [parent, child] = spec.entities;
  assert.notEqual(parent.name, child.name);
  assert.equal(parent.id_field, "_id");
  assert.equal(parent.fields.id.null_rate, 1);
  assert.equal(parent.fields.__proto__, "boolean");
  assert.deepEqual(parent.fields.tags, {list: "string", count: [0, 0]});
  assert.notEqual(child.id_field, "id");
  assert.deepEqual(child.fields.id, {fields: {part: "integer"}});
  assert.equal(warnings.length, 3);
});

test("rejects an invalid route, record count or response shape", () => {
  for (const path of ["https://example.org", "//example.org", "/a?b", "/a/../b", "/_datathor/api", "/{id}", "abc"]) {
    assert.throws(() => infer({id: 1}, {path}), /path/);
  }
  for (const count of [0, 0.2, 1001]) assert.throws(() => infer({id: 1}, {count}), /records/);
  for (const sample of [null, 3, {}, [], [null], {items: []}, [1, 2], {tags: [true, 1]}, [{x: 1}, {x: false}]]) {
    assert.throws(() => infer(sample), /record|type|object/);
  }
});
