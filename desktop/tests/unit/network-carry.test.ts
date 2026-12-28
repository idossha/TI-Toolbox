/**
 * An Analyzer network row moved to another subject keeps its definition and takes that subject's own
 * connections (2026-12-24), so one duplicated row builds a cohort.
 *
 * The second subject's network is authored here and served in place of `/api/tract/*`; the expected
 * pairs are read off it by hand. The Optimizer's own rule (its target is a mask in one head, so it
 * is cleared) stays in `network-target.test.ts`. The gesture itself: `tests/e2e/analyzer-network.spec.ts`.
 * Run: cd desktop && npx vitest run tests/unit/network-carry.test.ts
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { networkDefinition } from "../../src/renderer/pages/_shared/roi/networkChoice";
import { networkForSimulation, networkForSubject } from "../../src/renderer/pages/_shared/roi/networkCarry";
import { emptyRoi, type NetworkRoiValue } from "../../src/renderer/pages/_shared/roi/types";

const THAL = "Left-Thalamus-Proper";
const EDGES = [
  { edge_id: 0, region_a: "lh.cuneus", region_b: THAL, n: 40, share: 0.4 },
  { edge_id: 1, region_a: "lh.lingual", region_b: THAL, n: 7, share: 0.07 },
  { edge_id: 2, region_a: THAL, region_b: "lh.insula", n: 2, share: 0.02 },
  // Both ends in one region: `tit.tract.network.edges_from_labels` keeps those too.
  { edge_id: 3, region_a: "lh.bankssts", region_b: "lh.bankssts", n: 90, share: 0.9 },
];
const PRESET = { id: "posterior_thalamocortical", seeds: [THAL], pairs: [["lh.cuneus", THAL]], opposite_pairs: [["rh.cuneus", THAL]], reason: null as string | null };
const server = { available: true, presets: [PRESET] };

const NOT_MEASURED = "The connections of M2 cannot be ordered: the whole tractogram has not been measured in this simulation.";
const row = (region_a: string, n: number, ti_max_mean: number) => ({ region_a, region_b: THAL, n, ti_max_mean, ti_along_mean: 0, ti_avg_mean: 0, align_index: 0 });

vi.mock("../../src/renderer/pages/_shared/roi/tract", () => ({
  getTractConnections: (_subject: string, simulation: string) =>
    simulation === "M2" ? Promise.reject(new Error(NOT_MEASURED)) : Promise.resolve([row("lh.cuneus", 40, 0.1), row("lh.lingual", 7, 0.3), row("lh.insula", 2, 0.9)]),
  getTractManifest: () => Promise.resolve({ available: server.available }),
  getTractPresets: () => Promise.resolve(server.presets),
  getTractEdges: (_subject: string, seeds: string[]) =>
    seeds.includes("lh.nowhere") ? Promise.reject(new Error("Unknown region(s): lh.nowhere")) : Promise.resolve(EDGES.filter((e) => seeds.includes(e.region_a) || seeds.includes(e.region_b))),
}));

const from = (patch: Partial<NetworkRoiValue>): NetworkRoiValue => ({ ...(emptyRoi("network") as NetworkRoiValue), name: "net", seeds: [THAL], pairs: [["lh.pericalcarine", THAL]], ...patch });
const pairsOf = async (patch: Partial<NetworkRoiValue>) => ((await networkForSubject(from(patch), "B")).roi as NetworkRoiValue).pairs;

beforeEach(() => {
  server.available = true;
  server.presets = [PRESET];
});

describe("a network moved to another subject", () => {
  it("resolves a preset on the new subject's network", async () => {
    const preset = { how: "preset" as const, preset: PRESET.id, presetSameSide: true, minN: 1 };
    expect(await pairsOf(preset)).toEqual([["lh.cuneus", THAL]]);
    expect(await pairsOf({ ...preset, includeOpposite: true })).toEqual([["lh.cuneus", THAL], ["rh.cuneus", THAL]]);
  });

  it("resolves From and To, with the fewest streamlines, on the new subject's network", async () => {
    expect(await pairsOf({ how: "region", minN: 5 })).toEqual([["lh.cuneus", THAL], ["lh.lingual", THAL]]);
    expect(await pairsOf({ how: "region", minN: 1, to: ["lh.insula"] })).toEqual([[THAL, "lh.insula"]]);
  });

  it("keeps hand-picked connections as they are, the ones it lacks included", async () => {
    const pairs: [string, string][] = [[THAL, "lh.cuneus"], [THAL, "Brain-Stem"]];
    const value = from({ how: "connection", pairs });
    expect(await networkForSubject(value, "B")).toEqual({ roi: value, note: null });
  });

  it("carries the strongest connections of a simulation as their pairs, under the same name", async () => {
    const value = from({ how: "strongest", metric: "ti_max_mean", topN: 1, name: "top_1", pairs: [["lh.cuneus", THAL]] });
    const { roi } = await networkForSubject(value, "B");
    expect(roi).toMatchObject({ how: "connection", name: "top_1", nameEdited: true });
    expect(networkDefinition(roi as NetworkRoiValue)).toEqual(networkDefinition(value));
  });

  it.each([
    ["no network", { how: "region" as const }, () => { server.available = false; }, /no tractography/],
    ["a preset it cannot give", { how: "preset" as const, preset: PRESET.id }, () => { server.presets = [{ ...PRESET, reason: "0 streamlines join these regions in this network." }]; }, /0 streamlines/],
    ["no streamline of it", { how: "connection" as const, pairs: [["lh.insula", THAL]] as [string, string][], minN: 5 }, () => {}, /no streamline/],
    ["only the end region's own connection", { how: "connection" as const, pairs: [["lh.bankssts", THAL]] as [string, string][] }, () => {}, /no streamline/],
    ["a region its atlas lacks", { how: "region" as const, seeds: ["lh.nowhere"] }, () => {}, /Unknown region/],
  ])("is cleared, and says why, on a subject with %s", async (_what, patch, arrange, why) => {
    arrange();
    const { roi, note } = await networkForSubject(from(patch), "B");
    expect(roi).toEqual(emptyRoi("network"));
    expect(note).toMatch(/^The network net was cleared for sub-B: /);
    expect(note).toMatch(why);
  });
});

describe("a top N moved to another simulation", () => {
  const top = (patch: Partial<NetworkRoiValue> = {}) => from({ how: "strongest", metric: "ti_max_mean", topN: 1, name: "top_1_by_ti_max_mean", ...patch });

  it("is that simulation's own top N, over the same fewest streamlines", async () => {
    const { roi, note } = await networkForSimulation(top(), "A", "M3");
    expect(roi).toMatchObject({ how: "strongest", name: "top_1_by_ti_max_mean", pairs: [["lh.lingual", THAL]] });
    expect(note).toBeNull();
  });

  it.each([
    ["has nothing ranked", "M2", 5, NOT_MEASURED],
    ["has no connection that large", "M3", 100, "no connection has at least 100 streamlines."],
  ])("is cleared, and says why, when it %s", async (_what, simulation, minN, why) => {
    const { roi, note } = await networkForSimulation(top({ minN }), "A", simulation);
    expect(roi).toMatchObject({ how: "strongest", pairs: [] });
    expect((roi as NetworkRoiValue).metric).toBeUndefined();
    expect(note).toBe(`The network top_1_by_ti_max_mean was cleared for ${simulation}: ${why}`);
  });
});
