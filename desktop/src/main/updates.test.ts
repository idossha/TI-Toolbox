// TI-Toolbox's own release check (src/main/updates.ts): version order, when it runs, and that
// every failure comes back as `error` rather than a throw. Fetch is a fake; nothing touches GitHub.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { compareVersions, createUpdateChecker, isInstallerFor, RELEASE_FEED, releaseHighlights, updateChecksEnabled, type UpdateCheckerOptions } from "./updates";

function feed(body: unknown, status = 200) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status })) as unknown as typeof fetch & ReturnType<typeof vi.fn>;
}
const RELEASE = { tag_name: "v3.1.0", html_url: "https://github.com/idossha/TI-Toolbox/releases/tag/v3.1.0", draft: false, prerelease: false };

describe("compareVersions", () => {
  it("orders numerically, not lexically, and treats missing parts as 0", () => {
    expect(compareVersions("3.0.10", "3.0.9")).toBeGreaterThan(0);
    expect(compareVersions("3.1.0", "3.0.99")).toBeGreaterThan(0);
    expect(compareVersions("2.9.9", "3.0.0")).toBeLessThan(0);
    expect(compareVersions("3.0.2", "3.0.2")).toBe(0);
    expect(compareVersions("3.1", "3.1.0")).toBe(0);
  });
});

describe("updateChecksEnabled", () => {
  it("checks packaged apps only, never automated runs, and obeys TIT_UPDATE_CHECK", () => {
    expect(updateChecksEnabled({}, true)).toBe(true);
    expect(updateChecksEnabled({}, false)).toBe(false);
    expect(updateChecksEnabled({ TIT_E2E_TOKEN: "mock-token" }, true)).toBe(false);
    expect(updateChecksEnabled({ TIT_E2E_OFFSCREEN: "1" }, true)).toBe(false);
    expect(updateChecksEnabled({ TIT_UPDATE_CHECK: "1", TIT_E2E_TOKEN: "mock-token" }, false)).toBe(true);
    expect(updateChecksEnabled({ TIT_UPDATE_CHECK: "0" }, true)).toBe(false);
  });
});

describe("createUpdateChecker", () => {
  it("reports a newer release with its page and asks GitHub with a User-Agent, once", async () => {
    const fetchImpl = feed(RELEASE);
    const { check } = createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl });
    expect(await check()).toEqual({ current: "3.0.2", latest: "3.1.0", available: true, url: RELEASE.html_url, error: null, prompt: true, publishedAt: null, installer: null, highlights: [] });
    expect(fetchImpl).toHaveBeenCalledWith(RELEASE_FEED, expect.objectContaining({ headers: expect.objectContaining({ "User-Agent": "TI-Toolbox" }) }));
    await Promise.all([check(), check()]);
    expect(fetchImpl).toHaveBeenCalledTimes(1);
    await check(true);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("is up to date when the release is the same or older", async () => {
    expect(await createUpdateChecker({ current: "3.1.0", enabled: true, fetchImpl: feed(RELEASE) }).check()).toMatchObject({ latest: "3.1.0", available: false, error: null, prompt: false });
    expect(await createUpdateChecker({ current: "3.2.0", enabled: true, fetchImpl: feed(RELEASE) }).check()).toMatchObject({ available: false, error: null });
  });

  it("uses the overridden feed URL", async () => {
    const fetchImpl = feed(RELEASE);
    await createUpdateChecker({ current: "3.0.2", enabled: true, feedUrl: "http://127.0.0.1:9/latest", fetchImpl }).check();
    expect(fetchImpl).toHaveBeenCalledWith("http://127.0.0.1:9/latest", expect.anything());
  });

  it("returns an error, never throws, when offline, refused, unreadable or not a published version", async () => {
    const offline = vi.fn(async () => { throw new TypeError("fetch failed"); }) as unknown as typeof fetch;
    const cases: [typeof fetch, RegExp][] = [
      [offline, /offline/],
      [feed({ message: "rate limited" }, 403), /HTTP 403/],
      [vi.fn(async () => new Response("<html>", { status: 200 })) as unknown as typeof fetch, /read the release feed/],
      [feed({ ...RELEASE, tag_name: "nightly" }), /published version/],
      [feed({ ...RELEASE, prerelease: true }), /published version/],
      [feed({ ...RELEASE, draft: true }), /published version/],
    ];
    for (const [fetchImpl, message] of cases) {
      const result = await createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl }).check();
      expect(result).toMatchObject({ current: "3.0.2", latest: null, available: false, url: null, prompt: false });
      expect(result.error).toMatch(message);
    }
  });

  it("asks nobody when checks are off", async () => {
    const fetchImpl = feed(RELEASE);
    const result = await createUpdateChecker({ current: "3.0.2", enabled: false, fetchImpl }).check(true);
    expect(result).toMatchObject({ available: false, latest: null, prompt: false, error: "Update checks are off in development builds." });
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});

describe("when GitHub is asked again, and when the popup comes back", () => {
  const HOUR = 3_600_000;
  beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"], now: new Date("2027-01-04T09:00:00Z") }); });
  afterEach(() => vi.useRealTimers());
  const later = (ms: number) => vi.setSystemTime(Date.now() + ms);

  it("hears of a release published while the app stays open", async () => {
    let tag = "v3.0.2";
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify({ ...RELEASE, tag_name: tag })));
    const { check } = createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl });
    expect(await check()).toMatchObject({ available: false });
    tag = "v3.1.0";
    later(11 * HOUR);
    expect(await check()).toMatchObject({ available: false });
    later(HOUR);
    expect(await check()).toMatchObject({ available: true, prompt: true });
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("retries a failed check after 1, 5, then every 30 minutes, and recovers", async () => {
    let online = false;
    const fetchImpl = vi.fn(async () => { if (!online) throw new TypeError("fetch failed"); return new Response(JSON.stringify(RELEASE)); });
    const { check } = createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl });
    expect((await check()).error).toMatch(/offline/);
    let calls = 1;
    for (const minutes of [1, 5, 30, 30]) {
      later(minutes * 60_000 - 1);
      await check();
      expect(fetchImpl).toHaveBeenCalledTimes(calls);
      later(1);
      await check();
      expect(fetchImpl).toHaveBeenCalledTimes(++calls);
    }
    online = true;
    later(30 * 60_000);
    expect(await check()).toMatchObject({ available: true, prompt: true, error: null });
  });

  it("a failed recheck keeps the known release; Check again reports the failure", async () => {
    let online = true;
    const fetchImpl = vi.fn(async () => { if (!online) throw new TypeError("fetch failed"); return new Response(JSON.stringify(RELEASE)); });
    const { check } = createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl });
    await check();
    online = false;
    later(12 * HOUR);
    expect(await check()).toMatchObject({ available: true, error: null });
    expect((await check(true)).error).toMatch(/offline/);
    expect(await check()).toMatchObject({ available: true, error: null });
  });

  it("keeps prompting until answered, then waits a week, across launches; a newer release does not wait", async () => {
    let kept: { version: string; until: number } | undefined;
    const reminder: UpdateCheckerOptions["reminder"] = { read: () => kept, write: (value) => { kept = value; } };
    const launch = (body: object = RELEASE) => createUpdateChecker({ current: "3.0.2", enabled: true, fetchImpl: feed(body), reminder });
    const first = launch();
    // Two page loads (the window reloads when a project opens): neither answer uses the prompt up.
    expect((await first.check()).prompt).toBe(true);
    expect((await first.check()).prompt).toBe(true);
    first.snooze();
    expect(await first.check()).toMatchObject({ available: true, prompt: false });
    later(6 * 24 * HOUR);
    expect((await launch().check()).prompt).toBe(false);
    expect((await launch({ ...RELEASE, tag_name: "v3.1.1" }).check()).prompt).toBe(true);
    later(24 * HOUR);
    expect((await launch().check()).prompt).toBe(true);
  });
});

describe("isInstallerFor", () => {
  // The assets every release carries (dev/update/verify_release_assets.py).
  const ASSETS = ["SHA256SUMS", "TI-Toolbox-9.8.7-arm64-mac.zip", "TI-Toolbox-9.8.7-arm64.dmg", "TI-Toolbox-9.8.7-mac.zip", "TI-Toolbox-9.8.7.AppImage", "TI-Toolbox-9.8.7.dmg", "TI-Toolbox-9.8.7.exe", "ti-toolbox_9.8.7_amd64.deb"];
  it.each([
    ["darwin", "arm64", false, ["TI-Toolbox-9.8.7-arm64.dmg"]],
    ["darwin", "x64", false, ["TI-Toolbox-9.8.7.dmg"]],
    ["win32", "x64", false, ["TI-Toolbox-9.8.7.exe"]],
    ["linux", "x64", true, ["TI-Toolbox-9.8.7.AppImage"]],
    ["linux", "x64", false, []],
  ] as const)("%s %s (AppImage: %s)", (platform, arch, appImage, expected) => {
    expect(ASSETS.filter((name) => isInstallerFor({ platform, arch, appImage }, name))).toEqual(expected);
  });

  it("is offered with its size, and only over http(s)", async () => {
    const host = { platform: "win32", arch: "x64", appImage: false } as const;
    const answer = (url: string) => createUpdateChecker({ current: "3.0.2", enabled: true, host, fetchImpl: feed({ ...RELEASE, assets: [{ name: "TI-Toolbox-3.1.0.exe", size: 117, browser_download_url: url }] }) }).check();
    expect((await answer("https://github.com/x.exe")).installer).toEqual({ url: "https://github.com/x.exe", bytes: 117 });
    expect((await answer("file:///x.exe")).installer).toBeNull();
  });
});

describe("releaseHighlights", () => {
  it("reads the first bold-titled bullets, each with its first sentence, as plain text", () => {
    const notes = [
      "# Release v9.8.7", "", "**Release Date**: soon", "", "Intro.", "",
      "#### Highlights", "",
      "- **First highlight.** Reads a [link](https://x.y) and", "  `code` over two lines. More detail.",
      "  - **Nested.** Not a highlight.",
      `- **Too long:** ${"word ".repeat(40)}.`,
      "- **Title only**", "- plain bullet", "- **Four.** Yes!", "- **Five.** No.", "- **Six.** Too many.", "",
      "#### Fixed", "", "- **Other.** Not this section.",
    ].join("\r\n");
    expect(releaseHighlights(notes)).toEqual([
      { title: "First highlight", text: "Reads a link and code over two lines." },
      { title: "Too long", text: null },
      { title: "Title only", text: null },
      { title: "Four", text: "Yes!" },
      { title: "Five", text: "No." },
    ]);
    expect(releaseHighlights("Just text.")).toEqual([]);
  });

  it("finds a summary in the newest release page (docs/releases), which becomes the GitHub notes", () => {
    const folder = join(__dirname, "../../../docs/releases");
    const newest = readdirSync(folder).filter((name) => /^v\d+\.\d+\.\d+\.md$/.test(name))
      .sort((a, b) => compareVersions(a.slice(1, -3), b.slice(1, -3))).at(-1)!;
    expect(releaseHighlights(readFileSync(join(folder, newest), "utf8")).length, newest).toBeGreaterThan(0);
  });
});
