// @vitest-environment jsdom
/**
 * A network is drawn on its own subject's head and on no other. Its fibres are in that subject's
 * millimetres and its tinted regions are that subject's, so on the packaged reference head the pane
 * draws neither and says which head this is.
 *
 * `ScenePane` is rendered for real; the head models it reads are authored here and the canvas only
 * records what it was given.
 *
 * Run: npx vitest run tests/unit/scene-stand-in.test.tsx
 */
import React, { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ScenePane } from "../../src/renderer/pages/_shared/scene/ScenePane";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const canvas = vi.hoisted(() => ({ props: null as Record<string, unknown> | null }));
vi.mock("../../src/renderer/scene", async (original) => ({
  ...(await original<object>()),
  SceneCanvas: (props: Record<string, unknown>) => {
    canvas.props = props;
    return null;
  },
}));
const head = vi.hoisted(() => ({ subject: null as Record<string, unknown> | null }));
vi.mock("../../src/renderer/pages/_shared/scene/queries", () => {
  const none = { data: undefined, error: null, isPending: false };
  const parts = [{ id: "skin", url: "skin" }];
  const guide = { data: { guide: { id: "guide" }, atlases: [{ id: "DK40" }], nets: [], parts }, error: null, isPending: false };
  const skin = [{ data: { positions: new Float32Array(9), normals: new Float32Array(9), indices: new Uint32Array([0, 1, 2]) }, error: null }];
  const requests = (_a: unknown, manifest: unknown) => (manifest ? parts : []);
  const nothing = () => none;
  return {
    useGuideManifest: () => guide,
    useSceneManifest: () => ({ data: head.subject, error: null, isPending: false }),
    useGuideSurfaceRequests: (manifest: unknown) => requests(null, manifest),
    useSceneSurfaceRequests: requests,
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

const LINES = { positions: new Float32Array(6), offsets: new Uint32Array([0, 2]), groups: new Uint32Array([0]), colors: [null] };
let host: HTMLElement;
let unmount = () => {};
beforeEach(() => {
  host = document.createElement("div");
  const root = createRoot(host);
  unmount = () => act(() => root.unmount());
  mount = (atlas, note = "Click a line.") =>
    act(async () => root.render(<ScenePane mode="target" subject="S1" atlas={atlas} atlasLocked tinted={[{ id: 1, name: "insula", hemi: "lh" }]} lines={LINES} note={note} />));
});
let mount: (atlas: string | null, note?: string) => Promise<void>;
afterEach(() => unmount());
const hint = () => host.querySelector('[data-testid="scene-pane-hint"]')!.textContent;

it("draws a network's lines on its own subject's head, with the page's note and never a sentence of its own", async () => {
  head.subject = { building: false, atlases: [{ id: "DK40" }], nets: [], parts: [] };
  await mount("DK40");
  expect(canvas.props!.lines).toBe(LINES);
  expect(hint()).toBe("Click a line.");
  await mount("DK40", "");
  expect(hint()).toBe("");
});

it.each([
  ["is still being built", { building: true, atlases: [], nets: [] }, "Building S1's head model for the preview — showing the reference head meanwhile."],
  ["lacks the network's atlas", { building: false, atlases: [], nets: [] }, "S1 has no DK40 of its own — showing the reference head, where that atlas is packaged."],
])("draws no line on the reference head, and says which head it is, when the subject's %s", async (_what, manifest, says) => {
  head.subject = manifest;
  await mount("DK40");
  expect(canvas.props!.lines).toBeNull();
  expect(canvas.props!.label).toBe("guide head model");
  expect(hint()).toBe(says);
});

it("says the subject's own head is drawn, without a brain, when no head has the network's atlas", async () => {
  head.subject = { building: false, atlases: [], nets: [], parts: [] };
  await mount("gone");
  expect(canvas.props!.label).toBe("S1 head model");
  expect(canvas.props!.lines).toBe(LINES);
  expect(hint()).toBe("S1's head is shown without a brain: gone has no surface to draw. Click a line.");
  await mount("gone", "");
  expect(hint()).toBe("S1's head is shown without a brain: gone has no surface to draw.");
});

it("a page that fixes the atlas offers no atlas selector, whether or not it has one yet", async () => {
  head.subject = { building: false, atlases: [{ id: "DK40" }], nets: [], parts: [] };
  await mount(null);
  expect(host.querySelector('[aria-label="Atlas"]')).toBeNull();
  await mount("DK40");
  expect(host.querySelector('[data-testid="scene-pane-atlas-locked"]')!.textContent).toBe("Atlas: DK40");
  expect(host.querySelector('[aria-label="Atlas"]')).toBeNull();
});
