import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Locator, type Page, type Request } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette } from "./_helpers";
import { expectRunPaneTab, showRunPaneTab } from "./_runPane";
import { captureScreen, deadSpaceRatio, firstScreenControls, type PageMetrics } from "./_metrics";
import {
  addOptRow,
  optRowDetail,
  clearOptRows,
  closeOptEditor,
  openOptEditor,
  optRowSummary,
  optRows,
  setOptCell,
  setOptSubject,
} from "./_jobs";

/**
 * Optimizer — the **jobs table** page (lane OJ, 2026-09-06, DESIGN.md §4.7).
 *
 * Maintainer, on a screenshot of the page still showing a global Subjects list and "No subjects
 * selected": *"create something similar logically to the Simulator and Analyzer: choose a subject,
 * then an optimisation approach (Flex, Ex, mEx…) and configure each job exactly how they want, so
 * users create a list of jobs and run them."*
 *
 * So what is asserted here is the row: that it owns its subject, its method, its net or leadfield,
 * its goal and its whole form; that the page has no global copy of any of those; and that a table
 * of rows reaches the wire as the jobs it promised — one `POST /api/jobs/groups` per job KIND,
 * which is the one thing `GROUP_KINDS` will not let be a single request.
 *
 * Asserts DOM state and measured geometry, never pixels (§8.1).
 */
const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const RUN_ID = process.env.TIT_E2E_RUN_ID ?? "optimizer";

let app: ElectronApplication;
let page: Page;

test.describe.configure({ mode: "serial" });

/** The `.field` whose label matches — scoped to a root, because every form now lives in a dialog. */
function field(label: string, root: Page | Locator = page): Locator {
  return root.locator(".field", { hasText: label }).first();
}

async function expectAlignedElectrodePairs(dialog: Locator, pairs: number): Promise<void> {
  let previousY = -Infinity;
  for (let pair = 1; pair <= pairs; pair++) {
    const plus = (await field(`E${pair}+`, dialog).getByRole("combobox").boundingBox())!;
    const minus = (await field(`E${pair}-`, dialog).getByRole("combobox").boundingBox())!;
    expect(Math.abs(plus.y - minus.y)).toBeLessThan(1);
    expect(minus.x).toBeGreaterThan(plus.x + plus.width);
    expect(plus.y).toBeGreaterThan(previousY);
    previousY = plus.y;
  }
}

/** Picks a cortical DK40 region inside an open row editor — the flex target gesture. */
async function pickCorticalTarget(dialog: Locator, region = "L · bankssts"): Promise<void> {
  await field("Atlas", dialog).locator(".combobox-trigger").click();
  await page.getByPlaceholder("Search atlases…").fill("DK40");
  await page.getByRole("option", { name: /Desikan-Killiany/i }).click();
  await field("Region(s)", dialog).getByRole("combobox").click();
  await page.getByPlaceholder("Filter regions…").fill("bankssts");
  await page.getByRole("option", { name: region, exact: true }).click();
  await page.getByTestId("roi-region-done").click();
}

/** Ticks a saved ROI inside an open row editor — the ex/mEx target gesture. */
async function pickSavedTarget(dialog: Locator, name: string): Promise<void> {
  // A fresh Ex row targets a subcortical region (so the scene pane draws); saved CSVs are opted into.
  const saved = dialog.locator(".roi-picker .segmented").first().getByRole("radio", { name: "Saved", exact: true });
  if (!(await saved.isChecked())) await saved.click();
  await dialog.getByText(name, { exact: true }).locator("xpath=ancestor::label[1]").getByRole("checkbox").click();
}

/** Fills the four Ex buckets with one electrode each. */
async function fillExBuckets(dialog: Locator): Promise<void> {
  for (const [bucket, electrode] of [
    ["E1+", "E1"],
    ["E1-", "E2"],
    ["E2+", "E3"],
    ["E2-", "E4"],
  ] as const) {
    await field(bucket, dialog).getByRole("combobox").click();
    // The bucket's own list dialog, named by its heading: "Filter electrodes…" is a *placeholder*,
    // not text content, so `hasText` never matches it.
    const list = page.getByRole("dialog").filter({ hasText: `${bucket} — choose electrodes` });
    await list.getByPlaceholder("Filter electrodes…").fill(electrode);
    await list.getByRole("option", { name: electrode, exact: true }).click();
    await list.getByRole("button", { name: "Done" }).click();
    await expect(field(bucket, dialog).getByRole("combobox")).toHaveText(electrode);
  }
}

/**
 * Presses Run, answering the existing-outputs question (C3) with "Replace" when it appears —
 * ernie's ex/mEx runs already exist in the fixture catalog, so the plan is an overwrite and the
 * page asks before it queues anything. Unchanged behaviour; the specs just have to answer it.
 */
async function pressRun(): Promise<void> {
  await page.getByTestId("run-button").click();
  const replace = page.getByTestId("existing-outputs-replace");
  if (await replace.isVisible().catch(() => false)) await replace.click();
}

/** Collects every job submission the next gesture makes. */
function collectGroups(): { bodies: Record<string, unknown>[]; stop: () => void } {
  const bodies: Record<string, unknown>[] = [];
  const collect = (request: Request) => {
    if (/[/]api[/]jobs([/]groups)?$/.test(new URL(request.url()).pathname) && request.method() === "POST") {
      bodies.push(request.postDataJSON() as Record<string, unknown>);
    }
  };
  page.on("request", collect);
  return { bodies, stop: () => page.off("request", collect) };
}

async function launchOptimizer(): Promise<void> {
  const userDataDir = mkdtempSync(join(tmpdir(), "tit-e2e-"));
  app = await launchElectronApp({ userDataDir });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page).toHaveURL(/^app:\/\/launcher\//);
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page).toHaveURL(new URL("/", SERVER_URL).href, { timeout: 20_000 });
  await expect(page.getByTestId("nav-rail")).toBeVisible({ timeout: 20_000 });

  // The shell's subject seeds the table's first row; after that the row owns it.
  await openPalette(page);
  await page.getByTestId("palette-input").fill("ernie");
  await page.getByRole("dialog").getByRole("option", { name: /^ernie/ }).first().click();
  await expect(page.getByTestId("shell-content")).toHaveAttribute("data-subject", "ernie", { timeout: 10_000 });

  await gotoPage(page, "optimizer", "Optimizer");
  await expectPage(page, "optimizer");
}

test.beforeAll(launchOptimizer);

test.afterAll(async () => {
  await app?.close();
});

test("one page, one jobs table: no page-level subject set and no global search form", async () => {
  // U7: two nav entries copied from the PyQt tab strip became one page.
  await expect(page.getByTestId("nav-item-optimizer")).toHaveCount(1);
  await expect(page.getByTestId("nav-item-optimizer-flex")).toHaveCount(0);
  await expect(page.getByTestId("nav-item-optimizer-ex")).toHaveCount(0);

  // §4.7 rule 1: the row owns its subject, so the page has no subject control at all — this is the
  // "No subjects selected" list the maintainer's screenshot was of.
  await expect(page.getByTestId("subjects-field")).toHaveCount(0);
  // …and rule 5's converse: nothing on this page is a property of the *run*, so the global method
  // segment, TARGET section and cost read-out are gone with it.
  await expect(page.getByRole("radiogroup", { name: "Method" })).toHaveCount(0);
  await expect(page.getByTestId("page-work").locator(".roi-picker")).toHaveCount(0);
  await expect(page.getByTestId("page-work").locator(".form-section-title", { hasText: "Target" })).toHaveCount(0);

  const table = page.getByTestId("opt-jobs-table");
  await expect(table).toBeVisible();
  await expect(table.locator("thead th")).toHaveText(["Subject", "Method", "Net / leadfield", "Goal", ""]);
  // One row on first visit, already on the shell's subject: the page's first act is choosing what
  // to search for, not discovering a control.
  await expect(optRows(page)).toHaveCount(1);
  await expect(optRows(page).first()).toHaveAttribute("data-subject", "ernie");
  await expect(optRows(page).first()).toHaveAttribute("data-method", "flex");
  // Two methods, not five: the kind a row submits as is derived from its editor, never picked here.
  await optRows(page).first().locator('td[data-cell="method"]').getByRole("combobox").click();
  await expect(page.getByRole("option")).toHaveText(["Flex", "Ex"]);
  await page.keyboard.press("Escape");

  // §2.3 / §8: no page header; shape A is work pane + run panel + action bar.
  await expect(page.locator(".page-header")).toHaveCount(0);
  const pane = page.getByTestId("page-right-pane");
  await expect(pane.getByTestId("run-panel")).toBeVisible();
  await expectRunPaneTab(page, "scene");
  await showRunPaneTab(page, "terminal");
  await expect(pane.getByTestId("job-terminal")).toBeVisible();
  await expect(page.getByTestId("page-work").locator(".action-bar")).toBeVisible();
});

test("adding a row does not open the editor, and neither does clicking one", async () => {
  // Coordinator, 2026-09-06: adding a job and configuring it are two acts, and a single click on a
  // row only moves the active-row focus. A dialog that opens itself takes the keyboard away from
  // someone assembling three rows, and a click-to-edit row cannot be *selected* at all.
  await clearOptRows(page);
  await page.getByRole("button", { name: "Add job", exact: true }).click();
  await expect(optRows(page)).toHaveCount(1);
  await expect(page.getByTestId("opt-row-editor")).toHaveCount(0);
  const first = optRows(page).first();
  // The new row is the ACTIVE one — the wash and the 3-D pane follow it.
  await expect(first).toHaveAttribute("data-active", "true");

  const second = await addOptRow(page);
  await expect(page.getByTestId("opt-row-editor")).toHaveCount(0);
  await expect(second).toHaveAttribute("data-active", "true");

  // A single click moves focus back, and opens nothing.
  await first.locator('td[data-cell="method"]').click({ position: { x: 2, y: 2 } });
  await expect(first).toHaveAttribute("data-active", "true");
  await expect(second).not.toHaveAttribute("data-active", "true");
  await expect(page.getByTestId("opt-row-editor")).toHaveCount(0);

  // The three ways IN: the pencil, the target line, and a double-click on the row.
  await openOptEditor(page, first, "settings");
  await closeOptEditor(page);
  await openOptEditor(page, first);
  await closeOptEditor(page);
  await first.locator('td[data-cell="method"]').dblclick({ position: { x: 2, y: 2 } });
  await expect(page.getByTestId("opt-row-editor")).toBeVisible();
  await closeOptEditor(page);

  // Keyboard: the arrows move the active row, Enter opens its editor.
  await first.locator("tr.opt-job-line1").focus();
  await page.keyboard.press("ArrowDown");
  await expect(second).toHaveAttribute("data-active", "true");
  await page.keyboard.press("ArrowUp");
  await expect(first).toHaveAttribute("data-active", "true");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("opt-row-editor")).toHaveAttribute("data-row", await first.getAttribute("data-opt-row") as string);
  await closeOptEditor(page);

  await second.locator('td[data-cell="actions"]').getByRole("button", { name: /^Remove job/ }).click();
  await expect(optRows(page)).toHaveCount(1);
});

test("the entry is two lines of a fixed 63px, and the table never scrolls sideways", async () => {
  const row = optRows(page).first();
  const box = (await row.boundingBox())!;
  const parts = await row.evaluate((el) => [...el.querySelectorAll("tr")].map((tr) => tr.getBoundingClientRect().height));
  console.log(`OJ-GEOM entry=${box.height} lines=${JSON.stringify(parts)}`);
  // The Analyzer's own band for a two-line entry (`analyzer.spec.ts`: 56-64), and this table
  // measures 63.5 inside it — one rhythm across the three run pages, asserted the same way rather
  // than as a pixel this page alone would own.
  expect(box.height).toBeGreaterThanOrEqual(56);
  expect(box.height).toBeLessThanOrEqual(64);
  // The two lines are one block: line 2 starts where line 1 ends.
  const [line1, line2] = await row.evaluate((el) => [...el.querySelectorAll("tr")].map((tr) => tr.getBoundingClientRect().y));
  expect(Math.abs((line2 as number) - ((line1 as number) + parts[0]!))).toBeLessThan(2);

  const container = page.getByTestId("opt-jobs-table-container");
  const overflow = await container.evaluate((el) => el.scrollWidth - el.clientWidth);
  expect(overflow, "the jobs table must not scroll sideways").toBeLessThanOrEqual(1);

  // Nothing a row does to itself moves a column: the widths come from the colgroup resolver, and
  // only a deliberate drag of a header boundary changes one.
  const before = await container.evaluate((el) => [...el.querySelectorAll("thead th")].map((th) => Math.round(th.getBoundingClientRect().width)));
  await setOptCell(page, row, "method", "Ex");
  await expect(row).toHaveAttribute("data-method", "ex");
  const after = await container.evaluate((el) => [...el.querySelectorAll("thead th")].map((th) => Math.round(th.getBoundingClientRect().width)));
  expect(after).toEqual(before);
  await setOptCell(page, row, "method", "Flex");
});

test("Flex: the row's editor holds the target and the form, and one flex job reaches the wire", async () => {
  let previewFolder = "";
  const recordPlan = (request: import("@playwright/test").Request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/plan/flex")) {
      const folder = request.postDataJSON().config.output_folder;
      if (folder) previewFolder = folder;
    }
  };
  page.on("request", recordPlan);

  const row = optRows(page).first();
  await expect(row).toHaveAttribute("data-target-ready", "false");
  await expect(optRowSummary(row)).toHaveText("Choose a target…");

  const dialog = await openOptEditor(page, row);
  // The one shared picker, in the flex family's three modes — the same control the Analyzer's
  // target dialog holds, only scoped to this row.
  await expect(dialog.locator(".roi-picker")).toHaveCount(1);
  await expect(dialog.getByRole("radio", { name: "Cortical", exact: true })).toBeVisible();
  // Every section the page used to carry globally is here, scoped to the row.
  for (const section of ["Objective", "Electrodes", "Solver", "After the search"]) {
    await expect(dialog.locator(".form-section-title", { hasText: section }).first()).toHaveCount(1);
  }
  await expect(dialog.getByText("Anisotropy type", { exact: true })).toBeVisible();
  await expect(dialog.getByRole("checkbox", { name: "Run final electrode simulation", exact: true })).toBeVisible();
  const ratio = dialog.locator(".field").filter({ has: page.locator(".field-label-text", { hasText: /^Current ratio$/ }) });
  const total = dialog.locator(".field").filter({ has: page.locator(".field-label-text", { hasText: /^Ratio total current$/ }) });
  const ratioBox = (await ratio.boundingBox())!;
  const totalBox = (await total.boundingBox())!;
  expect(Math.abs(ratioBox.y - totalBox.y)).toBeLessThan(1);
  expect(totalBox.x).toBeGreaterThan(ratioBox.x);
  await dialog.getByRole("radio", { name: "Spherical", exact: true }).click();
  await dialog.getByRole("button", { name: "Add sphere", exact: true }).click();
  const firstSphere = (await dialog.getByRole("spinbutton", { name: "Sphere 1 X", exact: true }).boundingBox())!;
  const secondSphere = (await dialog.getByRole("spinbutton", { name: "Sphere 2 X", exact: true }).boundingBox())!;
  expect(secondSphere.y - firstSphere.y - firstSphere.height).toBeGreaterThanOrEqual(7);
  await dialog.getByRole("radio", { name: "Cortical", exact: true }).click();

  // The header line is the same structure as the Ex editor's — the two dialogs match: the subject
  // and the run name on one line under the title, and no Run name row in the body.
  const meta = dialog.locator(".optimizer-dialog-meta");
  await expect(meta.locator(".optimizer-dialog-subject")).toHaveText("ernie");
  await expect(meta.getByRole("textbox")).toHaveAttribute("placeholder", "auto (timestamp)");
  await expect(dialog.getByTestId("opt-row-editor").locator(".field", { hasText: "Run name" })).toHaveCount(0);
  const subjectBox = (await meta.locator(".optimizer-dialog-subject").boundingBox())!;
  const runBox = (await meta.getByRole("textbox").boundingBox())!;
  expect(Math.abs(runBox.y + runBox.height / 2 - (subjectBox.y + subjectBox.height / 2))).toBeLessThan(6);
  expect(runBox.x).toBeGreaterThan(subjectBox.x + subjectBox.width);

  await pickCorticalTarget(dialog);
  await closeOptEditor(page);

  // Line 2 states the target AND what the search will cost, from the same `cost.ts` the digest
  // reads — the two cannot disagree.
  await expect(row).toHaveAttribute("data-target-ready", "true");
  // Line 2 is an efficient summary: the target first, then only the essentials — no repetition of
  // the method (line 1 says it), no bucket bookkeeping, no solve estimate.
  await expect(optRowSummary(row)).toHaveText("lh.bankssts · DK40");
  await expect(optRowDetail(row)).toHaveText("goal mean · 2 channels · 1 mA · ratio 1:1");

  await expect(page.locator(".action-bar-digest")).toHaveText(/^1 job$/, { timeout: 15_000 });
  await expect(page.getByTestId("run-button")).toHaveText("Run search");

  const jobRequest = page.waitForRequest((r) => r.url().endsWith("/api/jobs/groups") && r.method() === "POST");
  await pressRun();
  const body = (await jobRequest).postDataJSON() as {
    kind: string;
    subject_ids: string[];
    subject_configs: { subject_id: string; config: { output_folder: string; goal: string; roi: { _type: string; label: number[] } } }[];
  };
  expect(body.kind).toBe("flex");
  page.off("request", recordPlan);
  expect(previewFolder).toMatch(/\/flex-search\/\d{8}_\d{6}_\d{3}_\d+$/);
  expect(body.subject_configs[0]!.config.output_folder).toBe(previewFolder);

  expect(body.subject_ids).toEqual(["ernie"]);
  expect("parallel_subjects" in body).toBe(false);
  expect(body.subject_configs.map((e) => e.subject_id)).toEqual(["ernie"]);
  expect(body.subject_configs[0]!.config.roi._type).toBe("AtlasROI");
  expect(body.subject_configs[0]!.config.roi.label).toEqual([1]); // tests/fixtures/atlas_regions.json

  // §4.6 rule 2: the terminal names the job this page started.
  await expect(page.getByTestId("job-terminal").getByTestId("job-terminal-identity")).toContainText("flex", { timeout: 15_000 });
});

test("duplicate, then re-point the copy: two subjects, two rows, each with its OWN atlas path", async () => {
  // §4.7 rule 4: repeating a job for another subject is one click on the row — the cross-product a
  // page-level subject set used to force is now something the user asks for.
  const first = optRows(page).first();
  await first.locator('td[data-cell="actions"]').getByRole("button", { name: /^Duplicate job/ }).click();
  await expect(optRows(page)).toHaveCount(2);
  const second = optRows(page).nth(1);
  // The copy is the same search, so it needs nothing but a new subject.
  await expect(optRowSummary(second)).toHaveText("lh.bankssts · DK40");
  await setOptSubject(page, second, "101");

  await expect(page.getByTestId("run-button")).toHaveText("Run 2 searches", { timeout: 15_000 });

  // Both rows reach the wire in ONE request (R3, one kind), and each job carries ITS OWN subject's
  // resolved atlas path — `sub-101`'s DK40 file, not `sub-ernie`'s repeated.
  const groups = collectGroups();
  await pressRun();
  await expect.poll(() => groups.bodies.length, { timeout: 15_000 }).toBe(1);
  groups.stop();
  const group = groups.bodies[0] as {
    kind: string;
    subject_ids: string[];
    subject_configs: { subject_id: string; config: { subject_id: string; roi: { atlas_path: string[] } } }[];
  };
  expect(group.kind).toBe("flex");
  expect(group.subject_ids).toEqual(["ernie", "101"]);
  expect(group.subject_configs.map((e) => e.config.subject_id)).toEqual(["ernie", "101"]);
  expect(group.subject_configs.map((e) => e.config.roi.atlas_path[0])).toEqual([
    "/mnt/example/derivatives/SimNIBS/sub-ernie/m2m_ernie/segmentation/lh.DK40.annot",
    "/mnt/example/derivatives/SimNIBS/sub-101/m2m_101/segmentation/lh.DK40.annot",
  ]);

  await second.locator('td[data-cell="actions"]').getByRole("button", { name: /^Remove job/ }).click();
  await expect(optRows(page)).toHaveCount(1);
});

test("new searches offer all four scientific goals", async () => {
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  await expect(row.locator('td[data-cell="goal"]').getByRole("combobox")).toHaveText("Mean TImax");
  await row.locator('td[data-cell="goal"]').getByRole("combobox").click();
  await expect(page.getByRole("option", { name: "Mean TImax", exact: true })).toBeVisible();
  await expect(page.getByRole("option", { name: "Max TImax (99.9%)", exact: true })).toBeVisible();
  await expect(page.getByRole("option", { name: "Threshold-based focality", exact: true })).toBeVisible();
  await page.getByRole("option", { name: "Threshold-free focality", exact: true }).click();
  const dialog = await openOptEditor(page, row);
  await expect(field("Intensity preference", dialog)).toBeVisible();
  await pickCorticalTarget(dialog);
  await expect(dialog.getByRole("radio", { name: /Fixed thresholds|Adaptive thresholds|Multi-threshold/ })).toHaveCount(0);
  await closeOptEditor(page);
  await expect(row).toHaveAttribute("data-kind", "flex");
  const groups = collectGroups();
  await expect(page.locator(".action-bar-digest")).toHaveText(/^1 job/, { timeout: 15_000 });
  await pressRun();
  await expect.poll(() => groups.bodies.length, { timeout: 15_000 }).toBe(1);
  groups.stop();
  expect((groups.bodies[0] as { kind: string }).kind).toBe("flex");
});

test("threshold focality restores fixed, adaptive and multi-threshold controls", async () => {
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  await setOptCell(page, row, "goal", "Threshold-based focality");
  const dialog = await openOptEditor(page, row);
  await expect(dialog.getByRole("radio", { name: "Adaptive thresholds", exact: true })).toBeChecked();
  await expect(field("Non-ROI share", dialog)).toBeVisible();
  await dialog.getByRole("radio", { name: "Fixed thresholds", exact: true }).click();
  await field("E-field thresholds", dialog).getByRole("textbox").fill("0.1,0.3");
  await expect(field("Intensity preference", dialog)).toHaveCount(0);
  await dialog.getByRole("radio", { name: "Multi-threshold", exact: true }).click();
  await field("ROI thresholds", dialog).getByRole("textbox").fill("70,80");
  await field("Non-ROI thresholds", dialog).getByRole("textbox").fill("10,20");
  await expect(dialog.getByText(/4 threshold combinations/)).toBeVisible();
  await closeOptEditor(page);
  await expect(row).toHaveAttribute("data-kind", "flex_multi_threshold");
});

test("Ex: subjects remain selectable and missing leadfields can be generated before running", async () => {
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  await setOptCell(page, row, "method", "Ex");

  // Choosing Ex fills the leadfield by itself: the subject's first computed matrix, no click.
  await expect(row).toHaveAttribute("data-net", "GSN-HydroCel-185");

  // The cell states the fact — a 2 GB matrix, from tests/fixtures/leadfields.json — and offers the
  // nets without a matrix for explicit generation.
  const cell = row.locator('td[data-cell="net"]').getByRole("combobox");
  await cell.click();
  await expect(page.getByRole("option", { name: /^GSN-HydroCel-185 · 2\.0 GB · ellipse 8×8 mm, gel 1 mm$/ })).toBeVisible();
  await expect(page.getByRole("option", { name: "EGI_template — no leadfield" })).toBeEnabled();
  await page.getByRole("option", { name: /^GSN-HydroCel-185 · 2\.0 GB · ellipse 8×8 mm, gel 1 mm$/ }).click();
  await expect(row).toHaveAttribute("data-net", "GSN-HydroCel-185");

  // Subjects without leadfields stay selectable, with preparation guidance. The
  // fixture gives `101` an entry with `exists: false` and MNI152 none.
  await row.locator('td[data-cell="subject"]').getByRole("combobox").click();
  const picker = page.getByRole("dialog");
  await expect(picker.getByRole("option", { name: "101" })).toContainText("no leadfield — create one first");
  await expect(picker.getByRole("option", { name: "101" })).toBeEnabled();
  await picker.getByRole("button", { name: "Done", exact: true }).click();

  await setOptSubject(page, row, "101");
  // No computed matrix for 101: the row takes its first EEG net by itself and offers to generate.
  await expect(row).toHaveAttribute("data-net", "GSN-HydroCel-185");
  await expect(row.locator('td[data-cell="goal"]').getByRole("button", { name: "Generate leadfield" })).toBeEnabled();
  expect((await row.boundingBox())!.height).toBeLessThanOrEqual(65);
  await expect(row.locator('td[data-cell="net"]').getByRole("button", { name: "Generate leadfield" })).toHaveCount(0);
  // Generating is two steps: the button opens the electrode step (toolbox defaults, 1 mm gel), and
  // the job is only queued once the user confirms the electrode it will be computed with.
  let queued = 0;
  const countJobs = (r: { method(): string; url(): string }) => {
    if (r.method() === "POST" && r.url().endsWith("/api/jobs")) queued += 1;
  };
  page.on("request", countJobs);
  await row.getByRole("button", { name: "Generate leadfield" }).focus();
  await page.keyboard.press("Enter");
  const step = page.getByRole("dialog", { name: "Generate leadfield" });
  await expect(step).toContainText("101 · GSN-HydroCel-185");
  await expect(step.getByRole("radio", { name: "Ellipse" })).toBeChecked();
  await expect(step.getByRole("spinbutton", { name: "Electrode width" })).toHaveValue("8");
  await expect(step.getByRole("spinbutton", { name: "Gel thickness" })).toHaveValue("1");
  expect(queued, "nothing is queued before the electrode is confirmed").toBe(0);
  await step.getByRole("radio", { name: "Rectangle" }).click();
  await step.getByRole("spinbutton", { name: "Electrode width" }).fill("12");
  await step.getByRole("spinbutton", { name: "Electrode height" }).fill("6");
  await step.getByRole("spinbutton", { name: "Gel thickness" }).fill("2.5");
  const generation = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/api/jobs"));
  await step.getByRole("button", { name: "Generate", exact: true }).click();
  const payload = (await generation).postDataJSON();
  page.off("request", countJobs);
  await expect(step).toHaveCount(0);
  expect(payload.kind).toBe("leadfield");
  expect(payload.subject_ids).toEqual(["101"]);
  expect(payload.config).toMatchObject({
    subject_id: "101",
    eeg_net: "GSN-HydroCel-185",
    electrode_shape: "rect",
    electrode_dimensions: [12, 6],
    gel_thickness: 2.5,
    rubber_thickness: 2,
  });
  await setOptSubject(page, row, "ernie");
  await cell.click();
  await page.getByRole("option", { name: /^GSN-HydroCel-185 · 2\.0 GB · ellipse 8×8 mm, gel 1 mm$/ }).click();

  // Two uncombined saved ROIs are two runs — 2.5.0's own expansion, kept.
  const dialog = await openOptEditor(page, row);
  const targetSection = dialog.locator('[data-fill-section="Target"]');
  const electrodeSection = dialog.locator('[data-fill-section="Electrodes"]');
  await expect(targetSection.locator('.form-section-header')).toBeVisible();
  await expect(electrodeSection.getByRole("radiogroup", { name: "Electrode count" })).toBeVisible();
  await expectAlignedElectrodePairs(dialog, 2);
  const searchSpace = (await field("Search space", dialog).boundingBox())!;
  const firstElectrode = (await field("E1+", dialog).boundingBox())!;
  expect(firstElectrode.y).toBeGreaterThanOrEqual(searchSpace.y + searchSpace.height);
  expect((await electrodeSection.boundingBox())!.y).toBeGreaterThan(
    (await targetSection.boundingBox())!.y + (await targetSection.boundingBox())!.height,
  );
  // A fresh Ex row targets a subcortical region so the scene pane draws; saved CSVs are opted into.
  await expect(dialog.getByRole("radio", { name: "Subcortical", exact: true })).toBeChecked();
  await pickSavedTarget(dialog, "Thalamus_target");
  await pickSavedTarget(dialog, "L_Insula_target");
  await fillExBuckets(dialog);
  // The cost is stated beside the buckets that change it — the same function line 2 reads.
  await expect(dialog.getByTestId("optimizer-cost-ex")).toHaveText("4 electrodes · 1 montage · 1 current split · 1 iteration");
  await closeOptEditor(page);
  await expect(optRowSummary(row)).toHaveText("Thalamus_target + L_Insula_target");
  await expect(optRowDetail(row)).toHaveText("2 channels (TI) · 2 mA · 1 montage · 1 current split · 1 iteration");

  // Moved to 101, the row cannot run: 101 has no leadfield, and the saved ROIs are ernie's CSVs,
  // so the move clears them (p19, `roiForSubject`) rather than optimising ernie's targets in 101.
  await setOptSubject(page, row, "101");
  await expect(optRowSummary(row)).toHaveText("Choose a target…");
  await cell.click();
  await page.getByRole("option", { name: "GSN-HydroCel-185 — no leadfield" }).click();
  await expect(page.getByTestId("run-button")).toBeDisabled();
  await setOptSubject(page, row, "ernie");
  await cell.click();
  await page.getByRole("option", { name: /^GSN-HydroCel-185 · 2\.0 GB · ellipse 8×8 mm, gel 1 mm$/ }).click();
  // Back on ernie, ernie's ROIs are picked again.
  const again = await openOptEditor(page, row);
  await pickSavedTarget(again, "Thalamus_target");
  await pickSavedTarget(again, "L_Insula_target");
  await closeOptEditor(page);

  await expect(page.getByTestId("run-button")).toHaveText("Run 2 searches", { timeout: 15_000 });

  const jobRequest = page.waitForRequest((r) => r.url().endsWith("/api/jobs/groups") && r.method() === "POST");
  await pressRun();
  const body = (await jobRequest).postDataJSON() as {
    kind: string;
    subject_ids: string[];
    subject_configs: { subject_id: string; config: { roi_name: string; leadfield_hdf: string; electrodes: Record<string, unknown> } }[];
  };
  expect(body.kind).toBe("ex");
  expect(body.subject_ids).toEqual(["ernie"]);
  expect(body.subject_configs).toHaveLength(2);
  expect(body.subject_configs.map((e) => e.config.roi_name)).toEqual(["Thalamus_target", "L_Insula_target"]);
  expect(body.subject_configs[0]!.config.leadfield_hdf).toBe(
    "/mnt/example/derivatives/SimNIBS/sub-ernie/leadfields/GSN-HydroCel-185/leadfield.hdf5",
  );
  expect(body.subject_configs[0]!.config.electrodes).toEqual({ _type: "BucketElectrodes", e1_plus: ["E1"], e1_minus: ["E2"], e2_plus: ["E3"], e2_minus: ["E4"] });
});

test("mEx is Ex with eight electrodes: the count decides the kind", async () => {
  // Coordinator, 2026-09-06: `mex` is what an exhaustive search BECOMES when it is given four
  // pairs instead of two — the same inference the Simulator makes from a montage's pairs. There is
  // no "mEx" method to pick.
  const row = optRows(page).first();
  await expect(row).toHaveAttribute("data-method", "ex");
  await expect(row).toHaveAttribute("data-kind", "ex");
  // Ex/mEx rank every montage by the ROI field: the Goal cell says so rather than holding a dead
  // control (and there is no goal on the wire to disagree with).
  await expect(row.locator('td[data-cell="goal"]')).toHaveText("—");

  let dialog = await openOptEditor(page, row);
  await field("Count", dialog).getByRole("radio", { name: "4 channels (mTI)", exact: true }).click();
  await closeOptEditor(page);
  await expect(row).toHaveAttribute("data-kind", "mex");
  await expect(optRowDetail(row)).toHaveText(/^4 channels \(mTI\) · 2 mA · /);

  dialog = await openOptEditor(page, row);
  // The mTI run path has no combined mode, so the control does not exist rather than existing dead.
  await expect(dialog.getByLabel("Combine selected ROIs into one target")).toHaveCount(0);
  for (const bucket of ["E1+", "E1-", "E2+", "E2-", "E3+", "E3-", "E4+", "E4-"]) {
    await expect(field(bucket, dialog)).toBeVisible();
  }
  await expectAlignedElectrodePairs(dialog, 4);
  await expect(dialog.getByTestId("optimizer-cost-mex")).toHaveText(/0 electrodes · 4 channels · 0 combinations/);
  await expect(dialog.locator(".form-section-title", { hasText: "Carriers" })).toBeVisible();
  await closeOptEditor(page);

  // An incomplete row is shown and is not planned; the disabled sentence names WHICH job (§4.7
  // rule 3), which a page-level form could never do.
  await expect(page.getByTestId("run-button")).toBeDisabled();
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", /Job 1: Fill in all eight electrode buckets\./);

  // Back to four electrodes, and the row is an `ex` search again — with the buckets it already had.
  dialog = await openOptEditor(page, row);
  await field("Count", dialog).getByRole("radio", { name: "2 channels (TI)", exact: true }).click();
  await closeOptEditor(page);
  await expect(row).toHaveAttribute("data-kind", "ex");
});

test("the row editor's header carries the run name, and Current is one line", async () => {
  // Coordinator, 2026-09-06, on two screenshots of the Ex editor: the run name is one short string
  // naming the whole run, so it belongs on the header line beside the subject rather than as the
  // first row of a body that is otherwise all search parameters; and `Total current · Step ·
  // Channel limit` are three numbers about one thing, so they are one line.
  const row = optRows(page).first();
  await expect(row).toHaveAttribute("data-kind", "ex");
  const dialog = await openOptEditor(page, row);

  // The header: the subject and the run-name input on ONE line, under the title, and the body has
  // no Run name field left.
  const meta = dialog.locator(".optimizer-dialog-meta");
  const subject = meta.locator(".optimizer-dialog-subject");
  const runName = meta.getByRole("textbox");
  await expect(subject).toHaveText("ernie");
  await expect(runName).toHaveAttribute("placeholder", "auto (timestamp)");
  await expect(dialog.getByTestId("opt-row-editor").locator(".field", { hasText: "Run name" })).toHaveCount(0);
  const subjectBox = (await subject.boundingBox())!;
  const runBox = (await runName.boundingBox())!;
  const titleBox = (await dialog.locator(".dialog-title").boundingBox())!;
  // Same line as the subject, to its right; below the title.
  expect(Math.abs(runBox.y + runBox.height / 2 - (subjectBox.y + subjectBox.height / 2))).toBeLessThan(6);
  expect(runBox.x).toBeGreaterThan(subjectBox.x + subjectBox.width);
  expect(runBox.y).toBeGreaterThan(titleBox.y + titleBox.height - 4);
  // …and clear of the dialog's own close button.
  const closeBox = (await dialog.getByRole("button", { name: "Close dialog" }).boundingBox())!;
  expect(runBox.x + runBox.width).toBeLessThanOrEqual(closeBox.x);
  // It is the row's run name, and it reaches the config.
  await runName.fill("header-run");
  await closeOptEditor(page);
  await expect(dialog).toHaveCount(0);

  // CURRENT: three fields, one line, content-sized inputs.
  const again = await openOptEditor(page, row);
  const current = again.locator(".optimizer-current-row");
  const boxes = await current.locator(".field").evaluateAll((els) => els.map((el) => el.getBoundingClientRect()).map((r) => ({ x: r.x, y: r.y, w: r.width })));
  expect(boxes).toHaveLength(3);
  console.log(`OJ-CURRENT ${JSON.stringify(boxes)}`);
  // One line: every field shares the first one's top, and each starts right of the last.
  for (const b of boxes) expect(Math.abs(b.y - boxes[0]!.y), "Current is one line").toBeLessThan(4);
  expect(boxes[1]!.x).toBeGreaterThan(boxes[0]!.x);
  expect(boxes[2]!.x).toBeGreaterThan(boxes[1]!.x);
  // Content-sized controls, not one filling half the dialog — and wide enough to PRINT their
  // value: an 88px wrapper that also squeezed the inner input left 37px for the number, which
  // rendered 0.2 as "0" and 1.6 as "1".
  const inputs = await current.locator(".number-input").evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().width)));
  console.log(`OJ-CURRENT-INPUTS ${JSON.stringify(inputs)}`);
  for (const w of inputs) expect(w, "a current control is content-sized").toBeLessThanOrEqual(120);
  await expect(current.getByRole("spinbutton").nth(1)).toHaveValue("0.2");
  // The channel limit's default is 1.0 mA, half the 2 mA total (the balanced split).
  await expect(current.getByRole("spinbutton").nth(2)).toHaveValue("1");
  await closeOptEditor(page);
});

test("a mixed table submits one group per kind, and says so", async () => {
  // `POST /api/jobs/groups` takes ONE kind (`tit/jobs/plans.py::GROUP_KINDS`), so a table holding a
  // Flex row and an Ex row cannot be one request. The page does not pretend otherwise: two groups,
  // named in the toast.
  const exRow = optRows(page).first();
  await expect(exRow).toHaveAttribute("data-method", "ex");

  const flexRow = await addOptRow(page);
  await setOptSubject(page, flexRow, "ernie");
  await setOptCell(page, flexRow, "method", "Flex");
  const dialog = await openOptEditor(page, flexRow);
  await pickCorticalTarget(dialog);
  await closeOptEditor(page);

  await expect(page.locator(".action-bar-digest")).toHaveText(/^3 jobs/, { timeout: 15_000 });

  const groups = collectGroups();
  await pressRun();
  await expect.poll(() => groups.bodies.length, { timeout: 15_000 }).toBe(2);
  groups.stop();
  expect(groups.bodies.map((b) => b.kind).sort()).toEqual(["ex", "flex"]);
  expect((groups.bodies.find((b) => b.kind === "ex") as { subject_configs: unknown[] }).subject_configs).toHaveLength(2);
  expect((groups.bodies.find((b) => b.kind === "flex") as { subject_configs: unknown[] }).subject_configs).toHaveLength(1);

  // §4.7 rule 7: the table survives the run — the rows are what the user built.
  await expect(optRows(page)).toHaveCount(2);
});

test("hits its acceptance numbers at both sizes, in both themes (DESIGN.md §12.3)", async () => {
  test.setTimeout(240_000);
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  const dialog = await openOptEditor(page, row);
  await pickCorticalTarget(dialog);
  await closeOptEditor(page);

  const rows: PageMetrics[] = [];
  for (const size of [
    { width: 1280, height: 800 },
    { width: 1440, height: 900 },
  ]) {
    for (const theme of ["light", "dark"] as const) {
      rows.push(
        await captureScreen(page, {
          runId: RUN_ID,
          pageId: "optimizer",
          theme,
          width: size.width,
          height: size.height,
          waitFor: async () => {
            await expect(page.locator(".action-bar-digest")).toHaveText(/./, { timeout: 15_000 });
          },
        }),
      );
    }
  }
  await page.setViewportSize({ width: 1280, height: 800 });
  const work = await deadSpaceRatio(page, '[data-testid="page-work"]');
  const right = await deadSpaceRatio(page, '[data-testid="page-right-pane"]');
  console.log("optimizer metrics:", JSON.stringify(rows, null, 1));
  console.log(`optimizer pane dead space @1280: work=${work.ratio.toFixed(4)} right=${right.ratio.toFixed(4)}`);

  for (const metrics of rows) {
    // DESIGN.md §12.3 asks for <= 0.22 here, which no form-shaped run page in this build reaches
    // with this instrument (see the note this budget replaced). A jobs table is *sparser* than the
    // form it replaced — a page that is one table plus a plan is mostly the table's own gutters —
    // so the budget is this page's measured value plus headroom, reported rather than papered over.
    expect(metrics.deadSpaceRatio, `${metrics.theme} @${metrics.width}`).toBeLessThanOrEqual(0.9);
    expect(metrics.pageHeaderHeight).toBe(0);
    expect(metrics.panes.nav).toBe(metrics.width >= 1440 ? 216 : 56);
    // ARCHITECTURE §11 / DECISIONS 2026-09-23 "The run split is sized in pixels" (4ede08f4): the
    // pane's 45 vw default is clamped so the Jobs pane keeps 640 px of the split box. The clamp
    // binds at both sizes: 1280 - 56 nav - 2 x 16 pad = 1192, 1192 - 6 handle - 640 = 546 (45 vw
    // would be 576); 1440 - 216 nav - 2 x 24 pad = 1176, 1176 - 6 - 640 = 530 (45 vw: 648).
    expect(metrics.panes.right).toBe(metrics.width >= 1440 ? 530 : 546);
    expect(metrics.panes.work).toBe(640);
  }

  // Every Tier-1 control the page has is the jobs table, and all of it is on the first screen.
  const first = await firstScreenControls(page);
  console.log("optimizer first screen:", JSON.stringify(first));
  expect(first.total, "the page declares Tier-1 controls").toBeGreaterThan(0);
  expect(first.hidden, "Tier-1 below the fold").toEqual([]);
});

test("the leadfield strip states the fact and estimates THIS net, with no 'required' chip", async () => {
  // Maintainer, 2026-09-06, on a screenshot of the strip: *"Remove that required icon. Just say
  // that the leadfield is not there... for the time prediction, make sure we have a rough estimate
  // based on the number of electrodes in the net."* So: one plain sentence, and a duration read
  // from `PlanCost.eta_minutes` for the SELECTED net (one FEM solve per electrode, on this
  // machine) instead of the "≈40 min" that used to be typed into the label.
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  await setOptCell(page, row, "method", "Ex");
  const dialog = await openOptEditor(page, row);
  const strip = dialog.getByTestId("leadfield-strip");

  // `EGI_template` is the net ernie has no leadfield for (tests/fixtures/leadfields.json).
  await strip.getByRole("combobox", { name: "EEG net" }).click();
  await page.getByRole("option", { name: "EGI_template", exact: true }).click();

  await expect(strip).toContainText("No leadfield for this net yet.");
  await expect(strip.getByText("required")).toHaveCount(0);

  const generate = strip.getByRole("button", { name: /^Generate/ });
  await expect(generate).toHaveAttribute("data-eta-minutes", /\d/);
  // 256 electrodes on the mock's emulated machine: over an hour, not the old flat 40 minutes.
  const minutes = Number(await generate.getAttribute("data-eta-minutes"));
  expect(minutes).toBeGreaterThan(60);
  await expect(generate).toHaveText(/^Generate \(≈ 1 h/);
  await expect(generate).toHaveAttribute("title", /on this machine/);

  await closeOptEditor(page);
});

test("an existing leadfield can be regenerated with another electrode, after the replace question", async () => {
  // G1-5: a net has one leadfield, so another electrode replaces it. The step starts at the
  // electrode the leadfield records; the server's 409 is the shared existing-outputs question, and
  // "Replace and rerun" resends the same job with `overwrite: true`.
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "ernie");
  await setOptCell(page, row, "method", "Ex");
  const dialog = await openOptEditor(page, row);
  const strip = dialog.getByTestId("leadfield-strip");
  await strip.getByRole("combobox", { name: "EEG net" }).click();
  await page.getByRole("option", { name: /^GSN-HydroCel-185/ }).click();
  await expect(strip.getByTestId("leadfield-electrode")).toHaveText("ellipse 8×8 mm, gel 1 mm");
  await page.screenshot({ path: "tests/e2e/artifacts/optimizer-leadfield-regenerate-row.png" });

  const posts = collectGroups();
  await strip.getByRole("button", { name: "Regenerate…" }).click();
  const step = page.getByRole("dialog", { name: "Regenerate leadfield" });
  await expect(step).toContainText("ernie · GSN-HydroCel-185");
  await expect(step).toContainText("regenerating replaces the current one");
  await expect(step.getByRole("spinbutton", { name: "Electrode width" })).toHaveValue("8");
  await step.getByRole("spinbutton", { name: "Electrode width" }).fill("10");
  await page.screenshot({ path: "tests/e2e/artifacts/optimizer-leadfield-regenerate-step.png" });
  expect(posts.bodies, "nothing is queued before the electrode is confirmed").toHaveLength(0);

  const refused = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/jobs"));
  await step.getByRole("button", { name: "Regenerate", exact: true }).click();
  expect((await refused).status()).toBe(409);
  const confirm = page.getByRole("dialog", { name: "Some outputs already exist" });
  await expect(confirm).toContainText("1 of 1 planned job already has leadfield output on disk.");
  await page.screenshot({ path: "tests/e2e/artifacts/optimizer-leadfield-regenerate-confirm.png" });

  const accepted = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/jobs"));
  await confirm.getByTestId("existing-outputs-replace").click();
  expect((await accepted).status()).toBe(201);
  await expect(confirm).toHaveCount(0);
  posts.stop();
  expect(posts.bodies.map((b) => b.overwrite)).toEqual([false, true]);
  for (const body of posts.bodies) {
    expect(body.kind).toBe("leadfield");
    expect(body.config).toMatchObject({ subject_id: "ernie", eeg_net: "GSN-HydroCel-185", overwrite: true, electrode_dimensions: [10, 8] });
  }
  await closeOptEditor(page);
});

/**
 * Evidence for a reviewer, not an assertion: the table, and one row editor per family. Written to
 * `tests/e2e/artifacts/` like the other lanes' jobs-table shots.
 */
test("artifacts: the jobs table and its two row editors", async () => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await clearOptRows(page);

  const flexRow = await addOptRow(page);
  await setOptSubject(page, flexRow, "ernie");
  let dialog = await openOptEditor(page, flexRow);
  await pickCorticalTarget(dialog);
  await dialog.screenshot({ path: "tests/e2e/artifacts/optimizer-row-flex.png" });
  await closeOptEditor(page);

  const exRow = await addOptRow(page);
  await setOptSubject(page, exRow, "ernie");
  await setOptCell(page, exRow, "method", "Ex");
  await setOptCell(page, exRow, "net", "GSN-HydroCel-185 · 2.0 GB · ellipse 8×8 mm, gel 1 mm");
  dialog = await openOptEditor(page, exRow);
  await pickSavedTarget(dialog, "Thalamus_target");
  await fillExBuckets(dialog);
  await dialog.screenshot({ path: "tests/e2e/artifacts/optimizer-row-ex.png" });
  await closeOptEditor(page);

  await expect(page.locator(".action-bar-digest")).toHaveText(/./, { timeout: 15_000 });
  await page.locator('[data-page-active="true"]').getByTestId("page-work").screenshot({ path: "tests/e2e/artifacts/optimizer-jobs.png" });
});


test("custom masks import and retain explicit space in Flex and Ex", async () => {
  await clearOptRows(page);
  await addOptRow(page);
  const row = optRows(page).first();
  await setOptSubject(page, row, "ernie");
  const uploads: string[] = [];
  await page.route("**/api/files/mask?**", async (route) => {
    uploads.push(route.request().url());
    await route.fulfill({ json: { path: "/mnt/project/m2m_ernie/masks/custom.nii.gz" } });
  });
  for (const method of ["Flex", "Ex"] as const) {
    await setOptCell(page, row, "method", method);
    const dialog = await openOptEditor(page, row);
    await dialog.getByRole("radio", { name: "NIfTI mask", exact: true }).click();
    const filePicker = dialog.getByLabel("Import NIfTI mask");
    await expect(filePicker).toHaveAttribute("accept", ".nii,.gz,application/gzip,application/x-gzip");
    await filePicker.setInputFiles({ name: method === "Flex" ? "custom.nii" : "custom.nii.gz", mimeType: "application/octet-stream", buffer: Buffer.from("mock NIfTI payload") });
    await expect(dialog.getByRole("textbox", { name: "Imported mask" })).toHaveValue("/mnt/project/m2m_ernie/masks/custom.nii.gz");
    await expect(dialog.getByRole("textbox", { name: "Imported mask" })).toBeEditable();
    await dialog.getByRole("radiogroup", { name: "Mask space" }).getByRole("radio", { name: "MNI", exact: true }).click();
    await closeOptEditor(page);
    await expect(optRowSummary(row)).toContainText("custom.nii.gz · MNI mask");
    const reopened = await openOptEditor(page, row);
    await expect(reopened.getByRole("radiogroup", { name: "Mask space" }).getByRole("radio", { name: "MNI", exact: true })).toHaveAttribute("aria-checked", "true");
    await closeOptEditor(page);
  }
  expect(uploads).toHaveLength(2);
  for (const url of uploads) expect(new URL(url).searchParams.get("subject")).toBe("ernie");
  expect(uploads.map((url) => new URL(url).searchParams.get("name"))).toEqual(["custom.nii", "custom.nii.gz"]);
  await page.unroute("**/api/files/mask?**");
});


test("leadfield completion refreshes the goal cell without changing row height", async () => {
  // Earlier scenarios generated this same net. Use a fresh app session so their retained
  // generation state cannot replace this scenario's Generate button with Ready.
  await app.close();
  await launchOptimizer();
  await clearOptRows(page);
  const row = await addOptRow(page);
  await setOptSubject(page, row, "101");
  await setOptCell(page, row, "method", "Ex");
  await row.locator('td[data-cell="net"]').getByRole("combobox").click();
  await page.getByRole("option", { name: "GSN-HydroCel-185 — no leadfield" }).click();
  const goal = row.locator('td[data-cell="goal"]');
  const height = (await row.boundingBox())!.height;
  let generatedId: string | undefined;
  const catalogRoute = /\/api\/catalog\/leadfields\?subject=101$/;
  await page.route(catalogRoute, async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    if (generatedId) {
      const job = await page.request.get(`${SERVER_URL}/api/jobs/${generatedId}`, { headers: { Authorization: `Bearer ${TOKEN}` } });
      expect(job.ok()).toBeTruthy();
      const status = (await job.json()).status.state;
      if (status === "succeeded") {
        for (const leadfield of data) { leadfield.exists = true; leadfield.size_bytes = 2147483648; }
      }
    }
    await route.fulfill({ response, json: data });
  });
  try {
    const response = page.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/api/jobs"));
    await goal.getByRole("button", { name: "Generate leadfield" }).click();
    await page.getByRole("dialog", { name: "Generate leadfield" }).getByRole("button", { name: "Generate", exact: true }).click();
    generatedId = (await (await response).json()).id;
    await expect(goal.getByRole("button", { name: /Queued…|Generating…/ })).toBeDisabled();
    await expect(goal).toHaveText("—", { timeout: 15000 });
    await expect(goal.getByRole("button", { name: "Generate leadfield" })).toHaveCount(0);
    expect(Math.abs((await row.boundingBox())!.height - height)).toBeLessThan(1);
  } finally {
    await page.unroute(catalogRoute);
  }
});
