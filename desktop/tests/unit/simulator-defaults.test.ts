import { readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createAjvResolver } from "../../src/renderer/forms/ajvResolver";
import { resetSchemaCache, type JSONSchema } from "../../src/renderer/forms/schema";
import { buildSimulationConfig, type GlobalParams } from "../../src/renderer/pages/simulator/buildConfig";
import {
  currentsCount,
  defaultCurrentsFor,
  emptyRow,
  inferMontageKind,
  isRunnableRow,
  isValidPairCount,
  carrierOnlyAllowed,
  polarityLabel,
  type SelectedRow,
} from "../../src/renderer/pages/simulator/types";
import { defaultJobSettings, isCustomised, settingsFor, type JobSettings } from "../../src/renderer/pages/simulator/types";
import { removeGroup } from "../../src/renderer/ui/ElectrodePairsEditor";
import {
  currentValues,
  montageOptionValue,
  parseMontageOptionValue,
  resolveColumnWidths,
  ACTIONS_W,
} from "../../src/renderer/pages/simulator/MontageManager";
import { jobSubjectsFrom, jobsSummary, runLabelFor } from "../../src/renderer/pages/simulator/index";
import { OPTIMIZED, placementsFor } from "../../src/renderer/pages/simulator/FlexTab";
import type { FlexRun } from "../../src/renderer/pages/simulator/api";
import { SIM_PLAN_STAGES, sourceOfJob } from "../../src/renderer/pages/simulator/RunControls";

// contracts/generated/config.schema.json is repo-root; desktop/tests/unit -> ../../.. reaches the repo root.
const schemaPath = join(__dirname, "..", "..", "..", "contracts", "generated", "config.schema.json");
const schemaDoc = JSON.parse(readFileSync(schemaPath, "utf8")) as JSONSchema;

// `createAjvResolver(name)` (forms/ajvResolver.ts) fetches `/api/schema` via `loadSchema()` and
// compiles the named `$defs` entry against the whole cached document, so `SimulationConfig`'s
// nested `$ref`s (e.g. `montages` -> `#/$defs/Montage`) resolve correctly — the resolver's
// original bug (compiling one `$defs` entry in isolation, "can't resolve reference
// #/$defs/<Nested> from id #") is fixed, so this test goes through the shared resolver directly
// like every other page's tests do.
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(schemaDoc), { status: 200, headers: { "content-type": "application/json" } })),
  );
  resetSchemaCache();
});

async function validate(defName: string, values: Record<string, unknown>): Promise<{ valid: boolean; errors: unknown }> {
  const resolver = createAjvResolver<Record<string, unknown>>(defName);
  const result = await resolver(values, undefined, { shouldUseNativeValidation: false } as never);
  return { valid: Object.keys(result.errors).length === 0, errors: result.errors };
}

const baseParams: GlobalParams = {
  conductivity: "scalar",
  electrodeShape: "ellipse",
  dimensions: [8, 8],
  gelThickness: 4,
  outputFields: ["TI_max"],
  customConductivities: {},
};

describe("Simulator page configs validate against contracts/generated/config.schema.json", () => {
  it.each(["vn", "dir", "mc"])("forwards %s tensor limits per job and supplies defaults for older settings", async (conductivity) => {
    const row: SelectedRow = { id: "anisotropic", subjectId: "ernie", source: "montage", name: "F3_F4", currents: "1,1", pairs: [["E24", "E124"], ["E67", "E77"]] };
    const custom = buildSimulationConfig({ ...row, settings: { ...baseParams, conductivity, anisoMaxratio: 7, anisoMaxcond: 1.5 } }, baseParams);
    expect(custom).toMatchObject({ conductivity, aniso_maxratio: 7, aniso_maxcond: 1.5 });
    expect(await validate("SimulationConfig", custom)).toMatchObject({ valid: true, errors: {} });
    expect(buildSimulationConfig(row, baseParams)).toMatchObject({ aniso_maxratio: 10, aniso_maxcond: 2 });
  });

  it("maps only the job that opts in, including older saved settings without the flag", () => {
    const row: SelectedRow = { id: "mapping", subjectId: "ernie", source: "montage", name: "F3_F4", currents: "1,1", pairs: [["E24", "E124"], ["E67", "E77"]] };
    expect(buildSimulationConfig(row, baseParams)).toMatchObject({ map_to_vol: false, map_to_mni: false });
    expect(buildSimulationConfig({ ...row, settings: { ...baseParams, writeNiftis: true } }, baseParams)).toMatchObject({ map_to_vol: true, map_to_mni: false });
    expect(buildSimulationConfig({ ...row, settings: { ...baseParams, writeNiftis: true, mapToMni: true } }, baseParams)).toMatchObject({ map_to_vol: true, map_to_mni: true });
    // MNI NIfTIs are NIfTIs: without the NIfTI opt-in an older saved MNI tick sends nothing.
    expect(buildSimulationConfig({ ...row, settings: { ...baseParams, mapToMni: true } }, baseParams)).toMatchObject({ map_to_vol: false, map_to_mni: false });
    expect(buildSimulationConfig({ ...row, settings: baseParams }, baseParams).map_to_mni).toBe(false);
    expect(buildSimulationConfig(row, baseParams).map_to_fsavg).toBe(false);
    expect(buildSimulationConfig({ ...row, settings: { ...baseParams, mapToFsavg: true } }, baseParams).map_to_fsavg).toBe(true);
    expect(buildSimulationConfig({ ...row, settings: baseParams }, baseParams).map_to_fsavg).toBe(false);
  });

  it("a montage-source (net mode, uni-polar) row builds a valid SimulationConfig", async () => {
    const row: SelectedRow = {
      id: "montage:GSN-HydroCel-185:uni_polar:F3_F4:ernie",
      subjectId: "ernie",
      source: "montage",
      kind: "uni_polar",
      eegNet: "GSN-HydroCel-185",
      name: "F3_F4",
      pairs: [["E24", "E124"], ["E67", "E77"]],
      currents: "1.0,1.0",
    };
    const config = buildSimulationConfig(row, baseParams);
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
    // The schema has no pair-count rule; SimulationConfig does (2, or an even count from 4).
    expect(isRunnableRow(row)).toBe(true);
    expect(isRunnableRow({ ...row, pairs: [["E24", "E124"]] })).toBe(false);
  });

  it("a montage-source (multi-polar / mTI) row builds a valid SimulationConfig", async () => {
    const row: SelectedRow = {
      id: "montage:GSN-HydroCel-185:multi_polar:mTI_F3F4_P3P4:ernie",
      subjectId: "ernie",
      source: "montage",
      kind: "multi_polar",
      eegNet: "GSN-HydroCel-185",
      name: "mTI_F3F4_P3P4",
      pairs: [
        ["E24", "E124"],
        ["E67", "E77"],
      ],
      currents: "1.0,1.0,1.0,1.0",
    };
    const config = buildSimulationConfig(row, { ...baseParams, outputFields: ["TI_max", "hf_peak"] });
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
  });

  it("a flex-search-source row (mapped labels) builds a valid SimulationConfig", async () => {
    const row: SelectedRow = {
      id: "flex:ernie:flex_Thalamus_20260810_101500",
      subjectId: "ernie",
      source: "flex",
      eegNet: "GSN-HydroCel-185",
      name: "flex_Thalamus_20260810_101500",
      pairs: [
        ["E37", "E87"],
        ["E12", "E102"],
      ],
      currents: "1.0,1.0,1.0,1.0",
    };
    const config = buildSimulationConfig(row, baseParams);
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
  });

  it("a flex-search-source row with no net (free XYZ) builds a valid flex_free SimulationConfig", async () => {
    const row: SelectedRow = {
      id: "flex:ernie:flex_Thalamus_20260810_101500",
      subjectId: "ernie",
      source: "flex",
      name: "flex_Thalamus_20260810_101500",
      xyzPairs: [
        [
          [81.0, 13.3, 38.1],
          [-74.4, 43.7, 6.1],
        ],
        [
          [-77.2, 11.8, 3.9],
          [80.8, 14.2, 3.8],
        ],
      ],
      currents: "1.0,1.0",
    };
    const config = buildSimulationConfig(row, baseParams);
    expect((config.montages as { mode: string }[])[0]?.mode).toBe("flex_free");
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
  });

  it("a free-hand-source row (xyz pairs) builds a valid SimulationConfig", async () => {
    const row: SelectedRow = {
      id: "freehand:ernie:custom_4electrode",
      subjectId: "ernie",
      source: "freehand",
      name: "custom_4electrode",
      xyzPairs: [
        [
          [-68.1, -12.3, 22.5],
          [-55.4, 24.7, -8.1],
        ],
        [
          [70.2, -10.9, 20.4],
          [52.6, 26.1, -7.3],
        ],
      ],
      currents: "1.0,1.0",
    };
    const config = buildSimulationConfig(row, baseParams);
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
  });

  it("a single typed current is channel 1's; channel 2 shows and sends the default 1.0 mA", () => {
    const row: SelectedRow = {
      id: "montage:GSN-HydroCel-185:uni_polar:F3_F4:ernie",
      subjectId: "ernie",
      source: "montage",
      kind: "uni_polar",
      eegNet: "GSN-HydroCel-185",
      name: "F3_F4",
      pairs: [["E24", "E124"], ["E67", "E77"]],
      currents: "2.0",
    };
    // The old wire broadcast "2.0" to [2, 2] while the row's two inputs showed 2.0 and 1.0: what
    // runs is now what the inputs show (MontageManager's currentValues).
    const config = buildSimulationConfig(row, baseParams);
    expect(config.intensities).toEqual([2, 1]);
  });

  it("custom tissue conductivity overrides are forwarded under tissue_conductivities", () => {
    const row: SelectedRow = {
      id: "montage:GSN-HydroCel-185:uni_polar:F3_F4:ernie",
      subjectId: "ernie",
      source: "montage",
      kind: "uni_polar",
      eegNet: "GSN-HydroCel-185",
      name: "F3_F4",
      pairs: [["E24", "E124"], ["E67", "E77"]],
      currents: "1.0,1.0",
    };
    const config = buildSimulationConfig(row, { ...baseParams, customConductivities: { 2: 0.3 } });
    expect(config.tissue_conductivities).toEqual({ 2: 0.3 });
  });

  // SimulationConfig.carrier_only (tit/sim/config.py): ΔF = 0 has no envelope, so the server
  // rejects any output field but hf_peak/hf_rms/hf_power_density and any montage that is not 2-pair TI.
  const tiRow: SelectedRow = {
    id: "carrier",
    subjectId: "ernie",
    source: "montage",
    kind: "uni_polar",
    eegNet: "GSN-HydroCel-185",
    name: "F3_F4",
    pairs: [
      ["E24", "E124"],
      ["E67", "E77"],
    ],
    currents: "1.0,1.0",
  };

  it("a carrier-only TI job sends the flag and only the carrier fields, and validates", async () => {
    const config = buildSimulationConfig(tiRow, { ...baseParams, carrierOnly: true, outputFields: ["TI_max", "TI_avg", "hf_rms"] });
    expect(config.carrier_only).toBe(true);
    expect(config.output_fields).toEqual(["hf_rms"]);
    expect(await validate("SimulationConfig", config)).toMatchObject({ valid: true, errors: {} });
  });

  it("a carrier-only job with no carrier field ticked computes hf_peak and hf_rms", () => {
    const config = buildSimulationConfig(tiRow, { ...baseParams, carrierOnly: true, outputFields: ["TI_max"] });
    expect(config.output_fields).toEqual(["hf_peak", "hf_rms"]);
  });

  it("an ordinary job omits carrier_only, so an older server sees the previous body", () => {
    expect(buildSimulationConfig(tiRow, baseParams)).not.toHaveProperty("carrier_only");
    expect(buildSimulationConfig(tiRow, { ...baseParams, carrierOnly: false })).not.toHaveProperty("carrier_only");
  });

  it("an mTI job is never carrier-only, even with the setting seeded from a TI job", () => {
    const mti: SelectedRow = {
      ...tiRow,
      kind: "multi_polar",
      pairs: [...tiRow.pairs!, ["E36", "E104"], ["E58", "E96"]],
      currents: "1.0,1.0,1.0,1.0",
    };
    expect(carrierOnlyAllowed(mti)).toBe(false);
    expect(carrierOnlyAllowed({ ...mti, kind: undefined })).toBe(false);
    expect(carrierOnlyAllowed(tiRow)).toBe(true);
    const config = buildSimulationConfig(mti, { ...baseParams, carrierOnly: true, outputFields: ["TI_max", "hf_peak"] });
    expect(config).not.toHaveProperty("carrier_only");
    expect(config.output_fields).toEqual(["TI_max", "hf_peak"]);
  });

  it("TI_mix is sent for a TI job when ticked and dropped for an mTI job (2-channel only)", async () => {
    // Off by default: the page defaults do not tick it.
    expect(defaultJobSettings().outputFields).not.toContain("TI_mix");
    const ti = buildSimulationConfig(tiRow, { ...baseParams, outputFields: ["TI_max", "TI_mix"] });
    expect(ti.output_fields).toEqual(["TI_max", "TI_mix"]);
    expect(await validate("SimulationConfig", ti)).toMatchObject({ valid: true, errors: {} });
    const mti: SelectedRow = { ...tiRow, kind: "multi_polar", pairs: [...tiRow.pairs!, ["E36", "E104"], ["E58", "E96"]], currents: "1.0,1.0,1.0,1.0" };
    expect(buildSimulationConfig(mti, { ...baseParams, outputFields: ["TI_max", "TI_mix"] }).output_fields).toEqual(["TI_max"]);
  });
});

/*
 * 2026-09-06 jobs rework: the page-level Subjects table is gone — the ROW owns the subject
 * (maintainer: "within a job users could manipulate the subject, the mode, the montage, the
 * current intensities"). What is left to test here is the readiness verdict the row's own Subject
 * cell renders, and the sentence the Jobs section prints.
 */
describe("the Simulator's job rows own their subject", () => {
  const subjects = [
    { id: "ernie", has_m2m: true },
    { id: "101", has_m2m: false },
  ] as Parameters<typeof jobSubjectsFrom>[0];

  it("a subject with no head model is listed with its reason rather than dropped", () => {
    expect(jobSubjectsFrom(subjects)).toEqual([
      { id: "ernie", blockedReason: undefined },
      { id: "101", blockedReason: "no head model (m2m)" },
    ]);
  });

  it("nothing is blocked when the project has no m2m subject at all (nothing to compare against)", () => {
    const none = [{ id: "ernie", has_m2m: false }] as Parameters<typeof jobSubjectsFrom>[0];
    expect(jobSubjectsFrom(none)[0]?.blockedReason).toBeUndefined();
  });

  it("isRunnableRow gates the plan: a half-filled row is shown but never planned", () => {
    expect(isRunnableRow(emptyRow("ernie"))).toBe(false);
    expect(isRunnableRow({ ...emptyRow("ernie"), name: "F3_F4" })).toBe(false);
    expect(isRunnableRow({ ...emptyRow(""), name: "F3_F4", pairs: [["E1", "E2"]] })).toBe(false);
    expect(isRunnableRow({ ...emptyRow("ernie"), name: "F3_F4", pairs: [["E1", "E2"], ["E3", "E4"]] })).toBe(true);
    // A flex/free-hand row is resolved by its XYZ pairs instead — two pairs, as for a label montage.
    const xyz: SelectedRow["xyzPairs"] = [[[60, 10, 40], [-60, 10, 40]], [[0, 70, 30], [0, -70, 30]]];
    expect(isRunnableRow({ ...emptyRow("ernie", "flex"), name: "run", xyzPairs: xyz })).toBe(true);
    expect(isRunnableRow({ ...emptyRow("ernie", "flex"), name: "run", xyzPairs: xyz!.slice(0, 1) })).toBe(false);
  });

  it("the Jobs summary counts complete jobs, their subjects, and what is still being filled in", () => {
    const done = (subject: string): SelectedRow => ({
      ...emptyRow(subject),
      name: "F3_F4",
      pairs: [["E1", "E2"], ["E3", "E4"]],
    });
    expect(jobsSummary([])).toBe("no jobs yet");
    expect(jobsSummary([emptyRow("ernie")])).toBe("no complete job · 1 incomplete");
    expect(jobsSummary([done("ernie")])).toBe("1 job · 1 subject");
    expect(jobsSummary([done("ernie"), done("101")])).toBe("2 jobs · 2 subjects");
    expect(jobsSummary([done("ernie"), done("ernie"), emptyRow("101")])).toBe("2 jobs · 1 subject · 1 incomplete");
  });

  it("the primary's label counts the jobs the table holds, not the subjects", () => {
    expect(runLabelFor(1)).toBe("Run simulation");
    expect(runLabelFor(4)).toBe("Run 4 simulations");
  });
});


// The montage table's own derivations: the net and the montage are columns of the table, and
// everything else in the row — the polarity chip, the pairs cell, how many current fields there
// are — follows from the montage rather than from a control the user has to set.
describe("montage table derivations", () => {
  it("infers a new montage's polarity from its pair count: 2 pairs is TI, more is mTI", () => {
    expect(inferMontageKind(2)).toBe("uni_polar");
    expect(inferMontageKind(4)).toBe("multi_polar");
    expect(inferMontageKind(6)).toBe("multi_polar");
    // Degenerate counts still resolve (the editor refuses to save them separately).
    expect(inferMontageKind(1)).toBe("uni_polar");
    expect(inferMontageKind(3)).toBe("multi_polar");
  });

  it("saves only a pair count the server accepts: 2, or an even count from 4", () => {
    // `tit.constants.is_valid_pair_count`. The editor's old `n === 2 || n >= 4` let a 5-pair
    // montage save, which the server then refused ("Expected an even number of electrode pairs").
    expect(Array.from({ length: 11 }, (_, n) => n).filter(isValidPairCount)).toEqual([2, 4, 6, 8, 10]);
  });

  it("caps mTI at 12 channels (24 electrodes), as the server's MAX_MTI_CHANNELS does", () => {
    // The maintainer's limit, 2026-11-02: 12 is the largest montage, 13 is odd, 14 is over the cap.
    expect([12, 13, 14, 26].filter(isValidPairCount)).toEqual([12]);
  });

  it("labels the polarity as the chip does", () => {
    expect(polarityLabel("uni_polar")).toBe("TI");
    expect(polarityLabel("multi_polar")).toBe("mTI");
  });

  it("takes 2 currents for a uni-polar montage and one per pair for a multi-polar one", () => {
    expect(currentsCount("uni_polar", 2)).toBe(2);
    expect(currentsCount("multi_polar", 4)).toBe(4);
    expect(defaultCurrentsFor("uni_polar", 2)).toBe("1.0,1.0");
    expect(defaultCurrentsFor("multi_polar", 4)).toBe("1.0,1.0,1.0,1.0");
  });

  it("normalises a row's currents to the count its polarity requires", () => {
    expect(currentValues("1.0,2.0", 2)).toEqual([1, 2]);
    expect(currentValues("1.0,2.0", 4)).toEqual([1, 2, 1, 1]);
    expect(currentValues("1,2,3,4", 2)).toEqual([1, 2]);
    expect(currentValues("", 2)).toEqual([1, 1]);
  });

  it("round-trips a montage option value, so one name can exist in both buckets of a net", () => {
    expect(montageOptionValue("multi_polar", "mTI:odd")).toBe("multi_polar:mTI:odd");
    expect(parseMontageOptionValue("multi_polar:mTI:odd")).toEqual({ kind: "multi_polar", name: "mTI:odd" });
    expect(parseMontageOptionValue(montageOptionValue("uni_polar", "F3_F4"))).toEqual({ kind: "uni_polar", name: "F3_F4" });
  });
});


// A montage is built in channels — two pairs (four electrodes) at a time — so the form can never
// produce an odd pair count, and the polarity that follows from it is always a legal one
// (`Montage.simulation_mode`: 2, or 4+).
describe("montage pairs come in groups of two", () => {
  it("adds and removes whole channels, never a single pair", () => {
    const pairs = [["A1", "A2"], ["B1", "B2"], ["A3", "A4"], ["B3", "B4"]];
    // Removing any pair of the first channel removes both of them.
    expect(removeGroup(pairs, 0, 2)).toEqual([["A3", "A4"], ["B3", "B4"]]);
    expect(removeGroup(pairs, 1, 2)).toEqual([["A3", "A4"], ["B3", "B4"]]);
    expect(removeGroup(pairs, 2, 2)).toEqual([["A1", "A2"], ["B1", "B2"]]);
    // `step = 1` is the plain per-row remove every other caller gets.
    expect(removeGroup(pairs, 1, 1)).toEqual([["A1", "A2"], ["A3", "A4"], ["B3", "B4"]]);
  });

  it("every reachable pair count is a legal polarity", () => {
    for (const count of [2, 4, 6, 8]) {
      expect(count === 2 || count >= 4).toBe(true);
      expect(inferMontageKind(count)).toBe(count === 2 ? "uni_polar" : "multi_polar");
    }
  });

  it("the four content columns always sum to the container, never below their minimums", () => {
    // The invariant the table's "never scrolls sideways" rests on, at the pane widths the run
    // shape actually produces and at one narrower than every minimum put together.
    for (const container of [608, 560, 900, 300]) {
      const w = resolveColumnWidths(container, {});
      expect(w.actions).toBe(ACTIONS_W);
      expect(w.subject + w.source + w.net + w.montage).toBe(container - ACTIONS_W);
    }
    // A stored drag is honoured as far as the other columns' minimums allow: the content area
    // minus what the other three cannot go below is the widest the net can get, so a 220px drag
    // stops there rather than pushing the table into a sideways scroll.
    const dragged = resolveColumnWidths(608, { net: 220 });
    expect(dragged.net).toBe(608 - ACTIONS_W - 56 - 84 - 156);
    expect(resolveColumnWidths(608, { net: 150 }).net).toBe(150);
    expect(dragged.subject + dragged.source + dragged.net + dragged.montage).toBe(608 - ACTIONS_W);
    // At 1280's default pane no column is below what its longest real value needs: a net name
    // (`GSN-HydroCel-185`, 113px) and a montage or flex-run name (`VAL_lhipp_flex_focality`,
    // 137px), each plus ~36px of select chrome.
    const defaults = resolveColumnWidths(608, {});
    expect(defaults.net).toBeGreaterThanOrEqual(148);
    expect(defaults.montage).toBeGreaterThanOrEqual(168);
  });
});

/**
 * The defect this guards: a flex run's `flex_meta.json` carries no electrodes at all, so the tab's
 * old `manifest.electrodes` read made every row ineligible and the whole "Flex result" mode
 * unclickable. The electrodes come from the run's own files, surfaced by the catalog.
 */
describe("Flex result placements", () => {
  const run = (extra: Partial<FlexRun>): FlexRun =>
    ({
      name: "flex_Thalamus_20260810_101500",
      path: "/p",
      goal: "mean",
      roi: {},
      created: "2026-08-10T10:15:00Z",
      manifest: {},
      artifacts: [],
      ...extra,
    }) as FlexRun;

  it("offers one placement per mapped net, then the free XYZ one", () => {
    const options = placementsFor(
      run({
        mappings: [{ eeg_net: "GSN-HydroCel-185.csv", pairs: [["E1", "E2"], ["E3", "E4"]] }],
        optimized: [
          [
            [1, 2, 3],
            [4, 5, 6],
          ],
        ],
      }),
    );
    expect(options.map((o) => o.value)).toEqual(["GSN-HydroCel-185.csv", OPTIMIZED]);
    expect(options.map((o) => o.pairs)).toEqual([[["E1", "E2"], ["E3", "E4"]], undefined]);
    expect(options.map((o) => o.xyzPairs)).toEqual([undefined, [[[1, 2, 3], [4, 5, 6]]]]);
  });

  it("a run that was never mapped is still selectable through its free positions", () => {
    const options = placementsFor(
      run({
        mappings: [],
        optimized: [
          [
            [1, 2, 3],
            [4, 5, 6],
          ],
        ],
      }),
    );
    expect(options.map((o) => o.value)).toEqual([OPTIMIZED]);
  });

  it("a manifest alone offers nothing — which is exactly what used to disable every row", () => {
    expect(placementsFor(run({ manifest: { goal: "mean", best_score: 0.5 } }))).toEqual([]);
  });
});

/**
 * The Simulator's plan grid is a per-subject *summary* (maintainer, 2026-09-06): three fixed
 * columns — Montage · Flex · Free-hand — rather than one column per selected simulation.
 */
describe("the Simulator's plan columns", () => {
  it("are the three sources, fixed and in order", () => {
    expect(SIM_PLAN_STAGES.map((s) => s.id)).toEqual(["montage", "flex", "freehand"]);
    expect(SIM_PLAN_STAGES.map((s) => s.label)).toEqual(["Montage", "Flex", "Free-hand"]);
  });

  it("maps a merged job index back to the row that planned it", () => {
    // Row 0 (montage) planned 2 jobs, row 1 (flex) 1, row 2 (free-hand) 1 — the concatenation
    // `mergePlanResults` produces.
    const resolved = [
      { data: { jobs: [{}, {}] }, row: { source: "montage" as const } },
      { data: { jobs: [{}] }, row: { source: "flex" as const } },
      { data: { jobs: [{}] }, row: { source: "freehand" as const } },
    ];
    expect([0, 1, 2, 3].map((i) => sourceOfJob(resolved, i))).toEqual(["montage", "montage", "flex", "freehand"]);
  });

  it("falls back to the montage column rather than dropping a job it cannot place", () => {
    expect(sourceOfJob([], 0)).toBe("montage");
  });
});


/**
 * Per-job settings (maintainer, 2026-09-06): the page's three sections are the **defaults for new
 * jobs**, and a row may disagree with them. The rule that matters is which rows a changed default
 * reaches — the ones that never disagreed, and only those.
 */
describe("per-job settings", () => {
  const defaults: JobSettings = defaultJobSettings();
  const row = (over: Partial<SelectedRow> = {}): SelectedRow => ({
    ...emptyRow("ernie"),
    name: "F3_F4",
    kind: "uni_polar",
    eegNet: "GSN-HydroCel-185.csv",
    pairs: [["E1", "E2"], ["E3", "E4"]],
    ...over,
  });
  const params = (s: JobSettings): GlobalParams => s as GlobalParams;

  it("a new row follows the defaults, and is not customised", () => {
    const r = row();
    expect(isCustomised(r)).toBe(false);
    expect(settingsFor(r, defaults)).toEqual(defaults);
  });

  it("a changed default reaches a row that follows it, and not one that does not", () => {
    const following = row();
    const custom = row({ settings: { ...defaults, electrodeShape: "rect", dimensions: [10, 10], gelThickness: 4 } });
    const changed: JobSettings = { ...defaults, gelThickness: 6 };

    expect(settingsFor(following, changed).gelThickness).toBe(6);
    expect(settingsFor(custom, changed).gelThickness).toBe(4);
    // ...and the customised row's config carries ITS values, not the defaults'.
    const built = buildSimulationConfig(custom, params(changed));
    expect(built.electrode_shape).toBe("rect");
    expect(built.electrode_dimensions).toEqual([10, 10]);
    expect(built.gel_thickness).toBe(4);
    expect(buildSimulationConfig(following, params(changed)).gel_thickness).toBe(6);
  });

  it("a row's own output fields and conductivity reach its config", () => {
    const custom = row({ settings: { ...defaults, conductivity: "dir", outputFields: ["TI_avg"], customConductivities: { 2: 0.4 } } });
    const built = buildSimulationConfig(custom, params(defaults));
    expect(built.conductivity).toBe("dir");
    expect(built.output_fields).toEqual(["TI_avg"]);
    expect(built.tissue_conductivities).toEqual({ 2: 0.4 });
  });

  it("reset drops the row's own settings, so it follows the defaults again", () => {
    const custom = row({ settings: { ...defaults, gelThickness: 9 } });
    const reset: SelectedRow = { ...custom, settings: undefined };
    expect(isCustomised(reset)).toBe(false);
    expect(buildSimulationConfig(reset, params({ ...defaults, gelThickness: 7 })).gel_thickness).toBe(7);
  });
});
