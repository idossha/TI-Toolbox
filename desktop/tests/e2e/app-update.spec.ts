/**
 * TI-Toolbox's own update notice, end to end (decision 2026-10-09). Main's release check is
 * pointed at a local fixture feed (`TIT_UPDATE_FEED_URL`, forced on with `TIT_UPDATE_CHECK=1`);
 * every other spec runs with checks off and never sees the popup. The fixture names a version
 * one minor above the app's own package.json, so the spec survives version bumps.
 */
import { createServer, type Server } from "node:http";
import { mkdirSync, mkdtempSync, readFileSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test, type ElectronApplication, type Page } from "@playwright/test";
import { connectLauncher, launchElectronApp, setTheme } from "./_helpers";

const SERVER_URL = process.env.TIT_E2E_SERVER_URL ?? "http://127.0.0.1:8790";
const TOKEN = process.env.TIT_E2E_TOKEN ?? "mock-token";
const ARTIFACTS = process.env.TIT_E2E_ARTIFACTS ?? join(__dirname, "artifacts");

const CURRENT = (JSON.parse(readFileSync(join(__dirname, "..", "..", "package.json"), "utf8")) as { version: string }).version;
const [major = 0, minor = 0] = CURRENT.split(".").map(Number);
const LATEST = `${major}.${minor + 1}.0`;

/** Written the way RELEASING.md asks for a release's Highlights. */
const NOTES = `# Release v${LATEST}

#### Highlights

- **White-matter networks.** Track the fibres between brain regions, then aim a search at them.
- **Your raw scans are safe.** Replace shows what it will delete and never touches a scan it cannot rebuild.
- **DTI tensors in the right place.** Tilted T1w scans now line up with the head model.
- **Sharper focality searches.** New default thresholds give every tested target a real optimum.
`;
const PLATFORM = process.platform === "darwin" ? "Mac" : "Windows";
/** Linux outside an AppImage has no known installer: the button opens the release page. */
const HAS_INSTALLER = process.platform !== "linux";

let feed: Server;
let feedUrl: string;
let feedHits = 0;
let feedDelay = 0;
let app: ElectronApplication;
let page: Page;

test.beforeAll(async () => {
  mkdirSync(ARTIFACTS, { recursive: true });
  feed = createServer((_req, res) => {
    feedHits += 1;
    setTimeout(() => {
      res.writeHead(200, { "Content-Type": "application/json" });
      res.end(JSON.stringify({
        tag_name: `v${LATEST}`, html_url: `${feedUrl}/release-page`, draft: false, prerelease: false,
        published_at: "2026-12-29T17:00:00Z", body: NOTES,
        // One installer per platform, so the spec holds on macOS, Windows and Linux.
        assets: ["-arm64.dmg", ".dmg", ".exe"].map((suffix) => ({ name: `TI-Toolbox-${LATEST}${suffix}`, size: 132_917_899, browser_download_url: `${feedUrl}/installer` })),
      }));
    }, feedDelay);
  });
  await new Promise<void>((resolve) => feed.listen(0, "127.0.0.1", resolve));
  feedUrl = `http://127.0.0.1:${(feed.address() as AddressInfo).port}`;
});
test.afterAll(() => new Promise<void>((resolve) => feed.close(() => resolve())));
test.beforeEach(() => { feedHits = 0; feedDelay = 0; });
test.afterEach(async () => {
  await app?.close();
});

test("announces a newer release with what is new, in the nav rail and in Settings ▸ Updates", async () => {
  app = await launchElectronApp({ env: { TIT_UPDATE_CHECK: "1", TIT_UPDATE_FEED_URL: `${feedUrl}/latest` } });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 900 });
  // Record the release page instead of opening the host browser.
  await app.evaluate(({ shell }) => {
    (globalThis as unknown as { opened: string[] }).opened = [];
    shell.openExternal = async (url: string) => { (globalThis as unknown as { opened: string[] }).opened.push(url); };
  });

  // At load, on the project home: the popup with both versions.
  const dialog = page.getByRole("dialog", { name: `TI-Toolbox ${LATEST} is available` });
  await expect(dialog).toBeVisible({ timeout: 20_000 });
  await expect(dialog).toContainText(`Released December 29, 2026. You have version ${CURRENT}.`);
  await expect(dialog.getByRole("region", { name: "What's new" }).getByRole("listitem")).toHaveCount(4);
  await expect(dialog.getByRole("button", { name: HAS_INSTALLER ? `Download for ${PLATFORM} (133 MB)` : "Download" })).toBeVisible();
  // In the middle of the window, on one screen: nothing in it scrolls.
  const place = await dialog.evaluate((el) => {
    const box = el.getBoundingClientRect();
    return { dx: Math.abs(box.left + box.right - innerWidth) / 2, dy: Math.abs(box.top + box.bottom - innerHeight) / 2, overflow: el.scrollHeight - el.clientHeight };
  });
  expect(place.dx).toBeLessThanOrEqual(1);
  expect(place.dy).toBeLessThanOrEqual(1);
  expect(place.overflow).toBe(0);
  await setTheme(page, "light");
  await page.screenshot({ path: join(ARTIFACTS, "app-update-popup-light.png") });
  await setTheme(page, "dark");
  await page.screenshot({ path: join(ARTIFACTS, "app-update-popup-dark.png") });
  await setTheme(page, "light");
  await dialog.getByRole("button", { name: "Remind me later" }).click();
  await expect(dialog).toHaveCount(0);
  // The project home's labelled rail does not scroll sideways either.
  await expect(page.getByTestId("nav-rail")).toHaveAttribute("data-rail-mode", "labels");
  expect(await page.getByTestId("nav-rail").evaluate((el) => el.scrollWidth - el.clientWidth), "labelled rail has no horizontal overflow").toBe(0);

  // Connecting reloads the window; the answered popup stays away and nothing is fetched again.
  await connectLauncher(page, SERVER_URL, TOKEN);
  await expect(page).toHaveURL(new URL("/", SERVER_URL).href, { timeout: 45_000 });
  await expect(page.getByTestId("overview-table")).toBeVisible({ timeout: 45_000 });
  const label = page.getByTestId("nav-app-version");
  await expect(label).toHaveAttribute("data-update", "available");
  await expect(label).toHaveText(`v${CURRENT}→ ${LATEST}`); // the arrow part is hidden in the icon rail
  await expect(label).toHaveAccessibleName(`TI-Toolbox ${LATEST} is available (you have ${CURRENT})`);
  await expect(dialog).toHaveCount(0);
  expect(feedHits).toBe(1);
  // The 56px icon rail (1280 px window) holds the whole label: inside the rail, text not clipped,
  // and the rail itself never scrolls sideways (its 40px rows used to overflow a 39px content box).
  const rail = page.getByTestId("nav-rail");
  await expect(rail).toHaveAttribute("data-rail-mode", "icons");
  expect(await rail.evaluate((el) => el.scrollWidth - el.clientWidth), "icon rail has no horizontal overflow").toBe(0);
  const fit = await label.evaluate((el) => {
    const rail = el.closest(".nav-rail")!;
    const box = el.getBoundingClientRect();
    const railBox = rail.getBoundingClientRect();
    return { inside: box.left >= railBox.left && box.right <= railBox.left + rail.clientWidth, clipped: el.scrollWidth > el.clientWidth };
  });
  expect(fit).toEqual({ inside: true, clipped: false });
  await label.screenshot({ path: join(ARTIFACTS, "app-update-nav-light.png") });
  await page.locator(".nav-rail").screenshot({ path: join(ARTIFACTS, "app-update-rail-light.png") });
  await setTheme(page, "dark");
  await page.locator(".nav-rail").screenshot({ path: join(ARTIFACTS, "app-update-rail-dark.png") });
  await setTheme(page, "light");

  // The label leads to Settings ▸ Updates, which shows both versions and the status.
  await label.click();
  await expect(page.getByRole("tab", { name: "Updates", exact: true })).toHaveAttribute("aria-selected", "true");
  const card = page.getByTestId("app-update-card");
  await expect(card).toHaveAttribute("data-status", "available");
  await expect(card).toContainText(CURRENT);
  await expect(card).toContainText(LATEST);
  await expect(card).toContainText("Update available");
  await page.locator(".settings-panel[data-state='active']").screenshot({ path: join(ARTIFACTS, "app-update-settings-light.png") });
  await setTheme(page, "dark");
  await page.locator(".settings-panel[data-state='active']").screenshot({ path: join(ARTIFACTS, "app-update-settings-dark.png") });
  await setTheme(page, "light");

  await card.getByRole("button", { name: `Download ${LATEST}` }).click();
  await expect.poll(() => app.evaluate(() => (globalThis as unknown as { opened: string[] }).opened)).toEqual([`${feedUrl}/${HAS_INSTALLER ? "installer" : "release-page"}`]);

  // Check again asks the feed anew.
  await card.getByRole("button", { name: "Check again" }).click();
  await expect.poll(() => feedHits).toBe(2);
  await expect(card).toHaveAttribute("data-status", "available");
});

test("a project opened before GitHub answers still gets the popup, and later launches wait a week", async () => {
  feedDelay = 3_000;
  const env = { TIT_UPDATE_CHECK: "1", TIT_UPDATE_FEED_URL: `${feedUrl}/latest` };
  const userDataDir = mkdtempSync(join(tmpdir(), "tit-e2e-"));
  app = await launchElectronApp({ env, userDataDir });
  page = await app.firstWindow();
  await page.setViewportSize({ width: 1280, height: 820 });
  await connectLauncher(page, SERVER_URL, TOKEN).catch(() => undefined); // the navigation ends the call
  await expect(page).toHaveURL(new URL("/", SERVER_URL).href, { timeout: 45_000 });
  const dialog = page.getByRole("dialog", { name: `TI-Toolbox ${LATEST} is available` });
  await expect(dialog).toBeVisible({ timeout: 20_000 });
  expect(feedHits).toBe(1);
  await setTheme(page, "light");
  await expect(page.getByTestId("overview-table")).toBeAttached({ timeout: 45_000 });
  await page.screenshot({ path: join(ARTIFACTS, "app-update-popup-project-light.png") });
  await dialog.getByRole("button", { name: "Remind me later" }).click();
  await expect(dialog).toHaveCount(0);
  await app.close();

  feedDelay = 0;
  app = await launchElectronApp({ env, userDataDir });
  page = await app.firstWindow();
  await expect(page.getByTestId("nav-app-version")).toHaveAttribute("data-update", "available", { timeout: 20_000 });
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
