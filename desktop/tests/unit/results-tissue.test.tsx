// @vitest-environment jsdom
/**
 * Results › Tissue analysis — the card over a subject's `tissue_analysis.json` (2026-12-17).
 *
 * Pins: the pane's formatting (`pages/results/preview/tissue.ts`), the tree node's presence for a
 * recorded run, a run of the older one-folder-per-tissue layout and a subject never analysed
 * (`pages/results/outputsTree.ts`), its "Open in viewer" link, and the card's three states — the
 * record's table, the legacy notice and a failed read — rendered through the real page.
 *
 * Numbers: every expectation comes from `tests/fixtures/tissue_analysis.json` (the record the mock
 * server serves for ernie), checked by parsing the rendered string back to within its rounding,
 * never by retyping a value, so replacing that fixture with another run needs no edit here.
 *
 * Reproduce: cd desktop && npx vitest run tests/unit/results-tissue.test.tsx
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "../../src/renderer/api/client";
import type { TissueAnalysis } from "../../src/renderer/pages/results/api";
import {
  filterOutputs,
  outputsStatusValue,
  outputsTreeFor,
  viewerLinkFor,
  type OutputNode,
  type SubjectCatalog,
} from "../../src/renderer/pages/results/outputsTree";
import {
  tissueHeader,
  tissueMethodNote,
  tissueRows,
  type TissueRecord,
} from "../../src/renderer/pages/results/preview/tissue";

const record = JSON.parse(readFileSync(join(__dirname, "..", "fixtures", "tissue_analysis.json"), "utf8")) as TissueRecord;

const DIR = "/mnt/example/derivatives/ti-toolbox/tissue_analysis/sub-ernie";
const ANALYSED: TissueAnalysis = {
  path: DIR,
  record,
  figure: `${DIR}/tissue_thickness.png`,
  thickness_map: `${DIR}/tissue_thickness.nii.gz`,
  table: `${DIR}/tissue_analysis.csv`,
  legacy_figures: [],
};
const LEGACY: TissueAnalysis = {
  path: DIR,
  record: null,
  figure: null,
  thickness_map: null,
  table: null,
  legacy_figures: [
    { path: `${DIR}/bone_analysis/bone_thickness_analysis.png`, kind: "image", label: "bone_thickness_analysis.png" },
    { path: `${DIR}/skin_analysis/skin_thickness_analysis.png`, kind: "image", label: "skin_thickness_analysis.png" },
  ],
};
const NEVER: TissueAnalysis = { path: DIR, record: null, figure: null, thickness_map: null, table: null, legacy_figures: [] };
const NO_OUTPUTS: SubjectCatalog = { simulations: [], flexRuns: [], exRuns: [], mexRuns: [], analyses: {}, reports: [] };

/** The rendered number is the source value to within half a unit of its last printed decimal. */
function expectRounded(text: string | undefined, value: number, places: number): void {
  expect(text, `a ${places}-decimal number for ${value}`).toMatch(new RegExp(`^\\d+\\.\\d{${places}}$`));
  expect(Math.abs(Number(text) - value)).toBeLessThanOrEqual(0.5 * 10 ** -places + 1e-9);
}

describe("tissue.ts — the strings the card prints", () => {
  it("has tissues with a thickness to check", () => {
    expect(record.tissues.length).toBeGreaterThan(0);
    expect(record.tissues.some((t) => t.thickness_mm)).toBe(true);
  });

  it("is one row per tissue in the record's order, volume in cm³ to one decimal", () => {
    const rows = tissueRows(record);
    expect(rows.map((r) => r.tissue)).toEqual(record.tissues.map((t) => t.name));
    rows.forEach((r, i) => expectRounded(r.volume, record.tissues[i]!.volume_cm3, 1));
  });

  it("prints thickness as median (IQR) and mean ± SD in mm, two decimals each", () => {
    tissueRows(record).forEach((r, i) => {
      const th = record.tissues[i]!.thickness_mm;
      if (!th) return;
      const median = /^(\S+) \((\S+)–(\S+)\)$/.exec(r.median);
      expect(median, r.median).not.toBeNull();
      expectRounded(median![1], th.median, 2);
      expectRounded(median![2], th.q1, 2);
      expectRounded(median![3], th.q3, 2);
      const mean = /^(\S+) ± (\S+)$/.exec(r.mean);
      expect(mean, r.mean).not.toBeNull();
      expectRounded(mean![1], th.mean, 2);
      expectRounded(mean![2], th.sd, 2);
    });
  });

  it("shows a dash, not a zero, for a tissue with no thickness", () => {
    const tissue = { ...record.tissues[0]!, thickness_mm: null };
    const [row] = tissueRows({ ...record, tissues: [tissue] });
    expect(row).toMatchObject({ median: "—", mean: "—" });
    expectRounded(row!.volume, tissue.volume_cm3, 1);
  });

  it("heads the card with the voxel size, the version, the date and the input volume", () => {
    const rows = Object.fromEntries(tissueHeader(record).map((r) => [r.label, r]));
    const voxel = rows["Voxel size"]!.value;
    expect(voxel.endsWith(" mm")).toBe(true);
    expect(voxel.slice(0, -" mm".length).split(" × ").map(Number)).toEqual(record.voxel_size_mm);
    expect(rows["Toolbox version"]!.value).toBe(record.toolbox_version);
    expect(rows.Created!.value).toContain(String(new Date(record.created!).getFullYear()));
    expect(rows.Input).toEqual({ label: "Input", value: record.input, mono: true });
  });

  it("quotes the record's own method text for thickness and region", () => {
    const note = tissueMethodNote(record)!;
    expect(note).toContain(record.method.thickness as string);
    expect(note).toContain(record.method.region as string);
    expect(tissueMethodNote({ ...record, method: {} })).toBeUndefined();
  });
});

describe("the tree node", () => {
  const nodeOf = (tissue: TissueAnalysis | undefined): OutputNode | undefined =>
    outputsTreeFor("ernie", { ...NO_OUTPUTS, tissue }).groups.flatMap((g) => g.nodes).find((n) => n.kind === "tissue");

  it("is one 'Head model' node on the folder, opening the thickness map", () => {
    const tree = outputsTreeFor("ernie", { ...NO_OUTPUTS, tissue: ANALYSED });
    expect(tree.groups.map((g) => [g.label, g.count])).toEqual([["Head model", 1]]);
    expect(tree.groups[0]!.nodes[0]).toEqual({
      id: "tissue:ernie",
      kind: "tissue",
      label: "Tissue analysis",
      badges: ["tissue"],
      path: DIR,
      created: record.created,
      preview: { type: "tissue", subject: "ernie" },
      viewTarget: ANALYSED.thickness_map,
    });
    expect(outputsStatusValue(tree)).toBe("ernie · 1 tissue analysis");
  });

  it("is present for a run of the older layout and absent for a subject never analysed", () => {
    expect(nodeOf(LEGACY)).toMatchObject({ id: "tissue:ernie", path: DIR });
    expect(nodeOf(LEGACY)?.viewTarget).toBeUndefined();
    expect(nodeOf(NEVER)).toBeUndefined();
    expect(nodeOf(undefined)).toBeUndefined();
    expect(outputsTreeFor("ernie", { ...NO_OUTPUTS, tissue: NEVER }).total).toBe(0);
  });

  it("shows under All only, and the filter box finds it by its badge", () => {
    const tree = outputsTreeFor("ernie", { ...NO_OUTPUTS, tissue: ANALYSED });
    expect(filterOutputs(tree, "all", "").total).toBe(1);
    for (const segment of ["simulation", "flex", "exmex", "analysis", "report"] as const) {
      expect(filterOutputs(tree, segment, "").total, segment).toBe(0);
    }
    expect(filterOutputs(tree, "all", "tissue").total).toBe(1);
  });

  it("opens its thickness map as a one-file view, and offers nothing without one", () => {
    expect(viewerLinkFor("ernie", nodeOf(ANALYSED)!)).toEqual({
      subject: "ernie",
      kind: "custom",
      path: ANALYSED.thickness_map,
      open: true,
    });
    expect(viewerLinkFor("ernie", nodeOf(LEGACY)!)).toBeUndefined();
  });
});

// ----------------------------------------------------------------------------- the card, rendered

const api = vi.hoisted(() => ({
  getSimulationsFor: vi.fn(),
  getFlexRuns: vi.fn(),
  getExRuns: vi.fn(),
  getReports: vi.fn(),
  getAnalyses: vi.fn(),
  getGroupCatalog: vi.fn(),
  getTissueAnalysis: vi.fn(),
}));
vi.mock("../../src/renderer/api/client", async (original) => ({
  ...(await original<object>()),
  getSubjects: vi.fn(async () => [{ id: "ernie", has_raw: true, has_fastsurfer: false, has_freesurfer: false, has_m2m: true, n_simulations: 0 }]),
}));
vi.mock("../../src/renderer/pages/results/api", async (original) => ({ ...(await original<object>()), ...api }));
vi.mock("../../src/renderer/pages/_shared/session/usePageScrollMemory", () => ({ usePageScrollMemory: () => {} }));

const { default: page } = await import("../../src/renderer/pages/results/index");
const { clearPageSession } = await import("../../src/renderer/app/pageSession");

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

describe("the card", () => {
  let container: HTMLDivElement;
  let root: Root;
  let client: QueryClient;

  async function settle() {
    for (let i = 0; i < 8; i++) await act(async () => await new Promise((resolve) => setTimeout(resolve, 0)));
  }

  /** ernie with nothing but a tissue analysis, so its one node is the selected one. */
  async function renderWith(tissue: TissueAnalysis) {
    api.getTissueAnalysis.mockResolvedValue(tissue);
    const Page = page.Component;
    act(() =>
      root.render(
        <QueryClientProvider client={client}>
          <MemoryRouter initialEntries={["/results"]}>
            <Page />
          </MemoryRouter>
        </QueryClientProvider>,
      ),
    );
    await settle();
    expect(container.querySelector('[data-testid="results-node-tissue:ernie"]')?.getAttribute("aria-selected")).toBe("true");
  }

  const pane = () => container.querySelector('[data-testid="results-preview"]')!;
  const notices = () => [...pane().querySelectorAll('[data-testid="results-notice"]')].map((n) => n.textContent ?? "");

  beforeEach(() => {
    for (const fn of Object.values(api)) fn.mockReset();
    api.getSimulationsFor.mockResolvedValue([]);
    api.getFlexRuns.mockResolvedValue([]);
    api.getExRuns.mockResolvedValue([]);
    api.getReports.mockResolvedValue([]);
    api.getAnalyses.mockResolvedValue([]);
    api.getGroupCatalog.mockResolvedValue({ stats: [], nilearn: [], group_analyses: [] });
    clearPageSession();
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

  it("prints the record's table, its method, its figure, its files and an Open in viewer", async () => {
    await renderWith(ANALYSED);
    const cells = [...pane().querySelectorAll('[data-testid="results-tissue-table"] tbody tr')].map((tr) =>
      [...tr.querySelectorAll("td")].map((td) => td.textContent),
    );
    expect(cells).toEqual(tissueRows(record).map((r) => [r.tissue, r.volume, r.median, r.mean]));
    expect(pane().querySelector('[data-testid="results-summary-rows"]')?.textContent).toContain(record.input);
    expect(pane().querySelector('[data-testid="results-tissue-method"]')?.textContent).toBe(tissueMethodNote(record));
    expect(pane().querySelector('[data-testid="results-figure-tissue_thickness.png"]')).not.toBeNull();
    const files = pane().querySelector('[data-testid="results-files"]')?.textContent ?? "";
    expect(files).toContain("tissue_analysis.csv");
    expect(files).toContain("tissue_analysis.json");
    expect(files).toContain("tissue_thickness.nii.gz");
    // The figure is a thumbnail; listing it again as a file row would say it twice.
    expect(files).not.toContain("tissue_thickness.png");
    expect(notices()).toEqual([]);
    expect(pane().querySelector('[data-testid="results-open-in-viewer"]')).not.toBeNull();
  });

  it("shows an earlier version's per-tissue figures under a notice, with no table and no viewer link", async () => {
    await renderWith(LEGACY);
    expect(notices()).toHaveLength(1);
    expect(notices()[0]).toContain("Written by an earlier version (one folder per tissue).");
    for (const f of LEGACY.legacy_figures) {
      expect(pane().querySelector(`[data-testid="results-figure-${f.path.split("/").pop()}"]`)).not.toBeNull();
    }
    expect(pane().querySelector('[data-testid="results-tissue-table"]')).toBeNull();
    expect(pane().querySelector('[data-testid="results-open-in-viewer"]')).toBeNull();
  });

  it("says so when the read fails", async () => {
    await renderWith(ANALYSED);
    api.getTissueAnalysis.mockRejectedValue(new ApiError(500, "/api/catalog/tissue-analysis", "tissue_analysis.json is unreadable"));
    await act(async () => client.invalidateQueries({ queryKey: ["results-tissue"] }));
    await settle();
    expect(notices()).toEqual(["Could not read this subject's tissue analysis."]);
  });
});
