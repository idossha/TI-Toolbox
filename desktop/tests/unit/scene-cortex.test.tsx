// @vitest-environment jsdom
/**
 * Where a cortex is drawn (user decision, 2026-11-07): the Networks tab of the Visual exporter has
 * one and offers a switch for it; no other pane offers one, and a sub-cortical atlas has none.
 *
 * The atlases come from the packaged guides' own manifests, so a rebuilt guide that aligned a
 * sub-cortical atlas to `gm` fails here. The split into cortical and sub-cortical MNI volumes is
 * authored, from what each atlas parcellates (docs/wiki/atlases.md). The switch itself, on pixels
 * and picks, is in tests/e2e/network-scene-layout.spec.ts.
 *
 * Run: npx vitest run tests/unit/scene-cortex.test.tsx
 */
import React, { act } from "react";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider, type UseQueryResult } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { atlasSurfacePart } from "../../src/renderer/pages/_shared/scene/model";
import { NetworkPane } from "../../src/renderer/pages/_shared/scene/NetworkPane";
import { OFFERED_LINE } from "../../src/renderer/pages/_shared/roi/tract";
import { TargetPreview } from "../../src/renderer/pages/_shared/scene/TargetPreview";
import { ExportPreview } from "../../src/renderer/pages/panels/visual-exporter/ExportPreview";
import type { NetworkRoiValue, RoiValue } from "../../src/renderer/pages/_shared/roi/types";

const scene = vi.hoisted(() => ({ props: null as Record<string, unknown> | null }));
vi.mock("../../src/renderer/pages/_shared/scene/ScenePane", () => ({
  ScenePane: (props: Record<string, unknown>) => {
    scene.props = props;
    return null;
  },
}));

const atlases = (guide: string): { id: string; kind?: string; aligned_to?: string }[] =>
  (JSON.parse(readFileSync(resolve(__dirname, `../../../tit/scene/${guide}/manifest.json`), "utf8")) as { atlases: { id: string }[] }).atlases;

const CORTICAL_VOLUME = /^(HarvardOxford-cortl|MNI_Glasser|Schaefer2018)/;

describe("a sub-cortical atlas has no cortex", () => {
  it("has sub-cortical atlases to check on both packaged heads", () => {
    expect(atlases("guide").filter((entry) => entry.kind === "subcortical").length).toBeGreaterThan(0);
    expect(atlases("guide-mni").filter((entry) => !CORTICAL_VOLUME.test(entry.id)).length).toBeGreaterThan(0);
  });

  it("draws each packaged atlas on the surface of what it parcellates", () => {
    for (const entry of atlases("guide")) {
      expect(atlasSurfacePart(entry) === "gm", entry.id).toBe(entry.kind !== "subcortical");
    }
    for (const entry of atlases("guide-mni")) {
      expect(atlasSurfacePart(entry) === "gm", entry.id).toBe(CORTICAL_VOLUME.test(entry.id));
    }
  });

  it("falls back to the cortex only for an atlas no manifest says is sub-cortical", () => {
    expect(atlasSurfacePart({ kind: "subcortical" })).toBe("subcortical");
    expect(atlasSurfacePart({})).toBe("gm");
    expect(atlasSurfacePart(undefined)).toBe("gm");
  });
});

const value: NetworkRoiValue = { mode: "network", space: "subject", seeds: [], pairs: [], minN: 10, minCount: 2, name: "" };
const roots: (() => void)[] = [];
let host: HTMLElement;
afterEach(() => {
  roots.splice(0).forEach((unmount) => unmount());
  vi.unstubAllGlobals();
  scene.props = null;
});
const mount = async (node: React.ReactNode, seed?: (client: QueryClient) => void) => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 404 })));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  seed?.(client);
  host = document.createElement("div");
  const root = createRoot(host);
  await act(async () => root.render(<QueryClientProvider client={client}>{node}</QueryClientProvider>));
  roots.push(() => {
    act(() => root.unmount());
    client.clear();
  });
};

describe("only the Networks tab offers the cortex switch", () => {
  it("the Visual exporter's Networks pane offers it", async () => {
    await mount(
      <ExportPreview mode="networks" subjectId="CHN" simulationName="" montage={{} as UseQueryResult<never, Error>} atlas="" regions={[]} onRegionsChange={() => {}} onAtlasChange={() => {}} montageOnly={false} labels={[]} niftiPath="" fieldName="" networkValue={value} />,
    );
    expect(scene.props!.cortexSwitch).toBe(true);
  });

  it("the Optimizer's Network target does not", async () => {
    await mount(<TargetPreview subject="CHN" roi={value} />);
    expect(scene.props).not.toBeNull();
    expect(scene.props!.cortexSwitch).toBeFalsy();
  });

  it("an atlas target does not", async () => {
    await mount(<TargetPreview subject="CHN" roi={{ mode: "subcortical", atlas: "labeling.nii.gz", space: "subject", regions: [], tissues: "GM" }} />);
    expect(scene.props).not.toBeNull();
    expect(scene.props!.cortexSwitch).toBeFalsy();
  });
});

describe("what a network pane shows", () => {
  // Authored: two connections, three cortical ends, one subcortical end, and a seed nothing joins.
  const chosen: NetworkRoiValue = { ...value, seeds: ["lh.insula", "rh.cuneus"], pairs: [["lh.insula", "rh.insula"], ["lh.precentral", "Left-Thalamus-Proper"]] };
  const manifest = (client: QueryClient) => client.setQueryData(["tract-manifest", "CHN"], { available: true, atlas: "DK40", regions: [], fingerprint: "f" });

  it("a network pane takes no region click, and tints both ends of each chosen connection and nothing else", async () => {
    const row = (label: number, name: string, hemi: "lh" | "rh") => ({ label, id: label, name, hemi, color: "#102030" });
    await mount(<NetworkPane subject="CHN" value={chosen} onChange={() => {}} />, (client) => {
      manifest(client);
      client.setQueryData(["scene", "regions", "CHN", "DK40"], { legend: [row(1, "insula", "lh"), row(2, "insula", "rh"), row(3, "precentral", "lh"), row(4, "cuneus", "rh")] });
    });
    expect(scene.props!.onRegionsChange).toBeUndefined();
    expect(scene.props!.regions).toBeUndefined();
    expect((scene.props!.tinted as { name: string; hemi: string }[]).map((r) => `${r.hemi}.${r.name}`)).toEqual(["lh.insula", "rh.insula", "lh.precentral"]);
  });

  it("asks for a network only when none is chosen, and says when a chosen one is loading or not drawn", async () => {
    await mount(<NetworkPane subject="CHN" value={value} />, manifest);
    expect(scene.props!.note).toBe("Choose a network to see it here.");

    let answer: (response: Response) => void = () => {};
    await mount(<NetworkPane subject="CHN" value={chosen} />, (client) => {
      manifest(client);
      vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>((resolve) => { answer = resolve; })));
    });
    expect(scene.props!.note).toBe("Loading this network's streamlines…");
    await act(async () => {
      answer(new Response("{}", { status: 500 }));
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    await vi.waitFor(() => expect(scene.props!.note).toBe("This network's streamlines could not be drawn."));
  });

  const insulae = { edge_id: 0, region_a: "lh.insula", region_b: "rh.insula", n: 20, share: 1 };
  const drawnFor = (pairs: NetworkRoiValue["pairs"], onChange?: (value: RoiValue) => void, patch: Partial<NetworkRoiValue> = {}) =>
    mount(<NetworkPane subject="CHN" value={{ ...chosen, minN: 5, pairs, ...patch }} onChange={onChange} />, (client) => {
      client.setDefaultOptions({ queries: { retry: false, staleTime: Infinity } });
      manifest(client);
      client.setQueryData(["tract-edges", "CHN", "f", ["lh.insula", "rh.cuneus"]], [insulae]);
      client.setQueryData(["tract-streamlines", "CHN", "f", [["lh.insula", "rh.insula"]]], { positions: new Float32Array(6), offsets: new Uint32Array([0, 2]), groups: new Uint32Array([0]) });
    });

  it("a subject with no network gets no atlas selector, which would do nothing", async () => {
    await mount(<NetworkPane subject="CHN" value={value} />, (client) => client.setQueryData(["tract-manifest", "CHN"], { available: false, regions: [] }));
    expect(scene.props!.atlas).toBeNull();
    expect(scene.props!.atlasLocked).toBe(true);
  });

  it("says what a click does once lines are drawn, and never offers a click on a region", async () => {
    await drawnFor([["lh.insula", "rh.insula"]], () => {});
    expect(scene.props!.note).toBe("Click a line to add or remove that connection. Grey ones are not chosen.");
    expect(scene.props!.onRegionsChange).toBeUndefined();
  });

  it("a clicked line gives the target the list gives: named after the choice, until the user names it", async () => {
    const onChange = vi.fn<(value: RoiValue) => void>();
    const click = () => (scene.props!.onLinePick as (group: number) => void)(0);
    await drawnFor([], onChange);
    click();
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ how: "connection", pairs: [["lh.insula", "rh.insula"]], name: "lh_insula_rh_insula" }));
    // An automatic name follows the click; one the user typed stays.
    await drawnFor([["lh.insula", "rh.insula"], ["lh.precentral", "Left-Thalamus-Proper"]], onChange, { name: "2_regions_2_edges" });
    click();
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ pairs: [["lh.precentral", "Left-Thalamus-Proper"]], name: "lh_precentral_Left-Thalamus-Proper" }));
    await drawnFor([], onChange, { name: "mine", nameEdited: true });
    click();
    expect(onChange).toHaveBeenLastCalledWith(expect.objectContaining({ pairs: [["lh.insula", "rh.insula"]], name: "mine" }));
  });

  it("while the lines of a changed choice load, each line on screen is still its own connection", async () => {
    const other = { edge_id: 1, region_a: "lh.insula", region_b: "Brain-Stem", n: 10, share: 1 };
    const seeds = ["lh.insula"];
    const at = (pairs: NetworkRoiValue["pairs"]) => <NetworkPane subject="CHN" value={{ ...value, seeds, pairs, minN: 5 }} onChange={() => {}} />;
    let rerender: (node: React.ReactNode) => void = () => {};
    const Held = () => {
      const [node, setNode] = React.useState<React.ReactNode>(at([]));
      rerender = setNode;
      return node;
    };
    await mount(<Held />, (client) => {
      client.setDefaultOptions({ queries: { retry: false, staleTime: Infinity } });
      // The next list's request never answers, so what is drawn is the last list's payload.
      vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
      manifest(client);
      client.setQueryData(["tract-edges", "CHN", "f", seeds], [insulae, other]);
      client.setQueryData(["tract-streamlines", "CHN", "f", [["lh.insula", "rh.insula"], ["lh.insula", "Brain-Stem"]]], { positions: new Float32Array([1, 0, 0, 2, 0, 0]), offsets: new Uint32Array([0, 1, 2]), groups: new Uint32Array([0, 1]) });
    });
    // x is 1 along lh.insula-rh.insula and 2 along lh.insula-Brain-Stem, whatever their numbers.
    const read = () => {
      const lines = scene.props!.lines as { positions: Float32Array; groups: Uint32Array; colors: (number[] | null)[] };
      return Object.fromEntries([...lines.groups].map((group, i) => [lines.positions[3 * i]!, { label: (scene.props!.lineLabel as (g: number) => string)(group), chosen: lines.colors[group] === null }]));
    };
    expect(read()).toEqual({ 1: { label: "lh.insula – rh.insula · n 20", chosen: false }, 2: { label: "lh.insula – Brain-Stem · n 10", chosen: false } });
    await act(async () => rerender(at([["lh.insula", "Brain-Stem"]])));
    expect(read()).toEqual({ 1: { label: "lh.insula – rh.insula · n 20", chosen: false }, 2: { label: "lh.insula – Brain-Stem · n 10", chosen: true } });
  });

  it("colours a chosen connection by its direction, and one only on offer grey", async () => {
    // `null` is the shader's own direction colour.
    const colors = () => (scene.props!.lines as { colors: unknown[] }).colors;
    await drawnFor([["lh.insula", "rh.insula"]]);
    expect(colors()).toEqual([null]);
    // The one chosen connection is not in this subject's list: what is drawn is only on offer, grey.
    await drawnFor([["lh.precentral", "Left-Thalamus-Proper"]]);
    expect(colors()).toEqual([OFFERED_LINE]);
  });
});
