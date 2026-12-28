// @vitest-environment jsdom
/**
 * An enlarged figure is the selected output's: its bar names the output, and choosing another output
 * closes it instead of leaving the first one's picture over the second.
 *
 * The catalog is authored here with two analyses that each have a figure called "histogram".
 *
 * Run: npx vitest run tests/unit/results-lightbox.test.tsx
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";

const DIR = "/p/derivatives/SimNIBS/sub-ernie/Simulations/Thalamus/tract";
const analysis = (name: string) => ({
  name: `tract__${name}`, space: "subject", analysis_space: null, field: "", roi: name,
  csv: `${DIR}/${name}.csv`, json: `${DIR}/summary.json`, msh: null, nifti: null, pdf: null,
  figures: [{ path: `${DIR}/${name}_histogram.png`, kind: "image", label: "histogram" }],
});

vi.mock("../../src/renderer/api/client", async (original) => ({
  ...(await original<object>()),
  getSubjects: vi.fn(async () => [{ id: "ernie", has_raw: true, has_fastsurfer: false, has_freesurfer: false, has_m2m: true, n_simulations: 1 }]),
}));
vi.mock("../../src/renderer/pages/results/api", async (original) => ({
  ...(await original<object>()),
  getSimulationsFor: vi.fn(async () => [{ name: "Thalamus", path: "/p/Thalamus", has_ti: true, has_mti: false, montages: [], fields: [], space: [], report_ids: [], niftis: [], meshes: [] }]),
  getFlexRuns: vi.fn(async () => []),
  getExRuns: vi.fn(async () => []),
  getReports: vi.fn(async () => []),
  getTissueAnalysis: vi.fn(async () => ({ path: "/p/t", record: null, figure: null, thickness_map: null, table: null, legacy_figures: [] })),
  getAnalyses: vi.fn(async () => [analysis("first"), analysis("second")]),
  getAnalysisSummary: vi.fn(async () => null),
  getGroupCatalog: vi.fn(async () => ({ stats: [], nilearn: [], group_analyses: [] })),
}));
vi.mock("../../src/renderer/pages/_shared/session/usePageScrollMemory", () => ({ usePageScrollMemory: () => {} }));

const { default: page } = await import("../../src/renderer/pages/results/index");

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

let unmount = () => {};
afterEach(() => unmount());

it("an enlarged figure names its analysis and closes when another one is selected", async () => {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  unmount = () => {
    act(() => root.unmount());
    host.remove();
  };
  const Page = (page as unknown as { Component: () => React.ReactElement }).Component;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  await act(async () => root.render(<QueryClientProvider client={client}><MemoryRouter><Page /></MemoryRouter></QueryClientProvider>));
  const node = async (name: string) => {
    const row = await vi.waitFor(() => {
      const found = [...host.querySelectorAll<HTMLElement>(".results-node")].find((n) => n.textContent?.includes(name));
      expect(found).toBeDefined();
      return found!;
    });
    await act(async () => row.click());
  };
  const lightbox = () => host.querySelector('[data-testid="results-lightbox"]');
  await node("first");
  const figure = await vi.waitFor(() => {
    const found = host.querySelector<HTMLButtonElement>('[data-testid="results-figures"] button');
    expect(found).not.toBeNull();
    return found!;
  });
  await act(async () => figure.click());
  expect(lightbox()!.querySelector(".results-lightbox-title")!.textContent).toMatch(/first.* · histogram$/);
  await node("second");
  expect(lightbox()).toBeNull();
});
