import assert from "node:assert/strict"
import { test } from "node:test"
import { findLink } from "../panel-src/src/link.ts"

test("a link is found, with or without https", () => {
  assert.equal(findLink("  https://jobs.example/1?a=b \n"), "https://jobs.example/1?a=b")
  assert.equal(findLink("www.jobs.example/job/1"), "https://www.jobs.example/job/1")
})

test("a link in a shared message is found", () => {
  assert.equal(findLink("Check out this job at Example: https://jobs.example/1."), "https://jobs.example/1")
  assert.equal(findLink("Data Analyst\n<https://jobs.example/1>"), "https://jobs.example/1")
})

test("a job description is never taken for a link", () => {
  assert.equal(findLink(`${"We need a data analyst. ".repeat(10)} Apply at https://jobs.example/1`), undefined)
  assert.equal(findLink("https://jobs.example/1 https://jobs.example/2"), undefined)
  for (const text of ["", "Data Analyst", "SQL/Python", "Node.js"]) assert.equal(findLink(text), undefined, text)
})
