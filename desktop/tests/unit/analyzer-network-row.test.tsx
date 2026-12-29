// @vitest-environment jsdom
/**
 * An Analyzer row's network target when the row, not the form, changes: "Strongest here" follows the
 * row's simulation or is cleared with the reason, and a choice that cannot run is named as what it
 * is, with Done shut on it.
 *
 * The ranking is authored here; which connection each simulation puts first is read off it by hand.
 *
 * Run: npx vitest run tests/unit/analyzer-network-row.test.tsx
 */
import React, { act, useState } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, expect, it, vi } from "vitest";
import { analyzerTargetLabel, AnalyzerJobRows, emptyAnalyzerRow, incompleteTargetReason, isAnalyzerTargetComplete, type AnalyzerRow } from "../../src/renderer/pages/analyzer/JobRows";
import { emptyRoi, type NetworkRoiValue } from "../../src/renderer/pages/_shared/roi/types";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const WHY = "The connections of M3 cannot be ordered: the whole tractogram has not been measured in this simulation.";
const answers = vi.hoisted(() => new Map<string, { resolve: (rows: unknown[]) => void; reject: (error: Error) => void }>());
const toast = vi.hoisted(() => ({ notify: { info: vi.fn() } }));
vi.mock("../../src/renderer/ui/Toast", () => toast);
vi.mock("../../src/renderer/pages/_shared/roi/tract", async (original) => ({
  ...(await original<object>()),
  getTractConnections: (_subject: string, simulation: string) => new Promise((resolve, reject) => answers.set(simulation, { resolve, reject })),
  getTractManifest: (subject: string) => new Promise((resolve, reject) => answers.set(subject, { resolve: () => resolve({ available: true }), reject })),
  getTractEdges: async () => [{ edge_id: 0, region_a: "x", region_b: "t", n: 50, share: 1 }],
}));
vi.mock("../../src/renderer/pages/analyzer/AnalyzerSettings", () => ({ AnalyzerSettings: () => null }));
// Radix's select needs a layout; the choice it reports is all this test is about.
vi.mock("../../src/renderer/ui/Select", () => ({
  Select: ({ value, onValueChange, options, ...rest }: { value?: string; onValueChange: (v: string) => void; options: { value: string }[]; "aria-label"?: string }) => (
    <select aria-label={rest["aria-label"]} value={value ?? ""} onChange={(e) => onValueChange(e.target.value)}>
      <option value="" />
      {options.map((o) => <option key={o.value}>{o.value}</option>)}
    </select>
  ),
}));
vi.mock("../../src/renderer/ui/SelectionList", async (original) => ({
  ...(await original<object>()),
  SelectionPicker: ({ value, onChange, items, label }: { value: string[]; onChange: (v: string[]) => void; items: { id: string }[]; label: string }) => (
    <select aria-label={label} value={value[0] ?? ""} onChange={(e) => onChange([e.target.value])}>
      <option value="" />
      {items.map((i) => <option key={i.id}>{i.id}</option>)}
    </select>
  ),
}));

const ranked = (first: string) => [first, first === "x" ? "y" : "x"].map((region_a, i) => ({ region_a, region_b: "t", n: 50, ti_max_mean: 1 - i, ti_along_mean: 0, ti_avg_mean: 0, align_index: 0 }));
const network = (patch: Partial<NetworkRoiValue> = {}): NetworkRoiValue => ({ ...(emptyRoi("network") as NetworkRoiValue), how: "strongest", metric: "ti_max_mean", topN: 1, seeds: ["x", "t"], pairs: [["x", "t"]], name: "top_1_by_ti_max_mean", ...patch });

let unmount = () => {};
afterEach(() => {
  unmount();
  answers.clear();
  vi.clearAllMocks();
});

function open(roi: NetworkRoiValue) {
  const seen: { rows: AnalyzerRow[] } = { rows: [emptyAnalyzerRow({ subjectId: "S1", simulation: "M1", roi })] };
  const Table = () => {
    const [rows, setRows] = useState(seen.rows);
    seen.rows = rows;
    return <AnalyzerJobRows subjects={[{ id: "S1", simulations: ["M1", "M2", "M3"] }, { id: "S2", simulations: ["M1"] }, { id: "S3", simulations: ["M1", "M2"] }]} rows={rows} onRowsChange={setRows} group={false} onGroupChange={() => {}} fieldsFor={() => []} activeRowId={null} onActiveRowChange={() => {}} />;
  };
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  act(() => root.render(<Table />));
  unmount = () => {
    act(() => root.unmount());
    host.remove();
  };
  const choose = (label: string) => (value: string) => act(async () => {
    const select = host.querySelector<HTMLSelectElement>(`select[aria-label="${label}"]`)!;
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  });
  return { host, row: () => seen.rows[0]!, roi: () => seen.rows[0]!.roi as NetworkRoiValue, move: choose("Simulation"), moveSubject: choose("Subject") };
}

it("a top N follows the row to its new simulation, and until that is ranked the row cannot run", async () => {
  const { roi, move } = open(network());
  await move("M2");
  expect(isAnalyzerTargetComplete(roi())).toBe(false);
  await act(async () => answers.get("M2")!.resolve(ranked("y")));
  expect(roi()).toMatchObject({ how: "strongest", pairs: [["y", "t"]], name: "top_1_by_ti_max_mean" });
});

it("one that cannot be ranked there is cleared with the reason", async () => {
  const { roi, move } = open(network());
  await move("M3");
  await act(async () => answers.get("M3")!.reject(new Error(WHY)));
  expect(roi().pairs).toEqual([]);
  expect(toast.notify.info).toHaveBeenCalledWith(`The network top_1_by_ti_max_mean was cleared for M3: ${WHY}`);
});

it("a late answer does not land on a row that has moved on", async () => {
  const { roi, move } = open(network());
  await move("M3");
  await move("M2");
  await act(async () => answers.get("M2")!.resolve(ranked("y")));
  await act(async () => answers.get("M3")!.resolve(ranked("x")));
  expect(roi().pairs).toEqual([["y", "t"]]);
});

// A ranking that gave nothing: `roiForSubject` hands a target with no regions on as the same object.
it.each([
  ["has that simulation too", "S3", "M2"],
  ["has no such simulation", "S2", ""],
])("a late ranking does not land on another subject's row, which %s", async (_what, subject, simulation) => {
  const { row, roi, move, moveSubject } = open(network({ seeds: [], pairs: [] }));
  await move("M2");
  await moveSubject(subject);
  await act(async () => answers.get("M2")!.resolve(ranked("x")));
  expect(row()).toMatchObject({ subjectId: subject, simulation });
  expect(roi().pairs).toEqual([]);
});

it("a subject's own connections land on its row whatever simulation it has by then", async () => {
  const { row, roi, move, moveSubject } = open(network({ how: "connection", metric: undefined, name: "mine" }));
  await moveSubject("S3");
  await move("M2");
  expect(roi().pairs).toEqual([]);
  await act(async () => answers.get("S3")!.resolve([]));
  expect(row()).toMatchObject({ subjectId: "S3", simulation: "M2" });
  expect(roi().pairs).toEqual([["x", "t"]]);
});

it("any other choice is the same network in every simulation", async () => {
  const { roi, move } = open(network({ how: "connection", metric: undefined, name: "mine" }));
  await move("M2");
  expect(roi()).toMatchObject({ name: "mine", pairs: [["x", "t"]] });
  expect(answers.size).toBe(0);
});

it("a network with a name that cannot be used is not called no target", () => {
  const roi = network({ name: "my net!", nameEdited: true });
  expect(analyzerTargetLabel(roi)).toBe("Network · “my net!” · the name cannot be used");
  const reason = incompleteTargetReason(emptyAnalyzerRow({ subjectId: "S1", simulation: "M1", roi }));
  expect(reason).toContain("Use letters, digits, _ and - only.");
  expect(reason).not.toContain("no target");
  expect(incompleteTargetReason(emptyAnalyzerRow({ subjectId: "S1", simulation: "M1", roi: network({ pairs: [], metric: undefined }) }))).toContain("has no target yet");
});

it.each<[string, Partial<NetworkRoiValue>, boolean]>([
  ["a usable network", {}, false],
  ["nothing chosen yet, or being measured", { pairs: [], seeds: [], metric: undefined }, false],
  ["regions, their lines still to be clicked", { how: "connection", metric: undefined, pairs: [] }, false],
  ["a bad name", { name: "my net!" }, true],
  ["the whole tractogram's name", { name: "all" }, true],
  ["regions nothing joins", { how: "region", metric: undefined, pairs: [] }, true],
  ["a ranking nothing is large enough for", { pairs: [], seeds: [] }, true],
])("Done on %s", async (_what, patch, shut) => {
  const { host } = open(network(patch));
  await act(async () => host.querySelector<HTMLButtonElement>('button[aria-label^="Job settings"], button[aria-label^="Edit"]')!.click());
  expect(document.querySelector<HTMLButtonElement>('[data-testid="analysis-target-done"]')!.disabled).toBe(shut);
});
