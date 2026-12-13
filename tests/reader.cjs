// Run the offline renderer with DOM sinks in Node. No external browser dependencies.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const html = fs.readFileSync("runs/reader.html", "utf8");
const elements = new Map();
for (const [, id] of html.matchAll(/id="([^"]+)"/g)) elements.set(id, {});
const tabs = ["overview", "sources", "history"].map((tab) => ({
  dataset: { tab },
  classList: { toggle() {} },
  setAttribute() {},
}));
let click;
const document = {
  getElementById: (id) => elements.get(id),
  querySelectorAll: () => tabs,
  querySelector: () => ({ scrollIntoView() {} }),
  addEventListener: (_, handler) => {
    click = handler;
  },
};
const context = vm.createContext({ document, window: {} });
for (const [, source] of html.matchAll(/<script>([\s\S]*?)<\/script>/g))
  vm.runInContext(source, context);
const output = () => elements.get("body").innerHTML;
function tap(dataset) {
  click({ target: { closest: () => ({ dataset }) } });
}
assert.match(output(), /126,000/);
tap({ filter: "paid" });
assert.match(output(), /Comparable pay \(5\)/);
assert.doesNotMatch(output(), /Team Velocity/);
tap({ filter: "s0" });
assert.match(output(), /Python \(8\)/);
tap({ sample: "ambiguous" });
assert.match(output(), /158,750/);
tap({ tab: "history" });
assert.match(output(), /Senior Product Designer/);
assert.match(output(), /Pass 3/);
tap({ tab: "sources" });
assert.match(output(), /Paradigm Information Services/);
assert.match(output(), /130,000/);
assert.doesNotMatch(output(), /undefined|NaN/);
console.log("Reader checks passed");
