/**
 * One space, two controls — and what each space draws (`docs/dev/DECISIONS.md § 2026-09-17`).
 *
 * Three claims, on the Optimizer and on the Analyzer:
 *
 *  - the Subject | MNI switch **above the pane** and the one **inside the ROI picker** are two
 *    views of the row's single `space`, so driving either moves both;
 *  - **Subject** draws the active row's own subject, not a stand-in;
 *  - **MNI** draws the packaged MNI152 guide and offers only MNI atlases.
 *
 * The middle one is the reversal of the 2026-09-06 rule that the pane draws the fixed guide and
 * never the subject, so it is asserted here rather than left to the unit tests: what the pane is
 * actually keyed on is visible only once the real query chain has run.
 */
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Locator, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette } from "./_helpers";
import { expectRunPaneTab } from "./_runPane";
import { analysisRows, closeAnalysisTarget, closeOptEditor, openAnalysisTarget, openOptEditor, optRows } from "./_jobs";

const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const SUBJECT = "ernie";

let app: ElectronApplication;
let page: Page;

test.describe.configure({ mode: "serial" });

/** The control above the pane, on whichever page is active. */
function paneSwitch(): Locator {
  return page.locator('[data-page-active="true"]').getByTestId("scene-pane-space-control");
}

/** The control inside the ROI picker's open panel. */
function pickerSwitch(root: Locator): Locator {
  return root.getByTestId("roi-picker-space");
}

/** Which segment a `SegmentedControl` currently has pressed. */
async function pressed(control: Locator): Promise<string> {
  return (await control.locator('[data-state="on"]').first().innerText()).trim();
}

/** The pane's own report of what it drew. */
async function paneDebug(): Promise<{ guideId: string | null; subject: string | null; atlas: string | null }> {
  return page.evaluate(() => {
    const handle = window.__scenePane;
    if (!handle) throw new Error("window.__scenePane is absent — build out/ with VITE_SCENE_HOOKS=1");
    return { guideId: handle.guideId ?? null, subject: handle.subject, atlas: handle.atlas };
  });
}

/** Every option the pane's own atlas selector offers. */
async function paneAtlases(): Promise<string[]> {
  const select = page.locator('[data-page-active="true"]').getByTestId("scene-pane-atlas").getByRole("combobox");
  await select.click();
  const names = (await page.getByRole("option").allInnerTexts()).map((t) => t.trim());
  await page.keyboard.press("Escape");
  return names;
}

/** Picks an atlas in the pane's own selector. */
async function chooseAtlas(name: RegExp): Promise<void> {
  await page.locator('[data-page-active="true"]').getByTestId("scene-pane-atlas").getByRole("combobox").click();
  await page.getByRole("option", { name }).first().click();
}

test.beforeAll(async () => {
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-scene-space-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 900 });
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page.getByTestId("nav-rail")).toBeVisible({ timeout: 20_000 });
  await openPalette(page);
  await page.getByTestId("palette-input").fill(SUBJECT);
  await page.getByRole("dialog").getByRole("option", { name: new RegExp(`^${SUBJECT}`) }).first().click();
  await expect(page.getByTestId("shell-content")).toHaveAttribute("data-subject", SUBJECT, { timeout: 10_000 });
});

test.afterAll(async () => {
  await app?.close();
});

test("Optimizer: subject space draws the row's own subject", async () => {
  await gotoPage(page, "optimizer", "Optimizer");
  await expectPage(page, "optimizer");
  await expectRunPaneTab(page, "scene");
  const host = page.locator('[data-page-panel="optimizer"]').getByTestId("scene-pane-host");
  await expect(host).toHaveAttribute("data-state", "ready", { timeout: 30_000 });
  await expect(paneSwitch()).toBeVisible();
  expect(await pressed(paneSwitch())).toBe("Subject");
  // The reversal of the 2026-09-06 rule: this used to be `null` with `guide: "ernie"`.
  await expect.poll(async () => (await paneDebug()).subject, { timeout: 30_000 }).toBe(SUBJECT);
});

test("Optimizer: the switch above the pane and the one in the picker are one value", async () => {
  const row = optRows(page).first();
  const editor = await openOptEditor(page, row, "settings");
  await expect(pickerSwitch(editor)).toBeVisible();
  expect(await pressed(pickerSwitch(editor))).toBe("Subject");

  // Picker -> pane.
  await pickerSwitch(editor).getByRole("radio", { name: "MNI", exact: true }).click();
  expect(await pressed(pickerSwitch(editor))).toBe("MNI");
  await closeOptEditor(page);
  await expect.poll(() => pressed(paneSwitch())).toBe("MNI");

  // Pane -> picker.
  await paneSwitch().getByRole("radio", { name: "Subject", exact: true }).click();
  const check = await openOptEditor(page, row, "settings");
  await expect.poll(() => pressed(pickerSwitch(check))).toBe("Subject");
  await closeOptEditor(page);
});

test("Optimizer: MNI space draws MNI152 and offers only MNI atlases", async () => {
  await paneSwitch().getByRole("radio", { name: "MNI", exact: true }).click();
  const host = page.locator('[data-page-panel="optimizer"]').getByTestId("scene-pane-host");
  await expect(host).toHaveAttribute("data-state", "ready", { timeout: 30_000 });
  await expect.poll(async () => (await paneDebug()).guideId, { timeout: 30_000 }).toBe("mni");
  // A millimetre of MNI152 is not this subject's, so the pane is never handed the subject here.
  expect((await paneDebug()).subject).toBeNull();

  const atlases = await paneAtlases();
  expect(atlases.length).toBeGreaterThan(0);
  expect(atlases.some((name) => /MNI152NLin/i.test(name))).toBe(true);
  // The subject's own parcellations have no meaning on the template.
  expect(atlases).not.toContain("DK40");
  expect(atlases.some((name) => name.includes("labeling.nii.gz"))).toBe(false);

  await paneSwitch().getByRole("radio", { name: "Subject", exact: true }).click();
  await expect.poll(async () => (await paneDebug()).guideId, { timeout: 30_000 }).toBeNull();
});

/**
 * The MNI template's cortex is its whole central surfaces, labelled from a cortical volume; a
 * sub-cortical atlas keeps the surface made from its own NIfTI (DECISIONS, 2026-11-07). Which part
 * is drawn, with its labels on, is read from the pane's own report.
 */
test("Optimizer: MNI opens on the whole cortex, and a sub-cortical atlas on its own volume surface", async () => {
  const host = page.locator('[data-page-panel="optimizer"]').getByTestId("scene-pane-host");
  await paneSwitch().getByRole("radio", { name: "MNI", exact: true }).click();
  await expect.poll(async () => (await paneDebug()).guideId, { timeout: 30_000 }).toBe("mni");
  const drawn = () =>
    page.evaluate(() => window.__scenePane!.parts.filter((part) => part.id !== "skin").map((part) => ({ id: part.id, labelled: part.labelled, triangles: part.triangles })));
  await expect.poll(drawn, { timeout: 30_000 }).toEqual([{ id: "gm", labelled: true, triangles: 513_364 }]);
  await expect.poll(async () => (await paneDebug()).atlas).toMatch(/^HarvardOxford-cortl/);
  await chooseAtlas(/CIT168/);
  await expect.poll(async () => (await drawn())[0]?.id, { timeout: 30_000 }).toMatch(/^atlas-CIT168/);
  await expect.poll(async () => (await drawn())[0]?.labelled, { timeout: 30_000 }).toBe(true);
  await expect(host).toHaveAttribute("data-state", "ready");
  // No cortex around it, and nothing here offers one: that switch is the Networks tab's.
  expect(await drawn()).toHaveLength(1);
  await expect(host.getByTestId("scene-part-switch-gm")).toHaveCount(0);
  // A sub-cortical row in subject space is drawn on the packaged head, from that head's own volume.
  await paneSwitch().getByRole("radio", { name: "Subject", exact: true }).click();
  await expect.poll(async () => (await paneDebug()).atlas, { timeout: 30_000 }).toBe("labeling.nii.gz");
  await expect.poll(async () => (await paneDebug()).guideId, { timeout: 30_000 }).toBe("default");
  await expect.poll(async () => (await drawn())[0]?.id, { timeout: 30_000 }).toBe("subcortical");
  expect(await drawn()).toHaveLength(1);
});

/**
 * Explode (2026-09-23): on the MNI template only, the skin goes and the regions spread apart —
 * read from the drawing buffer and the id pass, not from a screenshot.
 *
 * "Skin not drawn": pixels that are neither background nor any region are the translucent skin;
 * exploded, only anti-aliased region edges may remain (a sampled grid, so a small count). "Further
 * apart": the Left-* and Right-* labels' mean screen x, divided by the pixels one millimetre spans
 * at the origin (`project`), so the zoom-out that keeps the scene in view cannot fake the result.
 */
test("Optimizer: Explode pulls the MNI atlas apart, and only in MNI", async () => {
  const host = page.locator('[data-page-panel="optimizer"]').getByTestId("scene-pane-host");
  const explode = page.locator('[data-page-panel="optimizer"]').getByTestId("scene-pane-explode");
  await expect(host).toHaveAttribute("data-state", "ready", { timeout: 30_000 });
  await expect(explode).toHaveCount(0); // Subject space: a subject's own head has no Explode.
  await paneSwitch().getByRole("radio", { name: "MNI", exact: true }).click();
  await expect.poll(async () => (await paneDebug()).guideId, { timeout: 30_000 }).toBe("mni");
  await chooseAtlas(/HarvardOxford-cortl/);
  // The template's cortex is one sheet with nothing to pull apart; a volume atlas has parts.
  await expect(explode).toHaveCount(0);
  await chooseAtlas(/CIT168/);
  await expect(explode).toHaveText("Explode", { timeout: 30_000 });
  await host.getByRole("radio", { name: "F", exact: true }).click();
  await page.waitForFunction(() => window.__scene?.camera.settled === true, null, { timeout: 20_000 });

  const measure = () =>
    page.evaluate(() => {
      const scene = window.__scene!;
      const legend = window.__scenePane!.legend;
      const { widthCss: w, heightCss: h } = scene.canvas;
      const points: Array<[number, number]> = [];
      for (let y = 4; y < h - 4; y += 8) for (let x = 4; x < w - 4; x += 8) points.push([x, y]);
      const background = scene.samplePixels([[1, 1]], false)![0]!;
      const rgba = scene.samplePixels(points, false)!;
      const regions = scene.sampleRegions(points);
      let skinOnly = 0;
      const xs: Record<"L" | "R", number[]> = { L: [], R: [] };
      points.forEach(([x], i) => {
        const label = regions[i];
        if (label === null || label === undefined) {
          if (rgba[i]!.some((value, c) => Math.abs(value - background[c]!) > 6)) skinOnly += 1;
          return;
        }
        const name = legend.find((row) => row.label === label)?.name ?? "";
        if (/^Left-/.test(name)) xs.L.push(x);
        if (/^Right-/.test(name)) xs.R.push(x);
      });
      const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / Math.max(1, values.length);
      const pxPerMm = Math.abs(scene.project([10, 0, 0]).x - scene.project([0, 0, 0]).x) / 10;
      return { skinOnly, left: xs.L.length, right: xs.R.length, separationMm: Math.abs(mean(xs.R) - mean(xs.L)) / pxPerMm };
    });

  const collapsed = await measure();
  expect(collapsed.skinOnly).toBeGreaterThan(50);
  expect(collapsed.left).toBeGreaterThan(0);
  expect(collapsed.right).toBeGreaterThan(0);

  const selectedBefore = await page.evaluate(() => window.__scenePane!.selectedRegions);
  await explode.click();
  await expect(explode).toHaveText("Collapse");
  await page.waitForFunction(() => window.__scene?.explode === 1 && window.__scene.camera.settled, null, { timeout: 10_000 });
  const exploded = await measure();
  expect(exploded.skinOnly).toBeLessThan(collapsed.skinOnly / 10);
  expect(exploded.separationMm).toBeGreaterThan(collapsed.separationMm * 1.3);
  // Purely visual: the form's selection is untouched by the toggle.
  expect(await page.evaluate(() => window.__scenePane!.selectedRegions)).toEqual(selectedBefore);

  await explode.click();
  await expect(explode).toHaveText("Explode");
  await page.waitForFunction(() => window.__scene?.explode === 0 && window.__scene.camera.settled, null, { timeout: 10_000 });
  await paneSwitch().getByRole("radio", { name: "Subject", exact: true }).click();
  await expect(explode).toHaveCount(0);
});

test("Analyzer: the same two controls, over the same one value", async () => {
  await gotoPage(page, "analyzer", "Analyzer");
  await expectPage(page, "analyzer");
  await expectRunPaneTab(page, "scene");
  const host = page.locator('[data-page-panel="analyzer"]').getByTestId("scene-pane-host");
  await expect(host).toHaveAttribute("data-state", "ready", { timeout: 30_000 });
  expect(await pressed(paneSwitch())).toBe("Subject");
  await expect.poll(async () => (await paneDebug()).subject, { timeout: 30_000 }).toBe(SUBJECT);

  await paneSwitch().getByRole("radio", { name: "MNI", exact: true }).click();
  const editor = await openAnalysisTarget(page, analysisRows(page).first());
  await expect.poll(() => pressed(pickerSwitch(editor))).toBe("MNI");
  await pickerSwitch(editor).getByRole("radio", { name: "Subject", exact: true }).click();
  await closeAnalysisTarget(page);
  await expect.poll(() => pressed(paneSwitch())).toBe("Subject");
});
