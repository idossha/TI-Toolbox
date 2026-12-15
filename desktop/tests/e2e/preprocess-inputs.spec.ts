import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette, setTheme } from "./_helpers";
import { setSubjectChecked } from "./_subjects";

/**
 * Pre-processing's deletion list and raw-scan choice, against the mock server, offscreen
 * (2026-12-15).
 *
 * What it pins: Run with existing outputs opens "Permanently delete existing outputs?" listing the
 * plan's `removes` (with `contains` under its folder) and `keeps`, grouped by subject once there
 * are several; "Delete and rerun" submits replace; a long many-subject list scrolls inside the
 * dialog while its buttons stay on screen; the jobs pane's Rerun of a pre job shows the same list.
 * With several T1w/T2w candidates (`POST /api/__mock/bids`)
 * an "Input scans" row per scan type appears, Run says why it is blocked, a pick sends
 * `bids_filters` (null for an entity the pick lacks), and a pick that matches nothing for one
 * subject (also its only candidate) shows the server's warning under the row and blocks Run. Expected values come from the mock's fixture tables
 * (`preRemovesKeeps`, `AMBIGUOUS_SCANS` in tests/mock-server/server.mjs).
 *
 * Group submissions are answered here (`page.route`) so nothing is queued. Screenshots go to
 * `TIT_E2E_SHOTS` when set. Run: `npm run pree2e`, then
 * `TIT_E2E_OFFSCREEN=1 npx playwright test --project=default tests/e2e/preprocess-inputs.spec.ts`.
 */
const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const SHOTS = process.env.TIT_E2E_SHOTS;

interface GroupBody {
  config: { replace_existing_outputs: boolean; skip_existing_outputs: boolean; bids_filters?: unknown };
}
interface PlanBody {
  config: { bids_filters?: Record<string, Record<string, unknown>> };
}

let app: ElectronApplication;
let page: Page;
const submitted: GroupBody[] = [];
const planned: PlanBody[] = [];
const answered: string[][] = [];

test.describe.configure({ mode: "serial" });

async function mock(path: string, body: unknown): Promise<void> {
  const res = await fetch(new URL(path, SERVER_URL), {
    method: "POST",
    headers: { authorization: `Bearer ${TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  expect(res.ok).toBe(true);
}

async function shoot(name: string): Promise<void> {
  if (!SHOTS) return;
  mkdirSync(SHOTS, { recursive: true });
  for (const theme of ["light", "dark"] as const) {
    await setTheme(page, theme);
    await page.screenshot({ path: join(SHOTS, `${name}-${theme}.png`) });
  }
  await setTheme(page, "light");
}

/** Waits for a plan answered for exactly these subjects (the page shows it on arrival). */
async function planFor(subjects: string[]): Promise<void> {
  await expect.poll(() => answered.some((ids) => JSON.stringify(ids) === JSON.stringify(subjects)), { timeout: 15_000 }).toBe(true);
}

test.beforeAll(async () => {
  await mock("/api/__mock/reset", {});
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 800 });
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page.getByTestId("nav-rail")).toBeVisible({ timeout: 20_000 });
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/plan/pre")) planned.push(request.postDataJSON() as PlanBody);
  });
  page.on("response", (response) => {
    const request = response.request();
    if (request.method() === "POST" && response.url().endsWith("/api/plan/pre") && response.ok()) answered.push((request.postDataJSON() as { subject_ids: string[] }).subject_ids);
  });
  await page.route("**/api/jobs/groups", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    submitted.push(route.request().postDataJSON() as GroupBody);
    await route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ group_id: "e2e-inputs", jobs: [] }) });
  });
  await openPalette(page);
  await page.getByTestId("palette-input").fill("ernie");
  await page.getByRole("dialog").getByRole("option", { name: /^ernie/ }).first().click();
  await expect(page.getByTestId("shell-content")).toHaveAttribute("data-subject", "ernie", { timeout: 10_000 });
  await gotoPage(page, "preprocess", "Pre-processing");
  await expectPage(page, "preprocess");
});

test.afterAll(async () => {
  await app?.close();
  await mock("/api/__mock/bids", { ambiguous: false });
});

test("one subject: the dialog lists what Replace deletes and keeps, and Delete and rerun replaces", async () => {
  await planFor(["ernie"]);
  await page.getByTestId("run-button").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Permanently delete existing outputs?")).toBeVisible();
  await expect(dialog).toContainText("can't be recovered, even if the rerun fails.");
  const list = dialog.getByTestId("existing-outputs-detail");
  await expect(list).toContainText("derivatives/SimNIBS/sub-ernie/m2m_ernie");
  await expect(list).toContainText("ROIs/ (3 files)");
  await expect(list).toContainText("Convert DICOM to NIfTI · replaced once the new file is written");
  await expect(dialog.getByTestId("existing-outputs-keeps")).toContainText("sub-ernie/anat/sub-ernie_T2w.nii.gz");
  // One subject: no subject headings.
  await expect(list.locator("h3", { hasText: "ernie" })).toHaveCount(0);
  await expect(dialog.getByTestId("existing-outputs-replace")).toHaveText("Delete and rerun");
  await expect(dialog.getByTestId("existing-outputs-replace")).toBeEnabled();
  await shoot("dialog-one-subject");

  const before = submitted.length;
  await dialog.getByTestId("existing-outputs-replace").click();
  await expect.poll(() => submitted.length).toBe(before + 1);
  expect(submitted.at(-1)!.config.replace_existing_outputs).toBe(true);
  expect(submitted.at(-1)!.config.skip_existing_outputs).toBe(false);
  expect(submitted.at(-1)!.config.bids_filters ?? null).toBeNull();
});

test("outputs written after the plan was read still open the dialog, instead of a silent skip", async () => {
  // The page's plan says nothing exists; by the time Run is pressed, a conversion has finished.
  let converted = false;
  await page.route("**/api/plan/pre", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    const jobs = body.jobs.map((job: object) => ({ ...job, exists: converted, removes: converted ? [{ path: "sub-ernie/anat/sub-ernie_T1w.nii.gz", contains: [] }] : [], keeps: [] }));
    await route.fulfill({ response, json: { ...body, jobs } });
  });
  try {
    await page.reload();
    await gotoPage(page, "preprocess", "Pre-processing");
    await setSubjectChecked(page, "ernie", true);
    await expect(page.getByTestId("run-button")).toBeEnabled();
    const before = submitted.length;
    await page.getByTestId("run-button").click();
    await expect.poll(() => submitted.length).toBe(before + 1); // nothing exists: runs without asking

    converted = true;
    await page.getByTestId("run-button").click();
    const dialog = page.getByRole("dialog");
    await expect(dialog.getByText("Permanently delete existing outputs?")).toBeVisible();
    await expect(dialog.getByTestId("existing-outputs-detail")).toContainText("sub-ernie/anat/sub-ernie_T1w.nii.gz");
    expect(submitted.length).toBe(before + 1);
    await dialog.getByTestId("existing-outputs-cancel").click();
    await expect(dialog).toBeHidden();
  } finally {
    await page.unroute("**/api/plan/pre");
    await page.reload();
    await gotoPage(page, "preprocess", "Pre-processing");
    await expectPage(page, "preprocess");
  }
});

test("many subjects: the list is grouped by subject and scrolls, the buttons stay on screen", async () => {
  // Twelve subjects, every stage already done: built from the mock's own plan for the real three,
  // repeated, so the dialog sees the long list a batch re-run produces.
  const many = Array.from({ length: 12 }, (_, i) => `S${String(i + 1).padStart(3, "0")}`);
  await page.route("**/api/catalog/subjects", (route) =>
    route.fulfill({ json: { subjects: many.map((id) => ({ id, has_raw: true, has_fastsurfer: true, has_freesurfer: false, has_m2m: true, n_simulations: 0 })) } }),
  );
  let ids: string[] = [];
  await page.route("**/api/plan/pre", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    ids = (route.request().postDataJSON() as { subject_ids: string[] }).subject_ids;
    const tags = ["G1", "G2a", "G2b"];
    const jobs = ids.flatMap((s) => [
      { kind: "pre", subject: s, output_dir: "", exists: true, will_overwrite: false, removes: [{ path: `sub-${s}/anat/sub-${s}_T1w.nii.gz`, contains: [] }], keeps: [`sub-${s}/anat/sub-${s}_T2w.nii.gz`] },
      { kind: "pre", subject: s, output_dir: "", exists: true, will_overwrite: false, removes: [{ path: `derivatives/SimNIBS/sub-${s}/m2m_${s}`, contains: ["ROIs/ (2 files)"] }], keeps: [] },
      { kind: "pre", subject: s, output_dir: "", exists: true, will_overwrite: false, removes: [{ path: `derivatives/fastsurfer/sub-${s}`, contains: [] }], keeps: [] },
    ]);
    const stages = ids.flatMap((s) => tags.map((t) => ({ tags: [t], label: `sub-${s}:${t}` })));
    await route.fulfill({ response, json: { ...body, jobs, resolved: { stages, inputs: [] } } });
  });
  try {
    await page.reload();
    await gotoPage(page, "preprocess", "Pre-processing");
    await expectPage(page, "preprocess");
    for (const id of many) await setSubjectChecked(page, id, true);
    await expect.poll(() => many.every((id) => ids.includes(id)), { timeout: 15_000 }).toBe(true);
    await planFor(ids);
    await page.getByTestId("run-button").click();
    const dialog = page.getByRole("dialog");
    const list = dialog.getByTestId("existing-outputs-detail");
    // Every subject the page planned (the twelve, plus the shell's subject when it is kept selected).
    await expect(list.locator("section[data-subject]")).toHaveCount(ids.length);
    await expect(list.locator("section[data-subject] h3")).toContainText(many);
    const { scroll, client } = await list.evaluate((el) => ({ scroll: el.scrollHeight, client: el.clientHeight }));
    expect(scroll).toBeGreaterThan(client);
    for (const id of ["existing-outputs-cancel", "existing-outputs-replace", "existing-outputs-skip"]) await expect(dialog.getByTestId(id)).toBeInViewport();
    await shoot("dialog-many-subjects");
    await dialog.getByTestId("existing-outputs-cancel").click();
    await expect(dialog).toBeHidden();
  } finally {
    await page.unroute("**/api/catalog/subjects");
    await page.unroute("**/api/plan/pre");
    await page.reload();
    await gotoPage(page, "preprocess", "Pre-processing");
    await expectPage(page, "preprocess");
  }
});

test("Rerun of a finished pre job in the jobs pane confirms the same deletion list", async () => {
  const res = await fetch(new URL("/api/jobs", SERVER_URL), {
    method: "POST",
    headers: { authorization: `Bearer ${TOKEN}`, "content-type": "application/json" },
    body: JSON.stringify({ kind: "pre", subject_ids: ["ernie"], config: { subject_ids: ["ernie"], convert_dicom: false, create_m2m: true, run_fastsurfer: false, __mock_fast: true } }),
  });
  expect(res.ok).toBe(true);
  const { id } = (await res.json()) as { id: string };
  await page.getByRole("link", { name: "Jobs", exact: true }).click();
  await page.getByTestId("jobs-table").getByRole("row", { name: /pre/ }).first().click();
  const detail = page.getByTestId("job-detail");
  await expect(detail.getByText(`id ${id}`)).toBeVisible();
  await detail.getByRole("button", { name: "Rerun", exact: true }).click({ timeout: 15_000 });
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Permanently delete existing outputs?");
  await expect(dialog.getByTestId("existing-outputs-detail")).toContainText("derivatives/SimNIBS/sub-ernie/m2m_ernie");
  await expect(dialog.getByTestId("existing-outputs-detail")).toContainText("ROIs/ (3 files)");
  await dialog.getByTestId("existing-outputs-cancel").click();
  await expect(dialog).toBeHidden();
  await gotoPage(page, "preprocess", "Pre-processing");
  await expectPage(page, "preprocess");
});

test("several scans: Run waits for a choice, the choice sends bids_filters, a choice one subject lacks is the server's error", async () => {
  await mock("/api/__mock/bids", { ambiguous: true });
  await setSubjectChecked(page, "ernie", true);
  await setSubjectChecked(page, "101", true);
  const scans = page.getByTestId("input-scans");
  await expect(scans).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", "Choose which T1w and T2w to use under Input scans.");

  await page.getByRole("combobox", { name: "T1w scan" }).click();
  await expect(page.getByRole("option")).toHaveText(["ses-01 · acq-mprage", "ses-02 · acq-mprage", "ses-02"]);
  await shoot("scan-picker-open");
  await page.getByRole("option", { name: "ses-02", exact: true }).click();
  await expect.poll(() => planned.at(-1)?.config.bids_filters?.t1w).toEqual({ session: "02", acquisition: null });
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", "Choose which T2w to use under Input scans.");
  // Only some subjects: 101's single T2w is ses-01, so ses-02 fails for it alone, and the server's
  // sentence is shown under the row and is why Run waits.
  await page.getByRole("combobox", { name: "T2w scan" }).click();
  await page.getByRole("option", { name: "ses-02", exact: true }).click();
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", /^sub-101: no T2w image matches bids_filters\.t2w/, { timeout: 15_000 });
  await expect(scans).toContainText("sub-101: no T2w image matches");
  await shoot("scan-picker-error");
  await page.getByRole("combobox", { name: "T2w scan" }).click();
  await page.getByRole("option", { name: "ses-01", exact: true }).click();
  await expect(page.getByTestId("run-button")).not.toHaveAttribute("title", /.+/, { timeout: 15_000 });
  // The resolved choice stays on screen, so it can be seen and changed.
  await expect(page.getByRole("combobox", { name: "T1w scan" })).toContainText("ses-02");
  await shoot("scan-picker-chosen");

  // 101 has no ses-02 acq-mprage T1w: the server's warning is why Run is blocked.
  await page.getByRole("combobox", { name: "T1w scan" }).click();
  await page.getByRole("option", { name: "ses-02 · acq-mprage", exact: true }).click();
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", /^sub-101: no T1w image matches/, { timeout: 15_000 });
  await expect(scans).toBeVisible();

  await page.getByTestId("input-scans-clear-t1w").click();
  await page.getByTestId("input-scans-clear-t2w").click();
  // Cleared: back to the unfiltered plan (React Query may answer it from cache), which asks again.
  await expect(page.getByTestId("run-button")).toHaveAttribute("title", "Choose which T1w and T2w to use under Input scans.");
  await expect(page.getByRole("combobox", { name: "T1w scan" })).toContainText("Choose…");
});
