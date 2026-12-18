// @vitest-environment jsdom
/**
 * The Ex form's minimum electrode distance (2026-12-17, `ExConfig.min_electrode_distance`).
 *
 * What it pins: the field starts at the schema default 0 (off) and reaches the wire config and
 * back (`buildExConfig` / `exFormFromConfig`); the Electrodes section's input reads its range from
 * `EX_BOUNDS`, shows the bound inline and the row gate refuses a negative distance in mm; the cost
 * line and the row summary say what the server plan said (`ExPlanCount`): the unfiltered count as
 * a ceiling ("before the … filter", "at most … iterations") while the plan is pending, while the
 * row has nothing to plan (and why), and when the plan could not apply the distance (with its
 * warning); the plan's refusal or zero-montage sentence instead of a count; the filtered count only
 * when the plan applied the distance, with the montages derived from the plan's own split count;
 * a finished run's preview shows the distance only when it was on, labelled as Flex's is.
 *
 * Where the numbers come from: the unfiltered counts are hand arithmetic (a pool of 5 is
 * C(5,4) = 5 sets x 3 pairings = 15 montages at the default single 1:1 split; 2 mA in 0.2 mA steps
 * with a 1.4 mA limit is the 5 splits 1.4/0.6 .. 0.6/1.4, its own mirror); the "server" answers
 * are inputs the test chooses; the bounds are `EX_BOUNDS`, which is the point. The server's own
 * count is `tests/test_ex_min_electrode_distance.py`; the page's wiring of the plan into these is
 * `optimizer-ex-min-distance-wiring.test.tsx`.
 *
 * Reproduce: `npx vitest run tests/unit/optimizer-ex-min-distance.test.tsx`.
 */
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { EX_BOUNDS, exCost, exFormReason, exPlanSentence, type ExPlanCount } from "../../src/renderer/pages/optimizer/cost";
import { ExElectrodesSection } from "../../src/renderer/pages/optimizer/ExSections";
import { buildExConfig, defaultExFormState, exTargets, type ExFormState } from "../../src/renderer/pages/optimizer/exConfig";
import { exFormFromConfig } from "../../src/renderer/pages/optimizer/planStep";
import { emptyOptimizerRow, optimizerMethodSummary } from "../../src/renderer/pages/optimizer/rows";
import { parseExRunConfig } from "../../src/renderer/pages/results/preview/ex";

const POOL5 = ["E1", "E2", "E3", "E4", "E5"];
const pool = (patch: Partial<ExFormState> = {}): ExFormState => ({ ...defaultExFormState(), electrodeMode: "all", pool: POOL5, ...patch });
const counted = (combinations: number, applied: boolean, warnings: string[] = [], ratios = 1): ExPlanCount => ({ state: "counted", combinations, ratios, applied, warnings });
const UNFILTERED = "5 electrodes · 15 montages before the 30 mm distance filter · 1 current split · at most 15 iterations";
const ZERO = "ex-search has no candidate montages to evaluate: min_electrode_distance=90 mm removes every montage";

describe("the form state and the wire", () => {
  it("starts off, at the schema default", () => {
    expect(defaultExFormState().minElectrodeDistance).toBe(0);
  });

  it("reaches ExConfig.min_electrode_distance and comes back from it", () => {
    const [target] = exTargets({ mode: "saved", selected: ["a"], combine: false, radius: 3, space: "subject" }, () => undefined);
    const config = buildExConfig("101", "/x.hdf5", pool({ minElectrodeDistance: 30 }), target!, "run") as Record<string, unknown>;
    expect(config.min_electrode_distance).toBe(30);
    expect(exFormFromConfig(config).minElectrodeDistance).toBe(30);
    // An agent's plan without the key starts the form off.
    const older = { ...config };
    delete older.min_electrode_distance;
    expect(exFormFromConfig(older).minElectrodeDistance).toBe(0);
  });

  it("refuses a negative distance in the row gate, naming mm", () => {
    expect(exFormReason(pool({ minElectrodeDistance: -1 }))).toBe("Min distance must be between 0 and 300 mm.");
    expect(exFormReason(pool({ minElectrodeDistance: 0 }))).toBeNull();
    expect(exFormReason(pool({ minElectrodeDistance: 30 }))).toBeNull();
  });
});

describe("the count", () => {
  it("is unchanged when the distance is off, whatever the plan says", () => {
    expect(exCost(pool(), counted(6, true)).line).toBe("5 electrodes · 15 montages · 1 current split · 15 iterations");
    expect(exCost(pool(), { state: "failed", message: "boom" }).line).toBe("5 electrodes · 15 montages · 1 current split · 15 iterations");
  });

  it("is a ceiling, said to be one, until the plan has applied the distance", () => {
    const cost = exCost(pool({ minElectrodeDistance: 30 }), { state: "pending" });
    expect([cost.combinations, cost.ceiling]).toEqual([15, true]);
    expect(cost.line).toBe(UNFILTERED);
    expect(exCost(pool({ minElectrodeDistance: 30 })).line).toBe(UNFILTERED);
  });

  it("says when it will be counted on a row with nothing to plan yet", () => {
    expect(exCost(pool({ minElectrodeDistance: 30 }), { state: "unplannable" }).line).toBe(`${UNFILTERED}; counted once the job has a target and leadfield`);
  });

  it("keeps the unfiltered wording, with the plan's warning, when the plan could not apply the distance", () => {
    const warning = "search-space count ignores min_electrode_distance=30 mm (…); this is an upper bound";
    expect(exCost(pool({ minElectrodeDistance: 30 }), counted(15, false, [warning])).line).toBe(`${UNFILTERED}; ${warning}`);
  });

  it("states the plan's count once it has applied the distance", () => {
    const cost = exCost(pool({ minElectrodeDistance: 30 }), counted(6, true));
    expect([cost.montages, cost.combinations, cost.ceiling]).toEqual([6, 6, false]);
    expect(cost.line).toBe("5 electrodes · 6 montages ≥ 30 mm apart · 1 current split · 6 iterations");
  });

  it("derives the montages of a channel-limit sweep from the plan's split count", () => {
    const sweep = pool({ minElectrodeDistance: 30, totalCurrent: 2, currentStep: 0.2, channelLimit: 1.4 });
    expect(exCost(sweep).line).toBe("5 electrodes · 15 montages before the 30 mm distance filter · 5 current splits · at most 75 iterations");
    expect(exCost(sweep, counted(30, true, [], 5)).line).toBe("5 electrodes · 6 montages ≥ 30 mm apart · 5 current splits · 30 iterations");
    // The server's n_current_ratios, not the client's own count, divides its n_combinations.
    expect(exCost(sweep, counted(30, true, [], 6)).montages).toBe(5);
  });

  it("gives the server's sentence instead of a count when the plan refused or left nothing", () => {
    expect(exCost(pool({ minElectrodeDistance: 30 }), { state: "failed", message: "Leadfield is bad." }).line).toBe("Leadfield is bad.");
    expect(exCost(pool({ minElectrodeDistance: 90 }), counted(0, true, [ZERO])).line).toBe(ZERO);
    expect(exPlanSentence(counted(0, true, [ZERO]))).toBe(ZERO);
    // Zero without the distance applied is not the distance's doing: no sentence from it.
    expect(exPlanSentence(counted(0, false))).toBeNull();
    expect(exPlanSentence(counted(6, true))).toBeNull();
  });

  it("puts the same words in the row summary", () => {
    const row = emptyOptimizerRow({ subjectId: "101", method: "ex", ex: pool({ minElectrodeDistance: 30 }) });
    expect(optimizerMethodSummary(row)).toContain("15 montages before the 30 mm distance filter · 1 current split · at most 15 iterations");
    expect(optimizerMethodSummary(row, counted(6, true))).toContain("6 montages ≥ 30 mm apart · 1 current split · 6 iterations");
  });
});

describe("the Electrodes section", () => {
  let container: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });
  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  function render(form: ExFormState, plan?: ExPlanCount) {
    act(() => root.render(<ExElectrodesSection form={form} onChange={() => {}} electrodes={POOL5} plan={plan} />));
  }

  function minDistance(): HTMLInputElement {
    const field = [...container.querySelectorAll<HTMLElement>(".field")].find((f) => f.querySelector("label")?.textContent?.trim() === EX_BOUNDS.minElectrodeDistance.label);
    const input = field?.querySelector<HTMLInputElement>('input[type="number"]');
    if (!input) throw new Error("no Min distance input");
    return input;
  }

  it("has a Min distance input in mm with the table's range", () => {
    render(pool());
    const input = minDistance();
    expect(input.getAttribute("min")).toBe(String(EX_BOUNDS.minElectrodeDistance.min));
    expect(input.getAttribute("max")).toBe(String(EX_BOUNDS.minElectrodeDistance.max));
    expect(input.closest(".field")?.textContent).toContain("mm");
  });

  it.each([
    [0, false],
    [30, false],
    [-1, true],
    [301, true],
  ] as const)("marks %s mm invalid: %s", (mm, invalid) => {
    render(pool({ minElectrodeDistance: mm }));
    expect(minDistance().classList.contains("control-error")).toBe(invalid);
    // The bound in words under the field, as Flex's Min distance shows it.
    const error = minDistance().closest(".field")?.querySelector(".field-error")?.textContent;
    expect(error).toBe(invalid ? "Min distance must be between 0 and 300 mm." : undefined);
  });

  it("shows the plan's count beside the controls", () => {
    render(pool({ minElectrodeDistance: 30 }), counted(6, true));
    expect(container.querySelector('[data-testid="optimizer-cost-ex"]')?.textContent).toBe(
      "5 electrodes · 6 montages ≥ 30 mm apart · 1 current split · 6 iterations",
    );
  });
});

describe("a finished run's preview", () => {
  const run = (extra: Record<string, unknown>) =>
    Object.fromEntries(parseExRunConfig(JSON.stringify({ roi_name: "t.csv", electrode_mode: "pool", n_combinations: 6, ...extra }))!.rows.map((r) => [r.label, r.value]));

  it("shows the distance the run skipped montages by, labelled as Flex's", () => {
    expect(run({ min_electrode_distance_mm: 30 })["Min. distance"]).toBe("30 mm");
  });

  it("shows none for a run with it off, or from before the setting", () => {
    expect(run({ min_electrode_distance_mm: 0 })["Min. distance"]).toBeUndefined();
    expect(run({})["Min. distance"]).toBeUndefined();
  });
});
