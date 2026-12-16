/**
 * The documentation website's app pictures, taken from the **real** container on a demo project.
 *
 * `docs/` ships pictures of the product; a picture drawn by the mock server shows fixture names
 * and empty tables, which is exactly what a reader must not be shown. Only the public SimNIBS
 * example heads (ernie, MNI152) may appear, so this runs against a demo project made of those two,
 * never a maintainer dataset. `dev/capture_docs_screenshots.ts` says how the demo project and its
 * container are made, and is the one command that builds, runs this under the e2e lock and
 * restores the plain build; `-g "<test title>"` re-takes one picture.
 *
 * One study throughout, so the pictures agree with each other and with the home page: ernie, cap
 * EEG10-10_UI_Jurak_2007, montage "Thalamus" (FT7-P7, FT8-P8, 1 mA each), target both thalami
 * (FastSurfer labels 10 and 49 in aparc.DKTatlas+aseg.deep.nii.gz).
 *
 * Two phases:
 * - `TIT_DOCS_FILL=1` runs only the "Fill" tests: through the pages, like a user, it runs the
 *   Thalamus simulation (skipped when it exists), one analysis of it and one small ex-search, one
 *   job at a time. Run it once on a fresh demo project; it is the only part that writes.
 * - Without it, only the picture tests run, and they are **read-only against the project**: they
 *   open existing results and fill job rows without running them; the one plan they post is
 *   rejected and its record deleted.
 *
 * Light theme, window 1280x800 CSS pixels at the display's scale (2x on a Mac). Pictures are
 * written at device pixels, capped at `MAX_WIDTH` so a full window comes out 2000 px wide (a page
 * shows it 800-1000 px wide, i.e. crisp on a 2x screen). The home page's pipeline shows each step
 * in the app ("Home rows": `app-<step>-{light,dark}.webp`, docs/_data/pipeline_run.yml): WebP
 * (quality 90) at the full device scale, every one `HOME_ROW` CSS pixels, so 1280 x 348 at 2x.
 * `TIT_DOCS_SHOTS_DIR` / `TIT_DOCS_HOME_DIR` redirect the output, e.g. to check selectors first;
 * `TIT_DOCS_TEXT_DIR` also writes each picture's text (innerText) there, to search before committing.
 */
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type CDPSession, type ElectronApplication, type Locator, type Page } from "@playwright/test";
import { connectReal, expectPage, gotoPage, launchElectronApp, selectSubject, setTheme } from "../_helpers";
import {
  analysisRows,
  closeAnalysisTarget,
  closeOptEditor,
  configureMontageJob,
  jobRows,
  openAnalysisTarget,
  openOptEditor,
  optRows,
  setAnalysisCell,
  setAnalysisSubject,
  setOptCell,
} from "../_jobs";

const SUBJECT = process.env.TIT_DOCS_SUBJECT ?? "ernie";
const NET = "EEG10-10_UI_Jurak_2007";
const MONTAGE = "Thalamus";
const ATLAS = "aparc.DKTatlas+aseg.deep.nii.gz";
const REGIONS = ["Left-Thalamus-Proper", "Right-Thalamus-Proper"];
/** The ex-search pool: each bucket holds the montage's electrode and its neighbour. */
const BUCKETS = [
  ["E1+", ["FT7", "F7"]],
  ["E1-", ["P7", "TP7"]],
  ["E2+", ["FT8", "F8"]],
  ["E2-", ["P8", "TP8"]],
] as const;
const FILL = process.env.TIT_DOCS_FILL === "1";
const ROOT = join(__dirname, "..", "..", "..", "..", "docs", "assets", "imgs");
const SHOTS = process.env.TIT_DOCS_SHOTS_DIR ?? join(ROOT, "v3");
const HOME = process.env.TIT_DOCS_HOME_DIR ?? join(ROOT, "home");
const TEXT = process.env.TIT_DOCS_TEXT_DIR;
const VIEW = { width: 1280, height: 800 };
const MAX_WIDTH = 2000;

let app: ElectronApplication;
let page: Page;
let cdp: CDPSession;

test.describe.configure({ mode: "serial" });

/**
 * Writes `el` (default: the whole window) at device pixels, scaled down to `MAX_WIDTH` if wider.
 * CDP rather than `page.screenshot`: Playwright's own crop is CSS pixels on Electron.
 */
async function capture(
  name: string,
  el?: Locator,
  opts: { maxHeight?: number; webp?: boolean; box?: { x: number; y: number; width: number; height: number } } = {},
): Promise<void> {
  await page.mouse.move(4, 4);
  await page.waitForTimeout(1000);
  const box = opts.box ?? (el ? (await el.boundingBox())! : { x: 0, y: 0, ...page.viewportSize()! });
  const clip = { x: box.x, y: box.y, width: box.width, height: Math.min(box.height, opts.maxHeight ?? Infinity), scale: 1 };
  // The device width from a first PNG (bytes 16-19 of its header): window.devicePixelRatio read
  // from the page was 1 on some pages of a 2x window, which left those pictures 2560 px wide.
  const probe = Buffer.from((await cdp.send("Page.captureScreenshot", { clip })).data, "base64");
  // The home page's pictures stay at full device scale.
  if (!opts.webp) clip.scale = Math.min(1, MAX_WIDTH / probe.readUInt32BE(16));
  const format = opts.webp ? "webp" : "png";
  const { data } = await cdp.send("Page.captureScreenshot", { clip, format, ...(opts.webp ? { quality: 90 } : {}) });
  writeFileSync(join(opts.webp ? HOME : SHOTS, `${name}.${format}`), Buffer.from(data, "base64"));
  // The words in the picture, for the privacy search before it is kept (subject ids, home folders).
  if (TEXT) writeFileSync(join(TEXT, `${name}.txt`), await (el ?? page.locator("body")).innerText());
}

/** The home page's pipeline shows one step's place in the app at a time, all at one size. */
const HOME_ROW = { width: 640, height: 174 };

/**
 * Writes `app-<step>-{dark,light}.webp`: `HOME_ROW` CSS pixels of the window from `origin()` (its
 * top left), at full device scale, in both themes; the window is left light.
 */
async function homeRow(step: string, origin: () => Promise<{ x: number; y: number }>): Promise<void> {
  for (const theme of ["dark", "light"] as const) {
    await setTheme(page, theme);
    await capture(`app-${step}-${theme}`, undefined, { webp: true, box: { ...(await origin()), ...HOME_ROW } });
  }
}

/** The top left of `el`, shifted by `dx`, `dy` CSS pixels. */
function corner(el: Locator, dx = 0, dy = 0): () => Promise<{ x: number; y: number }> {
  return async () => {
    const b = (await el.boundingBox())!;
    return { x: b.x + dx, y: b.y + dy };
  };
}

async function open(id: string): Promise<void> {
  await gotoPage(page, id);
  await expectPage(page, id);
}

async function sceneReady(id: string): Promise<void> {
  await expect(page.locator(`[data-page-panel="${id}"]`).getByTestId("scene-pane-host")).toHaveAttribute("data-state", "ready", {
    timeout: 60_000,
  });
}

async function settingsTab(name: string): Promise<void> {
  await open("settings");
  await page.getByRole("tab", { name, exact: true }).click();
  await page.waitForTimeout(1500);
}

/** Picks the study's target in an open RoiPicker dialog: the volume atlas and both thalami. */
async function pickThalamus(dialog: Locator): Promise<void> {
  await dialog.getByRole("radio", { name: "Subcortical", exact: true }).click();
  await dialog.locator(".field", { hasText: "Volume atlas" }).first().locator(".combobox-trigger").click();
  await page.getByPlaceholder("Search atlases…").fill(ATLAS);
  await page.getByRole("option", { name: ATLAS, exact: true }).click();
  await dialog.locator(".field", { hasText: "Region(s)" }).first().getByRole("combobox").click();
  for (const region of REGIONS) {
    await page.getByPlaceholder(/Filter regions…|Search…/).fill(region);
    await page.getByRole("option", { name: region, exact: true }).click();
  }
  await page.getByTestId("roi-region-done").click();
}

/** The Analyzer's first row on the Thalamus simulation and target, not run. */
async function fillAnalysisRow(): Promise<Locator> {
  await open("analyzer");
  const row = analysisRows(page).first();
  await expect(row).toBeVisible({ timeout: 20_000 });
  await setAnalysisSubject(page, row, SUBJECT);
  await setAnalysisCell(page, row, "simulation", MONTAGE);
  // A deep target is measured in voxel space (grey matter, the default tissue); mesh is for cortex.
  await setAnalysisCell(page, row, "space", "Voxel");
  await pickThalamus(await openAnalysisTarget(page, row));
  await closeAnalysisTarget(page);
  await expect(row).toHaveAttribute("data-target-ready", "true");
  return row;
}

/** The Optimizer's first row as the study's ex-search, with its editor left open. */
async function fillExRow(): Promise<{ row: Locator; dialog: Locator }> {
  await open("optimizer");
  const row = optRows(page).first();
  await setOptCell(page, row, "method", "Ex");
  await row.locator('td[data-cell="net"]').getByRole("combobox").click();
  await page.getByRole("option", { name: new RegExp(NET) }).first().click();
  const dialog = await openOptEditor(page, row);
  await pickThalamus(dialog);
  for (const [bucket, electrodes] of BUCKETS) {
    await dialog.locator(".field", { hasText: bucket }).first().getByRole("combobox").click();
    const list = page.getByRole("dialog").filter({ hasText: `${bucket} — choose electrodes` });
    for (const e of electrodes) {
      await list.getByPlaceholder("Filter electrodes…").fill(e);
      await list.getByRole("option", { name: e, exact: true }).click();
    }
    await list.getByRole("button", { name: "Done" }).click();
  }
  return { row, dialog };
}

/** The Simulator's first row on the Thalamus montage. */
async function fillSimRow(): Promise<Locator> {
  await open("simulator");
  const row = jobRows(page).first();
  await expect(row).toBeVisible({ timeout: 20_000 });
  return configureMontageJob(page, row, { subject: SUBJECT, net: NET, montage: `${MONTAGE} · TI` });
}

/** Presses a Run button and waits until the server has no queued or running job. */
async function runAndWait(button: string, timeout: number): Promise<void> {
  const server = process.env.TIT_E2E_SERVER_URL as string;
  const headers = { Authorization: `Bearer ${process.env.TIT_E2E_TOKEN}` };
  const active = async () => {
    const res = await page.request.get(`${server}/api/jobs`, { headers });
    const body = await res.json();
    const jobs: { state: string }[] = Array.isArray(body) ? body : body.jobs ?? body.items ?? [];
    return jobs.filter((j) => j.state === "queued" || j.state === "running").length;
  };
  await page.getByRole("button", { name: button, exact: true }).click();
  await expect.poll(active, { timeout: 30_000 }).toBeGreaterThan(0);
  await expect.poll(active, { timeout, intervals: [5000] }).toBe(0);
}

test.beforeAll(async () => {
  mkdirSync(SHOTS, { recursive: true });
  mkdirSync(HOME, { recursive: true });
  if (TEXT) mkdirSync(TEXT, { recursive: true });
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-docs-")) });
  page = await app.firstWindow();
  await page.setViewportSize(VIEW);
  cdp = await page.context().newCDPSession(page);
  await setTheme(page, "light");
  if (!FILL) {
    // The launcher, before a project is open, with the folder a reader would type.
    await page.locator("#project-dir").fill("/data/ti-study");
    await page.locator("#project-dir").blur();
    await capture("overview-welcome");
  }
  await connectReal(page);
  await setTheme(page, "light");
  await selectSubject(page, SUBJECT);
});

test.afterAll(async () => {
  await app?.close();
});

test.describe("Fill", () => {
  test.skip(!FILL, "TIT_DOCS_FILL=1 runs the jobs the pictures show");

  test("Fill: simulate the Thalamus montage", async () => {
    test.setTimeout(40 * 60_000);
    const host = process.env.TIT_E2E_PROJECT_HOST as string;
    test.skip(existsSync(join(host, "derivatives", "SimNIBS", `sub-${SUBJECT}`, "Simulations", MONTAGE)), "the simulation exists");
    const row = await fillSimRow();
    await row.getByRole("button", { name: /^Job settings / }).click();
    await page.getByRole("checkbox", { name: "Write NIfTI volumes" }).check();
    await page.getByRole("button", { name: "Done", exact: true }).click();
    await runAndWait("Run simulation", 40 * 60_000);
  });

  test("Fill: analyse TI_max in the thalamus", async () => {
    test.setTimeout(20 * 60_000);
    await fillAnalysisRow();
    await runAndWait("Run analysis", 20 * 60_000);
  });

  test("Fill: ex-search for the thalamus", async () => {
    test.setTimeout(30 * 60_000);
    await fillExRow();
    await closeOptEditor(page);
    await runAndWait("Run search", 30 * 60_000);
  });
});

/**
 * The home page's pipeline: for each step, its place in the app beside the Python that does the
 * same (docs/_data/pipeline_run.yml). The Simulator's is taken with the Simulator's pictures below.
 */
test.describe("Home rows", () => {
  test.skip(FILL, "the pictures are taken in a separate, read-only run");
  const section = (row: Locator) => row.locator("xpath=ancestor::section[1]");

  test("Home: pre-processing", async () => {
    await open("preprocess");
    const panel = page.locator('[data-page-panel="preprocess"]');
    // The subject list folded to its summary line ("ernie · one job per subject"), so the steps fit.
    if (await panel.locator(".subjects-field-body").isVisible()) await panel.getByTestId("subjects-change").click();
    await page.waitForTimeout(2500);
    await homeRow("prepare", corner(panel.getByTestId("subjects-field"), 0, -6));
  });

  test("Home: flex-search", async () => {
    test.setTimeout(120_000);
    await open("optimizer");
    const row = optRows(page).first();
    await setOptCell(page, row, "method", "Flex");
    await setOptCell(page, row, "goal", "Mean TImax");
    await pickThalamus(await openOptEditor(page, row));
    await closeOptEditor(page);
    await homeRow("flex", corner(section(row)));
  });

  test("Home: ex-search", async () => {
    test.setTimeout(180_000);
    const { row } = await fillExRow();
    await closeOptEditor(page);
    await homeRow("ex", corner(section(row)));
  });

  test("Home: by hand", async () => {
    test.setTimeout(120_000);
    await fillSimRow();
    await page.getByRole("button", { name: `Edit ${MONTAGE}`, exact: true }).click();
    const editor = page.getByText(`Edit montage "${MONTAGE}"`).locator("xpath=ancestor::section[1]");
    await expect(editor).toBeVisible();
    await page.waitForTimeout(2000);
    // The pairs and the buttons under them: from the editor's left edge, its Channels label down.
    const channels = editor.getByText("Channels", { exact: true });
    await homeRow("hand", async () => ({ x: (await editor.boundingBox())!.x, y: (await channels.boundingBox())!.y - 12 }));
    await editor.getByRole("button", { name: "Cancel", exact: true }).click();
  });

  test("Home: analyzer", async () => {
    test.setTimeout(120_000);
    const row = await fillAnalysisRow();
    await homeRow("measure", corner(section(row)));
  });

  test("Home: results", async () => {
    // 40 px wider than the others: the preview pane stops growing at a share of the window, and
    // at 1280 that share is a little narrower than one row.
    await page.setViewportSize({ width: VIEW.width + 40, height: VIEW.height });
    try {
      await open("results");
      await page.getByTestId(`results-subject-${SUBJECT}`).click();
      await page.getByTestId(`results-node-simulation:${SUBJECT}:${MONTAGE}`).click();
      await page.waitForTimeout(3000);
      // The preview pane widened with its divider's arrow keys until it alone fills the row: the
      // simulation's field files and the button that opens them in TetraVox.
      const button = page.getByRole("button", { name: "Open in viewer" });
      const right = async () => {
        const b = (await button.boundingBox())!;
        return b.x + b.width + 12;
      };
      const bottom = async () => {
        const b = (await button.boundingBox())!;
        return b.y + b.height + 8;
      };
      const left = async () => (await page.getByText(/^path$/i).locator("visible=true").first().boundingBox())!.x - 12;
      const divider = page.locator('[data-page-panel="results"] [role="separator"]').last();
      for (let i = 0; i < 80 && (await right()) - (await left()) < HOME_ROW.width; i++) await divider.press("ArrowLeft");
      expect((await right()) - (await left())).toBeGreaterThanOrEqual(HOME_ROW.width);
      await divider.blur();
      await homeRow("look", async () => ({ x: (await right()) - HOME_ROW.width, y: (await bottom()) - HOME_ROW.height }));
    } finally {
      await page.setViewportSize(VIEW);
    }
  });
});

test.describe("Pictures", () => {
  test.skip(FILL, "the pictures are taken in a separate, read-only run");

  test("Overview with the project open", async () => {
    test.setTimeout(240_000);
    await open("overview");
    await expect(page.getByTestId("overview-table")).toBeVisible({ timeout: 20_000 });
    // A server that has just started measures the project's folders first.
    await expect(page.getByText("Measuring project data")).toHaveCount(0, { timeout: 180_000 });
    await capture("overview-project");
  });

  test("Pre-processing", async () => {
    await open("preprocess");
    await page.waitForTimeout(2500);
    await capture("preprocessing-page");
  });

  test("Optimizer with the ex-search row for the thalamus", async () => {
    test.setTimeout(180_000);
    const { row, dialog } = await fillExRow();
    await capture("ex-search-settings", dialog);
    await closeOptEditor(page);
    await capture("ex-search-row", row.locator("xpath=ancestor::table[1]"));
  });

  test("Optimizer Flex row and its settings dialog", async () => {
    test.setTimeout(120_000);
    await open("optimizer");
    const row = optRows(page).first();
    await setOptCell(page, row, "method", "Flex");
    await setOptCell(page, row, "goal", "Threshold-based focality");
    // Tall enough that the whole dialog lays out without an inner scroll.
    await page.setViewportSize({ width: VIEW.width, height: 2600 });
    const dialog = await openOptEditor(page, row);
    const clip = async (top: Locator, bottom: Locator, name: string) => {
      const b = (await dialog.boundingBox())!;
      const y0 = (await top.boundingBox())!.y;
      const y1 = (await bottom.boundingBox())!;
      await page.mouse.move(4, 4);
      await page.waitForTimeout(800);
      const { data } = await cdp.send("Page.captureScreenshot", {
        clip: { x: b.x, y: y0, width: b.width, height: y1.y + y1.height - y0, scale: 1 },
      });
      writeFileSync(join(SHOTS, `${name}.png`), Buffer.from(data, "base64"));
      if (TEXT) writeFileSync(join(TEXT, `${name}.txt`), await dialog.innerText());
    };
    await pickThalamus(dialog);
    for (const t of await dialog.locator('.form-section-header-trigger[aria-expanded="false"]').all()) await t.click();
    const section = (id: string) => dialog.locator(`[data-fill-section="${id}"]`);
    await clip(dialog, section("Objective"), "flex-search-settings-target");
    await clip(section("Electrodes"), dialog, "flex-search-settings-solver");
    await closeOptEditor(page);
    await page.setViewportSize(VIEW);
    await capture("flex-search-row", row.locator("xpath=ancestor::table[1]"));
  });

  test("Assistant page and a plan waiting on the Jobs page", async () => {
    test.setTimeout(120_000);
    // The start state only: starting Claude Code or Codex would open a real, signed-in session.
    await page.getByRole("link", { name: "Assistant", exact: true }).click();
    await expect(page.getByTestId("assistant-page")).toBeVisible();
    await page.waitForTimeout(1500);
    // The controls and the top of the (empty) terminal, not the whole blank pane.
    await capture("ai-assistant-page", page.getByTestId("assistant-page"), { maxHeight: 180 });

    // A plan posted the way the agent plugin posts it; rejected and its record deleted afterwards,
    // so nothing runs and the project is left as it was.
    const server = process.env.TIT_E2E_SERVER_URL as string;
    const auth = { Authorization: `Bearer ${process.env.TIT_E2E_TOKEN}` };
    const res = await page.request.post(`${server}/api/proposals`, {
      headers: auth,
      data: {
        title: "Maximise the field in the left thalamus",
        rationale:
          "You asked for the strongest field in the left thalamus; this optimises the electrodes on a 10 mm sphere there, then simulates the winning montage.",
        client: "Claude Code",
        steps: [
          {
            id: "opt",
            kind: "flex",
            subject_ids: [SUBJECT],
            config: {
              goal: "mean",
              postproc: "max_TI",
              current_mA: 1,
              output_folder: "left_thalamus_mean",
              electrode: { shape: "ellipse", dimensions: [8, 8], gel_thickness: 1 },
              roi: { _type: "SphericalROI", x: [-10], y: [-18], z: [8], radius: [10], use_mni: true, volumetric: true },
            },
          },
          { id: "sim", kind: "sim_from_flex", subject_ids: [SUBJECT], config: { flex_step: "opt", conductivity: "scalar" } },
        ],
      },
    });
    expect(res.status()).toBe(201);
    const { id } = await res.json();
    try {
      await page.setViewportSize({ width: VIEW.width, height: 1400 });
      await open("jobs");
      const card = page.getByTestId("proposal-card");
      await expect(card).toBeVisible({ timeout: 20_000 });
      await page.waitForTimeout(1500);
      await capture("ai-assistant-plan", card);
    } finally {
      await page.request.post(`${server}/api/proposals/${id}/reject`, { headers: auth, data: {} });
      rmSync(join(process.env.TIT_E2E_PROJECT_HOST as string, "code", "ti-toolbox", "proposals", `${id}.json`), { force: true });
      await page.setViewportSize(VIEW);
    }
  });

  test("Simulator with the Thalamus montage on the head", async () => {
    test.setTimeout(120_000);
    await fillSimRow();
    await sceneReady("simulator");
    // From the left: pair 1 (FT7-P7) in full view. No preset shows all four; from the top they sit on the rim.
    await page.locator('[data-page-panel="simulator"]').getByRole("radio", { name: "L", exact: true }).click();
    await page.waitForTimeout(2500);
    await capture("simulator-run-page");
    // The home page's pipeline row for this step (see "Home rows").
    await homeRow("simulator", corner(page.locator("section.form-section", { has: page.locator("tr[data-job-row]") })));
  });

  test("Simulator free-hand editor with dots on the scalp", async () => {
    test.setTimeout(180_000);
    await open("simulator");
    const pane = page.locator('[data-page-panel="simulator"]');
    await sceneReady("simulator");
    await page.getByRole("button", { name: "New placement", exact: true }).click();
    await expect(page.getByText("New free-hand placement", { exact: true })).toBeVisible();
    await expect(pane.getByTestId("scene-pane-host")).toHaveAttribute("data-gesture", "place", { timeout: 30_000 });
    const canvas = pane.getByTestId("scene-canvas");
    const markers = () => page.evaluate(() => window.__scene?.markers.length ?? 0);
    /** Clicks the head until this row actually gets a dot; an offset can miss the silhouette. */
    const place = async (row: number, offsets: [number, number][]) => {
      await page.getByTestId(`freehand-row-${row}`).click();
      const before = await markers();
      for (const [dx, dy] of offsets) {
        const box = (await canvas.boundingBox())!;
        await page.mouse.click(box.x + box.width / 2 + dx, box.y + box.height / 2 + dy);
        await page.waitForTimeout(600);
        if ((await markers()) > before) return;
      }
    };
    await place(0, [[30, 20], [10, -40], [60, 0]]);
    await place(1, [[-60, 30], [-30, -50], [-80, -10]]);
    await capture("simulator-freehand");
    await page.keyboard.press("Escape");
  });

  test("Viewer compose", async () => {
    await open("viewer");
    await page.waitForTimeout(2500);
    // The composer only: the column beside it is about launching the viewer, not composing.
    await capture("viewer-compose", page.getByTestId("viewer-builder-pane"));
  });

  test("Results with the Thalamus simulation selected", async () => {
    await open("results");
    await page.getByTestId(`results-subject-${SUBJECT}`).click();
    await page.getByTestId(`results-node-simulation:${SUBJECT}:${MONTAGE}`).click();
    await page.waitForTimeout(3000);
    await capture("results-page");
  });

  test("Notebooks with the worked example", async () => {
    await open("notebooks");
    const example = page.getByTestId("nb-list-item").filter({ hasText: "example_workflow" }).first();
    await expect(example).toBeVisible({ timeout: 20_000 });
    await example.click();
    await page.waitForTimeout(2500);
    await capture("notebooks-example");
  });

  test("Jobs with the project's history", async () => {
    await open("jobs");
    await page.getByText("ex", { exact: true }).locator("visible=true").first().click();
    await page.waitForTimeout(2500);
    await capture("jobs-page");
  });

  for (const [id, name] of [
    ["panel-source", "extension-source"],
    ["panel-cluster-permutation", "extension-cluster-permutation"],
    ["panel-visual-exporter", "extension-visual-exporter"],
  ] as const) {
    test(`Extension ${id}`, async () => {
      await open(id);
      // A subject chosen, so the panel shows what it would do rather than an empty form.
      if (id === "panel-source") await page.getByText(SUBJECT, { exact: true }).locator("visible=true").first().click();
      if (id === "panel-visual-exporter") {
        // Visible only: pages already visited stay mounted, hidden, with fields of the same names.
        await page.getByRole("combobox", { name: "Subject", exact: true }).locator("visible=true").first().click();
        await page.getByRole("option", { name: SUBJECT, exact: true }).click();
        await page.getByRole("combobox", { name: "Simulation", exact: true }).locator("visible=true").first().click();
        await page.getByRole("option", { name: MONTAGE, exact: true }).click();
      }
      await page.waitForTimeout(2500);
      await capture(name);
    });
  }

  test("System", async () => {
    await open("system");
    await page.waitForTimeout(4000);
    await capture("system-page");
  });

  for (const [tab, name] of [
    ["Project", "settings-project"],
    ["Pre-processing", "settings-preprocessing"],
    ["Extensions", "settings-extensions"],
  ] as const) {
    test(`Settings ${tab}`, async () => {
      await settingsTab(tab);
      await capture(name);
    });
  }
});
