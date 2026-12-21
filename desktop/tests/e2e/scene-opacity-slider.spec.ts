/**
 * The Simulator's Skin opacity slider has a track a user can drag (issue #199, 2026-12-03): *"the
 * Skin control looks tiny and compressed, and once it is turned down to 0 it cannot be turned back
 * up."* The opacity box is sized by its content, so a slider with no width floor collapsed to a
 * zero-width track and a thumb at 0 had nowhere to go.
 *
 * Pinned in the Simulator, whose box is the narrowest (its only adjustable part is the skin):
 *  - the track is several thumbs wide (the thumb's width is read off the page, not retyped);
 *  - from 0, a pointer drag along the track sets a visible opacity again;
 *  - in a 300 px pane the box still sits inside the stage (the narrow-pane guard kept).
 * The sliders sit behind the pane's Layers button, closed by default, so the spec opens it first.
 *
 * Mock server only; run: npm run pree2e && TIT_E2E_OFFSCREEN=1 npx playwright test tests/e2e/scene-opacity-slider.spec.ts
 */
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, expectPage, gotoPage, launchElectronApp, openPalette, openSceneLayers } from "./_helpers";
import { waitForScene } from "./_runPane";
import { jobRows } from "./_jobs";

const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const SUBJECT = "ernie";
const NET = "GSN-HydroCel-185";

let app: ElectronApplication;
let page: Page;

test.describe.configure({ mode: "serial" });

const active = () => page.locator('[data-page-active="true"]');

test.beforeAll(async () => {
  app = await launchElectronApp({ userDataDir: mkdtempSync(join(tmpdir(), "tit-e2e-scene-opacity-")) });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 900 });
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page.getByTestId("nav-rail")).toBeVisible({ timeout: 20_000 });
  await openPalette(page);
  await page.getByTestId("palette-input").fill(SUBJECT);
  await page.getByRole("dialog").getByRole("option", { name: new RegExp(`^${SUBJECT}`) }).first().click();
  await expect(page.getByTestId("shell-content")).toHaveAttribute("data-subject", SUBJECT, { timeout: 10_000 });
  await gotoPage(page, "simulator", "Simulator");
  await expectPage(page, "simulator");
  await jobRows(page).first().locator('td[data-cell="net"]').getByRole("combobox").click();
  await page.getByRole("option", { name: NET, exact: true }).click();
  await waitForScene(page);
  await openSceneLayers(active());
});

test.afterAll(async () => {
  await app?.close();
});

const skinRow = () => active().locator(".scene-opacity-row", { hasText: "Skin" });

async function sizes(): Promise<{ track: number; thumb: number }> {
  return skinRow().evaluate((row) => ({
    track: row.querySelector(".slider-track")!.getBoundingClientRect().width,
    thumb: row.querySelector(".slider-thumb")!.getBoundingClientRect().width,
  }));
}

test("Simulator: the Skin track is wide enough to drag, and 0 can be dragged back up", async () => {
  const { track, thumb } = await sizes();
  console.log(`Skin slider: track ${track.toFixed(1)} px, thumb ${thumb.toFixed(1)} px`);
  expect(thumb).toBeGreaterThan(0);
  expect(track, "track width against the thumb's").toBeGreaterThan(4 * thumb);

  const slider = skinRow().getByRole("slider", { name: "Skin opacity", exact: true });
  await slider.focus();
  await page.keyboard.press("Home");
  await expect(slider).toHaveAttribute("aria-valuenow", "0");

  const box = (await skinRow().locator(".slider-track").boundingBox())!;
  const y = box.y + box.height / 2;
  await page.mouse.move(box.x + 1, y);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * 0.75, y, { steps: 8 });
  await page.mouse.up();
  const after = Number(await slider.getAttribute("aria-valuenow"));
  console.log(`Skin opacity after dragging from 0 to 75 % of the track: ${after}`);
  expect(after, "opacity after the drag").toBeGreaterThanOrEqual(50);
});

test("a 300 px pane keeps the opacity box inside the stage", async () => {
  const stage = active().locator(".scene-pane-stage");
  await stage.evaluate((el) => {
    (el as HTMLElement).style.width = "300px";
  });
  await page.waitForTimeout(300);
  const boxes = await stage.evaluate((el) => {
    const rect = (selector: string) => el.querySelector(selector)!.getBoundingClientRect();
    return {
      stageWidth: el.getBoundingClientRect().width,
      stage: el.getBoundingClientRect().right,
      layers: rect(".scene-layers").right,
      opacity: rect(".scene-opacity").right,
      slider: rect(".scene-opacity-row .slider-root").right,
    };
  });
  console.log(`300 px pane: stage ${boxes.stageWidth.toFixed(1)} px wide; rights: slider ${boxes.slider.toFixed(1)}, box ${boxes.opacity.toFixed(1)}, layers ${boxes.layers.toFixed(1)}, stage ${boxes.stage.toFixed(1)}`);
  expect(boxes.stageWidth, "the pane really is narrow").toBeLessThanOrEqual(300);
  expect(boxes.layers, "the Layers overlay stays inside the stage").toBeLessThanOrEqual(boxes.stage);
  expect(boxes.opacity).toBeLessThanOrEqual(boxes.layers);
  expect(boxes.slider, "the slider stays inside the box's border").toBeLessThan(boxes.opacity);
  const { track, thumb } = await sizes();
  expect(track, "track width in a 300 px pane").toBeGreaterThan(4 * thumb);
  await stage.evaluate((el) => {
    (el as HTMLElement).style.width = "";
  });
});
