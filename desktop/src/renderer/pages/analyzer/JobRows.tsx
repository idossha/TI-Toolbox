import { AnalysisFieldSelect } from "./AnalysisFieldSelect";
import { AnalyzerSettings } from "./AnalyzerSettings";
/**
 * The Analyzer's **Jobs table** — one row per analysis job, and the row owns its inputs.
 *
 * Maintainer, 2026-09-06: *"This is also true for the Analyzer — we need a list of jobs in a table
 * that allows users flexibility in what they input to the job."* 2.5.0's analyzer tab was a
 * `Subject × Simulation` pair table with "+ Add Pair" and a "Quick Add" that filled in every
 * subject having a given simulation; group vs single was read off the row count. v3 had replaced
 * it with a page-level Subjects table plus a single Simulation combobox, which cannot express
 * "ernie/Thalamus and 101/Motor" at all.
 *
 * So the row is the pair again, plus every per-job choice that was global and had no business
 * being so — the analysis `Space` (mesh/voxel), the `Field`, and (maintainer, second pass) the
 * **Target**: *"we can modify our analysis input per job"*. The row's Target cell states the
 * target in words and opens the shared `RoiPicker` scoped to that row; the page-level TARGET
 * section is gone, as is the OUTPUT section (Results owns a simulation's existing analyses).
 *
 * Two layout rules the cell obeys, because a target changing must not move a row:
 *
 *  1. the columns are fixed percentages (`<colgroup>`), so a longer target cannot widen a column;
 *  2. the Target cell truncates to one line and carries the full text in `title`.
 *
 * Group mode is a switch over the same rows (`Combine into one group analysis`), living on the
 * table's own footer line beside `+ Add row`: the rows name the cohort, one job is submitted over
 * all of them, and rows that disagree about the simulation, the space, the field **or the target**
 * are refused with the reason on the Run button.
 */
import { useMemo, useState, type Dispatch, type SetStateAction } from "react";
import { Copy, Info, Plus, SlidersHorizontal, Target as TargetIcon, X } from "lucide-react";
import { Button, IconButton } from "../../ui/Button";
import { Dialog, Popover } from "../../ui/Overlay";
import { Switch } from "../../ui/Toggle";
import { Select } from "../../ui/Select";
import { SelectionPicker } from "../../ui/SelectionList";
import { emptyRoi, isRoiComplete, networkNameProblem, type RoiRegion, type RoiValue, type TissueKind } from "../_shared/roi";
import { AUTO_FIELD, rowTargets, type Space } from "./buildConfig";
import { fieldSpec } from "./fields";
import { roiForSubject, type SubjectChangeResult } from "../_shared/roi/subjectChange";
import { networkForSimulation, networkForSubject } from "../_shared/roi/networkCarry";
import { notify } from "../../ui/Toast";
import "./analyzer-page.css";

/**
 * One row of the table = one (subject, simulation, space, field, target) analysis job.
 *
 * `roi` is the row's own target — the same `RoiValue` the shared picker edits, in its cortical,
 * subcortical or spherical mode. `combine` is the picker's "Combine regions into one ROI":
 * checked, the row's regions are one ROI on one config (the config's `region` list); unchecked,
 * each region is its own analysis, which is what 2.5.0's per-sphere rows already did.
 */
export interface AnalyzerRow {
  id: string;
  subjectId: string;
  simulation: string;
  space: Space;
  field: string;
  /**
   * The compartment a **voxel** analysis measures in. It belongs to the row rather than to the page
   * (maintainer, 2026-09-06) and, of the two per-job axes it could sit on, to the row's *space*
   * rather than to its target: `tit/analyzer/analyzer.py` overwrites it with "GM" whenever
   * `space == "mesh"` (`AnalyzerConfig.tissue_type`, "voxel space only"), and it says nothing about
   * the ROI's shape. It lives in the row's **Job settings** dialog under "Space options" (it is a
   * setting, not something a user retypes per run), and line 2 names it only when it is not the
   * default GM — a default that is stated on every row is noise, a departure from it is not.
   */
  tissue: TissueKind;
  roi: RoiValue;
  combine: boolean;
}

/** What the runner accepts for `tissue_type` (`tit/analyzer/config.py`). */
export const TISSUE_OPTIONS = [
  { value: "GM", label: "Gray matter (GM)" },
  { value: "WM", label: "White matter (WM)" },
  { value: "both", label: "GM + WM (both)" },
] as const;

/** The target modes this page offers (`saved` is an ex/mEx target). The analyzer runner measures
 *  all but `network`, which the tract job's assess stage reads along the fibres. */
export const ANALYZER_ROI_MODES = ["cortical", "subcortical", "spherical", "mask", "network"] as const;

/** A network needs its connections and a name here, not the mask an optimizer target does. */
export function isAnalyzerTargetComplete(roi: RoiValue): boolean {
  return roi.mode === "network" ? roi.pairs.length > 0 && networkNameProblem(roi.name) === null : isRoiComplete(roi);
}

/** Why a network that has connections cannot run all the same: its name. */
function namedWrong(roi: RoiValue): string | null {
  return roi.mode === "network" && roi.pairs.length > 0 ? networkNameProblem(roi.name) : null;
}

/** What a row whose target cannot run still needs. */
export function incompleteTargetReason(row: AnalyzerRow): string {
  const problem = namedWrong(row.roi);
  const who = `${row.subjectId} · ${row.simulation}`;
  return problem
    ? `${who} has a network whose name cannot be used. ${problem} The name is in its Job settings, under Advanced.`
    : `${who} has no target yet — open its Target cell to choose one.`;
}

/** Settings chosen that give no network: Done would leave the row with a choice that cannot run. */
function choiceGivesNothing(roi: RoiValue): boolean {
  if (roi.mode !== "network") return false;
  if (roi.pairs.length > 0) return networkNameProblem(roi.name) !== null;
  return (roi.how === "region" && roi.seeds.length > 0) || (roi.how === "strongest" && !!roi.metric);
}

let rowSeq = 0;

function newAnalyzerRowId(): string {
  rowSeq += 1;
  return `analysis-${rowSeq}`;
}

/** A blank row, seeded with whatever the previous row decided (2.5.0's "+ Add Pair"). */
export function emptyAnalyzerRow(seed?: Partial<AnalyzerRow>): AnalyzerRow {
  return {
    id: newAnalyzerRowId(),
    subjectId: seed?.subjectId ?? "",
    simulation: seed?.simulation ?? "",
    space: seed?.space ?? "mesh",
    field: seed?.field ?? AUTO_FIELD,
    tissue: seed?.tissue ?? "GM",
    roi: seed?.roi ?? emptyRoi("cortical"),
    combine: seed?.combine ?? true,
  };
}

/** A row is a job once it names a subject and a simulation. */
export function isRunnableAnalyzerRow(row: AnalyzerRow): boolean {
  return !!row.subjectId && !!row.simulation;
}

/** A runnable row can be *planned* once its own target is complete too. */
export function isPlannableAnalyzerRow(row: AnalyzerRow): boolean {
  return isRunnableAnalyzerRow(row) && isAnalyzerTargetComplete(row.roi);
}

/** `lh.insula` — the hemisphere is part of a cortical region's identity. */
function regionLabel(r: RoiRegion): string {
  return r.hemi ? `${r.hemi}.${r.name}` : r.name;
}

function num(v: number | undefined): string {
  return v === undefined ? "?" : String(v);
}

/** Up to two names, then a count — the target line has room for two, never for nine. */
function joinNames(names: string[]): string {
  if (names.length <= 2) return names.join(" + ");
  return `${names.slice(0, 2).join(" + ")} + ${names.length - 2} more`;
}

/**
 * The row's target **in words** — the whole second line of the row, and its `title`.
 *
 * It gets a full line of its own (maintainer, 2026-09-06: *"line 2 = the Target as a full-width
 * readable line"*), so it states everything that changes what is measured: the atlas, the regions
 * and whether they are one ROI or one job each; the sphere's radius, its coordinate space and its
 * volumetric compartment. An incomplete target says so rather than printing half a coordinate.
 */
/** `WM` / `GM+WM`, or nothing at all for the default. */
export function tissueSuffix(row: Pick<AnalyzerRow, "space" | "tissue">): string {
  // Mesh runs as GM whatever the row says (`tit/analyzer/analyzer.py`), so a mesh row never
  // carries a tissue suffix — printing one would state something the run will not do.
  if (row.space !== "voxel" || row.tissue === "GM") return "";
  return row.tissue === "both" ? " · GM+WM" : ` · tissue ${row.tissue}`;
}

export function analyzerTargetLabel(roi: RoiValue, combine = true): string {
  if (namedWrong(roi)) return `Network · ${roi.mode === "network" && roi.name ? `“${roi.name}”` : "no name"} · the name cannot be used`;
  if (!isAnalyzerTargetComplete(roi)) return "Choose a target…";
  if (roi.mode === "network") return `Network · ${roi.name} · ${roi.pairs.length} connection${roi.pairs.length === 1 ? "" : "s"}`;
  if (roi.mode === "spherical") {
    const spheres = roi.spheres.map((s) => `${num(s.x)},${num(s.y)},${num(s.z)} r${num(s.radius)} mm`);
    // No "volumetric" here: the Analyzer never reads it (the row's space and tissue decide). Several
    // spheres are one analysis each (`rowTargets`), never a union, so the line says so.
    const head = [`Sphere ${joinNames(spheres)}`, roi.space === "mni" ? "MNI" : "Subject"].join(" · ");
    return spheres.length > 1 ? `${head} (separate jobs)` : head;
  }
  if (roi.mode === "mask") return `NIfTI mask · ${roi.path.split("/").pop()} · ${roi.space === "mni" ? "MNI" : "Subject"}`;
  if (roi.mode === "saved") return "Choose a target…";
  const names = roi.regions.map(regionLabel);
  // Cortical and subcortical both name their atlas: a region name means little without the
  // parcellation it came from, and both panels choose one.
  const head = `${roi.mode === "cortical" ? "Cortical" : "Subcortical"} · ${roi.atlas} · ${joinNames(names)}`;
  if (names.length < 2) return head;
  // What the combine checkbox actually decides, stated where the decision is visible: one ROI, or
  // one analysis per region.
  return `${head} (${combine ? "combined" : "separate jobs"})`;
}

/** Two rows agree about their target when the picker's whole value agrees. */
export function sameTarget(a: AnalyzerRow, b: AnalyzerRow): boolean {
  return JSON.stringify([a.roi, a.combine]) === JSON.stringify([b.roi, b.combine]);
}

/**
 * The Jobs section's summary: how many rows are jobs, over how many subjects, and — in group mode
 * — that they fold into one. The count the disabled-Run grammar and the plan grid then agree with.
 */
export function analyzerJobsSummary(rows: AnalyzerRow[], group: boolean): string {
  const runnable = rows.filter(isRunnableAnalyzerRow);
  if (rows.length === 0) return "no rows yet";
  const subjects = new Set(runnable.map((r) => r.subjectId)).size;
  const incomplete = rows.length - runnable.length;
  // Jobs, not rows: a row fans out into one job per sphere and, uncombined, one per region
  // (`rowTargets`) — the count Run's "Queue N jobs" states and submits. A group run is the lead
  // row's targets, each over the whole cohort.
  const jobs = group
    ? (runnable[0] ? rowTargets(runnable[0]).length : 0)
    : runnable.reduce((n, row) => n + rowTargets(row).length, 0);
  const of = `${subjects} subject${subjects === 1 ? "" : "s"}`;
  const head =
    runnable.length === 0
      ? "no complete row"
      : group
        ? `${jobs === 1 ? "one group analysis" : `${jobs} group analyses`} over ${of}`
        : `${jobs} analysis job${jobs === 1 ? "" : "s"} · ${of}`;
  return incomplete > 0 ? `${head} · ${incomplete} incomplete` : head;
}

export interface AnalyzerSubject {
  id: string;
  /** Simulation names this subject has run — the row's Simulation cell's options. */
  simulations: string[];
  /** `undefined` when usable here; otherwise why not (J3 wording). */
  blockedReason?: string;
}

export function AnalyzerJobRows({
  subjects,
  rows,
  onRowsChange,
  fieldsFor,
  carrierOnlyFor = () => false,
  group,
  onGroupChange,
  activeRowId,
  onActiveRowChange,
  onOpenViewer,
}: {
  subjects: AnalyzerSubject[];
  rows: AnalyzerRow[];
  onRowsChange: Dispatch<SetStateAction<AnalyzerRow[]>>;
  /** Cohort mode — the switch lives on the table's own footer line, beside `+ Add row`. */
  group: boolean;
  onGroupChange: (next: boolean) => void;
  /** Fields a given (subject, simulation) actually wrote; empty falls back to the registry. */
  fieldsFor: (subjectId: string, simulation: string) => string[];
  /** Whether the simulation is a carrier-only control (its catalog `carrier_only`). */
  carrierOnlyFor?: (subjectId: string, simulation: string) => boolean;
  /** The row the 3-D pane is drawing — highlighted here, exactly as the Simulator's table does. */
  activeRowId: string | null;
  onActiveRowChange: (id: string) => void;
  /** Spherical targets offer "Open T1 in viewer"; omitted, the button is not drawn. */
  onOpenViewer?: () => void;
}) {
  /** Which row's target dialog is open, if any, and the target it had when it opened. */
  const [targetRowId, setTargetRowId] = useState<string | null>(null);
  const [targetDraft, setTargetDraft] = useState<{ roi: RoiValue; combine: boolean } | null>(null);

  const subjectItems = useMemo(
    () =>
      subjects.map((s) => ({
        id: s.id,
        label: s.id,
        reason: s.blockedReason,
        // Listed with the reason, unselectable — the subject grammar's J3 rule, inside the row.
        disabled: !!s.blockedReason,
      })),
    [subjects],
  );

  const patch = (id: string, next: Partial<AnalyzerRow>) =>
    onRowsChange(rows.map((r) => (r.id === id ? { ...r, ...next } : r)));

  function simulationsOf(subjectId: string): string[] {
    return subjects.find((s) => s.id === subjectId)?.simulations ?? [];
  }

  /** The moved network once its connections are in, if the row still is what they were asked `of`. */
  async function settleNetwork(id: string, of: Partial<AnalyzerRow>, moving: Promise<SubjectChangeResult>) {
    const moved = await moving;
    const still = (r: AnalyzerRow) => (Object.keys(of) as (keyof AnalyzerRow)[]).every((key) => r[key] === of[key]);
    onRowsChange((all) => all.map((r) => (r.id === id && still(r) ? { ...r, roi: moved.roi } : r)));
    if (moved.note) notify.info(moved.note);
  }

  function changeSubject(row: AnalyzerRow, next: string) {
    // A simulation the new subject has not run is not a job — clear it rather than carrying a row
    // the plan will refuse.
    const simulation = simulationsOf(next).includes(row.simulation) ? row.simulation : "";
    if (row.roi.mode === "network" && row.roi.pairs.length > 0 && next !== row.subjectId) {
      // The definition carries over; until the new subject's own connections are in, the row has
      // no target, so nothing can run on the old subject's.
      const pending: RoiValue = { ...row.roi, pairs: [] };
      patch(row.id, { subjectId: next, simulation, roi: pending });
      void settleNetwork(row.id, { subjectId: next, roi: pending }, networkForSubject(row.roi, next));
      return;
    }
    // A target in the old subject's own frame (subject-space sphere or mask) would be measured in
    // the wrong head without any error — cleared, and said so; atlas and MNI targets carry over
    // (`roiForSubject`).
    const moved = roiForSubject(row.roi, row.subjectId, next);
    patch(row.id, { subjectId: next, simulation, roi: moved.roi });
    if (moved.note) notify.info(moved.note);
  }

  function changeSimulation(row: AnalyzerRow, next: string) {
    const roi = row.roi;
    const change = { simulation: next, field: AUTO_FIELD };
    if (next === row.simulation || roi.mode !== "network" || roi.how !== "strongest" || !roi.metric) return patch(row.id, change);
    // As for a subject: no target until the new simulation's own connections are ranked.
    const pending: RoiValue = { ...roi, pairs: [] };
    patch(row.id, { ...change, roi: pending });
    void settleNetwork(row.id, { subjectId: row.subjectId, simulation: next, roi: pending }, networkForSimulation(roi, row.subjectId, next));
  }

  function addRow() {
    const last = rows[rows.length - 1];
    const seed = last ?? { subjectId: subjects.find((s) => !s.blockedReason)?.id };
    const next = emptyAnalyzerRow(seed);
    onRowsChange([...rows, next]);
    onActiveRowChange(next.id);
  }

  function duplicate(row: AnalyzerRow) {
    const at = rows.findIndex((r) => r.id === row.id);
    const copy = { ...row, id: newAnalyzerRowId() };
    onRowsChange([...rows.slice(0, at + 1), copy, ...rows.slice(at + 1)]);
    onActiveRowChange(copy.id);
  }

  /** Opens a row's Target dialog, remembering what it had so Cancel can put it back. */
  function openTarget(row: AnalyzerRow): void {
    onActiveRowChange(row.id);
    setTargetDraft({ roi: row.roi, combine: row.combine });
    setTargetRowId(row.id);
  }

  /**
   * Keyboard on the table: ↑/↓ move the active row, Enter opens that row's target dialog
   * (coordinator, 2026-09-06 — a single click must only move focus, so the keyboard needs its own
   * way in). Typing inside a cell's control is that control's.
   */
  function onTableKeyDown(e: React.KeyboardEvent<HTMLTableElement>): void {
    if (rows.length === 0) return;
    const inControl = (e.target as HTMLElement).closest("input, textarea, [role='combobox'], [role='dialog']");
    if (inControl) return;
    if (e.key === "Enter") {
      const row = rows.find((r) => r.id === activeRowId) ?? rows[0];
      if (!row) return;
      e.preventDefault();
      openTarget(row);
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const at = rows.findIndex((r) => r.id === activeRowId);
    const next = e.key === "ArrowDown" ? Math.min(rows.length - 1, at + 1) : Math.max(0, (at === -1 ? 0 : at) - 1);
    onActiveRowChange(rows[next]!.id);
    e.currentTarget.querySelectorAll<HTMLElement>("tbody tr.analysis-job-line1")[next]?.focus();
  }

  const targetRow = rows.find((r) => r.id === targetRowId) ?? null;

  /** Cancel puts back the target the row had when the dialog opened. */
  function cancelTarget() {
    if (targetRow && targetDraft) patch(targetRow.id, targetDraft);
    setTargetRowId(null);
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
      <div className="data-table-container" data-testid="analysis-jobs-table-container">
        <table className="data-table analysis-jobs-table" onKeyDown={onTableKeyDown} data-testid="analysis-jobs-table">
          {/*
            Fixed widths in pixels, not percentages (maintainer, 2026-09-06: the cells were
            printing "Choose a sim…", "M…" and a truncated atlas name). Space 88px prints "Voxel",
            Field 128px a closed "Auto (HF<sub>peak</sub>)" (the trigger's padding and chevron take
            40px of it), Subject 120px an id of ten characters; Simulation takes whatever is left,
            because a montage name is the one cell whose length nobody controls (2026-10-30: a
            150px Field and Subject left "docs_exam…" at the default 1280px window).
            `table-layout: fixed` (analyzer-page.css) makes them authoritative. The actions column
            grew from 72 to 96 when the row gained its Edit pencil.
          */}
          <colgroup>
            <col style={{ width: "120px" }} />
            <col />
            <col style={{ width: "88px" }} />
            <col style={{ width: "128px" }} />
            {/* 96px: three 28px icon buttons (duplicate · edit · remove) plus their gaps — the
                same actions column the Simulator's and Optimizer's jobs tables reserve. */}
            <col style={{ width: "96px" }} />
          </colgroup>
          <thead>
            <tr>
              <th>Subject</th>
              <th>Simulation</th>
              <th>Space</th>
              <th>Field</th>
              <th />
            </tr>
          </thead>
          {rows.map((row, i) => {
            // No suffix on "Choose a target…": a row with no target yet has nothing to qualify.
            const target = analyzerTargetLabel(row.roi, row.combine);
            const network = row.roi.mode === "network";
            const label = isAnalyzerTargetComplete(row.roi) && !network ? `${target}${tissueSuffix(row)}` : target;
            return (
              /*
                One job is one `<tbody>` of TWO rows (maintainer: "a thicker two-line row"): line 1
                is `Subject · Simulation · Space · Field` at full width, line 2 is the target as a
                readable sentence across the whole table. A `<tbody>` per job — rather than a
                `rowspan` or a second `<table>` — is what lets the two lines share one hover, one
                active wash and one set of row attributes while each line keeps its own cells.
              */
              <tbody
                key={row.id}
                className="analysis-job-group"
                data-analysis-row={row.id}
                data-subject={row.subjectId || undefined}
                data-simulation={row.simulation || undefined}
                data-runnable={isRunnableAnalyzerRow(row) ? "true" : "false"}
                data-target-ready={isAnalyzerTargetComplete(row.roi) ? "true" : "false"}
                data-active={activeRowId === row.id ? "true" : undefined}
                aria-selected={activeRowId === row.id}
                onClick={(e) => {
                  // A click on a control in the row is that control's, not the row's.
                  if ((e.target as HTMLElement).closest("button, input, [role='combobox'], [role='dialog']")) return;
                  onActiveRowChange(row.id);
                }}
                /* A single click only moves the active-row focus; the *second* click is the one
                   that means "let me change this" — the same gesture a file gets in a file list. */
                onDoubleClick={(e) => {
                  if ((e.target as HTMLElement).closest("button, input, [role='combobox'], [role='dialog']")) return;
                  openTarget(row);
                }}
                onFocus={() => onActiveRowChange(row.id)}
              >
                <tr className="analysis-job-line1" tabIndex={0}>
                  <td data-cell="subject">
                    <SelectionPicker
                      mode="single"
                      label="Subject"
                      items={subjectItems}
                      value={row.subjectId ? [row.subjectId] : []}
                      onChange={(v) => {
                        if (v[0]) changeSubject(row, v[0]);
                      }}
                      placeholder="Subject"
                      headers={{ label: "Subject", reason: "Why not" }}
                      hideBulk
                      idPrefix={`analysis-subject-${row.id}`}
                      triggerTestId={`analysis-subject-${row.id}`}
                    />
                  </td>
                  <td data-cell="simulation">
                    <Select
                      value={simulationsOf(row.subjectId).includes(row.simulation) ? row.simulation : undefined}
                      onValueChange={(v) => changeSimulation(row, v)}
                      options={simulationsOf(row.subjectId).map((s) => ({ value: s, label: s }))}
                      placeholder={row.subjectId ? (simulationsOf(row.subjectId).length === 0 ? "No simulations" : "Choose a simulation") : "Pick a subject"}
                      disabled={!row.subjectId || simulationsOf(row.subjectId).length === 0}
                      aria-label="Simulation"
                    />
                  </td>
                  <td data-cell="space">
                    {network ? <span className="analysis-fixed-cell">Fibers</span> : <Select
                      value={row.space}
                      onValueChange={(v) =>
                        // Voxel space cannot analyze a surface field (TI_normal, TI_mix_normal), so a row
                        // switching into it drops back to Auto rather than planning a field that will not resolve.
                        patch(row.id, { space: v as Space, field: v === "voxel" && fieldSpec(row.field)?.meshOnly ? AUTO_FIELD : row.field })
                      }
                      options={[
                        { value: "mesh", label: "Mesh" },
                        { value: "voxel", label: "Voxel" },
                      ]}
                      aria-label="Space"
                    />}
                  </td>
                  <td data-cell="field">
                    {network ? <span className="analysis-fixed-cell" title="ti_along, TI_max, ti_avg and align_index, all in one run">All four</span> : <AnalysisFieldSelect value={row.field} space={row.space} available={fieldsFor(row.subjectId,row.simulation)} carrierOnly={carrierOnlyFor(row.subjectId,row.simulation)} onChange={(field)=>patch(row.id,{field})}/>}
                  </td>
                  <td data-cell="actions" className="montage-actions">
                    <IconButton aria-label={`Duplicate row ${i + 1}`} icon={<Copy size={14} />} onClick={() => duplicate(row)} />
                    {/* The explicit way in, beside the implicit ones (the target line, a
                        double-click, Enter). The Simulator's and Optimizer's rows carry exactly
                        this button — same icon, same position, same `Job settings N` name — and a
                        row's parameters are "job settings" on all three pages, so a pencil here
                        was a third word for one idea. */}
                    <IconButton
                      aria-label={`Job settings ${i + 1}`}
                      title="Target and space options for this job"
                      icon={<SlidersHorizontal size={14} />}
                      onClick={() => openTarget(row)}
                    />
                    <IconButton
                      aria-label={`Remove row ${i + 1}`}
                      icon={<X size={14} />}
                      onClick={() => onRowsChange(rows.filter((r) => r.id !== row.id))}
                    />
                  </td>
                </tr>
                <tr className="analysis-job-line2">
                  {/* Line 2: the whole target, across the whole table. It STATES the target and
                      opens the shared picker scoped to this row; "Target" is a caption here rather
                      than a column header, because the line is not a column. */}
                  {/*
                    The caption is OUTSIDE the button (coordinator, 2026-09-06, on a screenshot of
                    `TARGET ◎ Choose a target…` spanning the whole row): the dialog opens when the
                    user clicks the target *text*, not when they click anywhere on line 2. So the
                    button is a tight `inline-flex` around the icon and the sentence, and the rest
                    of the line — the caption and the space to the right of the text — is inert and
                    only focuses the row, like any other empty part of it.
                  */}
                  <td data-cell="target" colSpan={5}>
                    {/* The flex row is an inner <div>, not the <td>: `display: flex` on a cell
                        makes the browser drop its `colSpan`, so the cell stopped spanning the
                        table and the inert half of line 2 was not part of the row at all. */}
                    <div className="analysis-target-line">
                    <span className="analysis-target-caption text-eyebrow">Target</span>
                    <button
                      type="button"
                      className="analysis-target-button"
                      data-testid={`analysis-target-${row.id}`}
                      data-empty={isAnalyzerTargetComplete(row.roi) ? undefined : "true"}
                      title={label}
                      aria-label={`Target for row ${i + 1}: ${label}`}
                      onClick={() => openTarget(row)}
                    >
                      <TargetIcon size={12} aria-hidden />
                      <span className="analysis-target-text">{label}</span>
                    </button>
                    </div>
                  </td>
                </tr>
              </tbody>
            );
          })}
        </table>
      </div>

      {/* One footer line: the add gesture on the left, the cohort switch right-aligned on the same
          row (maintainer, 2026-09-06). The switch is not a `Field` — a "Combine" label above a
          control that already reads "Combine into one group analysis" said it twice. */}
      <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap" }} data-testid="analysis-jobs-footer">
        <Button variant="secondary" size="sm" icon={<Plus size={14} />} onClick={addRow}>
          Add row
        </Button>
        <div
          style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: "var(--space-2)" }}
          data-testid="analysis-combine-row"
        >
          {/* The help trigger sits outside the <label> on purpose — inside it, opening the popover
              would also toggle the switch. */}
          <label className="checkbox-label-row">
            <Switch checked={group} onCheckedChange={onGroupChange} aria-label="Combine into one group analysis" />
            Combine into one group analysis
          </label>
          <Popover
            trigger={
              <button type="button" className="field-help-trigger" aria-label="Help">
                <Info size={12} aria-hidden />
              </button>
            }
          >
            <div className="field-help-popover">
              <div className="field-help-popover-title">Combine into one group analysis</div>
              One cohort analysis over every row&apos;s subject (run_group_analysis), instead of one job per row.
              Every row must name the same simulation, space, field and target.
            </div>
          </Popover>
        </div>
      </div>

      {/*
        The row's target editor. A dialog rather than a popover because the picker itself opens an
        atlas combobox and a region dialog — overlays a popover would have to survive.

        Organised as one structure whatever the mode (maintainer, 2026-09-06): a fixed 560px width,
        the mode segmented control full-width across the top, the picker's own label-left form
        under it, and the row's own "Combine regions into one ROI" as the last line with its help
        inline. `Cancel` restores the target the row had when the dialog opened, which is the only
        thing that makes a Cancel button honest here — the picker edits the row live.
      */}
      <Dialog
        open={targetRow !== null}
        onOpenChange={(open) => {
          if (!open) setTargetRowId(null);
        }}
        title="Job settings"
        description={
          targetRow
            ? `${targetRow.subjectId || "no subject"} · ${targetRow.simulation || "no simulation"}`
            : undefined
        }
        footer={
          <>
            <Button variant="secondary" onClick={cancelTarget} data-testid="analysis-target-cancel">
              Cancel
            </Button>
            <Button variant="primary" disabled={!!targetRow && choiceGivesNothing(targetRow.roi)} onClick={() => setTargetRowId(null)} data-testid="analysis-target-done">
              Done
            </Button>
          </>
        }
      >
        {targetRow && (
          <AnalyzerSettings row={targetRow} onChange={(changes)=>patch(targetRow.id,changes)} onOpenViewer={onOpenViewer}/>
        )}
      </Dialog>
    </div>
  );
}
