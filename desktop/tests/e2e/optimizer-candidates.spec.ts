/** Authored fixture proves selection → subject preview → exact editable simulation draft.
 * Electron uses the shared hidden launch policy; run only under /tmp/tit-e2e.lock after pree2e.
 * This is UI/metadata evidence, not a numerical FEM validation.
 * 2026-12-17: the second test serves fixtures/contracts/candidate_page_*.json — the real server's answer
 * for a goal-"mean" sub-101 flex run with no non-ROI metric and a sub-101 ex run — through the
 * candidates route, so the panel is held to real recordings, not to authored complete rows.
 */
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp } from "./_helpers";

import { setJobPlacement } from "./_jobs";

const SERVER = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
let app: ElectronApplication;
let page: Page;
test.beforeEach(async () => {
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-candidates-e2e-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 800 });
  await connectLauncher(page, SERVER, process.env.TIT_E2E_TOKEN ?? "mock-token");
  await expect(page.getByTestId("overview-table")).toBeVisible({ timeout: 20_000 });
});
test.afterEach(async () => { await app?.close(); });

test("candidate table and trade-off plot select one exact subject montage for a normal draft", async () => {
  const plans: Record<string, unknown>[] = [];
  const submitted: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "POST") return;
    if (request.url().endsWith("/api/plan/sim")) plans.push(request.postDataJSON().config);
    if (/\/api\/jobs(?:\/groups)?$/.test(request.url())) submitted.push(request.url());
  });
  await gotoPage(page, "results", "Results");
  await page.getByTestId("results-subject-ernie").click();
  await page.getByTestId("results-node-flex:ernie:flex_Thalamus_20260810_101500").click();
  await page.getByRole("button", { name: "Expand the preview pane", exact: true }).click();
  const browser = page.getByTestId("candidate-browser");
  await expect(browser.locator(".candidate-table tbody tr")).toHaveCount(50);
  const tableBox = await browser.locator(".candidate-table").boundingBox();
  expect(tableBox!.height).toBeLessThanOrEqual(301);
  const plotBox = await browser.locator(".candidate-plot-panel").boundingBox();
  expect(plotBox!.x).toBeGreaterThanOrEqual(tableBox!.x + tableBox!.width);
  await expect(browser.locator("circle")).toHaveCount(60);
  await browser.locator('circle[aria-label="Select candidate trial-55"]').focus();
  await browser.locator('circle[aria-label="Select candidate trial-55"]').press("Enter");
  await expect(browser.getByRole("button", { name: "trial-55", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(browser).toContainText("Selected: trial-55");
  await expect(browser).toContainText("51–60 of 60");
  await expect(browser.locator(".candidate-table tbody tr")).toHaveCount(10);
  await browser.getByRole("button", { name: "Previous", exact: true }).click();
  const point = browser.locator('circle[aria-label="Select candidate trial-1"]');
  await point.focus(); await point.press("Enter");
  await expect(browser.getByRole("button", { name: "trial-1", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(browser).toContainText("Selected: trial-1");
  await expect.poll(() => page.evaluate(() => window.__scenePane?.subject), { timeout: 20_000 }).toBe("ernie");
  await expect.poll(() => page.evaluate(() => window.__scenePane?.markers)).toBe(4);
  await browser.getByRole("button", { name: "trial-2", exact: true }).click();
  await expect(browser.locator('circle[aria-label="Select candidate trial-2"]')).toHaveAttribute("data-selected", "true");
  // The server's resolved candidate (the mock serves the real `candidate_detail` output from
  // fixtures/contracts/) is the expectation: the draft plans exactly what it answered.
  const detailResponse = page.waitForResponse((response) => /\/api\/catalog\/optimization-candidates\/trial-2\?/.test(response.url()));
  await browser.getByRole("button", { name: "Use in Simulator", exact: true }).click();
  const expected = (await (await detailResponse).json()).simulation_config;
  const name = expected.montages[0].name as string;
  expect(name).toMatch(/^candidate_[0-9a-f]{16}$/);
  expect(expected.montages[0].provenance).toMatchObject({ kind: "flex", candidate_id: "trial-2", run: "flex_Thalamus_20260810_101500" });
  // Left out when there are no tissue overrides; `null` on the server, the same default.
  delete expected.tissue_conductivities;
  await expectPage(page, "simulator");
  await expect(page.getByTestId("sim-jobs-table").locator(".job-candidate-source")).toHaveAttribute("title", /Candidate trial-2/);
  await expect.poll(() => plans.find((config) => (config.montages as { name: string }[])?.[0]?.name === name), { timeout: 20_000 }).toBeTruthy();
  expect(plans.find((config) => (config.montages as { name: string }[])?.[0]?.name === name)).toEqual(expected);
  expect(submitted).toEqual([]);
  const signedCurrent = page.getByRole("spinbutton", { name: `${name} channel 2 current (mA)` });
  await expect(signedCurrent).toHaveCount(1);
  await signedCurrent.fill("-1.1");
  await signedCurrent.press("Tab");
  await expect.poll(() => plans.at(-1)?.intensities).toEqual([0.7, -1.1]);
  expect((plans.at(-1)?.montages as typeof expected.montages)[0].electrode_poses).toEqual(expected.montages[0].electrode_poses);
  await expect(page.getByText("its optimization metrics no longer describe this simulation", { exact: false })).toBeVisible();
  const row = page.getByTestId("sim-jobs-table").locator("tbody tr").first();
  const table = page.getByTestId("sim-jobs-table");
  await expect(table.locator('[data-cell="custom"]')).toHaveCount(0);
  const channels = table.locator(".job-channel");
  const firstChannel = await channels.nth(0).boundingBox();
  const secondChannel = await channels.nth(1).boundingBox();
  expect(Math.abs(firstChannel!.y - secondChannel!.y)).toBeLessThan(2);
  const labels = ["E0-0", "E0-1", "E0-2", "E0-3"];
  const cap = JSON.parse(readFileSync(join(__dirname, "../fixtures/scene/electrodes.json"), "utf8"));
  await page.route("**/api/scene/electrodes?**", (route) => route.fulfill({ json: { ...cap, electrodes: cap.electrodes.map((electrode: { id: string; world: number[] }) => ({ name: electrode.id, world: electrode.world })) } }));
  const mappingRequests: string[] = [];
  await page.route("**/api/catalog/optimization-candidates/trial-2/mapping?**", (route) => {
    mappingRequests.push(route.request().url());
    return route.fulfill({ json: { eeg_net: "GSN-HydroCel-185", pairs: [labels.slice(0, 2), labels.slice(2)], optimized_positions: [], mapped_positions: [], distances: [] } });
  });
  await setJobPlacement(page, row, "GSN-HydroCel-185");
  await expect.poll(() => mappingRequests.length).toBe(1);
  await expect.poll(() => (plans.at(-1)?.montages as Record<string, unknown>[])?.[0]?.mode).toBe("flex_mapped");
  expect((plans.at(-1)?.montages as Record<string, unknown>[])[0]?.electrode_poses).toBeUndefined();
  expect((plans.at(-1)?.montages as Record<string, unknown>[])[0]?.electrode_pairs).toEqual([labels.slice(0,2),labels.slice(2)]);
  await page.getByRole("radio", { name: "Scene", exact: true }).click();
  await expect.poll(() => page.evaluate(() => window.__scenePane?.selection.markers.length)).toBe(4);
  const links = page.getByTestId("scene-displacements");
  await expect(links.locator("line")).toHaveCount(4);
  await expect(links.locator("text").first()).toContainText("mm");
  await expect(links.locator("line").first()).toHaveAttribute("x1", /^-?\d+(\.\d+)?$/);
  await expect.poll(() => links.locator("g").evaluateAll((groups) => groups.filter((group) => (group as SVGGElement).style.display !== "none").length)).toBeGreaterThan(0);
  await setJobPlacement(page, row, "Optimised (XYZ)");
  // Restoring an identical config reuses the plan cache, so it need not POST again.
  await expect(page.getByTestId("sim-jobs-table").getByText("XYZ", { exact: true })).toHaveCount(2);
  await expect.poll(() => page.evaluate(() => window.__scenePane?.markers)).toBe(4);
  await expect(page.getByTestId("scene-displacements")).toHaveCount(0);
  expect(submitted).toEqual([]);
});

test("an ex candidate's Simulator draft puts its net under EEG net and its run under Montage", async () => {
  await gotoPage(page, "results", "Results");
  await page.getByTestId("results-subject-ernie").click();
  await page.getByTestId("results-node-ex:ernie:ex_L_Insula_20260812_090000").click();
  const browser = page.getByTestId("candidate-browser");
  await expect(browser.locator(".candidate-table tbody tr").first()).toBeVisible();
  const detailResponse = page.waitForResponse((response) => /\/api\/catalog\/optimization-candidates\/ex-\d+\?/.test(response.url()));
  await browser.getByRole("button", { name: "Use in Simulator", exact: true }).click();
  // The server's answer names the net and the run; the row must show each under its own header.
  const { candidate } = await (await detailResponse).json();
  await expectPage(page, "simulator");
  const table = page.getByTestId("sim-jobs-table");
  await expect(table.locator("th[data-column=net]")).toHaveText("EEG net");
  await expect(table.locator("th[data-column=montage]")).toHaveText("Montage");
  const row = table.locator("tbody tr").first();
  await expect(row.locator("td[data-cell=net]")).toHaveText((candidate.eeg_net as string).replace(/\.csv$/, ""));
  await expect(row.locator("td[data-cell=montage]")).toHaveText("ex_L_Insula_20260812_090000");
  await expect(row.locator("td[data-cell=montage] .job-candidate-source")).toHaveAttribute("title", `ex_L_Insula_20260812_090000 · Candidate ${candidate.id}`);
  await table.screenshot({ path: join(__dirname, "artifacts", "simulator-ex-candidate-row.png") });
});

type CandidatePage = { candidates: { objective: number; metrics: Record<string, number | null>; csv?: Record<string, string> }[]; total: number; legacy: boolean };
const realPage = (name: string): CandidatePage => JSON.parse(readFileSync(join(__dirname, "../fixtures/contracts", `candidate_page_${name}.json`), "utf8")).response;

test("real intensity-only flex and ex recordings plot every candidate", async () => {
  const pages = { flex: realPage("flex_intensity_only"), ex: realPage("ex_real") };
  // As `list_candidates`: sorted on the requested key over every row, then one page.
  await page.route((url) => url.pathname === "/api/catalog/optimization-candidates", (route) => {
    const query = new URL(route.request().url()).searchParams;
    const { candidates, legacy } = pages[query.get("kind") as "flex" | "ex"];
    const sort = query.get("sort")!, sign = query.get("descending") === "false" ? 1 : -1;
    const value = (row: CandidatePage["candidates"][number]) => sort === "objective" ? row.objective : row.csv ? Number(row.csv[sort]) : row.metrics[sort]!;
    const rows = candidates.toSorted((a, b) => sign * (value(a) - value(b)));
    const offset = Number(query.get("offset")), limit = Number(query.get("limit"));
    return route.fulfill({ json: { candidates: rows.slice(offset, offset + limit), total: rows.length, legacy } });
  });
  await gotoPage(page, "results", "Results");
  await page.getByTestId("results-subject-ernie").click();
  await page.getByTestId("results-node-flex:ernie:flex_Thalamus_20260810_101500").click();
  const browser = page.getByTestId("candidate-browser");
  await expect(browser.locator(".candidate-point")).toHaveCount(pages.flex.candidates.length);
  await expect(browser).toContainText(`${pages.flex.candidates.length} have comparable measurements`);
  await expect(browser.getByLabel("Vertical axis")).toHaveText("ROI p99.9 (V/m)");
  await expect(browser.locator(".candidate-table")).not.toContainText("Unavailable");
  // Every number is whole: no table cell is clipped by its column or the pane.
  const clipped = await browser.locator(".candidate-table td.data-table-numeric").evaluateAll((cells) => cells.filter((cell) => cell.scrollWidth > cell.clientWidth).length);
  expect(clipped).toBe(0);
  // DataTable's own container is the element that scrolls sideways.
  const width = () => browser.locator(".candidate-table .data-table-container").evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
  const table = await width();
  expect(table.scroll).toBeLessThanOrEqual(table.client);

  await page.getByTestId("results-node-ex:ernie:ex_L_Insula_20260812_090000").click();
  await expect(browser.locator(".candidate-point")).toHaveCount(pages.ex.candidates.length);
  await expect(browser.getByLabel("Vertical axis")).toHaveText("Focality");
  // By default the table shows the montage, its currents, the sort column and the plotted axes;
  // every other recorded column is one click away.
  const exColumns = Object.keys(pages.ex.candidates[0]!.csv!);
  const header = browser.locator(".candidate-table thead th");
  const compactColumns = exColumns.filter((column) => column === "Montage" || column.startsWith("Current_") || ["Composite_Index", "TImean_ROI", "Focality"].includes(column));
  await expect(header).toHaveText(compactColumns);
  const compact = await width();
  await browser.locator(".candidate-list-panel").screenshot({ path: join(__dirname, "artifacts", "ex-table-compact-narrow.png") });
  await browser.locator(".candidate-table .data-table-container").evaluate((el) => { el.scrollLeft = el.scrollWidth; });
  await browser.locator(".candidate-list-panel").screenshot({ path: join(__dirname, "artifacts", "ex-table-compact-narrow-scrolled-right.png") });
  await browser.getByRole("button", { name: `All columns (${exColumns.length})`, exact: true }).click();
  await expect(header).toHaveText(exColumns);
  // At ~450 px even the compact set (a whole montage name and five numbers) scrolls a little; it is
  // the narrower table, and no number is clipped in either.
  const full = await width();
  expect(compact.scroll).toBeLessThan(full.scroll);
  console.log(`EX-TABLE-WIDTH client=${compact.client} compact=${compact.scroll} all=${full.scroll}`);
  expect(await browser.locator(".candidate-table td.data-table-numeric").evaluateAll((cells) => cells.filter((cell) => cell.scrollWidth > cell.clientWidth).length)).toBe(0);
  await browser.locator(".candidate-list-panel").screenshot({ path: join(__dirname, "artifacts", "ex-table-all-columns-narrow.png") });
  await browser.locator(".candidate-table .data-table-container").evaluate((el) => { el.scrollLeft = el.scrollWidth; });
  await browser.locator(".candidate-list-panel").screenshot({ path: join(__dirname, "artifacts", "ex-table-all-columns-narrow-scrolled-right.png") });
  await browser.getByRole("button", { name: "Fewer columns", exact: true }).click();
  await expect(header).toHaveText(compactColumns);
});
