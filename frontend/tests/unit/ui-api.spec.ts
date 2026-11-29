import { expect, test } from "@playwright/test";
import { GET, POST } from "../../app/ui-api/[...path]/route";

const originalFetch = globalThis.fetch;
const originalTokens = process.env.API_TOKENS;
const originalBackend = process.env.BACKEND_URL;
const token = "test-server-only-token-at-least-32-characters";

test.beforeEach(() => {
  process.env.API_TOKENS = JSON.stringify({ demo: token });
  process.env.BACKEND_URL = "http://backend:8000";
});

test.afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalTokens === undefined) delete process.env.API_TOKENS;
  else process.env.API_TOKENS = originalTokens;
  if (originalBackend === undefined) delete process.env.BACKEND_URL;
  else process.env.BACKEND_URL = originalBackend;
});

test("submits an Anfrage without browser credentials and keeps the token server-side", async () => {
  let calls = 0;
  globalThis.fetch = async (url, init) => {
    calls += 1;
    expect(url).toBe("http://backend:8000/workflow/run");
    expect(new Headers(init?.headers).get("Authorization")).toBe(`Bearer ${token}`);
    expect(init?.body).toBe(JSON.stringify({ message: "Meine Anfrage" }));
    return Response.json({ status: "completed", reply: "Erledigt" });
  };
  const response = await POST(new Request("http://localhost/ui-api/workflow/run", {
    method: "POST", headers: { "Content-Type": "application/json", host: "localhost", origin: "http://localhost" },
    body: JSON.stringify({ message: "Meine Anfrage" }),
  }), { params: Promise.resolve({ path: ["workflow", "run"] }) });

  expect(response.status).toBe(200);
  expect(await response.json()).toEqual({ status: "completed", reply: "Erledigt" });
  expect(response.headers.has("Authorization")).toBe(false);
  expect(calls).toBe(1);
});

test("does not proxy arbitrary backend routes", async () => {
  const response = await GET(new Request("http://localhost/ui-api/admin"), {
    params: Promise.resolve({ path: ["admin"] }),
  });
  expect(response.status).toBe(404);
});

test("rejects cross-origin workflow submissions", async () => {
  const response = await POST(new Request("http://localhost/ui-api/workflow/approve", {
    method: "POST", headers: { "Content-Type": "application/json", host: "localhost", origin: "http://other-site" },
    body: "{}",
  }), { params: Promise.resolve({ path: ["workflow", "approve"] }) });
  expect(response.status).toBe(403);
});

test("reports missing server credentials without exposing configuration", async () => {
  delete process.env.API_TOKENS;
  const response = await GET(new Request("http://localhost/ui-api/ready"), {
    params: Promise.resolve({ path: ["ready"] }),
  });
  expect(response.status).toBe(503);
});
