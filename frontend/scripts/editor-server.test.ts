import test from "node:test";
import assert from "node:assert/strict";
import { editor } from "../lib/editor-server";

const origin = "https://editor.example.test";
const path = "/api/author/posts";
const headers = {
  origin, "sec-fetch-site": "same-origin", "content-type": "application/json",
  authorization: "Bearer fixture", cookie: "never-forward", "x-forwarded-for": "never-forward",
};

test("only validated post requests invoke the private function", async () => {
  const events: object[] = [];
  const deps = {
    origin,
    async verify(token: string) { assert.equal(token, "fixture"); },
    async invoke(event: object) {
      events.push(event);
      return { statusCode: "rawPath" in event && event.rawPath === path + "/release" ? 200 : 201, body: '{"status":"draft"}' };
    },
  };
  const post = (suffix = "", extra = {}) => new Request(origin + path + suffix, {
    method: "POST", headers: { ...headers, ...extra }, body: "{}",
  });
  for (const req of [
    post("", { authorization: "" }), post("", { authorization: "Bearer invalid" }),
    post("", { origin: "https://other.example.test" }), post("", { "sec-fetch-site": "cross-site" }),
    post("/release"), post("/images"), post("?version=1"), post("", { "content-type": "text/plain" }),
    new Request(origin + path, { headers, method: "DELETE" }),
  ]) {
    const result = await editor(req, deps);
    assert.ok(result.status >= 400);
    assert.match(result.headers.get("cache-control")!, /no-store/);
  }
  assert.equal(events.length, 0);
  const result = await editor(post(), deps);
  assert.equal(result.status, 201);
  assert.equal(events.length, 1);
  assert.doesNotMatch(JSON.stringify(events), /never-forward/);
  const status = await editor(new Request(origin + path + "/release", { headers }), deps);
  assert.equal(status.status, 200);
  assert.equal(events.length, 2);
  assert.match(status.headers.get("cache-control")!, /no-store/);
  const failure = await editor(post(), { ...deps, async invoke() { throw Error("sensitive"); } });
  assert.equal(failure.status, 502);
  assert.equal(await failure.text(), "");
});
