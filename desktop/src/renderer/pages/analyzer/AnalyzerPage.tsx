/**
 * Analyzer page. A Jobs table where one row is one analysis job, a Plan panel, and the 3-D pane
 * showing the active row's target.
 *
 * Uses plain component state rather than the react-hook-form + ajv infra: the config here is
 * really a *batch* of `AnalyzerConfig` objects (one per row, and one per sphere/region a row's
 * target expands into, `rowTargets`), which does not map onto a single schema-validated form
 * the way a one-shot Run screen does. Matches the existing `pages/overview/index.tsx` precedent of
 * plain `useState` for non-trivial screens.
 *
 * **2026-09-06, maintainer, second jobs pass.** Two sections left the page:
 *
 *  - **OUTPUT** ("Analyses of this simulation…") — `pages/results` owns a simulation's existing
 *    analyses, and a run screen restating them was a second place for the same truth.
 *  - **TARGET** — *"we can modify our analysis input per job"*. The target is now a cell of the
 *    row (`JobRows.tsx`), editable in a dialog holding the shared `RoiPicker` scoped to that row.
 *    The 3-D pane draws the **active** row's target, and its region clicks edit that row.
 *
 * Nothing is global any more. The last page-level section, "Space options", held the voxel tissue
 * compartment — and `AnalyzerConfig.tissue_type` is "voxel space only" (`tit/analyzer/config.py`;
 * `analyzer.py` overwrites it with GM in mesh), so it is a property of the ROW's space and is now a
 * control on the row's second line. The work column is the Jobs table and nothing else.
 */
import { useEffect, useMemo, useState } from "react";
import { useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { FormSection, PageLayout, PaneHeaderControls, usePaneController } from "../../ui/Layout";
import { ActionBar } from "../../ui/Chrome";
import { Button } from "../../ui/Button";
import { Callout, EmptyState } from "../../ui/Feedback";
import { notify, notifySubmitError } from "../../ui/Toast";
import { useSubject } from "../../app/subjectContext";
import { usePageSession } from "../../app/pageSession";
import { subjectsBlockedReason } from "../_shared/subjects";
import { ExistingOutputsDialog, collisionReason, planCounts, planFailureReason, jobCountLabel, RunPanel, RunWork, planModelFrom, stepsFor, useRunShortcut, type PlanModel, type PlanResult as SharedPlanResult } from "../_shared/run";
import { buildNetworkAssessConfig, networkSelection, type RoiValue } from "../_shared/roi";
import { networkDefinition, sameNetworkDefinition } from "../_shared/roi/networkChoice";
import { TargetPreview } from "../_shared/scene/TargetPreview";
import {
  AnalyzerJobRows,
  analyzerJobsSummary,
  emptyAnalyzerRow,
  incompleteTargetReason,
  isAnalyzerTargetComplete,
  isPlannableAnalyzerRow,
  isRunnableAnalyzerRow,
  sameTarget,
  type AnalyzerRow,
  type AnalyzerSubject,
} from "./JobRows";
import { EMPTY_SPHERE } from "./SphereRows";
import { useOpenInViewer } from "../../app/openInViewer";
import {
  buildConfig, buildNetworkGroupConfig, rowTargets,
  type AnalysisType,
} from "./buildConfig";
import {
  AnalyzerPlanError,
  getSimulationDetails,
  newAnalysisTag,
  planAnalyzer,
  planAnalyzerBatch,
  submitAnalyzerJob,
  isNetworkAnalysis,
  type AnalysisConfig,
  type AnalyzerJobSpec,
} from "./api";
import { batchReceipt, splitOutputConflicts, submitBatch } from "./submitBatch";

/** Cortical atlas picking stays on the interactive surface pane. */
export function corticalSceneRoi(roi: RoiValue | undefined): Extract<RoiValue, { mode: "cortical" }> | null {
  return roi?.mode === "cortical" ? roi : null;
}

/** Same small local hook every other Run screen defines for its debounced Plan query
 *  (`optimizer-flex/index.tsx`, `optimizer-ex/queries.ts`, `simulator/PlanPanel.tsx`) — not
 *  worth centralizing across lanes for one `setTimeout`. Setting `debounced` from inside the
 *  timeout callback (not synchronously in the effect body) is why this is exempt from
 *  `react-hooks/set-state-in-effect`. */
function useDebounced<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

/** One analysis runs the same four steps whatever the ROI is. */
const ANALYZER_STEPS = stepsFor("analyzer");
/** A network target runs as a `tract` job, and its log belongs in this page's terminal too. */
const ANALYZER_JOB_KINDS = ["analyzer", "tract"];

/**
 * The subjects a **group** analysis runs over: the distinct subjects the rows name, in row order
 * (`AnalyzerConfig.subject_ids`). In per-row mode each row is its own single-subject job, so this
 * is only the cohort's membership.
 */
export function cohortSubjects(rows: AnalyzerRow[]): string[] {
  return [...new Set(rows.filter(isRunnableAnalyzerRow).map((r) => r.subjectId))];
}

const ONE_TARGET = "A group analysis measures one target — these rows name more than one.";

/**
 * A group analysis is one job over one simulation name in one space, measuring one field in one
 * ROI (`run_group_analysis` reads the same thing out of every subject's derivatives), so rows that
 * disagree are a state the page must refuse rather than silently resolve to the first row's answer.
 */
export function groupMismatchReason(rows: AnalyzerRow[]): string | null {
  const runnable = rows.filter(isRunnableAnalyzerRow);
  if (runnable.length === 0) return null;
  // A row left out silently is a subject missing from the group's answer.
  const unfinished = rows.findIndex((r) => !isRunnableAnalyzerRow(r));
  if (unfinished >= 0) return `Row ${unfinished + 1} needs a subject and a simulation before the rows can be combined.`;
  if (cohortSubjects(rows).length < 2) return "A group analysis compares subjects — add a row for a second one.";
  const sims = [...new Set(runnable.map((r) => r.simulation))];
  if (sims.length > 1) return `A group analysis runs one simulation — these rows name ${sims.join(", ")}.`;
  // A network's own rule: each subject has its own fibers, so its rows agree about the definition
  // rather than the connections it gives, and none of the settings below apply to it.
  const networks = runnable.flatMap((r) => (r.roi.mode === "network" ? [r.roi] : []));
  if (networks.length > 0) {
    const same = networks.length === runnable.length && networks.every((n) => sameNetworkDefinition(networks[0]!, n));
    return same ? null : ONE_TARGET;
  }
  const spaces = [...new Set(runnable.map((r) => r.space))];
  if (spaces.length > 1) return "A group analysis runs in one space — these rows mix mesh and voxel.";
  const fields = [...new Set(runnable.map((r) => r.field))];
  if (fields.length > 1) return "A group analysis measures one field — these rows name more than one.";
  // Tissue only reaches the config in voxel space — the runner overwrites it with GM in mesh
  // (`tit/analyzer/analyzer.py`), so mesh rows that "disagree" build identical configs and refusing
  // them would be a refusal about nothing.
  if (spaces[0] === "voxel") {
    const tissues = [...new Set(runnable.map((r) => r.tissue))];
    if (tissues.length > 1) return "A group analysis measures one tissue — these rows name more than one.";
  }
  // Since the target became a row's own (maintainer, 2026-09-06), a cohort needs the rows to agree
  // about it too — the one ROI the group job is given.
  const lead = runnable[0] as AnalyzerRow;
  if (lead.roi.mode === "mask" && lead.roi.space !== "mni")
    return "Group mask analysis requires an MNI-space mask, transformed separately for each subject.";
  // The same rule for a sphere: subject-space millimetres are a point in ONE head, so one centre
  // shared by a cohort measures a different place in every other subject.
  if (lead.roi.mode === "spherical" && lead.roi.space !== "mni")
    return "Group sphere analysis requires MNI coordinates, transformed separately for each subject.";
  if (runnable.some((r) => !sameTarget(lead, r)))
    return ONE_TARGET;
  return null;
}

/**
 * The `AnalyzerConfig`-shaped targets one row expands into.
 *
 * A row owns **one** ROI, and normally is one config. Two cases fan out, both 2.5.0's own
 * semantics: `AnalyzerConfig.center`/`.radius` are a single point, so N sphere rows are N separate
 * analyses (`build_single_analysis_commands`, never a union); and with "Combine regions into one
 * ROI" unchecked, each selected region is its own analysis.
 */
export { rowTargets } from "./buildConfig";

export function AnalyzerPage() {
  const navigate = useNavigate();
  const launchViewer = useOpenInViewer();
  const { id: shellSubject, subjects } = useSubject();
  /*
   * 2026-09-06 jobs rework (maintainer): "we need a list of jobs in a table that allows users
   * flexibility in what they input to the job", then "we can modify our analysis input per job".
   * The page-level Subjects table, the Simulation combobox and the TARGET section are gone — a ROW
   * names its subject, its simulation, its space, its field and its target.
   *
   * `usePageSession` for what the user chose (lane N2): this page unmounts on every navigation.
   */
  const [rows, setRows] = usePageSession<AnalyzerRow[]>("jobRows", []);
  const [group, setGroup] = usePageSession("group", false);
  const [activeRowId, setActiveRowId] = usePageSession<string | null>("activeRow", null);
  const queryClient = useQueryClient();
  /** The open existing-outputs question and its numbers — from the plan, or from the server's refusal. */
  const [confirm, setConfirm] = useState<{ existing: number; total: number } | null>(null);
  const [running, setRunning] = useState(false);
  /**
   * Specs the server refused on the last Run press — what the next press retries (UI-05). Tagged
   * with the specs serialisation it belongs to, so editing the rows retires it without an effect
   * that sets state during render.
   */
  const [retry, setRetry] = useState<{ key: string; specs: AnalyzerJobSpec[] }>({ key: "", specs: [] });
  const [pinnedJobId, setPinnedJobId] = usePageSession<string | null>("pinnedJob", null);
  // The jobs this Run press started: they keep their log and final status line in the terminal
  // after they finish, instead of the pane emptying itself the moment the run succeeds
  // (maintainer, 2026-09-07). Page-session state, like the pin, so navigating away and back keeps
  // the output; a new Run replaces it.
  const [startedJobIds, setStartedJobIds] = usePageSession<string[]>("startedJobs", []);

  // One simulation query per project subject — the Simulation cell's options, and the readiness
  // the row's Subject cell states.
  const subjectSimQueries = useQueries({
    queries: subjects.map((s) => ({
      queryKey: ["simulations", s.id],
      queryFn: () => getSimulationDetails(s.id),
      staleTime: 60_000,
    })),
  });
  // Derived every render rather than memoized: `useQueries` hands back a fresh array each render,
  // so a `useMemo` over it cannot preserve identity — this is a map over a project's few subjects.
  const detailsFor = (subjectId: string) => {
    const i = subjects.findIndex((s) => s.id === subjectId);
    return subjectSimQueries[i]?.data ?? [];
  };
  const jobSubjects: AnalyzerSubject[] = subjects.map((s) => {
    const sims = detailsFor(s.id).map((d) => d.name);
    return { id: s.id, simulations: sims, blockedReason: sims.length > 0 ? undefined : "no simulations" };
  });
  const fieldsFor = (subjectId: string, simulation: string): string[] =>
    detailsFor(subjectId).find((d) => d.name === simulation)?.fields ?? [];
  const carrierOnlyFor = (subjectId: string, simulation: string): boolean =>
    detailsFor(subjectId).find((d) => d.name === simulation)?.carrier_only === true;

  // The table starts with one row on the shell's primary subject, so the page's first act is
  // choosing a simulation rather than discovering an "Add row" button.
  const [seeded, setSeeded] = useState(false);
  if (!seeded && rows.length === 0 && subjects.length > 0) {
    setSeeded(true);
    const first = emptyAnalyzerRow({ subjectId: shellSubject ?? subjects[0]?.id ?? "" });
    setRows([first]);
    setActiveRowId(first.id);
  }

  const runnableRows = rows.filter(isRunnableAnalyzerRow);
  const cohort = cohortSubjects(rows);
  const firstRow = runnableRows[0];
  const primarySubjectId = firstRow?.subjectId ?? rows[0]?.subjectId ?? null;
  // The row the 3-D pane draws and the pane's clicks edit — the Simulator's idiom, here for the
  // target. Falls back to the first row so a pane is never showing nothing while rows exist.
  const activeRow = rows.find((r) => r.id === activeRowId) ?? rows[0] ?? null;
  const effectiveSubjectIds = group ? cohort : runnableRows.map((r) => r.subjectId);

  /** Patches the ACTIVE row's ROI — the writer the 3-D pane's region/atlas picks go through. */
  function patchActiveRoi(roi: RoiValue) {
    if (!activeRow) return;
    setRows(rows.map((r) => (r.id === activeRow.id ? { ...r, roi } : r)));
  }

  // Every runnable row must carry a complete target of its own; the disabled Run says which.
  const incompleteTargetRow = runnableRows.find((r) => !isAnalyzerTargetComplete(r.roi));
  const targetReady = runnableRows.length > 0 && incompleteTargetRow === undefined;
  const groupMismatch = group ? groupMismatchReason(rows) : null;
  const plannableRows = rows.filter(isPlannableAnalyzerRow);
  const configsValid = plannableRows.length > 0 && targetReady && !groupMismatch;

  /**
   * One `AnalyzerConfig` per (row × target) — the row's own ROI, expanded by `rowTargets`. In
   * group mode the rows are the cohort instead: the lead row's target (every row shares it, or
   * `groupMismatchReason` refuses), carrying every row's subject in `subject_ids`.
   *
   * Derived on every render rather than memoized (the precedent `RunControls.tsx`'s `useSimPlan`
   * set): the rows are derived arrays, so a `useMemo` over them could only be keyed on a
   * serialisation — which React Compiler correctly refuses to treat as preserved memoization. The
   * debounce below is keyed on that serialisation instead, which is where identity actually
   * matters.
   */
  const configs: AnalysisConfig[] = !configsValid
    ? []
    : (() => {
        const make = (row: AnalyzerRow, roi: RoiValue): AnalysisConfig => {
          if (roi.mode === "network")
            return group
              ? buildNetworkGroupConfig(cohort, row.simulation, networkDefinition(roi))
              : buildNetworkAssessConfig(row.subjectId, row.simulation, networkSelection(roi));
          return buildConfig({
            mode: group ? "group" : "single",
            subjectId: group ? null : row.subjectId,
            subjectIds: group ? cohort : [],
            simulation: row.simulation,
            space: row.space,
            tissueType: row.tissue,
            field: row.field,
            analysisType: roi.mode as AnalysisType,
            coordinateSpace:
              roi.space,
            roiValue: roi,
            sphere: roi.mode === "spherical" ? (roi.spheres[0] ?? EMPTY_SPHERE) : EMPTY_SPHERE,
          });
        };
        if (group) {
          const lead = plannableRows[0];
          return lead ? rowTargets(lead).map((roi) => make(lead, roi)) : [];
        }
        return plannableRows.flatMap((row) => rowTargets(row).map((roi) => make(row, roi)));
      })();

  /** Each config's row, as the table numbers it — in the order `configs` was built. */
  const configLabels: string[] = group
    ? configs.map(() => "Group analysis")
    : plannableRows.flatMap((row) => rowTargets(row).map(() => `Job ${rows.indexOf(row) + 1}`));
  /**
   * Every config with the subjects IT runs over: one row's own subject per job, or the whole
   * cohort on each of a group run's configs.
   */
  const jobSpecs: AnalyzerJobSpec[] = configs.map((config, i) => ({
    config,
    subjectIds: group ? cohort : [config.subject_id as string],
    label: configLabels[i],
  }));

  /*
   * Debounced plan, per DESIGN.md's Plan panel ("POST /api/plan/{kind} on debounce") — debounced on
   * the SERIALISATION, not on the array. `configs` is rebuilt every render, so debouncing its
   * identity would re-arm the timer on the render its own resolution caused and never settle.
   */
  const specsKey = useDebounced(JSON.stringify(jobSpecs), 400);
  const debouncedSpecs = useMemo(() => JSON.parse(specsKey) as AnalyzerJobSpec[], [specsKey]);
  const plan = useQuery({
    queryKey: ["analyzer-plan", specsKey, false],
    queryFn: () => planAnalyzerBatch(debouncedSpecs, false),
    enabled: debouncedSpecs.length > 0,
  });

  /** `"ask"` is a plain Run press; `"skip"`/`"replace"` are the dialog's answers. */
  async function runNow(policy: "ask" | "skip" | "replace" = "ask") {
    setRunning(true);
    try {
      const tag = newAnalysisTag();
      // Retry only what was refused last time: re-submitting the accepted ones would run them
      // twice (audit UI-05). `allSettled`, not `all`, so one rejection cannot hide the jobs that
      // WERE accepted — the receipt names both halves.
      let specs = retry.key === specsKey && retry.specs.length > 0 ? retry.specs : jobSpecs;
      if (policy === "skip") {
        // Skip means "queue only the new ones": the server refuses an existing output without
        // `overwrite`, so drop them here, from a fresh plan rather than the cached one.
        const fresh = await Promise.all(specs.map((spec) => planAnalyzer(spec.config, spec.subjectIds, false)));
        specs = specs.filter((_, i) => !fresh[i]!.jobs.some((job) => job.will_overwrite));
        if (specs.length === 0) {
          setRetry({ key: specsKey, specs: [] });
          notify.info("Nothing to queue: every selected analysis already has output.");
          return;
        }
      }
      const outcome = await submitBatch(specs, (spec) =>
        submitAnalyzerJob(spec.config, spec.subjectIds, policy === "replace", [tag]),
      );
      setRetry({ key: specsKey, specs: outcome.rejected.map((entry) => entry.spec) });
      // A new run takes the terminal over: drop any explicit pin and follow this press's jobs,
      // which stay in the pane with their final status line after they finish (2026-09-07).
      if (outcome.acceptedIds.length > 0) {
        setPinnedJobId(null);
        setStartedJobIds(outcome.acceptedIds);
      }
      // The server's refusal of existing output opens the dialog, whatever the (possibly stale)
      // pre-check said. The refused specs are already `retry`, so its answer resubmits just those.
      const { conflicts, reported } = splitOutputConflicts(outcome);
      if (conflicts.length > 0) {
        void queryClient.invalidateQueries({ queryKey: ["analyzer-plan"] });
        setConfirm({ existing: conflicts.length, total: outcome.rejected.length });
      }
      if (reported.acceptedIds.length + reported.rejected.length === 0) return;
      const receipt = batchReceipt(reported);
      // The same input can be missing for several rows (one head model, N analyses): name it once.
      const missing = reported.rejected.flatMap((entry) => entry.missing ?? []);
      const uniqueMissing = missing.filter(
        (m, i) => missing.findIndex((o) => o.what === m.what && o.expected_path === m.expected_path) === i,
      );
      if (reported.rejected.length === 0) notify.success(receipt);
      else if (uniqueMissing.length > 0) notify.blocked(receipt, uniqueMissing);
      else notify.error(receipt, reported.rejected.map((entry) => entry.message).join("\n\n"));
    } catch (error) {
      notifySubmitError("Could not queue the analysis job(s).", error);
    } finally {
      setRunning(false);
    }
  }

  function handleRunClick() {
    if (blockedReason || !configsValid) {
      notify.error(blockedReason ?? "Complete the rows and the target before running.");
      return;
    }
    // The one existing-outputs question (C3) — this page used to have none of its own wording at
    // all past a two-button overwrite alert, and no way to run only the new jobs.
    if (counts.existing > 0) {
      setConfirm({ existing: counts.existing, total: counts.jobs });
      return;
    }
    void runNow();
  }

  function openInViewer() {
    if (!primarySubjectId) return;
    launchViewer({ subject: primarySubjectId, kind: "subject" });
  }

  const runLabel = configs.length > 1 ? `Queue ${configs.length} jobs` : "Run analysis";

  // What the server said about the debounced specs, read only while they are still the current
  // ones: a refusal of a superseded table is not this table's.
  const planCurrent = specsKey === JSON.stringify(jobSpecs);
  const planError = plan.error instanceof AnalyzerPlanError ? plan.error : null;
  const planFailure = !planCurrent
    ? null
    : planFailureReason([
        planError
          ? { label: debouncedSpecs[planError.index]?.label, error: planError.reason }
          : { error: plan.error },
      ]);
  const outputCollision =
    planCurrent && plan.data?.items
      ? collisionReason(
          plan.data.items.flatMap((item, i) =>
            item.jobs.map((job) => {
              const config = debouncedSpecs[i]?.config;
              // Networks share the simulation's tract/ folder, each under its own name.
              const own = config && isNetworkAnalysis(config) ? `/${config.assess?.selections?.[0]?.name}` : "";
              return { label: debouncedSpecs[i]?.label ?? `Job ${i + 1}`, outputDir: `${job.output_dir}${own}` };
            }),
          ),
        )
      : null;

  const blockedReason = blockedReasonFor({
    // The subject clause is still the shared grammar's, but it is now about the subjects the ROWS
    // name rather than a page-level tick list (J3 wording, unchanged).
    subjectsBlocked: subjectsBlockedReason(
      effectiveSubjectIds,
      effectiveSubjectIds
        .map((id) => ({ id, reason: jobSubjects.find((s) => s.id === id)?.blockedReason }))
        .filter((b): b is { id: string; reason: string } => !!b.reason),
    ),
    planFailure,
    // The 400 ms debounce, or the request itself: until the plan of THESE specs is in, the
    // collision check and the retry key would speak for an older table.
    planPending: configsValid && (!planCurrent || plan.isFetching || !plan.data),
    outputCollision,
    rowCount: runnableRows.length,
    groupMismatch,
    targetReady,
  });

  // Derived on every render rather than memoized: `effectiveSubjectIds` is itself derived from the
  // rows, so a `useMemo` here could only be keyed on a serialisation. `planModelFrom` is a fold
  // over at most a few dozen plan jobs.
  const planModel: PlanModel | null =
    blockedReason || !plan.data
      ? null
      : planModelFrom("analyzer", plan.data as unknown as SharedPlanResult, effectiveSubjectIds);

  const counts = planCounts(planModel);

  useRunShortcut(handleRunClick);

  const digest = planModel ? (jobCountLabel(planModel) ?? "Resolving the plan…") : (blockedReason ?? "Resolving the plan…");

  /*
   * The scene pane in `inspect` mode (plan §2.4): the ACTIVE ROW's target is drawn where it will
   * be measured, and a click in the pane edits that row's regions — the same `onRegionsChange` /
   * `onAtlasChange` writers, now pointed at one row rather than at a page-level ROI.
   */
  const activeRoi = activeRow?.roi;
  const scenePane = usePaneController({ pageId: "analyzer", name: "run" });


  return (
    // No page header: the nav rail already says which page this is (DESIGN.md §2.3).
    <PageLayout
      variant="run"
      rightPaneKind="run"
      paneController={scenePane}
      rightPane={
        <RunPanel
          kind="analyzer"
          jobKinds={ANALYZER_JOB_KINDS}
          subjects={effectiveSubjectIds}
          pinnedJobId={pinnedJobId}
          startedJobIds={startedJobIds}
          onPinJob={setPinnedJobId}
          steps={ANALYZER_STEPS}
          paneControls={<PaneHeaderControls controller={scenePane} />}
          scene={
            <TargetPreview subject={activeRow?.subjectId} roi={activeRoi} onRoiChange={patchActiveRoi} />
          }
        />
      }
      actionBar={
        <ActionBar
          digest={digest}
          blocked={!!blockedReason}
          primary={
            <Button
              variant="primary"
              loading={running}
              disabled={!!blockedReason}
              onClick={handleRunClick}
              data-testid="run-button"
              title={blockedReason ?? undefined}
            >
              {runLabel}
            </Button>
          }
        />
      }
    >
      <RunWork>
        {/*
         * JOBS (2026-09-06 rework): the one table where the analysis is described, first on the
         * page and `data-tier="1"` (§8 — never closed by `RunWork`'s fill controller). A row names
         * its own subject, simulation, space, field and TARGET, which is 2.5.0's Subject ×
         * Simulation pair table with every per-job choice folded in.
         *
         * It is deliberately not wrapped in a plain `FormSection` alone for the fill controller's
         * sake — the `data-tier="1"` box is what keeps it out of the oscillation lane UC measured.
         */}
        <div data-tier="1">
          <FormSection title="Jobs" summary={analyzerJobsSummary(rows, group)}>
            <div style={{ gridColumn: "1 / -1" }}>
              {subjects.length === 0 ? (
                <EmptyState
                  message="No subjects in this project yet."
                  actionLabel="Go to Simulator"
                  onAction={() => navigate("/simulator")}
                />
              ) : (
                <AnalyzerJobRows
                  subjects={jobSubjects}
                  rows={rows}
                  onRowsChange={setRows}
                  fieldsFor={fieldsFor}
                  carrierOnlyFor={carrierOnlyFor}
                  group={group}
                  onGroupChange={setGroup}
                  activeRowId={activeRow?.id ?? null}
                  onActiveRowChange={setActiveRowId}
                  onOpenViewer={primarySubjectId ? openInViewer : undefined}
                />
              )}
            </div>
            {groupMismatch && (
              <div style={{ gridColumn: "1 / -1" }}>
                <Callout kind="warning">{groupMismatch}</Callout>
              </div>
            )}
            {!groupMismatch && incompleteTargetRow && (
              <div style={{ gridColumn: "1 / -1" }}>
                <Callout kind="warning">
                  {incompleteTargetReason(incompleteTargetRow)}
                </Callout>
              </div>
            )}
          </FormSection>
        </div>

      </RunWork>

      <ExistingOutputsDialog
        open={confirm !== null}
        onOpenChange={(open) => { if (!open) setConfirm(null); }}
        existing={confirm?.existing ?? 0}
        total={confirm?.total ?? 0}
        noun="analysis output"
        busy={running}
        onDecide={(decision) => {
          setConfirm(null);
          void runNow(decision);
        }}
      />
    </PageLayout>
  );
}

/**
 * Why the plan cannot resolve, in the order the form asks for it. The action bar prints this
 * verbatim and the primary carries it as a tooltip — never a silently disabled button
 * (DESIGN.md §4.2 rule 8).
 */
export function blockedReasonFor(state: {
  subjectsBlocked: string | null;
  /** Rows that name both a subject and a simulation. */
  rowCount: number;
  /** Group mode over rows that disagree about simulation, space, field or target. */
  groupMismatch?: string | null;
  /** Every runnable row carries a complete target of its own. */
  targetReady: boolean;
  /** The server's refusal of a job's plan (`planFailureReason`), quoted with its row. */
  planFailure?: string | null;
  /** The plan of the current specs has not resolved yet (debounce pending or request in flight). */
  planPending?: boolean;
  /** Two jobs writing one analysis folder (`collisionReason`). */
  outputCollision?: string | null;
}): string | null {
  // The table is what is empty, so that is what the button says — before the subject grammar's
  // "select at least one subject", which is not the truth about a page with no rows.
  if (state.rowCount === 0) return "Add a row with a subject and a simulation.";
  // The subject clause is the grammar's own (`pages/_shared/subjects`), so "no subject" and "this
  // subject cannot run" read identically here and on the other three run pages (J3).
  if (state.subjectsBlocked) return state.subjectsBlocked;
  if (state.groupMismatch) return state.groupMismatch;
  if (!state.targetReady) return "Complete the target before running.";
  // Only a complete table is planned, so what the plan says comes last.
  if (state.planFailure) return state.planFailure;
  if (state.planPending) return "Resolving the plan…";
  if (state.outputCollision) return state.outputCollision;
  return null;
}
