// Tests panel-src/src/hosts/watchText.ts with a pretend document. Run by test_word.py.
import assert from "node:assert/strict"
import { mock, test } from "node:test"
import { watchText } from "../panel-src/src/hosts/watchText.ts"

// A pretend clock, so that a busy computer cannot change the result.
mock.timers.enable({ apis: ["setTimeout", "setInterval"] })
async function wait(ms) {
  for (let passed = 0; passed < ms; passed += 10) {
    mock.timers.tick(10)
    await new Promise((done) => setImmediate(done))
  }
}

function watchDocument(options = {}) {
  const page = { text: "one", known: "one", changes: 0, looks: 0, trouble: [], fail: false }
  page.stop = watchText({
    look: async () => {
      page.looks++
      if (page.fail) throw new Error("busy")
      return page.text
    },
    known: () => page.known,
    changed: () => {
      page.changes++
      page.known = page.text // the panel reads the document again
    },
    trouble: (isStuck) => page.trouble.push(isStuck),
    every: 20,
    ...options,
  })
  return page
}

test("an edit is noticed without any event from Word, and only once", async () => {
  const page = watchDocument()
  page.text = "one, edited"
  await wait(200)
  page.stop()
  assert.equal(page.changes, 1)
})

test("text that stays the same is never read again", async () => {
  const page = watchDocument()
  await wait(200)
  page.stop()
  assert.ok(page.looks >= 3)
  assert.equal(page.changes, 0)
})

test("it waits until typing pauses", async () => {
  const page = watchDocument({ every: 40 })
  let letters = 0
  const typing = setInterval(() => (page.text = `one ${++letters}`), 10)
  await wait(300)
  assert.equal(page.changes, 0)
  clearInterval(typing)
  await wait(200)
  page.stop()
  assert.equal(page.changes, 1)
})

test("it says when Word cannot be read, and when it works again", async () => {
  const page = watchDocument()
  page.fail = true
  await wait(250)
  assert.deepEqual(page.trouble, [true])
  page.fail = false
  page.text = "one, edited"
  await wait(200)
  page.stop()
  assert.deepEqual(page.trouble, [true, false])
  assert.equal(page.changes, 1)
})

test("a look that never ends does not stop the watching", async () => {
  let looks = 0
  const stop = watchText({
    look: () => (++looks, new Promise(() => {})),
    known: () => null, changed: () => {}, trouble: () => {}, every: 10, patience: 20,
  })
  await wait(200)
  stop()
  assert.ok(looks >= 3)
})

test("nothing happens after it is stopped", async () => {
  const page = watchDocument()
  page.stop()
  page.text = "one, edited"
  await wait(100)
  assert.equal(page.looks, 0)
})
