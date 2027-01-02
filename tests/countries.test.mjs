import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { test } from "node:test"
import { findCountries, fullName } from "../panel-src/src/countries.ts"

const all = JSON.parse(readFileSync(new URL("../server/countries.json", import.meta.url), "utf8")).countries
const names = (typed) => findCountries(all, typed).map((country) => country.name)

test("ind finds India", () => assert.deepEqual(names("ind"), ["India"]))

test("other names and short names work", () => {
  for (const [typed, name] of [["uk", "United Kingdom"], ["england", "United Kingdom"], ["usa", "United States"], ["holland", "Netherlands"], ["czech r", "Czechia"]])
    assert.equal(names(typed)[0], name, typed)
})

test("capitals, spaces and accents do not matter", () => {
  assert.equal(names("  IRE ")[0], "Ireland")
  assert.deepEqual(names("osterreich"), ["Austria"])
})

test("names that start with the letters come first", () => {
  assert.equal(names("s")[0][0], "S")
  assert.ok(names("united").length === 2)
})

test("nothing typed lists all, and nonsense lists none", () => {
  assert.equal(names("").length, all.length)
  assert.deepEqual(names("zzz"), [])
})

test("a whole name chooses the country, and part of one does not", () => {
  assert.equal(fullName(all, " australia ")?.name, "Australia")
  for (const typed of ["", "austr", "uk"]) assert.equal(fullName(all, typed), undefined, typed)
})

test("no whole name is the start of another, so typing never stops too early", () => {
  for (const { name } of all) assert.deepEqual(all.filter((other) => other.name.startsWith(name)).map((other) => other.name), [name])
})
