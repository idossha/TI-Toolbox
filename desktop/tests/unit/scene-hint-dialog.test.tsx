// @vitest-environment jsdom
/**
 * The 3D pane's hint while a modal dialog is over it: a click there closes the dialog and reaches
 * nothing in the pane, and the pointer hovers nothing, so the hint must not promise otherwise.
 *
 * First on the two pages whose Job settings open over the pane, with their own job tables and
 * dialogs; then every other hint that invites a click, beside a dialog. Real throughout: `ScenePane`
 * and what gives it its hint. Mocked: the run pane (its scene slot alone), the head model, the
 * canvas and the wire. The network is authored: one connection.
 *
 * Run: cd desktop && npx vitest run tests/unit/scene-hint-dialog.test.tsx
 */
import React, { act, type ReactNode } from "react";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider, type UseQueryResult } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../src/renderer/api/client";
import { PageIdContext, clearPageSession, sessionSlot, writeSession } from "../../src/renderer/app/pageSession";
import type { NetworkRoiValue, RoiValue } from "../../src/renderer/pages/_shared/roi/types";
import { CommandPalette } from "../../src/renderer/app/CommandPalette";
import { AlertDialog, Dialog, Drawer, Popover } from "../../src/renderer/ui/Overlay";

// The palette's theme store reads it on import and its list scrolls: jsdom has neither.
vi.hoisted(() => {
  Object.defineProperty(window, "matchMedia", { value: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }) });
  Element.prototype.scrollIntoView = () => {};
});
vi.mock("../../src/renderer/app/subjectContext", async (original) => ({ ...(await original<object>()), useSubject: () => ({ id: "101", subjects: [{ id: "101", has_m2m: true }] }) }));
vi.mock("../../src/renderer/app/openInViewer", () => ({ useOpenInViewer: () => vi.fn() }));
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => ({ jobs: {} }) }));
vi.mock("../../src/renderer/pages/_shared/run/RunPanel", () => ({ RunPanel: ({ scene }: { scene: ReactNode }) => scene }));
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
const { ScenePane } = await import("../../src/renderer/pages/_shared/scene/ScenePane");
const { NetworkPane } = await import("../../src/renderer/pages/_shared/scene/NetworkPane");
const { ExportPreview } = await import("../../src/renderer/pages/panels/visual-exporter/ExportPreview");
const { sceneFor } = await import("../../src/renderer/pages/simulator/sceneFocus");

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
  client.setQueryData(["tract-edges", "101", "f", ["lh.insula"]], [{ edge_id: 0, region_a: "lh.insula", region_b: "rh.insula", n: 20, share: 1 }]);
  client.setQueryData(["tract-streamlines", "101", "f", [["lh.insula", "rh.insula"]]], { positions: new Float32Array(6), offsets: new Uint32Array([0, 2]), groups: new Uint32Array([0]) });
  host = document.body.appendChild(document.createElement("div"));
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  client.clear();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
const render = (node: ReactNode) => act(async () => root.render(<QueryClientProvider client={client}>{node}</QueryClientProvider>));
const hint = () => host.querySelector('[data-testid="scene-pane-hint"]')!.textContent;
const press = (selector: string) => act(async () => document.querySelector<HTMLButtonElement>(selector)!.click());

const network = (how: NetworkRoiValue["how"]): RoiValue => ({ mode: "network", space: "subject", how, seeds: ["lh.insula"], pairs: [["lh.insula", "rh.insula"]], minN: 5, minCount: 1, name: "mine", nameEdited: true });
const pages = {
  Analyzer: { id: "analyzer", Page: AnalyzerPage, row: (roi: RoiValue) => emptyAnalyzerRow({ subjectId: "101", simulation: "sim1", roi }) },
  Optimizer: { id: "optimizer", Page: optimizer.Component, row: (roi: RoiValue) => emptyOptimizerRow({ subjectId: "101", roi }) },
};
const targets: [string, RoiValue, string, string][] = [
  ["an atlas target", { mode: "cortical", space: "subject", atlas: "DK40", regions: [] }, "Click a region to add or remove it from the ROI.", "Close the dialog, then click a region to add or remove it from the ROI."],
  ["a network chosen by connection", network("connection"), "Click a line to add or remove that connection. Grey ones are not chosen.", "Close the dialog, then click a line to add or remove that connection. Grey ones are not chosen."],
  ["a ready-made network", network("preset"), "", ""],
];

it.each((["Analyzer", "Optimizer"] as const).flatMap((page) => targets.map((target) => [page, ...target] as const)))("%s, %s: open Job settings change what the pane offers, until they close", async (page, _what, roi, offers, covered) => {
  const { id, Page, row } = pages[page];
  clearPageSession();
  writeSession(sessionSlot(id, "jobRows"), [row(roi)]);
  await render(
    <MemoryRouter>
      <PageIdContext.Provider value={id}>
        <Page />
      </PageIdContext.Provider>
    </MemoryRouter>,
  );
  expect(hint()).toBe(offers);
  await press('button[aria-label="Job settings 1"]');
  expect(hint()).toBe(covered);
  await press('button[aria-label="Close dialog"]');
  expect(hint()).toBe(offers);
});

it("a drawn network is shown without a sentence or a key to its colours, unless a click picks", async () => {
  const pane = async (how: NetworkRoiValue["how"], pairs?: NetworkRoiValue["pairs"]) => {
    const value = network(how) as NetworkRoiValue;
    await render(<NetworkPane subject="101" value={{ ...value, pairs: pairs ?? value.pairs }} onChange={() => {}} />);
    return host.querySelector('[data-testid="scene-pane-hint"]')!;
  };
  for (const how of ["preset", "region", "strongest"] as const) {
    // Empty to the stylesheet as well: scene-pane.css hides an `:empty` note, and draws no box for it.
    expect((await pane(how)).matches(":empty"), how).toBe(true);
    expect(host.textContent, how).not.toMatch(/Your network|left–right|front–back|up–down/);
  }
  expect((await pane("connection")).textContent).toBe("Click a line to add or remove that connection. Grey ones are not chosen.");
  expect((await pane("preset", [])).textContent).toBe("Choose a network to see it here.");
});

const nothing = () => {};
const simulatorNote = (openForm: "montage" | null) =>
  sceneFor({ rowId: "r", on: "row" } as never, { rows: [{ id: "r", subjectId: "101", source: "montage", eegNet: "net" }] as never, draft: null, placementSubject: null, flexRuns: {}, openForm }).note;
const others: [string, () => ReactNode, string, string][] = [
  ["the Optimizer's buckets", () => <ScenePane mode="target" subject="101" atlas="DK40" onRegionsChange={nothing} electrodeNet="net" electrodeChannels={{}} onElectrodePick={nothing} />, "Click an electrode to add or remove it from the active bucket.", "Close the dialog, then click an electrode to add or remove it from the active bucket."],
  ["an empty montage", () => <ScenePane mode="montage" subject="101" net="net" pairs={[]} />, "Click an electrode to start a montage.", "Close the dialog, then click an electrode to start a montage."],
  ["a montage's next electrode", () => <ScenePane mode="montage" subject="101" net="net" pairs={[["", ""]]} onPairsChange={nothing} />, "Click an electrode to set E1+ (Channel 1).", "Close the dialog, then click an electrode to set E1+ (Channel 1)."],
  ["a montage on the reference head", () => <ScenePane mode="montage" subject={null} net="net" pairs={[]} />, "Reference head — this job has no subject yet. Click an electrode to start a montage.", "Reference head — this job has no subject yet. Close the dialog, then click an electrode to start a montage."],
  ["the Simulator's row", () => <ScenePane mode="montage" subject="101" net="net" note={simulatorNote(null)} />, "Click an electrode to start a new montage on this net.", "Close the dialog, then click an electrode to start a new montage on this net."],
  ["the Simulator's open form", () => <ScenePane mode="montage" subject="101" net="net" note={simulatorNote("montage")} />, "Click an electrode to go back to the open montage form.", "Close the dialog, then click an electrode to go back to the open montage form."],
  ["the exporter's regions", () => <ExportPreview mode="regions" subjectId="101" simulationName="" montage={{} as UseQueryResult<never, Error>} atlas="DK40" regions={[]} onRegionsChange={nothing} onAtlasChange={nothing} montageOnly={false} labels={[]} niftiPath="" fieldName="" />, "Click atlas regions to add or remove them from the export. Empty selection exports whole grey matter.", "Close the dialog, then click atlas regions to add or remove them from the export. Empty selection exports whole grey matter."],
  ["a hint that offers nothing", () => <ScenePane mode="inspect" subject="101" atlas="DK40" />, "101's own head model.", "101's own head model."],
];

it.each(others)("%s: the hint beside a closed and an open dialog", async (what, pane, offers, covered) => {
  const at = (open: boolean) => render(<>{pane()}<Dialog open={open} title="Over the pane" /></>);
  await at(false);
  if (what === "the Optimizer's buckets") await act(async () => [...host.querySelectorAll<HTMLButtonElement>("button")].find((button) => button.textContent === "Electrodes")!.click());
  expect(hint()).toBe(offers);
  await at(true);
  expect(hint()).toBe(covered);
});

it("the hint follows every overlay that covers the page, one at a time or stacked, and nothing else", async () => {
  const offers = "Click an electrode to start a montage.";
  const covered = "Close the dialog, then click an electrode to start a montage.";
  const under = async (over: ReactNode) => {
    await render(<MemoryRouter><ScenePane mode="montage" subject="101" net="net" pairs={[]} />{over}</MemoryRouter>);
    return hint();
  };
  const stacked = (first: boolean, second: boolean) => <><Dialog open={first} title="First" /><Dialog open={second} title="Second" /></>;
  expect(await under(stacked(true, false))).toBe(covered);
  expect(await under(stacked(true, true))).toBe(covered);
  expect(await under(stacked(false, true))).toBe(covered);
  expect(await under(stacked(false, false))).toBe(offers);
  expect(await under(<AlertDialog open title="Replace?" description="It is there." confirmLabel="Replace" onConfirm={nothing} />)).toBe(covered);
  expect(await under(null)).toBe(offers);
  expect(await under(<Drawer open onOpenChange={nothing} title="Notes">notes</Drawer>)).toBe(covered);
  expect(await under(null)).toBe(offers);
  const palette = (open: boolean) => <CommandPalette open={open} onOpenChange={nothing} actions={{ openJobs: nothing, openKeyboardSheet: nothing, openQuickNotes: nothing }} />;
  expect(await under(palette(true))).toBe(covered);
  expect(document.querySelector('[data-testid="palette-input"]')).not.toBeNull();
  expect(await under(palette(false))).toBe(offers);
  expect(await under(<Popover open trigger={<button>Choose</button>}>choices</Popover>)).toBe(offers);
  expect(document.body.textContent).toContain("choices");
});
