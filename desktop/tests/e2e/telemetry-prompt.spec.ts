/**
 * The one-time usage-data question, in the real bundle: it appears while unanswered, its answer
 * reaches PUT /api/settings, and it is gone after a reload. The mock server's seed is "answered",
 * so no other spec ever sees it.
 */
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const ARTIFACTS = process.env.TIT_E2E_ARTIFACTS ?? join(__dirname, "artifacts");

test("asks once, saves the answer and does not ask again", async ({ page }) => {
  mkdirSync(ARTIFACTS, { recursive: true });
  let settings = { theme: "light", panels: [] as string[], agent_auto_submit: false, telemetry: { consented: false, enabled: false } };
  const saved: unknown[] = [];
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() === "PUT") {
      settings = route.request().postDataJSON() as typeof settings;
      saved.push(settings.telemetry);
    }
    await route.fulfill({ json: settings });
  });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(`${SERVER_URL}/auth/session?token=${encodeURIComponent(TOKEN)}`);

  const dialog = page.getByRole("dialog", { name: "Share anonymous usage data?" });
  await expect(dialog).toBeVisible({ timeout: 30_000 });
  await page.screenshot({ path: join(ARTIFACTS, "telemetry-prompt.png") });
  await dialog.getByRole("button", { name: "No thanks" }).click();
  await expect(dialog).toBeHidden();
  expect(saved).toEqual([{ consented: true, enabled: false }]);

  await page.reload();
  await expect(page.getByTestId("shell-content")).toBeVisible();
  await expect(page.locator('[data-testid="nav-app-version"]')).toBeVisible();
  await expect(dialog).toBeHidden();
});
