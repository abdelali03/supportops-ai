import { expect, test, type Page } from "@playwright/test";

const token = process.env.E2E_API_TOKEN;
const backend = process.env.E2E_API_URL ?? "http://127.0.0.1:8001";
test.skip(!token, "Set E2E_API_TOKEN and start the deterministic PostgreSQL E2E backend");

async function open(page: Page) {
  await page.goto("/");
  await page.getByLabel("API-Zugangstoken").fill(token!);
}

async function submit(page: Page, message: string) {
  await page.getByLabel("Neue Anfrage").fill(message);
  await page.getByRole("button", { name: "Workflow starten" }).click();
}

test("analytics chart, policy sources and actual tool trace", async ({ page }) => {
  await open(page);
  await submit(page, "Analysiere Rückgaben der letzten 30 Tage und prüfe Richtlinien");
  await expect(page.getByText("Gesamt: 4 Rückgaben", { exact: false })).toBeVisible();
  await expect(page.locator(".recharts-surface")).toBeVisible();
  await expect(page.getByTestId("workflow-trace")).toContainText("tool_completed");
  await expect(page.getByTestId("workflow-trace")).toContainText("get_return_statistics");
  await expect(page.getByTestId("workflow-trace")).toContainText("search_company_policies");
  await expect(page.getByText("knowledge_base/returns.md", { exact: true })).toBeVisible();
});

for (const approved of [true, false]) {
  test(`email ${approved ? "approval" : "rejection"} after graph restart and page reload`, async ({ page, request }) => {
    await open(page);
    await submit(page, "Analysiere Rückgaben, prüfe Richtlinien und erstelle einen E-Mail-Bericht");
    await expect(page.getByRole("button", { name: "Entwurf freigeben", exact: true })).toBeVisible();
    const threadText = await page.getByTestId("workflow-trace").getByText(/^Thread:/).innerText();
    const thread = threadText.replace("Thread: ", "");
    const restarted = await request.post(`${backend}/__test/restart`, { headers: { Authorization: `Bearer ${token}` } });
    expect(restarted.ok()).toBeTruthy();
    await page.reload();
    await page.getByLabel("API-Zugangstoken").fill(token!);
    await page.getByLabel("Workflow-ID wiederherstellen").fill(thread);
    await page.getByRole("button", { name: "Workflow laden" }).click();
    await page.getByRole("button", { name: approved ? "Entwurf freigeben" : "Ablehnen", exact: true }).click();
    await expect(page.getByText(approved ? "Entwurf freigegeben. Keine E-Mail versendet." : "E-Mail-Entwurf abgelehnt.", { exact: true }).last()).toBeVisible();
    await expect(page.getByTestId("workflow-trace")).toContainText("approval_received");
    await expect(page.getByTestId("workflow-trace")).toContainText("workflow_completed");
    const duplicate = await request.post(`${backend}/workflow/approve`, { headers: { Authorization: `Bearer ${token}` }, data: { thread_id: thread, approved } });
    expect(duplicate.status()).toBe(409);
  });
}

test("failure is visible and unauthorized requests are rejected", async ({ page, request }) => {
  await open(page);
  await submit(page, "SIMULATE_FAILURE");
  await expect(page.getByRole("alert").filter({ hasText: "Workflow fehlgeschlagen" })).toContainText("Workflow fehlgeschlagen");
  const denied = await request.post(`${backend}/workflow/run`, { data: { message: "Draft report" } });
  expect(denied.status()).toBe(401);
});

test("trace loading, empty and error states", async ({ page }) => {
  await page.route("**/trace?*", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 500));
    await route.fulfill({ json: { thread_id: "fixture", events: [], next_cursor: 0 } });
  });
  await open(page);
  await submit(page, "Erstelle einen E-Mail-Entwurf");
  await expect(page.getByRole("status")).toContainText("Trace wird geladen");
  await expect(page.getByText("Noch keine Trace-Ereignisse.")).toBeVisible();
  await page.unroute("**/trace?*");
  await page.route("**/trace?*", (route) => route.fulfill({ status: 503, json: { detail: "Unavailable" } }));
  await page.getByRole("button", { name: "Trace aktualisieren" }).click();
  await expect(page.getByTestId("workflow-trace").getByRole("alert")).toContainText("Trace konnte nicht geladen werden");
});
