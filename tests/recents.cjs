// Run from the project root with node --test tests/recents.cjs.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const app = fs.readFileSync("scout/static/app.js", "utf8");
const source = app.slice(app.indexOf("function recentBriefs"), app.indexOf("function library"));
function load(value) {
  return vm.runInNewContext(source + "\nrecentBriefs()", {
    localStorage: { getItem: () => value },
  });
}
test("unreadable or obsolete history is ignored", () => {
  for (const value of ["{", "null", "{}", "[null,42]"]) assert.equal(load(value).length, 0);
});
test("keep recent valid entries in order", () => {
  const items = Array.from({ length: 9 }, (_, id) => ({ id: String(id) }));
  assert.deepEqual(Array.from(load(JSON.stringify([null, ...items])), x => x.id),
    items.slice(0, 7).map(x => x.id));
});
