// @vitest-environment jsdom
// The one-time usage-data question (src/renderer/app/telemetryPrompt.tsx): asked only while
// unanswered, each button saves exactly its answer over the latest settings, and closing saves none.
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

const { getSettings, putSettings } = vi.hoisted(() => ({ getSettings: vi.fn(), putSettings: vi.fn() }));
vi.mock("../../src/renderer/pages/settings/api", () => ({ getSettings, putSettings }));
import { TelemetryPrompt } from "../../src/renderer/app/telemetryPrompt";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
let container: HTMLDivElement;
let root: Root;
let client: QueryClient;
const doc = (consented: boolean, enabled = false, theme = "system") => ({ theme, panels: [], agent_auto_submit: false, telemetry: { consented, enabled } });

beforeEach(() => {
  vi.resetAllMocks();
  putSettings.mockImplementation(async (body: unknown) => body);
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
});
afterEach(() => {
  act(() => root.unmount());
  client.clear();
  container.remove();
});
const settle = () => act(async () => { await new Promise((resolve) => setTimeout(resolve, 20)); });
async function render() {
  act(() => root.render(<QueryClientProvider client={client}><TelemetryPrompt /></QueryClientProvider>));
  await settle();
}
const dialog = () => document.querySelector('[role="dialog"]');
const click = async (id: string) => {
  act(() => document.querySelector<HTMLButtonElement>(`[data-testid="${id}"]`)!.click());
  await settle();
};

it("does not ask again once answered", async () => {
  getSettings.mockResolvedValue(doc(true));
  await render();
  expect(dialog()).toBeNull();
});

it.each([["telemetry-accept", true], ["telemetry-decline", false]])("%s saves its answer and keeps the other settings", async (id, enabled) => {
  getSettings.mockResolvedValueOnce(doc(false)).mockResolvedValue(doc(false, false, "dark"));
  await render();
  expect(dialog()?.textContent).toContain("Share anonymous usage data?");
  await click(id);
  expect(putSettings.mock.calls).toEqual([[doc(true, enabled, "dark")]]);
  expect(dialog()).toBeNull();
});

it("Escape closes it without answering", async () => {
  getSettings.mockResolvedValue(doc(false));
  await render();
  act(() => { document.activeElement!.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })); });
  await settle();
  expect(dialog()).toBeNull();
  expect(putSettings).not.toHaveBeenCalled();
});

it("a failed save keeps the question open and says so", async () => {
  getSettings.mockResolvedValue(doc(false));
  putSettings.mockRejectedValue(new Error("offline"));
  await render();
  await click("telemetry-accept");
  expect(dialog()?.querySelector('[role="alert"]')?.textContent).toContain("could not be saved");
});
