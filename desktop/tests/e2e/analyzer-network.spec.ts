import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette } from "./_helpers";
import { analysisRows, analysisTargetText, closeAnalysisTarget, openAnalysisTarget, setAnalysisSubject } from "./_jobs";

/**
 * A network chosen in the Analyzer runs as a tract job and comes back as an analysis in Results.
 * Combined over subjects it is one group job that carries the network's definition.
 */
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
  const table = page.waitForRequest((r) => r.url().includes("/api/tract/connections"));
  await node.click();
  // The network's own table: its run measured no other connection.
  expect(new URL((await table).url()).searchParams.get("network")).toBe("posterior_test");
  await expect(page.getByTestId("results-network-whole").locator("tbody tr")).toHaveCount(4);
  await expect(page.getByTestId("results-network-connections").locator("tbody tr").first()).toBeVisible();
  await expect(page.locator('[data-testid="results-figures"] img').first()).toHaveAttribute("src", /posterior_test_histogram\.png/);
  await expect(page.getByRole("button", { name: "Open in viewer" })).toBeEnabled();
});

test("the same network in two subjects is one group job, and Results holds its tables", async () => {
  // Only ernie has a network: the row that moves to 101 says so and keeps nothing of ernie's.
  await gotoPage(page, "analyzer", "Analyzer");
  const first = analysisRows(page).first();
  const dialog = await openAnalysisTarget(page, first);
  await dialog.getByTestId("network-more").locator("summary").click();
  await dialog.locator("#network-mask-name").fill("posterior_group");
  await closeAnalysisTarget(page);
  await page.getByRole("button", { name: "Duplicate row 1" }).click();
  const second = analysisRows(page).nth(1);
  await setAnalysisSubject(page, second, "101");
  await expect(second).toHaveAttribute("data-target-ready", "false");
  await expect(page.getByText(/posterior_group was cleared for sub-101: it has no tractography/).first()).toBeVisible();

  // With a network of its own, 101 takes the same definition.
  await fetch(`${SERVER_URL}/api/__mock/tract`, { method: "POST", headers: { Authorization: `Bearer ${TOKEN}`, "Content-Type": "application/json" }, body: JSON.stringify({ subjects: ["ernie", "101"] }) });
  await page.getByRole("button", { name: "Remove row 2" }).click();
  await page.getByRole("button", { name: "Duplicate row 1" }).click();
  await setAnalysisSubject(page, second, "101");
  await expect(second).toHaveAttribute("data-target-ready", "true");
  await expect(analysisTargetText(second)).toContainText("Network · posterior_group · 1 connection");

  await page.getByRole("switch", { name: "Combine into one group analysis" }).click();
  const request = page.waitForRequest((r) => r.url().endsWith("/api/jobs") && r.method() === "POST");
  await page.getByTestId("run-button").click();
  const sent = (await request).postDataJSON() as { kind: string; config: unknown; subject_ids: string[] };
  expect(sent).toMatchObject({
    kind: "analyzer",
    subject_ids: ["ernie", "101"],
    config: { mode: "group", analysis_type: "network", simulation: "Thalamus", network: { name: "posterior_group", preset: "posterior_thalamocortical", include_opposite: false } },
  });

  await gotoPage(page, "results", "Results");
  await page.getByTestId("results-subject-Group").click();
  // The Overview page, still mounted and hidden, names the run too.
  const results = page.locator('[data-page-active="true"]');
  const node = results.getByText(/^Thalamus_network_posterior_group_/).first();
  await expect(node).toBeVisible({ timeout: 60_000 });
  await node.click();
  for (const file of ["group_summary.csv", "group_connections.csv"]) await expect(results.getByText(file).first()).toBeVisible();
  // The comparison is a figure, and its label is also a chip in the tree: look in the pane.
  await expect(results.getByRole("button", { name: /group comparison/ })).toBeVisible();
});

test("a top N is ranked again in the row's new simulation, or cleared with the reason", async () => {
  await gotoPage(page, "analyzer", "Analyzer");
  await page.getByRole("switch", { name: "Combine into one group analysis" }).click();
  await page.getByRole("button", { name: "Remove row 2" }).click();
  const row = analysisRows(page).first();
  const dialog = await openAnalysisTarget(page, row);
  // The name typed above is handed back, so it follows the choice.
  await dialog.getByTestId("network-more").locator("summary").click();
  await dialog.locator("#network-mask-name").fill("");
  await dialog.getByRole("radio", { name: "Strongest here" }).click();
  await dialog.locator("#network-metric").click();
  await page.getByRole("option", { name: "Median TI_max (V/m)" }).click();
  await closeAnalysisTarget(page);
  await expect(row).toHaveAttribute("data-target-ready", "true");

  const simulation = async (name: string) => {
    await row.locator('td[data-cell="simulation"]').getByRole("combobox").click();
    await page.getByRole("option", { name, exact: true }).click();
  };
  await simulation("docs_example");
  await expect(analysisTargetText(row)).toContainText("Network · top_10_by_ti_max_mean · 4 connections");

  // The simulation is run again after its tractogram was measured: its ranking no longer counts.
  await fetch(`${SERVER_URL}/api/__mock/tract`, { method: "POST", headers: { Authorization: `Bearer ${TOKEN}`, "Content-Type": "application/json" }, body: JSON.stringify({ outdated: "ernie/Thalamus" }) });
  await simulation("Thalamus");
  await expect(page.getByText(/top_10_by_ti_max_mean was cleared for Thalamus: .*changed since the whole tractogram was measured/).first()).toBeVisible();
  await expect(row).toHaveAttribute("data-target-ready", "false");
  await expect(page.getByTestId("run-button")).toBeDisabled();
});
