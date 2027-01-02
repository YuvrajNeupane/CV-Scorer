import assert from "node:assert/strict"
import { test } from "node:test"
import { change, changes, points } from "../panel-src/src/trend.ts"

test("only changes for the same role and country are compared", () => {
  const checks = [["Chef", "", 1], ["Chef", "India", 2], ["Chef", "", 1], ["Baker", "", 3], ["Chef", "", 4], ["Chef", "", 1]].map(([profile, country, cv_score]) => ({ profile, country, cv_score }))
  assert.deepEqual(changes(checks, { profile: "Chef", country: "" }).map((check) => check.cv_score), [1, 4, 1])
})

test("a higher score is higher in the chart, and every point is inside it", () => {
  assert.deepEqual(points([50, 100, 75], 100, 40, 4), [[4, 36], [50, 4], [96, 20]])
  assert.deepEqual(points([80], 100, 40, 4), [[4, 20]])
  assert.deepEqual(points([80, 80], 100, 40, 4), [[4, 20], [96, 20]])
})

test("a change is said in words", () => {
  assert.deepEqual([change(88, 82), change(80, 82), change(82, 82)], ["up 6", "down 2", "no change"])
})
