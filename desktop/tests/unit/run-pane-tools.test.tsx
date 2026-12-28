// @vitest-environment jsdom
/**
 * The scene's own controls sit in the row of the Terminal · Scene tabs, not in a row of their own
 * above the scene (user decision, 2026-12-28), on every page whose run pane has a scene; the
 * Terminal tab shows none of them. Where they wrap is `tests/e2e/network-scene-layout.spec.ts`.
 *
 * Real throughout: the pages or their panes, the tab host, `ScenePane`. Mocked: the terminal, the
 * head model, the canvas and the wire.
 *
 * Run: cd desktop && npx vitest run tests/unit/run-pane-tools.test.tsx
 */
import React, { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider, type UseQueryResult } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../src/renderer/api/client";
import { PageIdContext, clearPageSession, sessionSlot, writeSession } from "../../src/renderer/app/pageSession";
import type { NetworkRoiValue, RoiValue } from "../../src/renderer/pages/_shared/roi/types";

vi.hoisted(() => {
  Object.defineProperty(window, "matchMedia", { value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }) });
});
vi.mock("../../src/renderer/app/subjectContext", async (original) => ({ ...(await original<object>()), useSubject: () => ({ id: "101", subjects: [{ id: "101", has_m2m: true }] }) }));
vi.mock("../../src/renderer/app/openInViewer", () => ({ useOpenInViewer: () => vi.fn() }));
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => ({ jobs: {} }) }));
vi.mock("../../src/renderer/pages/_shared/run/JobTerminal", () => ({ JobTerminal: () => null }));
vi.mock("../../src/renderer/scene", async (original) => ({ ...(await original<object>()), SceneCanvas: () => null }));
vi.mock("../../src/renderer/pages/_shared/scene/queries", () => {
  const none = { data: undefined, error: null, isPending: false };
  const parts = [{ id: "skin", url: "skin" }];
  const head = { data: { building: false, guide: { id: "guide" }, atlases: [{ id: "DK40" }], nets: [{ name: "net.csv" }], volumes: [], parts }, error: null, isPending: false };
  const skin = [{ data: { positions: new Float32Array(9), normals: new Float32Array(9), indices: new Uint32Array([0, 1, 2]) }, error: null }];
  const nothing = () => none;
  return {
    useGuideManifest: () => head,
    useSceneManifest: (subject: string | null) => (subject ? head : none),
    useGuideSurfaceRequests: () => parts,
    useSceneSurfaceRequests: () => parts,
    useGuideSurfaces: () => skin,
    useSceneSurfaces: () => skin,
    useGuideRegions: nothing,
    useSceneRegions: nothing,
    useGuideLabels: nothing,
    useSceneLabels: nothing,
    useGuideElectrodes: nothing,
    useSceneElectrodes: nothing,
  };
});

const { AnalyzerPage } = await import("../../src/renderer/pages/analyzer/AnalyzerPage");
const { emptyAnalyzerRow } = await import("../../src/renderer/pages/analyzer/JobRows");
const { default: optimizer } = await import("../../src/renderer/pages/optimizer/index");
const { emptyOptimizerRow } = await import("../../src/renderer/pages/optimizer/rows");
const { RunPanel } = await import("../../src/renderer/pages/_shared/run/RunPanel");
const { ExtensionRunPanel } = await import("../../src/renderer/pages/panels/ExtensionRunPanel");
const { ScenePane } = await import("../../src/renderer/pages/_shared/scene/ScenePane");
const { ExportPreview } = await import("../../src/renderer/pages/panels/visual-exporter/ExportPreview");

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

let client: QueryClient;
let host: HTMLElement;
let root: Root;
beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
  vi.spyOn(api, "GET").mockImplementation((async () => ({ data: [], response: new Response() })) as never);
  vi.spyOn(api, "POST").mockImplementation((() => new Promise(() => {})) as never);
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  client.setQueryData(["schema"], true);
  client.setQueryData(["tract-manifest", "101"], { available: true, atlas: "DK40", regions: [], fingerprint: "f" });
  host = document.body.appendChild(document.createElement("div"));
  root = createRoot(host);
  clearPageSession();
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  client.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const nothing = () => {};
const icons = <span><button aria-label="Expand" /></span>;
const atlas: RoiValue = { mode: "cortical", space: "subject", atlas: "DK40", regions: [] };
const network: NetworkRoiValue = { mode: "network", space: "subject", how: "preset", seeds: ["lh.insula"], pairs: [["lh.insula", "rh.insula"]], minN: 5, minCount: 1, name: "mine", nameEdited: true, mask: { path: "/m.nii.gz", fingerprint: "f", nEdges: 1, nStreamlines: 20, nVoxels: 1, volumeMm3: 1 } };
const analyzer = (roi: RoiValue) => () => {
  writeSession(sessionSlot("analyzer", "jobRows"), [emptyAnalyzerRow({ subjectId: "101", simulation: "sim1", roi })]);
  return ["analyzer", <AnalyzerPage key="a" />] as const;
};
const optimizerPage = (roi: RoiValue) => () => {
  writeSession(sessionSlot("optimizer", "jobRows"), [emptyOptimizerRow({ subjectId: "101", roi })]);
  return ["optimizer", <optimizer.Component key="o" />] as const;
};
const exporter = (mode: "regions" | "networks") => () =>
  ["panel-visual-exporter", (
    <ExtensionRunPanel key="e" kind="blender" subjects={["101"]} plan={null} startedJobIds={[]} pinnedJobId={null} setPinnedJobId={nothing} paneControls={icons}
      scene={<ExportPreview mode={mode} subjectId="101" simulationName="" montage={{} as UseQueryResult<never, Error>} atlas="DK40" regions={[]} onRegionsChange={nothing} onAtlasChange={nothing} montageOnly={false} labels={[]} niftiPath="" fieldName="" networkValue={network} onNetworkChange={nothing} />} />
  )] as const;
const simulator = () =>
  ["simulator", <RunPanel key="s" kind="sim" subjects={["101"]} paneControls={icons} scene={<ScenePane mode="montage" subject="101" net="net" pairs={[["", ""]]} showing={{ montage: "M", net: "net" }} />} />] as const;

/** Every control of the row in the order it is met: a button's name, a picker's, or a label's words. */
const words = (row: Element) =>
  [...row.querySelectorAll('[role="radiogroup"], [role="combobox"], button, [data-testid="scene-pane-atlas-locked"], [data-testid="scene-pane-showing"]')]
    .filter((el) => !el.parentElement!.closest('[role="radiogroup"]'))
    .map((el) => el.getAttribute("aria-label") ?? el.textContent);

const pages: [string, () => readonly [string, ReactNode], string[]][] = [
  ["the Analyzer's atlas target", analyzer(atlas), ["Target space", "Atlas", "Clear selection"]],
  ["the Analyzer's network target", analyzer(network), ["Open mask in TetraVox", "Atlas: DK40"]],
  ["the Optimizer's atlas target", optimizerPage(atlas), ["Target space", "Atlas", "Clear selection"]],
  ["the Optimizer's network target", optimizerPage(network), ["Open mask in TetraVox", "Atlas: DK40"]],
  ["the exporter's regions", exporter("regions"), ["Atlas", "Clear selection"]],
  ["the exporter's networks", exporter("networks"), ["Atlas: DK40"]],
  ["the Simulator's montage", simulator, ["Showing: M · net", "E1+ — · E1- —"]],
];

it.each(pages)("%s: the scene's controls are in the tabs' row, in their order, and not on Terminal", async (_what, page, controls) => {
  const [id, node] = page();
  await act(async () =>
    root.render(
      <QueryClientProvider client={client}>
        <MemoryRouter>
          <PageIdContext.Provider value={id}>{node}</PageIdContext.Provider>
        </MemoryRouter>
      </QueryClientProvider>,
    ),
  );
  const head = host.querySelector(".run-tabs-head")!;
  const tools = head.querySelector<HTMLElement>('[data-testid="run-pane-tools"]')!;
  const tab = (name: string) => act(async () => [...head.querySelectorAll<HTMLButtonElement>('[aria-label="Run pane"] button')].find((button) => button.textContent === name)!.click());
  expect(words(tools)).toEqual(controls);
  // Between the tabs and the pane's icons, and nowhere above the scene.
  expect(words(head)).toEqual(["Run pane", ...controls, ...words(head.lastElementChild!)]);
  expect(host.querySelectorAll('[data-testid="run-pane-panel-scene"] :is(.scene-pane-atlas, .scene-pane-head)')).toHaveLength(0);
  expect(tools.hidden).toBe(false);
  await tab("Terminal");
  expect(tools.hidden).toBe(true);
  await tab("Scene");
  expect(tools.hidden).toBe(false);
  expect(words(tools)).toEqual(controls);
});
