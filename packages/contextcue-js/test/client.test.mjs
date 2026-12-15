import assert from "node:assert/strict";
import { test } from "node:test";

import { ContextCueClient, ContextCueError } from "../dist/index.js";

function fakeFetch(handler) {
  const calls = [];
  const fn = async (url, init) => {
    calls.push({ url, init, body: init.body ? JSON.parse(init.body) : undefined });
    const { status = 200, body } = handler(url, init) ?? {};
    return new Response(body === undefined ? "" : JSON.stringify(body), { status });
  };
  fn.calls = calls;
  return fn;
}

const CTX = { robot_id: "aria", event: { type: "user_requests_help" }, user_emotion: "sadness" };

test("decide posts the context and returns the decision", async () => {
  const f = fakeFetch(() => ({ body: { status: "selected", chosen: { id: "guide_step_by_step" } } }));
  const c = new ContextCueClient({ baseUrl: "http://x:8000/", fetch: f });
  const d = await c.decide(CTX);
  assert.equal(d.chosen.id, "guide_step_by_step");
  assert.equal(f.calls[0].url, "http://x:8000/v1/decide");
  assert.equal(f.calls[0].init.method, "POST");
  assert.equal(f.calls[0].init.headers["content-type"], "application/json");
  assert.deepEqual(f.calls[0].body, CTX);
  assert.equal(f.calls[0].init.headers.authorization, undefined);
});

test("every method hits the right route", async () => {
  const f = fakeFetch(() => ({ body: {} }));
  const c = new ContextCueClient({ baseUrl: "http://x", fetch: f });
  await c.health();
  await c.explain(CTX, "reassure");
  await c.whatIf(CTX, { robot_states: ["available"] });
  await c.recordExperience({
    robot_id: "aria", event_type: "user_requests_help", strategy_id: "offer_help",
    outcome: "accepted", emotional_load: "positive", description: "d",
  });
  await c.updateRobotState("aria", ["low_battery"]);
  await c.getRobot("a/b");
  await c.schema();
  assert.deepEqual(
    f.calls.map((x) => `${x.init.method} ${x.url.replace("http://x", "")}`),
    [
      "GET /health",
      "POST /v1/explain",
      "POST /v1/what-if",
      "POST /v1/experiences",
      "PUT /v1/robots/aria/state",
      "GET /v1/robots/a%2Fb",
      "GET /v1/schema",
    ],
  );
  assert.deepEqual(f.calls[1].body, { context: CTX, strategy_id: "reassure" });
  assert.deepEqual(f.calls[2].body, { context: CTX, changes: { robot_states: ["available"] } });
  assert.deepEqual(f.calls[4].body, { states: ["low_battery"] });
});

test("a token is sent as a bearer header", async () => {
  const f = fakeFetch(() => ({ body: {} }));
  await new ContextCueClient({ baseUrl: "http://x", token: "t0k", fetch: f }).health();
  assert.equal(f.calls[0].init.headers.authorization, "Bearer t0k");
});

test("404s become ContextCueError with the entity", async () => {
  const f = fakeFetch(() => ({
    status: 404,
    body: { detail: "unknown Emotion: 'melancholy'", label: "Emotion", id: "melancholy" },
  }));
  const c = new ContextCueClient({ baseUrl: "http://x", fetch: f });
  await assert.rejects(c.decide({ ...CTX, user_emotion: "melancholy" }), (err) => {
    assert.ok(err instanceof ContextCueError);
    assert.equal(err.status, 404);
    assert.equal(err.label, "Emotion");
    assert.equal(err.id, "melancholy");
    assert.match(err.message, /unknown Emotion/);
    return true;
  });
});

test("validation errors keep the body", async () => {
  const f = fakeFetch(() => ({ status: 422, body: { detail: [{ loc: ["body", "x"], msg: "bad" }] } }));
  const c = new ContextCueClient({ baseUrl: "http://x", fetch: f });
  await assert.rejects(c.decide(CTX), (err) => err.status === 422 && Array.isArray(err.body.detail));
});

test("transport failures and timeouts have status 0", async () => {
  const down = async () => {
    throw new TypeError("fetch failed");
  };
  await assert.rejects(new ContextCueClient({ baseUrl: "http://x", fetch: down }).health(), (err) => err.status === 0);
  const slow = (url, init) =>
    new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(new Error("aborted"))));
  const c = new ContextCueClient({ baseUrl: "http://x", fetch: slow, timeoutMs: 20 });
  await assert.rejects(c.health(), (err) => err.status === 0 && /timed out/.test(err.message));
});

test("constructor checks its options", () => {
  assert.throws(() => new ContextCueClient({ baseUrl: "" }), TypeError);
});
