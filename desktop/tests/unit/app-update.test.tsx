// @vitest-environment jsdom
// The update notice's three faces (src/renderer/app/appUpdate.tsx) driven by a fake bridge answer:
// the popup opens on load or on returning to the window, never over other work, and stays closed once answered; the Settings card
// names each state and Check again forces a new lookup; the nav label always shows the version.
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { AppUpdateCard, AppUpdatePrompt, AppVersionLabel } from "../../src/renderer/app/appUpdate";
import type { TitAppUpdate, TitBridge } from "../../src/shared/tit-bridge";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let container: HTMLDivElement;
let root: Root;
let client: QueryClient;
const checkAppUpdate = vi.fn<(force?: boolean) => Promise<TitAppUpdate>>();
const openExternal = vi.fn();
const snoozeAppUpdate = vi.fn();

const URL = "https://github.com/idossha/TI-Toolbox/releases/tag/v3.1.0";
const NOTHING = { publishedAt: null, installer: null, highlights: [] };
const INSTALLER = "https://github.com/idossha/TI-Toolbox/releases/download/v3.1.0/TI-Toolbox-3.1.0-arm64.dmg";
const AVAILABLE: TitAppUpdate = {
  current: "3.0.2", latest: "3.1.0", available: true, url: URL, error: null, prompt: true,
  publishedAt: "2026-10-09T17:55:15Z", installer: { url: INSTALLER, bytes: 132_917_899 },
  highlights: [{ title: "The Assistant page", text: "Runs your own agent." }, { title: "Title only", text: null }],
};
const CURRENT: TitAppUpdate = { current: "3.1.0", latest: "3.1.0", available: false, url: URL, error: null, prompt: false, ...NOTHING };
const OFFLINE: TitAppUpdate = { current: "3.0.2", latest: null, available: false, url: null, error: "Couldn't reach GitHub to check for updates (offline?).", prompt: false, ...NOTHING };

beforeEach(() => {
  vi.resetAllMocks();
  window.tit = { checkAppUpdate, snoozeAppUpdate, openExternal, appVersion: vi.fn(), platform: () => "darwin" } as unknown as TitBridge;
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});
afterEach(() => {
  act(() => root.unmount());
  client.clear();
  container.remove();
  delete window.tit;
});
async function render(node: React.ReactNode) {
  act(() => root.render(<QueryClientProvider client={client}><MemoryRouter>{node}</MemoryRouter></QueryClientProvider>));
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
}
const dialog = () => document.querySelector('[role="dialog"]');
const button = (text: string) => [...document.querySelectorAll("button")].find((item) => item.textContent?.trim() === text);

const comeBack = () => act(async () => { window.dispatchEvent(new Event("focus")); await new Promise((resolve) => setTimeout(resolve, 20)); });
const DOWNLOAD = "Download for Mac (133 MB)";

it("announces a newer release with what's new, and Remind me later snoozes it", async () => {
  checkAppUpdate.mockResolvedValue(AVAILABLE);
  await render(<AppUpdatePrompt />);
  const text = dialog()!.textContent;
  for (const part of ["TI-Toolbox 3.1.0 is available", "Released October 9, 2026. You have version 3.0.2.", "The Assistant page", "Runs your own agent.", "Title only"]) expect(text).toContain(part);
  // The opening focus is on the harmless button, so a stray key starts no download.
  expect(document.activeElement).toBe(button("Remind me later"));
  act(() => button("Remind me later")!.click());
  expect(dialog()).toBeNull();
  expect(snoozeAppUpdate).toHaveBeenCalledTimes(1);
  expect(openExternal).not.toHaveBeenCalled();
});

it("Download opens this computer's installer, and Full changelog the website without closing", async () => {
  checkAppUpdate.mockResolvedValue(AVAILABLE);
  await render(<AppUpdatePrompt />);
  act(() => button("Full changelog")!.click());
  expect(openExternal).toHaveBeenLastCalledWith("https://idossha.github.io/TI-Toolbox/releases/changelog/");
  expect(dialog()).not.toBeNull();
  act(() => button(DOWNLOAD)!.click());
  expect(openExternal).toHaveBeenLastCalledWith(INSTALLER);
  expect(dialog()).toBeNull();
  expect(snoozeAppUpdate).toHaveBeenCalledTimes(1);
});

it("without a known installer or summary, Download opens the release page", async () => {
  checkAppUpdate.mockResolvedValue({ ...AVAILABLE, ...NOTHING });
  await render(<AppUpdatePrompt />);
  expect(dialog()!.textContent).not.toContain("What's new");
  act(() => button("Download")!.click());
  expect(openExternal).toHaveBeenCalledWith(URL);
});

it("shows no popup when up to date, offline, or snoozed", async () => {
  for (const answer of [CURRENT, OFFLINE, { ...AVAILABLE, prompt: false }]) {
    checkAppUpdate.mockResolvedValue(answer);
    client.clear();
    await render(<AppUpdatePrompt />);
    expect(dialog()).toBeNull();
  }
});

it("an update found later waits for the user to come back to the window", async () => {
  checkAppUpdate.mockResolvedValue(OFFLINE);
  await render(<AppUpdatePrompt />);
  checkAppUpdate.mockResolvedValue(AVAILABLE);
  await act(async () => { await client.refetchQueries({ queryKey: ["app-update"] }); });
  expect(dialog()).toBeNull();
  await comeBack();
  expect(dialog()?.textContent).toContain("TI-Toolbox 3.1.0 is available");
});

it("does not open over a dialog the user is working in", async () => {
  checkAppUpdate.mockResolvedValue(OFFLINE);
  await render(<><div role="dialog">Editing</div><AppUpdatePrompt /></>);
  checkAppUpdate.mockResolvedValue(AVAILABLE);
  await comeBack();
  expect(document.querySelectorAll('[role="dialog"]')).toHaveLength(1);
});

it("the Settings card names each state", async () => {
  const card = () => container.querySelector('[data-testid="app-update-card"]')!;
  checkAppUpdate.mockResolvedValue(CURRENT);
  await render(<AppUpdateCard />);
  expect(card().getAttribute("data-status")).toBe("current");
  expect(card().textContent).toContain("Up to date");
  expect(button("Download 3.1.0")).toBeUndefined();

  checkAppUpdate.mockResolvedValue(OFFLINE);
  client.clear();
  await render(<AppUpdateCard />);
  expect(card().getAttribute("data-status")).toBe("error");
  expect(card().textContent).toContain("Couldn't check");
  expect(card().textContent).toContain("(offline?)");

  checkAppUpdate.mockResolvedValue(AVAILABLE);
  client.clear();
  await render(<AppUpdateCard />);
  expect(card().getAttribute("data-status")).toBe("available");
  expect(card().textContent).toContain("Update available");
  act(() => button("Download 3.1.0")!.click());
  expect(openExternal).toHaveBeenCalledWith(INSTALLER);
});

it("Check again forces a new lookup and shows its answer", async () => {
  checkAppUpdate.mockResolvedValueOnce(OFFLINE).mockResolvedValueOnce(AVAILABLE);
  await render(<AppUpdateCard />);
  expect(checkAppUpdate).toHaveBeenLastCalledWith(false);
  await act(async () => { button("Check again")!.click(); await new Promise((resolve) => setTimeout(resolve, 20)); });
  expect(checkAppUpdate).toHaveBeenLastCalledWith(true);
  expect(container.querySelector('[data-testid="app-update-card"]')!.getAttribute("data-status")).toBe("available");
});

it("the nav label shows the version, and marks an available update", async () => {
  checkAppUpdate.mockResolvedValue(CURRENT);
  await render(<AppVersionLabel />);
  const label = () => container.querySelector('[data-testid="nav-app-version"]')!;
  expect(label().textContent).toBe("v3.1.0");
  expect(label().getAttribute("data-update")).toBeNull();

  checkAppUpdate.mockResolvedValue(AVAILABLE);
  client.clear();
  await render(<AppVersionLabel />);
  expect(label().textContent).toBe("v3.0.2→ 3.1.0");
  expect(label().getAttribute("data-update")).toBe("available");
  expect(label().getAttribute("aria-label")).toBe("TI-Toolbox 3.1.0 is available (you have 3.0.2)");
});
