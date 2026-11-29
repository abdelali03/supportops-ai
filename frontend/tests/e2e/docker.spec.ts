import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, test } from "@playwright/test";

const token = process.env.E2E_API_TOKEN;
const otherToken = process.env.E2E_OTHER_API_TOKEN;
test.skip(!process.env.DOCKER_SMOKE_URL || !token, "Requires the isolated Docker stack and test tokens");

test("Nginx routes frontend, readiness, SQL and authentication", async ({ page, request }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Multi-Agent Workspace" })).toBeVisible();
  expect((await request.get("/api/ready")).status()).toBe(200);
  expect((await request.get("/api/analytics/returns")).status()).toBe(401);
  const summary = await request.get("/api/analytics/returns?days=30", { headers: { Authorization: `Bearer ${token}` } });
  expect(summary.status()).toBe(200);
  const data = await summary.json();
  expect(data.total_returns).toBe(4);
  expect(data.breakdown.reduce((sum: number, item: { count: number }) => sum + item.count, 0)).toBe(4);
});

test("live agents, charts, RAG, durable approval/rejection and traces through Nginx", async ({ page, request }) => {
  test.skip(process.env.DOCKER_LIVE_TESTS !== "1", "Opt-in real Gemini calls and backend restart");
  test.setTimeout(300000);
  await page.goto("/");
  await page.getByLabel("API-Zugangstoken").fill(token!);
  await page.getByLabel("Neue Anfrage").fill("Analysiere die Rückgaben der letzten 30 Tage, prüfe die Rückgaberichtlinie und erstelle einen E-Mail-Bericht zur Freigabe.");
  const firstResponse = page.waitForResponse((response) => response.url().endsWith("/api/workflow/run") && response.request().method() === "POST", { timeout: 210000 });
  await page.getByRole("button", { name: "Workflow starten" }).click();
  const response = await firstResponse;
  expect(response.status(), "Live workflow must complete before UI checks").toBe(200);
  const first = await response.json();
  expect(first.status).toBe("pending_approval");
  expect(first.agents_used).toEqual(["analytics", "knowledge", "email"]);
  expect(first.sources.length).toBeGreaterThan(0);
  await expect(page.getByText("Gesamt: 4 Rückgaben", { exact: false })).toBeVisible();
  await expect(page.locator(".recharts-surface")).toBeVisible();
  await expect(page.getByTestId("workflow-trace")).toContainText("tool_completed");
  await expect(page.getByTestId("workflow-trace")).toContainText("search_company_policies");
  await expect(page.getByRole("button", { name: "Entwurf freigeben", exact: true })).toBeVisible();

  const secondResponse = await request.post("/api/workflow/run", {
    headers: { Authorization: `Bearer ${token}` }, data: { message: "Erstelle einen kurzen E-Mail-Entwurf zur Begrüßung des Supportteams, ohne ihn zu versenden." }, timeout: 180000,
  });
  expect(secondResponse.status()).toBe(200);
  const second = await secondResponse.json();
  expect(second.status).toBe("pending_approval");

  execFileSync("docker", ["compose", "--project-name", process.env.DOCKER_TEST_PROJECT ?? "supportops-m10-test", "--env-file", process.env.DOCKER_TEST_ENV_FILE ?? ".env.docker-test", "restart", "backend"], {
    cwd: path.resolve(process.cwd(), ".."), timeout: 60000, stdio: "pipe",
  });
  await expect.poll(async () => {
    try { return (await request.get("/api/ready")).status(); } catch { return 0; }
  }, { timeout: 90000 }).toBe(200);

  if (otherToken) {
    const denied = await request.get(`/api/workflow/${first.thread_id}/trace`, { headers: { Authorization: `Bearer ${otherToken}` } });
    expect(denied.status()).toBe(404);
  }
  for (const [thread, approved] of [[first.thread_id, true], [second.thread_id, false]] as const) {
    await page.reload();
    await page.getByLabel("API-Zugangstoken").fill(token!);
    await page.getByLabel("Workflow-ID wiederherstellen").fill(thread);
    await page.getByRole("button", { name: "Workflow laden" }).click();
    await page.getByRole("button", { name: approved ? "Entwurf freigeben" : "Ablehnen", exact: true }).click();
    await expect(page.getByText(approved ? "Entwurf freigegeben. Keine E-Mail versendet." : "E-Mail-Entwurf abgelehnt.", { exact: true }).last()).toBeVisible();
    await expect(page.getByTestId("workflow-trace")).toContainText("approval_received");
    const duplicate = await request.post("/api/workflow/approve", { headers: { Authorization: `Bearer ${token}` }, data: { thread_id: thread, approved } });
    expect(duplicate.status()).toBe(409);
  }
});
