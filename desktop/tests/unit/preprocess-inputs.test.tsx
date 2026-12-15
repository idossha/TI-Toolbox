// @vitest-environment jsdom
/**
 * Pre-processing's raw-scan choice and deletion list, read from the plan (2026-12-15).
 *
 * What it pins: `resolved.inputs` → the distinct choices per scan (`ses-01 · acq-mprage`), the
 * `bids_filters` a pick writes (its entities, `null` for an entity another choice has and it
 * lacks: the fMRIPrep/QSIPrep `--bids-filter-file` shape), when Run is blocked, that
 * `toSubmitConfig` sends `bids_filters` only once something was chosen, and `preRemovals` naming
 * each removal's step from `resolved.stages`. Expected values are authored from the build contract.
 * Run: `npx vitest run tests/unit/preprocess-inputs.test.tsx`. The page wiring is in
 * `tests/e2e/preprocess-inputs.spec.ts`.
 */
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  InputScans,
  entityLabel,
  inputsBlockedReason,
  needsChoice,
  filterProblems,
  scanOptions,
  type PlanInput,
} from "../../src/renderer/pages/preprocess/InputScans";
import { preRemovals } from "../../src/renderer/pages/preprocess/removals";
import { defaultConfig, toSubmitConfig } from "../../src/renderer/pages/preprocess/index";
import type { PlanResult } from "../../src/renderer/pages/_shared/run";

const cand = (path: string, entities: Record<string, string | number>) => ({ path, entities });
const ERNIE_T1: PlanInput = {
  subject: "ernie",
  scan: "T1w",
  selected: null,
  candidates: [
    cand("a", { subject: "ernie", session: "01", acquisition: "mprage", suffix: "T1w", extension: ".nii.gz", datatype: "anat" }),
    cand("b", { session: "02", acquisition: "mprage" }),
    cand("c", { session: "02" }),
  ],
};
const S101_T1: PlanInput = { subject: "101", scan: "T1w", selected: null, candidates: [cand("d", { session: "01", acquisition: "mprage" }), cand("e", { session: "02" })] };
const PLAIN_T1: PlanInput = { subject: "MNI", scan: "T1w", selected: "f", candidates: [cand("f", {}), cand("g", { run: 2 })] };

describe("scan choices", () => {
  it("labels in BIDS order with short keys, ignoring the entities every candidate shares", () => {
    expect(entityLabel(ERNIE_T1.candidates[0]!.entities)).toBe("ses-01 · acq-mprage");
    expect(entityLabel({ run: 2, session: "01", echo: 1, foo: "x" })).toBe("ses-01 · run-2 · echo-1 · foo-x");
    expect(entityLabel({ subject: "x", suffix: "T1w" })).toBe("plain name");
  });

  it("offers each distinct choice once, across subjects, with null for entities it lacks", () => {
    const options = scanOptions([ERNIE_T1, S101_T1], "T1w");
    expect(options.map((o) => o.label)).toEqual(["ses-01 · acq-mprage", "ses-02 · acq-mprage", "ses-02"]);
    expect(options[2]!.filter).toEqual({ session: "02", acquisition: null });
    expect(options[0]!.filter).toEqual({ session: "01", acquisition: "mprage" });
  });

  it("asks only where a subject has several candidates and none was selected", () => {
    expect(needsChoice([ERNIE_T1, S101_T1, PLAIN_T1], "T1w")).toEqual(["ernie", "101"]);
    expect(needsChoice([PLAIN_T1], "T1w")).toEqual([]);
    expect(inputsBlockedReason([PLAIN_T1])).toBeNull();
    expect(inputsBlockedReason(undefined)).toBeNull();
    expect(inputsBlockedReason([ERNIE_T1, { ...ERNIE_T1, scan: "T2w" }])).toBe("Choose which T1w and T2w to use under Input scans.");
  });
});

describe("a chosen scan that fails", () => {
  const WARN = 'sub-101: no T2w image matches bids_filters.t2w {"session": "02"}; the subject has sub-101/ses-01/anat/sub-101_ses-01_T2w.nii.gz.';
  // 101 has one T2w, which the filter excludes; ernie's matches.
  const T2: PlanInput[] = [
    { subject: "ernie", scan: "T2w", selected: "x", candidates: [cand("x", { session: "02" }), cand("y", { session: "01" })] },
    { subject: "101", scan: "T2w", selected: null, candidates: [cand("z", { session: "01" })] },
  ];
  const filters = { t2w: { session: "02" } };
  it("blocks Run with the server's sentence, even for a subject with a single candidate", () => {
    expect(filterProblems(T2, "T2w", filters, [WARN])).toEqual([WARN]);
    expect(inputsBlockedReason(T2, [WARN], filters)).toBe(WARN);
  });
  it("names the subject when the server sent no sentence, and ignores subjects with no scan at all", () => {
    const none: PlanInput = { subject: "MNI", scan: "T2w", selected: null, candidates: [] };
    expect(filterProblems([...T2, none], "T2w", filters, [])).toEqual(["sub-101: no T2w image matches the chosen scan."]);
  });
  it("a set filter is not a choice still to make", () => {
    expect(needsChoice([ERNIE_T1], "T1w", { t1w: { session: "01" } })).toEqual([]);
    expect(filterProblems(T2, "T2w", {}, [WARN])).toEqual([]);
  });
});

describe("InputScans", () => {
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

  it("shows nothing when every scan is unambiguous and nothing was chosen", () => {
    act(() => root.render(<InputScans inputs={[PLAIN_T1]} filters={{}} onChange={() => {}} />));
    expect(container.innerHTML).toBe("");
  });

  it("keeps a chosen scan on screen, with Clear, after the choice resolved every subject", () => {
    const onChange = vi.fn();
    const chosen = { t1w: { session: "02", acquisition: null } };
    // The server now selects for every subject; the row must not vanish with the ambiguity.
    const resolved = [{ ...ERNIE_T1, selected: "c" }];
    act(() => root.render(<InputScans inputs={resolved} filters={chosen} onChange={onChange} />));
    expect(container.querySelector('[aria-label="T1w scan"]')?.textContent).toContain("ses-02");
    act(() => (container.querySelector('[data-testid="input-scans-clear-t1w"]') as HTMLButtonElement).click());
    expect(onChange).toHaveBeenCalledExactlyOnceWith({});
  });

  it("shows the server's sentence under the row whose choice fails", () => {
    const warn = "sub-101: no T1w image matches bids_filters.t1w {}; the subject has d, e.";
    act(() => root.render(<InputScans inputs={[S101_T1]} warnings={[warn]} filters={{ t1w: { session: "03" } }} onChange={() => {}} />));
    expect(container.textContent).toContain(warn);
  });

  it("shows a stored choice no current subject offers, so it can still be cleared", () => {
    act(() => root.render(<InputScans inputs={[]} filters={{ t2w: { run: 3 } }} onChange={() => {}} />));
    expect(container.querySelector('[aria-label="T2w scan"]')?.textContent).toContain("run-3");
    expect(container.querySelector('[aria-label="T1w scan"]')).toBeNull();
  });
});

describe("toSubmitConfig bids_filters", () => {
  it("sends no filter until a scan was chosen, then the filters as picked", () => {
    expect(toSubmitConfig(defaultConfig(), ["ernie"], "skip").bids_filters ?? null).toBeNull();
    const filters = { t1w: { session: "02", acquisition: null } };
    expect(toSubmitConfig({ ...defaultConfig(), bids_filters: filters }, ["ernie"], "skip").bids_filters).toEqual(filters);
  });
});

describe("preRemovals", () => {
  const job = (subject: string, removes: { path: string; contains: string[] }[], keeps: string[] = []) =>
    ({ kind: "pre" as const, subject, output_dir: "", exists: removes.length > 0, will_overwrite: false, removes, keeps });
  it("names each removal's step from resolved.stages and notes conversion's swap", () => {
    const plan = {
      jobs: [job("ernie", [{ path: "sub-ernie/anat/sub-ernie_T1w.nii.gz", contains: [] }], ["sub-ernie/anat/sub-ernie_T2w.nii.gz"]), job("ernie", [{ path: "m", contains: ["ROIs/ (3 files)"] }]), job("ernie", [])],
      lock_conflicts: [],
      cost: { cpus: 1, mem_gb: 1 },
      warnings: [],
      resolved: { stages: [{ tags: ["G1"] }, { tags: ["G2a"] }, { tags: ["G2b"] }] },
    } satisfies PlanResult;
    expect(preRemovals(plan)).toEqual({
      removes: [
        { subject: "ernie", step: "Convert DICOM to NIfTI", path: "sub-ernie/anat/sub-ernie_T1w.nii.gz", contains: [], note: "replaced once the new file is written" },
        { subject: "ernie", step: "SimNIBS charm", path: "m", contains: ["ROIs/ (3 files)"], note: undefined },
      ],
      keeps: ["sub-ernie/anat/sub-ernie_T2w.nii.gz"],
    });
  });
});
