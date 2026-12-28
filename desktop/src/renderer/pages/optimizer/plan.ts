/**
 * From a jobs-table row to the wire — the pure half of the Optimizer's Run button (lane OJ).
 *
 * Kept out of `index.tsx` so it can be unit-tested without a React tree, and out of `rows.ts` so
 * the row model stays free of the config builders. The invariant this module exists to hold is the
 * U16 one, now made per row: **every per-subject path in an optimizer config points into that
 * subject's own derivatives** — `leadfield_hdf` at `sub-<id>/leadfields/`, an atlas target's
 * `atlas_path` at `derivatives/freesurfer/sub-<id>/`. Resolving either once and reusing it across
 * a table produces jobs that silently optimise every subject against another subject's anatomy,
 * which is why both facts arrive through `resolve` rather than being closed over.
 */
import { roiToConfig, type AtlasLookup, type RoiValue } from "../_shared/roi";
import { entityNameProblem } from "../_shared/entityNames";
import type { GroupKind, OutputClaim } from "../_shared/run";
import type { FlexConfigWire, ValidateResult } from "./api";
import { buildFlexConfig, flexFormReason } from "./flexConfig";
import { buildExConfig, buildMExConfig, exTargets, EX_BUCKET_KEYS, MEX_BUCKET_KEYS, type ExTarget } from "./exConfig";
import { exFormReason, mexFormReason } from "./cost";
import { isNetworkTarget, OPT_METHOD_LABEL, rowJobKind, rowStage, type OptimizerRow } from "./rows";

/** One planned/submitted job: which row it came from, its kind, its subject and its wire config. */
export interface OptimizerJobSpec {
  rowId: string;
  kind: GroupKind;
  /** The plan grid's column — the family, not the individual run. */
  stage: "flex" | "ex" | "mex";
  subject: string;
  label: string;
  config: unknown;
}

/**
 * Expand one row into the jobs it will queue: one for a Flex row, one per resolved target for an
 * Ex/mEx row (an uncombined two-ROI selection is two runs, which is what 2.5.0 did too).
 */
export function jobsForRow(
  row: OptimizerRow,
  resolve: {
    atlas: (subject: string, roi: RoiValue) => (atlas: string) => AtlasLookup | undefined,
    leadfield: (subject: string, net: string | null) => string | null,
  },
): OptimizerJobSpec[] {
  if (!row.subjectId) return [];
  if (row.method === "flex") {
    const form = row.flex;
    const roi = roiToConfig(row.roi, resolve.atlas(row.subjectId, row.roi));
    if (!roi) return [];
    const focality = form.goal === "focality_tf" || form.goal === "focality";
    const nonRoi =
      focality && form.nonRoiMethod === "specific"
        ? roiToConfig(row.nonRoi, resolve.atlas(row.subjectId, row.nonRoi))
        : undefined;
    if (focality && form.nonRoiMethod === "specific" && !nonRoi) return [];
    const config = buildFlexConfig(row.subjectId, form, roi, nonRoi) as FlexConfigWire;
    // The run name is the flex output folder; the wire field is `output_folder`.
    if (row.runName.trim()) config.output_folder = row.runName.trim();
    // The KIND is derived from the form's focality mode (`jobKindFor`), never chosen.
    return [{ rowId: row.id, kind: rowJobKind(row) as GroupKind, stage: "flex", subject: row.subjectId, label: OPT_METHOD_LABEL[row.method], config }];
  }
  const hdf = resolve.leadfield(row.subjectId, row.net);
  if (!hdf) return [];
  // Two pairs is the two-channel TI search, four is the multipolar mTI one — the same inference the
  // Simulator makes from a montage's pairs, and the only thing that decides `ex` from `mex`.
  const kind = rowJobKind(row);
  const targets: ExTarget[] = exTargets(row.roi, resolve.atlas(row.subjectId, row.roi), kind === "ex");
  return targets.map((t) => {
    const runName = exRunName(row.runName, t, targets.length);
    return {
      rowId: row.id,
      kind: kind as GroupKind,
      stage: rowStage(row),
      subject: row.subjectId,
      label: t.roiName,
      config:
        kind === "ex"
          ? buildExConfig(row.subjectId, hdf, row.ex, t, runName)
          : buildMExConfig(row.subjectId, hdf, row.mex, t, runName),
    };
  });
}

/**
 * The run name one target of an Ex/mEx row runs under. One target keeps the row's name exactly.
 * Several targets (an uncombined ROI selection, and every multi-ROI mEx row) are several runs,
 * and `ex-search/<run_name>` is one folder: sharing the name, the second run would rewrite the
 * first's `final_output.csv` and `run_config.json` (`tit/opt/ex/ex.py`, `pm.ex_search_run`). So
 * each takes the row's name plus its own target. A blank name stays blank — every run then picks
 * its own timestamp when it starts, one after another.
 */
export function exRunName(rowRunName: string, target: ExTarget, targetCount: number): string {
  const name = rowRunName.trim();
  if (!name || targetCount <= 1) return name;
  return `${name}_${target.roiName}`;
}

function isVolumeRoi(roi: RoiValue): boolean {
  return roi.mode === "spherical" ? roi.volumetric : roi.mode !== "cortical";
}

/**
 * Why a row that *looks* filled in still cannot run — the form-level checks the page used to make
 * globally, now made per row so the sentence can name which row.
 */
export function rowFormReason(row: OptimizerRow): string | null {
  const runNameProblem = runNameReason(row.runName);
  if (runNameProblem) return runNameProblem;
  if (row.method === "flex") {
    const form = row.flex;
    const reason = flexFormReason(form);
    if (reason) return reason;
    if ((form.goal === "focality" || form.goal === "focality_tf") && form.nonRoiMethod === "specific" && nonRoiIsRoi(row)) {
      return "The non-ROI region is the ROI itself; pick a different non-ROI region or Everything else.";
    }
    if (form.postproc === "ti_along") {
      if (!isNetworkTarget(row.roi)) return "TI along the fibers needs a network target; set Target to Network or Post-processing to max_TI.";
      if (form.goal !== "mean" && form.goal !== "max") return "TI along the fibers needs a Mean or Max goal; focality also scores a region without fibers.";
    } else if (form.postproc !== "max_TI") {
      // `FlexConfig` refuses it: a direction relative to the cortical surface has no value in a volume.
      const specific = (form.goal === "focality" || form.goal === "focality_tf") && form.nonRoiMethod === "specific";
      const volume = isVolumeRoi(row.roi) ? "ROI" : specific && isVolumeRoi(row.nonRoi) ? "non-ROI" : null;
      if (volume) return `${form.postproc} needs a cortical surface; pick a cortical ${volume} or set Post-processing to max_TI.`;
    }
    if (form.enableMapping && !form.eegNet) return "Select an EEG net for the mapped-electrode simulation.";
    if (form.visualizeSkinElectrodes && !form.skinVisualizationNet) return "Select a visualization EEG net.";
    return null;
  }
  if (row.exPairs === 2) {
    if (row.ex.electrodeMode === "bucketed" && EX_BUCKET_KEYS.some((k) => (row.ex.buckets[k] ?? []).length === 0)) {
      return "Fill in every electrode bucket.";
    }
    if (row.ex.electrodeMode === "all" && row.ex.pool.length < 4) return "Add at least four electrodes to the pool.";
    return exFormReason(row.ex);
  }
  if (MEX_BUCKET_KEYS.some((k) => (row.mex.buckets[k] ?? []).length === 0)) return "Fill in all eight electrode buckets.";
  return mexFormReason(row.mex);
}

/**
 * True when the row's non-ROI is its ROI. FlexConfig refuses that under a focality goal: ROI and
 * background are the same samples, so every candidate scores a ratio of 1. Compared on the wire
 * shape `roiToConfig` builds, each atlas id standing in for its path: both regions resolve against
 * the same subject's atlases, so the same id is the same file.
 */
function nonRoiIsRoi(row: OptimizerRow): boolean {
  const byId = (atlas: string): AtlasLookup => ({ path: atlas });
  const roi = roiToConfig(row.roi, byId);
  const nonRoi = roiToConfig(row.nonRoi, byId);
  return roi !== undefined && nonRoi !== undefined && JSON.stringify(roi) === JSON.stringify(nonRoi);
}

/**
 * Why a typed Run name cannot name a run folder, or `null`. The folder is one path component that
 * the server holds to `tit.paths.NAME_RE` (`FlexConfig.output_folder`, `pm.ex_search_run`): a name
 * outside it is refused at plan time, and a flex folder named outside it used to hide every flex
 * run of that subject. An absolute path (flex only) is judged by its last component.
 */
export function runNameReason(runName: string): string | null {
  const name = runName.trim();
  if (!name) return null;
  const component = name.startsWith("/") ? (name.replace(/\/+$/, "").split("/").pop() ?? "") : name;
  return entityNameProblem(component, "run");
}

/**
 * What each job of a Run press writes, for `collisionReason`: the folder its plan resolved, named
 * by its row ("Job 2"). An Ex/mEx job with no run name plans a timestamp PREVIEW that the run
 * re-picks when it starts, so it claims nothing; every other folder is final — a flex job is
 * submitted with exactly the `output_folder` it was planned with. `plans[i]` is `jobs[i]`'s plan.
 */
export function optimizerOutputClaims(
  jobs: Pick<OptimizerJobSpec, "rowId" | "stage" | "config">[],
  plans: ({ jobs: { output_dir: string }[] } | undefined)[],
  rowNumber: (rowId: string) => number,
): OutputClaim[] {
  return jobs.flatMap((job, i) => {
    const preview = job.stage !== "flex" && !(job.config as { run_name?: string | null }).run_name;
    return (plans[i]?.jobs ?? []).map((planned) => ({ label: `Job ${rowNumber(job.rowId)}`, outputDir: preview ? null : planned.output_dir }));
  });
}

/**
 * Validate EVERY job a Run press would queue, before any is queued, and return one line per
 * problem ("Job 2 · ex: roi_radius: must be > 0"). A validate request that fails (network, 5xx)
 * is a problem too: it blocks rather than letting an unchecked config through.
 */
export async function validateJobs(
  jobs: { kind: string; config: unknown; label: string }[],
  validate: (kind: string, config: unknown) => Promise<ValidateResult>,
): Promise<string[]> {
  const results = await Promise.allSettled(jobs.map((job) => validate(job.kind, job.config)));
  return results.flatMap((result, i) => {
    const job = jobs[i]!;
    if (result.status === "rejected") {
      const why = result.reason instanceof Error ? result.reason.message : String(result.reason);
      return [`${job.label} · ${job.kind}: could not be validated (${why})`];
    }
    return result.value.ok ? [] : result.value.errors.map((e) => `${job.label} · ${job.kind}: ${e.path}: ${e.message}`);
  });
}

/** Resolve a run-name control under the subject's server-provided flex directory. */
export function flexOutputFolder(defaultFolder: string, manualName: string, autoName: string): string {
  const name = manualName.trim();
  if (name.startsWith("/")) return name;
  if (name.includes("/") || name.includes("\\") || name === "." || name === "..") throw new Error("Use a run name without directory separators.");
  const slash = defaultFolder.lastIndexOf("/");
  if (slash <= 0 || !defaultFolder.startsWith("/")) throw new Error("The server did not resolve the subject’s results directory.");
  const parent = defaultFolder.slice(0, slash);
  if (!parent) throw new Error("The server did not resolve the subject's results directory.");
  return `${parent}/${name || autoName}`;
}

/** Date and time, with milliseconds and row identity to distinguish simultaneous jobs. */
export function automaticRunName(rowId: string, now = new Date()): string {
  const pad = (value: number, width = 2) => String(value).padStart(width, "0");
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}_${pad(now.getHours())}${pad(now.getMinutes())}${pad(now.getSeconds())}_${pad(now.getMilliseconds(), 3)}_${rowId.replace(/^opt-/, "")}`;
}
