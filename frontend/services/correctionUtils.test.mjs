import assert from "node:assert/strict";
import { diffCorrection, textDirection } from "./correctionUtils.ts";

assert.equal(textDirection("ar", "مرحبا"), "rtl");
assert.equal(textDirection("fr", "Bonjour"), "ltr");
assert.equal(textDirection("derja", "barcha behi"), "ltr");
assert.equal(textDirection("derja", "برشا behi صاحبي"), "rtl");
assert.deepEqual(diffCorrection("robe rouge", "robe bleue"), [
  { kind: "replaced", before: "rouge", after: "bleue" },
]);
assert.deepEqual(diffCorrection("robe rouge", "robe"), [
  { kind: "deleted", before: "rouge", after: "" },
]);
assert.deepEqual(diffCorrection("robe", "robe neuve"), [
  { kind: "added", before: "", after: "neuve" },
]);
assert.deepEqual(diffCorrection("trois robes", "robes trois"), [
  { kind: "reordered", before: "trois robes", after: "robes trois" },
]);
console.log("correctionUtils checks passed");
