import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette } from "./_helpers";
import { analysisRows, analysisTargetText, closeAnalysisTarget, openAnalysisTarget } from "./_jobs";

/** A network chosen in the Analyzer runs as a tract job and comes back as an analysis in Results. */
const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
let app: ElectronApplication;
let page: Page;

test.beforeAll(async () => {
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 800 });
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page.getByTestId("nav-rail")).toBeVisible({ timeout: 20_000 });
  await openPalette(page);
  await page.getByTestId("palette-input").fill("ernie");
  await page.getByRole("dialog").getByRole("option", { name: /^ernie/ }).first().click();
  await gotoPage(page, "analyzer", "Analyzer");
  await expectPage(page, "analyzer");
});
test.afterAll(async () => { await app?.close(); });

test("measure a network, then read its connections in Results", async () => {
  const row = analysisRows(page).first();
  await row.locator('td[data-cell="simulation"]').getByRole("combobox").click();
  await page.getByRole("option", { name: "Thalamus", exact: true }).click();
  const dialog = await openAnalysisTarget(page, row);
  await dialog.getByRole("radio", { name: "Network", exact: true }).click();
  await dialog.getByTestId("network-presets").getByRole("option").first().click();
  await expect(dialog.locator("#network-mask-name")).toHaveValue("posterior_thalamocortical");
  await expect(dialog.getByRole("radio", { name: "Preset" })).toBeChecked();
  await dialog.getByTestId("network-more").locator("summary").click();
  await dialog.locator("#network-mask-name").fill("posterior_test");
  // The Analyzer reads the fibers, so it offers no mask and no tissue choice.
  await expect(dialog.getByTestId("network-create-mask")).toHaveCount(0);
  await expect(dialog.getByTestId("analysis-space-options")).toHaveCount(0);
  await closeAnalysisTarget(page);
  await expect(row).toHaveAttribute("data-target-ready", "true");
  await expect(analysisTargetText(row)).toContainText("Network · posterior_test");
  await expect(row.locator('td[data-cell="field"]')).toHaveText("All four");

  const request = page.waitForRequest((r) => r.url().endsWith("/api/jobs") && r.method() === "POST");
  await page.getByTestId("run-button").click();
  const sent = (await request).postDataJSON() as { kind: string; config: unknown };
  expect(sent).toMatchObject({ kind: "tract", config: { stages: ["assess"], assess: { simulations: ["Thalamus"], selections: [{ name: "posterior_test" }] } } });

  await gotoPage(page, "results", "Results");
  const node = page.getByText("Thalamus / posterior_test").first();
  await expect(node).toBeVisible({ timeout: 60_000 });
  await node.click();
  await expect(page.getByTestId("results-network-whole").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("results-network-connections").locator("tbody tr").first()).toBeVisible();
});
