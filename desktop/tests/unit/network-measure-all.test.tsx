// @vitest-environment jsdom
/**
 * "Strongest here" with nothing to rank (2026-12-27): the button's request, and that it says a job
 * is queued or running exactly while the live jobs hold one that measures this simulation's whole
 * tractogram, whoever queued it and however often the form is opened.
 *
 * The jobs and the server's answers are authored here. The press in the app and the list filling in
 * are in tests/e2e/visual-exporter.spec.ts.
 *
 * Run: npx vitest run tests/unit/network-measure-all.test.tsx
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { NetworkChooser } from "../../src/renderer/pages/_shared/roi/NetworkChooser";
import type { NetworkRoiValue } from "../../src/renderer/pages/_shared/roi/types";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const stream = vi.hoisted(() => ({ jobs: {} as Record<string, unknown> }));
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => stream }));

// Node refuses the page's origin-relative URLs.
vi.mock("../../src/renderer/api/client", async (original) => {
  const real = await original<typeof import("../../src/renderer/api/client")>();
  return { ...real, api: real.createApi({ baseUrl: "http://127.0.0.1", fetch: (request) => fetch(request) }) };
});

const toast = vi.hoisted(() => ({ notify: { success: vi.fn(), error: vi.fn(), blocked: vi.fn() }, notifySubmitError: vi.fn() }));
vi.mock("../../src/renderer/ui/Toast", () => toast);

const value: NetworkRoiValue = { mode: "network", space: "subject", how: "strongest", seeds: [], pairs: [], minN: 5, minCount: 1, name: "" };
const job = (state: string) => ({ id: "j", kind: "tract", state, subject_ids: ["S1"], created_at: "", artifacts: [] });
const spec = (assess: object, stages = ["assess"]) => ({ spec: { kind: "tract", subject_ids: ["S1"], config: { stages, assess } } });
const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

let unmount = () => {};
afterEach(() => {
  unmount();
  stream.jobs = {};
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

/** The chooser on "Strongest here", its list answered 404; what it posted. */
async function open(detail: unknown, submitted: () => Response = () => reply({ group_id: "g", jobs: [job("queued")] }, 201), refusal = "The connections of M1 cannot be ordered: not measured.") {
  const posted: unknown[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: Request | string) => {
    const url = typeof input === "string" ? input : input.url;
    if (url.includes("/api/jobs/groups")) {
      posted.push(await (input as Request).json());
      return submitted();
    }
    if (url.includes("/api/jobs/j")) return detail instanceof Promise ? detail : reply(detail);
    if (!url.includes("/api/tract/connections")) return reply({ available: true, atlas: "DK40", regions: [], fingerprint: "f" });
    return reply({ detail: refusal }, 404);
  }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const host = document.createElement("div");
  const root = createRoot(host);
  await act(async () => root.render(<QueryClientProvider client={client}><NetworkChooser value={value} onChange={() => {}} subject="S1" simulation="M1" /></QueryClientProvider>));
  unmount = () => act(() => root.unmount());
  await vi.waitFor(() => expect(host.querySelector('[data-testid="network-strongest-empty"]')).not.toBeNull());
  const button = host.querySelector<HTMLButtonElement>('[data-testid="network-measure-all"]')!;
  return { posted, button, text: () => host.querySelector('[data-testid="network-strongest-empty"]')!.textContent };
}

it("asks for the whole tractogram and to replace an out-of-date measurement, once", async () => {
  const { posted, button, text } = await open({});
  expect(button.disabled).toBe(false);
  expect(text()).toContain("needed again only after the simulation or the tractography changes");
  await act(async () => button.click());
  await vi.waitFor(() => expect(text()).toContain("queued or running"));
  expect(posted).toMatchObject([{ kind: "tract", subject_ids: ["S1"], overwrite: true, config: { stages: ["assess"], assess: { simulations: ["M1"], selections: [] } } }]);
  expect(button.disabled).toBe(true);
});

it("passes the server's whole refusal on, and still says what the job is", async () => {
  const { button, text } = await open({}, () => reply({ detail: "Missing inputs", missing: [] }, 422));
  await act(async () => button.click());
  await vi.waitFor(() => expect(toast.notifySubmitError).toHaveBeenCalledOnce());
  expect(text()).toContain("One job reads");
  expect(button.disabled).toBe(false);
});

it.each([
  ["no selection", { simulations: ["M0", "M1"], selections: [] }, "running", true],
  ["one of kind all", { simulations: ["M1"], selections: [{ name: "all", kind: "all" }] }, "queued", true],
  ["one network", { simulations: ["M1"], selections: [{ name: "n", kind: "edges", pairs: [["a", "b"]] }] }, "running", false],
  ["another simulation", { simulations: ["M2"], selections: [] }, "running", false],
  ["the user's own file", { simulations: ["M1"], selections: [], own_network: "mine" }, "running", false],
  ["a finished job", { simulations: ["M1"], selections: [] }, "failed", false],
])("an opened form knows a job already under way: %s", async (_name, assess, state, measuring) => {
  stream.jobs = { j: job(state) };
  const { button, text } = await open(spec(assess));
  // A finished job is not read; any other has been before the button is judged.
  const read = () => vi.mocked(fetch).mock.calls.filter(([request]) => (request as Request).url.endsWith("/api/jobs/j")).length;
  await vi.waitFor(() => expect(read()).toBe(state === "failed" ? 0 : 1));
  await act(async () => new Promise((resolve) => setTimeout(resolve, 50)));
  expect(button.disabled).toBe(measuring);
  expect(text()).toContain(measuring ? "queued or running" : "One job reads");
});

it("a job without stages runs the default ones, assess among them", async () => {
  stream.jobs = { j: job("running") };
  const { button } = await open({ spec: { kind: "tract", subject_ids: ["S1"], config: { assess: { simulations: ["M1"], selections: [] } } } });
  await act(async () => new Promise((resolve) => setTimeout(resolve, 50)));
  expect(button.disabled).toBe(true);
});

it("does not offer the job again while what a running job does is not known yet", async () => {
  stream.jobs = { j: job("running") };
  const { button, text } = await open(new Promise<Response>(() => {}));
  expect(button.disabled).toBe(true);
  expect(text()).toContain("queued or running");
});

it("is not offered for an answer measuring cannot change", async () => {
  const { button, text } = await open({}, undefined, "sub-S1 has no simulation 'M1'.");
  expect(text()).toBe("sub-S1 has no simulation 'M1'.");
  expect(button).toBeNull();
});
