// @vitest-environment jsdom
/**
 * A candidate draft's Simulator row puts each value under the header that names it.
 *
 * 2026-12-17: an ex candidate row showed its run name under "EEG net" and its net under
 * "Montage" (example run c2-simulator-draft-from-ex-candidate.png). The rows are the real
 * `candidate_detail` answers (fixtures/contracts/candidate_detail_<kind>.json, written by
 * dev/make_contract_fixtures.py) through the same `candidateRow` handoff the page uses, so the
 * expected net and run come from those files, not from the component. An ex/mEx candidate is a
 * net montage (net | run); a flex candidate is a run simulated in a placement (run | placement).
 * Run: npx vitest run tests/unit/simulator-candidate-cells.test.tsx
 */
import React, { act } from "react";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

const NET = "GSN-HydroCel-185.csv";
vi.mock("../../src/renderer/pages/simulator/api", () => ({
  getMontages: vi.fn(async () => ({ nets: { [NET]: { uni_polar: {}, multi_polar: {} } } })),
  getEegNets: vi.fn(async () => [{ name: NET, electrodes: ["E020", "E074", "E101", "E133"], n: 4 }]),
  getFlexRuns: vi.fn(async () => []),
  getFreehand: vi.fn(async () => []),
  getFlexMapping: vi.fn(async () => ({ pairs: [] })),
  getCandidateMapping: vi.fn(async () => ({ pairs: [] })),
  putMontage: vi.fn(async () => []),
  deleteMontage: vi.fn(async () => undefined),
  deleteFreehand: vi.fn(async () => undefined),
  putFreehand: vi.fn(async () => undefined),
}));
vi.mock("../../src/renderer/ui/Toast", () => ({ notify: { error: vi.fn(), success: vi.fn(), blocked: vi.fn(), info: vi.fn(), warning: vi.fn() }, notifySubmitError: vi.fn() }));

import { PageIdContext, clearPageSession } from "../../src/renderer/app/pageSession";
import { JobsTable } from "../../src/renderer/pages/simulator/MontageManager";
import { candidateRow } from "../../src/renderer/pages/simulator/candidateHandoff";
import { FreehandDraftProvider } from "../../src/renderer/pages/simulator/freehandDraft";

interface Fixture {
  request: { subject: string; kind: string; run: string; candidate_id: string };
  response: { candidate: { eeg_net?: string }; simulation_config: Record<string, unknown> };
}
const load = (kind: string): Fixture => JSON.parse(readFileSync(join(__dirname, "..", "fixtures", "contracts", `candidate_detail_${kind}.json`), "utf8")) as Fixture;
const rowOf = ({ request, response }: Fixture) => candidateRow({ id: request.candidate_id, subject: request.subject, kind: request.kind, run: request.run, config: structuredClone(response.simulation_config) });

let container: HTMLDivElement, root: Root, client: QueryClient;
beforeEach(() => {
  clearPageSession();
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  container = document.createElement("div"); document.body.append(container); root = createRoot(container);
});
afterEach(() => { act(() => root.unmount()); client.clear(); container.remove(); });

async function renderRow(kind: string) {
  act(() => root.render(
    <QueryClientProvider client={client}><PageIdContext.Provider value="simulator"><FreehandDraftProvider>
      <JobsTable subjects={[{ id: "ernie" }]} subjectNets={{ ernie: [NET] }} rows={[rowOf(load(kind))]} onRowsChange={() => {}} draft={null} onDraftChange={() => {}} />
    </FreehandDraftProvider></PageIdContext.Provider></QueryClientProvider>,
  ));
  for (let i = 0; i < 6; i += 1) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
const text = (selector: string) => container.querySelector(selector)?.textContent?.trim();

for (const kind of ["ex", "mex"]) {
  it(`${kind}: the net is under "EEG net" and the run under "Montage"`, async () => {
    const fixture = load(kind);
    await renderRow(kind);
    expect(text("th[data-column=net]")).toBe("EEG net");
    expect(text("th[data-column=montage]")).toBe("Montage");
    expect(text("td[data-cell=net]")).toBe(fixture.response.candidate.eeg_net!.replace(/\.csv$/, ""));
    const montage = container.querySelector("td[data-cell=montage] .job-candidate-source")!;
    expect(montage.textContent).toBe(fixture.request.run);
    expect(montage.getAttribute("title")).toBe(`${fixture.request.run} · Candidate ${fixture.request.candidate_id}`);
  });
}

it("flex: the run is under \"Flex run\" and the placement control under \"Placement\"", async () => {
  const fixture = load("flex");
  await renderRow("flex");
  expect(text("th[data-column=net]")).toBe("Flex run");
  expect(text("th[data-column=montage]")).toBe("Placement");
  expect(text("td[data-cell=net]")).toBe(fixture.request.run);
  expect(container.querySelector("td[data-cell=montage] [aria-label]")).not.toBeNull();
});
