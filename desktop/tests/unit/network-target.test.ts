/**
 * The `network` ROI mode: what its value builds, when it is complete, and what its pane draws.
 * The wire shape is also validated here against `contracts/generated/config.schema.json`; the
 * server's own verdict on the same configs is `tests/test_desktop_config_corpus.py`.
 * Run: cd desktop && npx vitest run tests/unit/network-target.test.ts
 */
import { readFileSync } from "node:fs";
import { join } from "node:path";
import Ajv2020 from "ajv/dist/2020";
import { describe, expect, it } from "vitest";
import { drawnEdges, regroupLines, samePair, thinLines, type TractEdge } from "../../src/renderer/pages/_shared/roi/tract";
import { autoNetworkName, networkSelection, pairsFromTo, presetPairs, presetTotals, removedSentence, samePairSet, strongestPairs, withChoice, type TractConnection, type TractPreset } from "../../src/renderer/pages/_shared/roi/networkChoice";
import { emptyRoi, isRoiComplete, networkNameProblem, roiToConfig, withNetworkEdit, withRoiSpace, type NetworkRoiValue } from "../../src/renderer/pages/_shared/roi/types";
import { roiForSubject } from "../../src/renderer/pages/_shared/roi/subjectChange";
import { targetPreviewRoi } from "../../src/renderer/pages/_shared/scene/targetPreviewModel";
import { exTargets, buildExConfig, defaultExFormState } from "../../src/renderer/pages/optimizer/exConfig";
import { networkPlanLine } from "../../src/renderer/pages/panels/visual-exporter/config";
import { summarizeRegions } from "../../src/renderer/pages/panels/visual-exporter/NetworkSetup";
import { groupRenders, renderLabel } from "../../src/renderer/pages/panels/visual-exporter/NetworkRenders";
import { rankingConfig, rankingEstimate } from "../../src/renderer/pages/results/NetworkRanking";
import { optimizerTargetLabel, roiModesFor } from "../../src/renderer/pages/optimizer/rows";
import { decodePickId, decodePickPixel, encodePickId, pickIdToRgb, PICK_KIND_EDGE } from "../../src/renderer/scene/pickId";
import { EMPTY_SELECTION, MODE_RULES, selectionReducer } from "../../src/renderer/scene/selection";

const PATH = "/p/derivatives/SimNIBS/sub-S1/m2m_S1/masks/tract-net.nii.gz";
const noAtlas = () => undefined;

function complete(): NetworkRoiValue {
  return {
    ...(emptyRoi("network") as NetworkRoiValue),
    seeds: ["lh.insula"],
    pairs: [["lh.insula", "Left-Thalamus-Proper"]],
    name: "net",
    mask: { path: PATH, fingerprint: "f", nEdges: 1, nStreamlines: 300, nVoxels: 900, volumeMm3: 900 },
  };
}

const preset = (over: Partial<TractPreset> = {}): TractPreset => ({
  id: "posterior_thalamocortical",
  label: "Posterior thalamocortical",
  seeds: ["Left-Thalamus-Proper", "Right-Thalamus-Proper"],
  same_side: true,
  pairs: [["Left-Thalamus-Proper", "lh.lingual"], ["Right-Thalamus-Proper", "rh.lingual"]],
  n_edges: 2,
  n_streamlines: 1407,
  opposite_pairs: [["Right-Thalamus-Proper", "lh.lingual"], ["Left-Thalamus-Proper", "rh.lingual"]],
  n_opposite: 191,
  right_thalamus_to_left_cortex: 167,
  left_thalamus_to_right_cortex: 24,
  missing: [],
  ...over,
});

describe("choosing a network", () => {
  const base = { how: "preset" as const, seeds: [] as string[], pairs: [] as [string, string][], minN: 5 };

  it("a preset keeps same-side edges until the opposite ones are asked for, and says what left", () => {
    expect(presetPairs(preset(), false)).toEqual(preset().pairs);
    expect(presetPairs(preset(), true)).toHaveLength(4);
    expect(presetTotals(preset(), false)).toEqual({ streamlines: 1407, edges: 2 });
    expect(presetTotals(preset(), true)).toEqual({ streamlines: 1598, edges: 4 });
    expect(removedSentence(preset())).toBe("1,407 of 1,598; 191 opposite-hemisphere removed (right thalamus to left cortex 167, left thalamus to right cortex 24)");
  });

  it("the toggle reaches the network's name, for a same-side preset only", () => {
    expect(autoNetworkName({ ...base, preset: "posterior_thalamocortical", presetSameSide: true })).toBe("posterior_thalamocortical");
    expect(autoNetworkName({ ...base, preset: "posterior_thalamocortical", presetSameSide: true, includeOpposite: true })).toBe("posterior_thalamocortical_with_opposite");
    expect(autoNetworkName({ ...base, preset: "interhemispheric_cortical", presetSameSide: false, includeOpposite: true })).toBe("interhemispheric_cortical");
  });

  it("names follow the choice and are always valid Selection names", () => {
    expect(autoNetworkName({ ...base, how: "region", seeds: ["lh.insula"] })).toBe("lh_insula");
    expect(autoNetworkName({ ...base, how: "region", seeds: ["lh.insula"], to: ["Brain-Stem"] })).toBe("lh_insula_to_Brain-Stem");
    expect(autoNetworkName({ ...base, how: "region", seeds: ["lh.insula", "rh.insula"], to: ["a", "b", "c"] })).toBe("2_regions_to_3_regions");
    expect(autoNetworkName({ ...base, how: "connection", seeds: ["a"], pairs: [["lh.x", "Brain-Stem"]] })).toBe("lh_x_Brain-Stem");
    expect(autoNetworkName({ ...base, how: "connection", seeds: ["a.b"], pairs: [["a.b", "c"], ["a.b", "d"]] })).toBe("a_b_2_edges");
    expect(autoNetworkName({ ...base, how: "strongest" })).toBe("");
    expect(autoNetworkName({ ...base, how: "strongest", metric: "ti_max_mean", topN: 5 })).toBe("top_5_by_ti_max_mean");
  });

  it("a fewest-streamlines value of the user's is in the name, however long the rest is", () => {
    expect(autoNetworkName({ ...base, how: "region", seeds: ["lh.insula"], minN: 50 })).toBe("lh_insula_min_50");
    expect(autoNetworkName({ ...base, how: "strongest", metric: "ti_max_mean", topN: 5, minN: 1 })).toBe("top_5_by_ti_max_mean_min_1");
    const long = autoNetworkName({ ...base, how: "region", seeds: ["a".repeat(200)], minN: 50 });
    expect(long).toMatch(/_min_50$/);
    expect(long).toHaveLength(96);
    // A preset takes every connection of its set, so it has no such value; nothing chosen has no name.
    expect(autoNetworkName({ ...base, preset: "posterior_thalamocortical", minN: 1 })).toBe("posterior_thalamocortical");
    expect(autoNetworkName({ ...base, how: "connection", minN: 50 })).toBe("");
  });

  it("a name that cannot be used says why: none, a wrong character, the whole tractogram's", () => {
    expect(networkNameProblem("")).toBe("Give this network a name.");
    expect(networkNameProblem("my net!")).toBe("Use letters, digits, _ and - only.");
    for (const name of ["all", "ALL"]) expect(networkNameProblem(name)).toContain("the name of the whole tractogram");
    expect(networkNameProblem("all_of_it")).toBeNull();
  });

  it("from and to take every edge joining them, either way round, above the minimum", () => {
    const edges = [
      { region_a: "a", region_b: "x", n: 9 },
      { region_a: "y", region_b: "a", n: 4 },
      { region_a: "b", region_b: "x", n: 2 },
      { region_a: "c", region_b: "d", n: 9 },
    ];
    expect(pairsFromTo(edges, ["a"], [], 1)).toEqual([["a", "x"], ["y", "a"]]);
    expect(pairsFromTo(edges, ["a"], ["y"], 1)).toEqual([["y", "a"]]);
    expect(pairsFromTo(edges, ["a", "b"], ["x"], 3)).toEqual([["a", "x"]]);
  });

  it("the top N follow the named metric, above the minimum, with a stable tie", () => {
    const row = (region_a: string, n: number, ti_max_mean: number, align_index: number): TractConnection => ({ region_a, region_b: "z", n, ti_max_mean, align_index, ti_along_mean: 0, ti_avg_mean: 0 });
    const rows = [row("a", 9, 0.1, 3), row("b", 9, 0.3, 1), row("c", 1, 0.9, 9), row("d", 9, 0.3, 2)];
    expect(strongestPairs(rows, "ti_max_mean", 2, 5)).toEqual([["b", "z"], ["d", "z"]]);
    expect(strongestPairs(rows, "align_index", 1, 5)).toEqual([["a", "z"]]);
  });

  it("a top N names no seed, so the render lights its busiest ends instead", () => {
    const value = { ...(emptyRoi("network") as NetworkRoiValue), how: "strongest" as const, name: "n", seeds: ["a", "z"], pairs: [["a", "z"]] as [string, string][] };
    expect(networkSelection(value)).toEqual({ name: "n", kind: "edges", regions: [], pairs: [["a", "z"]] });
    expect(networkSelection({ ...value, how: "region" }).regions).toEqual(["a", "z"]);
  });

  it("two pair lists are the same network whichever way round", () => {
    expect(samePairSet([["a", "b"], ["c", "d"]], [["d", "c"], ["b", "a"]])).toBe(true);
    expect(samePairSet([["a", "b"]], [["a", "b"], ["c", "d"]])).toBe(false);
  });

  it("a name stays the user's once typed", () => {
    const value = { ...(emptyRoi("network") as NetworkRoiValue), how: "preset" as const, name: "mine", nameEdited: true };
    expect(withChoice(value, { preset: "x" }, withNetworkEdit).name).toBe("mine");
    expect(withChoice({ ...value, nameEdited: false }, { preset: "x" }, withNetworkEdit).name).toBe("x");
  });
});

describe("what the column says", () => {
  it("the Plan as one line says what it queues, draws and that it writes a new folder", () => {
    expect(networkPlanLine({ jobs: 1, memGb: 6, network: "mine.tck", streamlines: 4332 })).toBe("1 job · 6 GB · mine.tck · 4,332 streamlines · a new dated folder");
    expect(networkPlanLine({ jobs: 1, blendMb: 38 })).toBe("1 job · network.blend about 38 MB · a new dated folder");
    expect(networkPlanLine({ jobs: 2 })).toBe("2 jobs · a new dated folder");
  });

  it("a long region list is summarised, by the word running through it when there is one", () => {
    const cingulate = ["caudalanteriorcingulate", "isthmuscingulate", "posteriorcingulate", "rostralanteriorcingulate"].flatMap((p) => [`lh.${p}`, `rh.${p}`]);
    expect(summarizeRegions(cingulate)).toBe("8 cingulate regions");
    expect(summarizeRegions(["lh.a", "rh.b", "Brain-Stem", "lh.c"])).toBe("4 regions");
    expect(summarizeRegions(["Left-Thalamus-Proper", "Right-Thalamus-Proper"])).toBe("Left-Thalamus-Proper, Right-Thalamus-Proper");
  });

  it("a colour's figure reads as its colour, a video and an older folder's still with their view", () => {
    expect(renderLabel({ colour: "ti_max", view: "" })).toBe("TI_max");
    expect(renderLabel({ colour: "ti_max", view: "turntable" })).toBe("TI_max · turntable");
    expect(renderLabel({ colour: "direction", view: "oblique" })).toBe("Fibre direction · oblique");
  });

  it("renders group by network, newest network first, and read as colour and view", () => {
    const render = (network: string, colour: string, view: string) => ({ path: `/${network}/${colour}_${view}.png`, name: `${colour}_${view}.png`, label: `${network} label`, kind: "image" as const, modified_at: "t", network, colour, view });
    const groups = groupRenders([render("b", "ti_max", "superior"), render("a", "direction", "lateral"), render("b", "ti_max", "posterior")]);
    expect(groups.map((g) => g.network)).toEqual(["b", "a"]);
    expect(groups[0]!.label).toBe("b label");
    expect(groups[0]!.renders.map(renderLabel)).toEqual(["TI_max · posterior", "TI_max · superior"]);
    expect(renderLabel({ colour: "direction", view: "lateral" })).toBe("Fibre direction · lateral");
  });
});

describe("ranking a run", () => {
  const mask = { name: "m", pairs: [["a", "b"]], min_count: 2 } as Parameters<typeof rankingConfig>[3];

  it("All sends no limit, and a top N its number", () => {
    expect(rankingConfig("S", "run", "lf.hdf5", mask, null).target).toMatchObject({ top_n: null, ex_run: "run", min_count: 2 });
    expect(rankingConfig("S", "run", "lf.hdf5", mask, 20).target.top_n).toBe(20);
  });

  it("estimates from the measured rate: 14,535 montages took about 29 minutes", () => {
    expect(rankingEstimate(14_535)).toBe("about 29 min");
    expect(rankingEstimate(210)).toBe("under a minute");
  });
});

const edge = (region_a: string, region_b: string, n: number, edge_id = 0): TractEdge => ({ edge_id, region_a, region_b, n, share: n / 1000 });

describe("network value", () => {
  it("is offered for flex and ex, in subject space only", () => {
    expect(roiModesFor("flex")).toContain("network");
    expect(roiModesFor("ex")).toContain("network");
    expect(withRoiSpace(complete(), "mni").space).toBe("subject");
  });

  it("is complete only with a mask", () => {
    expect(isRoiComplete(emptyRoi("network"))).toBe(false);
    expect(isRoiComplete(complete())).toBe(true);
  });

  it("builds the flex ROI as white matter in subject space", () => {
    expect(roiToConfig(complete(), noAtlas)).toEqual({ _type: "SubcorticalROI", atlas_path: PATH, label: null, tissues: "WM", atlas_space: "subject" });
    expect(roiToConfig(emptyRoi("network"), noAtlas)).toBeUndefined();
  });

  it("builds the ex target as an atlas-only mask", () => {
    expect(exTargets(complete(), noAtlas)).toEqual([
      { roiName: "tract-net", roiNames: [], roiAtlas: [{ atlas_path: PATH, label: null, atlas_space: "subject" }], radius: 3, space: "subject" },
    ]);
    expect(exTargets(emptyRoi("network"), noAtlas)).toEqual([]);
  });

  it("validates against the generated config schema", () => {
    const schema = JSON.parse(readFileSync(join(__dirname, "..", "..", "..", "contracts", "generated", "config.schema.json"), "utf8"));
    const ajv = new Ajv2020({ strict: false, allErrors: true });
    ajv.addSchema({ ...schema, $id: "config" });
    const flexRoi = ajv.compile({ $ref: "config#/$defs/SubcorticalROI" });
    expect(flexRoi(roiToConfig(complete(), noAtlas)), JSON.stringify(flexRoi.errors)).toBe(true);
    const exConfig = ajv.compile({ $ref: "config#/$defs/ExConfig" });
    const config = buildExConfig("S1", "lf.hdf5", defaultExFormState(), exTargets(complete(), noAtlas)[0]!, "run");
    expect(exConfig(config), JSON.stringify(exConfig.errors)).toBe(true);
    const tract = ajv.compile({ $ref: "config#/$defs/TractConfig" });
    const rank = { _type: "TractConfig", subject_id: "S1", stages: ["target"], target: { selection: { name: "net", kind: "edges", pairs: [["a", "b"]] } } };
    expect(tract(rank), JSON.stringify(tract.errors)).toBe(true);
    expect(tract({ ...rank, target: { selection: { name: "net", kind: "nope" } } })).toBe(false);
  });

  it("any edit drops the mask and marks it stale, which leaves the row incomplete", () => {
    for (const patch of [{ seeds: [] }, { pairs: [] }, { minCount: 2 }, { minN: 9 }, { name: "other" }]) {
      const edited = withNetworkEdit(complete(), patch);
      expect(edited.mask).toBeUndefined();
      expect(edited.stale).toBe(true);
      expect(isRoiComplete(edited)).toBe(false);
    }
    // A first edit with no mask ever made has nothing to call stale.
    expect(withNetworkEdit(emptyRoi("network") as NetworkRoiValue, { name: "a" }).stale).toBeUndefined();
  });

  it("is cleared when the row moves to another subject", () => {
    const moved = roiForSubject(complete(), "S1", "S2");
    expect(isRoiComplete(moved.roi)).toBe(false);
    expect(moved.note).toContain("sub-S1");
  });

  it("names its mask in the target chip and the preview", () => {
    expect(optimizerTargetLabel(complete())).toBe("net · 1 connection · network");
    expect(optimizerTargetLabel(emptyRoi("network"))).toBe("Choose a target…");
    expect(targetPreviewRoi(complete())).toEqual({ kind: "mask", path: PATH, space: "subject" });
    expect(targetPreviewRoi(emptyRoi("network"))).toBeNull();
  });
});

describe("drawn edges", () => {
  const edges = [edge("a", "b", 900), edge("a", "c", 500), edge("a", "d", 3)];

  it("treats a pair as unordered", () => {
    expect(samePair(["a", "b"], ["b", "a"])).toBe(true);
    expect(samePair(["a", "b"], ["a", "c"])).toBe(false);
  });

  it("draws the selected edge and only the largest dozen of the rest", () => {
    const many = Array.from({ length: 70 }, (_, i) => edge("a", `r${i}`, 1000 - i));
    const drawn = drawnEdges(many, [["r69", "a"]]);
    expect(drawn).toHaveLength(13);
    expect(drawn[0]!.region_b).toBe("r69");
    expect(drawn.slice(1).map((e) => e.region_b)).toEqual(many.slice(0, 12).map((e) => e.region_b));
  });

  it("stops at the server's budget when everything is selected", () => {
    const many = Array.from({ length: 70 }, (_, i) => edge("a", `r${i}`, 1000 - i));
    expect(drawnEdges(many, many.map((e): [string, string] => [e.region_a, e.region_b]))).toHaveLength(64);
  });

  it("draws nothing but the choice when it was made in the form", () => {
    expect(drawnEdges(edges, [["a", "d"]], true).map((e) => e.region_b)).toEqual(["d"]);
  });
});

describe("thinned lines", () => {
  it("keeps every connection and each kept streamline whole", () => {
    // Four streamlines of two points; group 1 has a single one.
    const positions = Float32Array.from({ length: 24 }, (_, i) => i);
    const lines = { positions, offsets: Uint32Array.of(0, 2, 4, 6, 8), groups: Uint32Array.of(0, 0, 0, 1) };
    const thin = thinLines(lines, 2);
    expect([...thin.groups]).toEqual([0, 0, 1]);
    expect([...thin.offsets]).toEqual([0, 2, 4, 6]);
    expect([...thin.positions]).toEqual([...positions.slice(0, 6), ...positions.slice(12, 24)]);
    expect(thinLines(lines, 4)).toBe(lines);
  });

  it("lines asked for in one order keep their own connection in another, and a dropped one goes", () => {
    // Three lines of one point each; the point's x says which connection it is: 1 = a-b, 2 = c-d, 3 = e-f.
    const lines = { positions: new Float32Array([1, 0, 0, 2, 0, 0, 3, 0, 0]), offsets: new Uint32Array([0, 1, 2, 3]), groups: new Uint32Array([0, 1, 2]) };
    const moved = regroupLines(lines, [["a", "b"], ["c", "d"], ["e", "f"]], [["f", "e"], ["a", "b"], ["new", "one"]]);
    expect([...moved.groups]).toEqual([1, 0]);
    expect([...moved.positions]).toEqual([1, 0, 0, 3, 0, 0]);
    expect([...moved.offsets]).toEqual([0, 1, 2]);
  });
});

describe("pick kind 3", () => {
  it("round-trips an edge through the bytes a shader writes", () => {
    for (const index of [0, 1, 63, 0xfffff]) {
      const id = encodePickId("edge", index);
      expect(id >>> 20).toBe(PICK_KIND_EDGE);
      expect(decodePickId(id)).toEqual({ kind: "edge", index });
      expect(decodePickPixel(pickIdToRgb(id))).toEqual({ kind: "edge", index });
    }
    expect(PICK_KIND_EDGE).toBe(3);
  });

  it("changes no selection of the pane's own: the page's row list owns it", () => {
    const state = { markers: [], regions: [7] };
    expect(selectionReducer(state, { type: "pick", target: { kind: "edge", index: 7 } }, MODE_RULES.target)).toBe(state);
    expect(selectionReducer(EMPTY_SELECTION, { type: "pick", target: { kind: "edge", index: 1 } }, MODE_RULES.target)).toBe(EMPTY_SELECTION);
  });
});
