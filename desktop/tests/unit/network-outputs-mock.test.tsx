// @vitest-environment jsdom
/**
 * What the pages say is already there for a network, from the plan and catalog of the running mock
 * server: a network beside a measured one, and one under whose name a cancelled job left a file.
 *
 * The expected answers are the real server's rules (`_plan_tract`, `catalog.simulation_networks`),
 * held for the mock by `tests/mock-server/contract.test.ts`; here the client's own code reads them.
 * The exporter is rendered for real but for its run pane and its 3D preview.
 *
 * Run: cd desktop && npx vitest run tests/unit/network-outputs-mock.test.tsx
 */
import { spawn, type ChildProcess } from "node:child_process";
import { join } from "node:path";
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterAll, afterEach, beforeAll, beforeEach, expect, it, vi } from "vitest";

/** The renderer's own client asks origin-relative URLs, which Node refuses: they go to the mock. */
const server = vi.hoisted(() => {
  const port = 10800 + (process.pid % 500);
  const base = `http://127.0.0.1:${port}`;
  const auth = { authorization: "Bearer outputs-token" };
  const NodeRequest = globalThis.Request;
  globalThis.Request = class extends NodeRequest {
    constructor(input: RequestInfo | URL, init?: RequestInit) {
      super(typeof input === "string" && input.startsWith("/") ? base + input : input, { ...init, headers: { ...Object.fromEntries(new Headers(init?.headers)), ...auth } });
    }
  };
  return { port, base, auth };
});
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => ({ jobs: {} }) }));
vi.mock("../../src/renderer/pages/panels/ExtensionRunPanel", () => ({
  ExtensionRunPanel: () => null,
  useExtensionJobs: () => ({ startedJobIds: [], pinnedJobId: null, setPinnedJobId: () => {}, trackJob: () => {} }),
}));
vi.mock("../../src/renderer/pages/panels/visual-exporter/ExportPreview", () => ({ ExportPreview: () => null }));
vi.mock("../../src/renderer/pages/_shared/session/usePageScrollMemory", () => ({ usePageScrollMemory: () => {} }));

import { clearPageSession, sessionSlot, writeSession } from "../../src/renderer/app/pageSession";
import { prepareJobRerun } from "../../src/renderer/app/jobs-rail/api";
import { ProposalCard } from "../../src/renderer/app/proposals/ProposalCard";
import type { Proposal } from "../../src/renderer/app/proposals/model";
import { planAnalyzer, type AnalysisConfig } from "../../src/renderer/pages/analyzer/api";
import blenderPage from "../../src/renderer/pages/panels/visual-exporter/index";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const ask = async <T,>(path: string, body?: object): Promise<T> => (await fetch(new Request(path, body && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }))).json() as Promise<T>;
interface Job { id: string; kind: string; state: string; overwrite: boolean }
let child: ChildProcess;
let root: Root;
let host: HTMLElement;
beforeAll(async () => {
  child = spawn(process.execPath, [join(__dirname, "..", "mock-server", "server.mjs")], { env: { ...process.env, TIT_MOCK_PORT: String(server.port), TIT_MOCK_TOKEN: "outputs-token", TIT_MOCK_WS_INTERVAL_MS: "60000" }, stdio: "ignore" });
  await vi.waitFor(async () => expect((await fetch(`${server.base}/api/health`)).ok).toBe(true), { timeout: 10_000 });
}, 20_000);
afterAll(() => void child.kill());
beforeEach(async () => {
  await ask("/api/__mock/reset", {});
  host = document.body.appendChild(document.createElement("div"));
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const config = (name: string, extra = {}) => ({ _type: "TractConfig", subject_id: "ernie", stages: ["assess"], assess: { simulations: ["docs_example"], selections: [{ name, kind: "edges", regions: [], pairs: [["lh.insula", "Left-Thalamus-Proper"]] }] }, __mock_fast: true, ...extra }) as unknown as AnalysisConfig;
/** The id of a job that has ended; one that failed measured nothing. */
async function ran(name: string, fail = false): Promise<string> {
  const { id } = await ask<Job>("/api/jobs", { kind: "tract", config: config(name, { __mock_fail: fail }), subject_ids: ["ernie"] });
  await vi.waitFor(async () => expect((await ask<{ status: Job }>(`/api/jobs/${id}`)).status.state).toBe(fail ? "failed" : "succeeded"), { timeout: 5_000 });
  return id;
}

it("running a network again counts its own output, not that of the measured one beside it", async () => {
  const measured = await ran("measured");
  const beside = await ran("beside", true);
  expect((await prepareJobRerun(beside)).existing).toBe(0);
  expect((await prepareJobRerun(measured)).existing).toBe(1);
}, 15_000);

it("an agent's plan says a network exists once it is measured, not once another in its folder is", async () => {
  await ran("measured");
  const said = async (name: string) => {
    // `tit/server/proposals.py` hands on the plan's own answer for each output.
    const outputs = (await planAnalyzer(config(name), ["ernie"], false)).jobs.map(({ subject, output_dir, exists }) => ({ subject, output_dir, exists }));
    const step = { id: "net", kind: "tract", subject_ids: ["ernie"], after: [], overwrite: false, job_ids: [], state: "proposed", config: config(name), plan: { errors: [], missing_inputs: [], outputs, will_overwrite: [], warnings: [], eta_minutes: null, deferred: null } };
    const proposal = { id: "p", title: "Measure", rationale: "", created_by: "agent", client: "", created_at: "2026-12-27T10:00:00+00:00", updated_at: "2026-12-27T10:00:00+00:00", status: "pending", decision: { state: "pending", at: null, note: null }, edited: false, proposed_steps: [], steps: [step] } as unknown as Proposal;
    act(() => root.render(<QueryClientProvider client={new QueryClient()}><MemoryRouter><ProposalCard proposal={proposal} jobs={{}} /></MemoryRouter></QueryClientProvider>));
    return host.querySelector(".proposal-output")!.textContent;
  };
  expect(await said("beside")).toBe("/mnt/example/derivatives/SimNIBS/sub-ernie/Simulations/docs_example/tract");
  expect(await said("measured")).toMatch(/docs_example\/tract · exists$/);
}, 15_000);

it("the exporter keeps a name a cancelled job left a file under, and replaces that file only after asking", async () => {
  const name = "posterior_thalamocortical";
  await ask("/api/__mock/tract", { leftover: `ernie/docs_example/${name}` });
  clearPageSession();
  const networkValue = { mode: "network", space: "subject", how: "preset", preset: name, presetSameSide: true, seeds: ["Left-Thalamus-Proper", "Right-Thalamus-Proper"], pairs: [["lh.precentral", "Left-Thalamus-Proper"]], minN: 1, minCount: 1, name };
  for (const [key, value] of Object.entries({ mode: "networks", subjectId: "ernie", simulationName: "docs_example", networkValue })) writeSession(sessionSlot("", key), value);
  const Panel = (blenderPage as unknown as { Component: () => React.ReactElement }).Component;
  act(() => root.render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><MemoryRouter><Panel /></MemoryRouter></QueryClientProvider>));
  const run = () => host.querySelector<HTMLButtonElement>('[data-testid="run-button"]')!;
  // An `act` around the whole wait would hold back the renders it waits for.
  const until = (check: () => unknown) => vi.waitFor(async () => { await act(() => new Promise<void>((resolve) => setTimeout(resolve, 20))); await check(); }, { timeout: 5_000 });
  await until(() => expect([run().disabled, run().title]).toEqual([false, ""]));
  await act(async () => run().click());
  const queued = () => ask<Job[]>("/api/jobs?subject=ernie");
  const replace = () => document.querySelector<HTMLButtonElement>('[data-testid="existing-outputs-replace"]');
  await until(() => expect(replace()).not.toBeNull());
  expect(await queued()).toEqual([]);
  await act(async () => replace()!.click());
  await until(async () => expect((await queued()).map((job) => job.kind).sort()).toEqual(["blender", "tract"]));
  const assess = (await queued()).find((job) => job.kind === "tract")!;
  const { spec } = await ask<{ spec: { overwrite: boolean; config: { assess: { selections: { name: string }[] } } } }>(`/api/jobs/${assess.id}`);
  expect([spec.overwrite, spec.config.assess.selections.map((s) => s.name)]).toEqual([true, [name]]);
}, 20_000);
