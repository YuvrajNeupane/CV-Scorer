import assert from "node:assert/strict"
import { test } from "node:test"
import { average, describeChanges } from "../panel-src/src/changes.ts"

const HELPED = { text: "Helped with moving laptops to Windows 11", score: 3 }
const MOVED = { text: "Moved 60 laptops to Windows 11 for the sales team, so that everyone kept working", score: 10 }
const FIXED = { text: "Fixed printers for the finance team", score: 4 }
const WROTE = { text: "Wrote a guide for new starters", score: 6 }
const cv = (total, bullets, match = null) => ({ total, match, bullets })

test("an edited bullet is named with its old and new score", () => {
  const said = describeChanges(cv(67, [HELPED, FIXED]), cv(70, [MOVED, FIXED]))

  assert.equal(said, "Bullet 1: 3 → 10. Bullet average 3.5 → 7.0. CV score 67 → 70.")
})

test("a change that is too small for the total is still shown", () => {
  const many = Array.from({ length: 30 }, (_, i) => ({ text: `Task number ${i}`, score: 5 }))
  const said = describeChanges(cv(54, [HELPED, ...many]), cv(54, [MOVED, ...many]))

  assert.equal(said, "Bullet 1: 3 → 10. Bullet average 4.9 → 5.2. CV score still 54.")
})

test("a pasted bullet does not make the others look changed", () => {
  const said = describeChanges(cv(60, [HELPED, FIXED]), cv(62, [HELPED, WROTE, FIXED]))

  assert.equal(said, "Bullet 2 is new: 6 out of 10. Bullet average 3.5 → 4.3. CV score 60 → 62.")
})

test("removed bullets, other edits and the job match are named", () => {
  assert.match(describeChanges(cv(60, [HELPED, FIXED]), cv(61, [FIXED])), /^1 bullet removed\./)
  assert.match(describeChanges(cv(60, [FIXED]), cv(60, [{ ...FIXED, text: `${FIXED.text} daily` }])), /^Bullet 1 was edited: still 4 out of 10\./)
  assert.equal(describeChanges(cv(60, [FIXED], 40), cv(61, [FIXED], 45)), "No bullet changed. CV score 60 → 61. Job match 40 → 45.")
})

test("many changes are only counted", () => {
  const old = [1, 2, 3, 4, 5].map((n) => ({ text: `Old words here ${n}`, score: 2 }))
  const said = describeChanges(cv(50, old), cv(60, old.map(({ text }) => ({ text: `${text} better`, score: 6 }))))

  assert.match(said, /Bullet 3: 2 → 6\. 2 more bullets changed\./)
})

test("no bullets at all", () => {
  assert.equal(average([]), "0.0")
  assert.equal(describeChanges(cv(20, []), cv(20, [])), "No bullet changed. CV score still 20.")
})
