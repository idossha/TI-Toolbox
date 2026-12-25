/**
 * A network from target to numbers through the real app, offscreen: the Optimizer shows the posterior
 * thalamocortical network and makes its mask, the Analyzer measures the same network in a finished
 * simulation, Results reads it back and the values agree with the job's own table on disk.
 *
 * Needs a subject with tractography and a simulation. It writes the mask, `Simulations/<sim>/tract/`
 * and nothing else. `TIT_E2E_SCREENS` receives one PNG per state.
 *
 * Run: env TIT_E2E_OFFSCREEN=1 TIT_E2E_SERVER_URL=... TIT_E2E_TOKEN=... TIT_E2E_PROJECT_HOST=<project> \
 *   TIT_E2E_NETWORK_SUBJECT=001 TIT_E2E_NETWORK_SIMULATION=<sim> npx playwright test --project=real tests/e2e/real/analyzer-network.spec.ts
 */
import { mkdirSync, mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectReal, expectPage, gotoPage, launchElectronApp, selectSubject, waitForJobTerminal } from "../_helpers";
import { addOptRow, analysisRows, clearOptRows, closeAnalysisTarget, closeOptEditor, openAnalysisTarget, openOptEditor, setOptSubject } from "../_jobs";

const SERVER_URL = process.env.TIT_E2E_SERVER_URL as string;
const TOKEN = process.env.TIT_E2E_TOKEN as string;
const SUBJECT = process.env.TIT_E2E_NETWORK_SUBJECT ?? "";
const SIMULATION = process.env.TIT_E2E_NETWORK_SIMULATION ?? "";
const PROJECT = process.env.TIT_E2E_PROJECT_HOST ?? "";
const SCREENS = process.env.TIT_E2E_SCREENS ?? join(tmpdir(), "tit-analyzer-network");
const NAME = "posterior_thalamocortical";

test.skip(!SUBJECT || !SIMULATION || !PROJECT, "skipping: TIT_E2E_NETWORK_SUBJECT, _SIMULATION and TIT_E2E_PROJECT_HOST name no simulation");
test.describe.configure({ mode: "serial" });

let app: ElectronApplication;
let page: Page;
const shot = (name: string) => page.screenshot({ path: join(SCREENS, `${name}.png`) });
const preset = () => page.getByTestId("network-presets").getByRole("option", { name: /Posterior thalamocortical/ });

async function linesDrawn(): Promise<void> {
  await page.waitForFunction(() => (window.__scene?.lines?.streamlines ?? 0) > 0 && window.__scene?.camera.settled === true, null, { timeout: 180_000 });
}

test.beforeAll(async () => {
  mkdirSync(SCREENS, { recursive: true });
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-real-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1440, height: 900 });
  await connectReal(page, { url: SERVER_URL, token: TOKEN });
  const offer = page.getByRole("dialog").filter({ hasText: "Add example data?" });
  await offer.waitFor({ timeout: 10_000 }).then(() => offer.getByRole("button", { name: "Close dialog" }).click()).catch(() => undefined);
  await selectSubject(page, SUBJECT);
});
test.afterAll(async () => { await app?.close(); });

test("the Optimizer lists the network, draws it and makes its mask", async () => {
  test.setTimeout(600_000);
  await gotoPage(page, "optimizer", "Optimizer");
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, SUBJECT);
  const dialog = await openOptEditor(page, row);
  await dialog.getByRole("radio", { name: "Network", exact: true }).click();
  await preset().click();
  await shot("1-optimizer-network");
  const created = page.waitForResponse((r) => r.url().endsWith("/api/tract/mask") && r.status() === 201, { timeout: 300_000 });
  await dialog.getByTestId("network-create-mask").click();
  const replace = page.getByRole("alertdialog").getByRole("button", { name: "Replace mask" });
  await Promise.race([created, replace.waitFor({ timeout: 300_000 }).then(() => replace.click(), () => undefined)]);
  expect((await (await created).json()).n_voxels).toBeGreaterThan(0);
  await expect(dialog.getByTestId("network-panel")).toHaveAttribute("data-state", "S4");
  await shot("2-optimizer-mask");
  await closeOptEditor(page);
  await linesDrawn();
  await shot("3-optimizer-scene");
});

test("the Analyzer measures it, with no mask, and Results reads the job's own numbers", async () => {
  test.setTimeout(1_800_000);
  await gotoPage(page, "analyzer", "Analyzer");
  await expectPage(page, "analyzer");
  const row = analysisRows(page).first();
  await row.locator('td[data-cell="simulation"]').getByRole("combobox").click();
  await page.getByRole("option", { name: SIMULATION, exact: true }).click();
  const dialog = await openAnalysisTarget(page, row);
  await dialog.getByRole("radio", { name: "Network", exact: true }).click();
  await preset().click();
  await expect(dialog.locator("#network-mask-name")).toHaveValue(NAME);
  await shot("4-analyzer-network");
  await closeAnalysisTarget(page);
  await expect(row).toHaveAttribute("data-target-ready", "true");
  await linesDrawn();
  await shot("5-analyzer-scene");

  const accepted = page.waitForResponse((r) => r.url().endsWith("/api/jobs") && r.request().method() === "POST" && r.status() < 300, { timeout: 60_000 });
  await page.getByRole("button", { name: "Run analysis", exact: true }).click();
  const replace = page.getByRole("button", { name: "Replace and rerun" });
  await replace.waitFor({ timeout: 5_000 }).then(() => replace.click(), () => undefined);
  const job = (await (await accepted).json()) as { id: string; kind: string };
  expect(job.kind).toBe("tract");
  await page.waitForTimeout(8_000);
  await shot("6-analyzer-running");
  expect((await waitForJobTerminal(page, { url: SERVER_URL, token: TOKEN, jobId: job.id, timeoutMs: 1_500_000 })).state).toBe("succeeded");

  const csv = readFileSync(join(PROJECT, "derivatives", "SimNIBS", `sub-${SUBJECT}`, "Simulations", SIMULATION, "tract", `${NAME}.csv`), "utf8").trim().split(/\r?\n/).map((line) => line.split(","));
  await gotoPage(page, "results", "Results");
  await page.getByText(`${SIMULATION} / ${NAME}`).first().click();
  const whole = page.getByTestId("results-network-whole");
  const column = csv[0]!.indexOf("ti_max_mean_median");
  await expect(whole).toContainText(String(Number(Number(csv[1]![column]).toPrecision(3))));
  const connections = page.getByTestId("results-network-connections");
  await expect(connections.locator("tbody tr")).toHaveCount(csv.length - 2);
  await connections.getByRole("button", { name: "TI_max" }).or(connections.locator("th", { hasText: "TI_max" })).first().click();
  await shot("7-results-network");
});
