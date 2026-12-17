// @vitest-environment jsdom
/**
 * The Ex form's minimum electrode distance (2026-12-17, `ExConfig.min_electrode_distance`).
 *
 * What it pins: the field starts at the schema default 0 (off) and reaches the wire config and
 * back (`buildExConfig` / `exFormFromConfig`); the Electrodes section's input reads its range from
 * `EX_BOUNDS` and the row gate refuses a negative distance in mm; the cost line and the row
 * summary state the unfiltered count as a ceiling until the server plan's count arrives, then
 * that count (the client has no electrode positions, so it cannot filter); a finished run's
 * preview shows the distance only when the run recorded one.
 *
 * Where the numbers come from: the unfiltered counts are hand arithmetic (a pool of 5 is
 * C(5,4) = 5 sets x 3 pairings = 15 montages at the default single 1:1 split); the "server" count
 * is an input the test chooses; the bounds are `EX_BOUNDS`, which is the point. The server's own
 * count is `tests/test_ex_min_electrode_distance.py`.
 *
 * Reproduce: `npx vitest run tests/unit/optimizer-ex-min-distance.test.tsx`.
 */
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { EX_BOUNDS, exCost, exFormReason } from "../../src/renderer/pages/optimizer/cost";
import { ExElectrodesSection } from "../../src/renderer/pages/optimizer/ExSections";
import { buildExConfig, defaultExFormState, exTargets, type ExFormState } from "../../src/renderer/pages/optimizer/exConfig";
import { exFormFromConfig } from "../../src/renderer/pages/optimizer/planStep";
import { emptyOptimizerRow, optimizerMethodSummary } from "../../src/renderer/pages/optimizer/rows";
import { parseExRunConfig } from "../../src/renderer/pages/results/preview/ex";

const POOL5 = ["E1", "E2", "E3", "E4", "E5"];
const pool = (patch: Partial<ExFormState> = {}): ExFormState => ({ ...defaultExFormState(), electrodeMode: "all", pool: POOL5, ...patch });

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
    expect(exCost(pool(), 6).line).toBe("5 electrodes · 15 montages · 1 current split · 15 iterations");
  });

  it("says the count is a ceiling until the plan's count arrives", () => {
    const cost = exCost(pool({ minElectrodeDistance: 30 }));
    expect(cost.combinations).toBe(15);
    expect(cost.line).toBe("5 electrodes · 15 montages before the 30 mm distance filter · 1 current split · 15 iterations");
  });

  it("states the plan's count once it arrives", () => {
    const cost = exCost(pool({ minElectrodeDistance: 30 }), 6);
    expect([cost.montages, cost.combinations]).toEqual([6, 6]);
    expect(cost.line).toBe("5 electrodes · 6 montages ≥ 30 mm apart · 1 current split · 6 iterations");
  });

  it("puts the same words in the row summary", () => {
    const row = emptyOptimizerRow({ subjectId: "101", method: "ex", ex: pool({ minElectrodeDistance: 30 }) });
    expect(optimizerMethodSummary(row)).toContain("15 montages before the 30 mm distance filter");
    expect(optimizerMethodSummary(row, 6)).toContain("6 montages ≥ 30 mm apart · 1 current split · 6 iterations");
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

  function render(form: ExFormState, searchCount?: number) {
    act(() => root.render(<ExElectrodesSection form={form} onChange={() => {}} electrodes={POOL5} searchCount={searchCount} />));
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
  });

  it("shows the plan's count beside the controls", () => {
    render(pool({ minElectrodeDistance: 30 }), 6);
    expect(container.querySelector('[data-testid="optimizer-cost-ex"]')?.textContent).toBe(
      "5 electrodes · 6 montages ≥ 30 mm apart · 1 current split · 6 iterations",
    );
  });
});

describe("a finished run's preview", () => {
  const run = (extra: Record<string, unknown>) =>
    Object.fromEntries(parseExRunConfig(JSON.stringify({ roi_name: "t.csv", electrode_mode: "pool", n_combinations: 6, ...extra }))!.rows.map((r) => [r.label, r.value]));

  it("shows the distance the run skipped montages by", () => {
    expect(run({ min_electrode_distance_mm: 30 })["Min distance"]).toBe("30 mm");
  });

  it("shows none for a run without one", () => {
    expect(run({})["Min distance"]).toBeUndefined();
  });
});
