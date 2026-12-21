import { useEffect, useMemo, useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { getSurferSettings, putSurferSettings, type SurferSettings } from "../settings/api";
import { Workflow } from "lucide-react";
import { getSubjects, type Subject } from "../../api/client";
import type { PageDef } from "../../app/registry";
import { withAppDefaults } from "../../forms/appDefaults";
import { useSubject } from "../../app/subjectContext";
import { usePageSession, usePageSessionRef } from "../../app/pageSession";
import { createAjvResolver } from "../../forms/ajvResolver";
import { Button } from "../../ui/Button";
import { ActionBar } from "../../ui/Chrome";
import { InlineError } from "../../ui/Feedback";
import { PageLayout } from "../../ui/Layout";
import { notify, notifySubmitError } from "../../ui/Toast";
import { SubjectsField, notConvertedColumn, presenceColumns, subjectsBlockedReason } from "../_shared/subjects";
import {
  RunPanel,
  RunWork,
  jobCountLabel,
  planFailureReason,
  planModelFrom,
  stepsFor,
  planCounts,
  ExistingOutputsDialog,
  useRunShortcut,
  type PlanModel,
  type PlanStage,
} from "../_shared/run";
import {
  getSubjectDetail,
  planPre,
  submitPreGroup,
  type PlanResult,
  type PreprocessConfig,
  type QsiPrepSettings,
  type QsiReconSettings,
} from "./api";
import { defaultQsiPrepConfig, defaultQsiReconConfig, qsiPrepPreferences, qsiReconPreferences } from "./qsi";
import { QsiPrepDialog } from "./QsiPrepDialog";
import { TractographyDialog } from "./TractographyDialog";
import { QsiReconDialog } from "./QsiReconDialog";
import { PreprocessSteps } from "./PreprocessSteps";
import { defaultConfig } from "./config";
import { PRE_STAGE_HEADING, preRemovals } from "./removals";
import { InputScans, inputsBlockedReason, type BidsFilters } from "./InputScans";
import { PlanStepBanner, usePlanStepActions, usePlanStepEdit, type PlanStepTarget } from "../../app/proposals/stepForm";
import type { StepEdit } from "../../app/proposals/api";
import "./preprocess.css";

export type ExistingOutputPolicy = "skip" | "replace";

/** A catalog row plus the two booleans only `GET /api/catalog/subjects/{id}` carries. */
type SubjectRow = Subject & { has_dwi?: boolean; has_ct?: boolean };

/**
 * Pre-processing shows the whole readiness set — this is the general case J3 names, and the other
 * run pages take a subset of the same columns rather than inventing their own.
 */
const PRE_COLUMNS = [...presenceColumns<SubjectRow>({ dwi: true, ct: true }), notConvertedColumn<SubjectRow>()];

export { defaultConfig } from "./config";

export function toSubmitConfig(
  values: PreprocessConfig,
  subjectIds: string[],
  policy: ExistingOutputPolicy,
  preferences?: SurferSettings,
): PreprocessConfig {
  return {
    ...values,
    subject_ids: subjectIds,
    fastsurfer_threads: null,
    freesurfer_threads: null,
    charm_threads: null,
    charm_options: preferences?.charm_options ?? null,
    freesurfer_recon_all: preferences?.freesurfer_recon_all ?? true,
    freesurfer_subregions: preferences?.freesurfer_subregions ?? ["thalamus", "hippo-amygdala"],
    qsiprep_config: values.run_qsiprep ? { ...(preferences?.qsiprep_config ?? values.qsiprep_config ?? defaultQsiPrepConfig()), cpus: preferences?.effective_qsiprep_threads ?? null, memory_gb: preferences?.qsiprep_memory_gb ?? null, omp_threads: preferences?.qsiprep_omp_threads ?? preferences?.effective_qsiprep_threads ?? 1 } : null,
    qsi_recon_config: values.run_qsirecon ? { ...(preferences?.qsi_recon_config ?? values.qsi_recon_config ?? defaultQsiReconConfig()), cpus: preferences?.effective_qsirecon_threads ?? null, memory_gb: preferences?.qsirecon_memory_gb ?? null, omp_threads: preferences?.qsirecon_omp_threads ?? preferences?.effective_qsirecon_threads ?? 1 } : null,
    skip_existing_outputs: policy === "skip",
    replace_existing_outputs: policy === "replace",
  };
}

/** The form a plan step opens in (`stepForm.tsx`): the page's defaults under the step's config. */
export function preStepValues(step: PlanStepTarget): PreprocessConfig {
  return { ...defaultConfig(), ...(step.config as Partial<PreprocessConfig>), subject_ids: [] };
}

/** "Save to plan": the step's config with the form's values over it, for the selected subjects. */
export function preStepEdit(step: PlanStepTarget, values: PreprocessConfig, subjects: string[]): StepEdit {
  if (subjects.length === 0) throw new Error("Select at least one subject.");
  if (plannedSteps(values).length === 0) throw new Error("Select at least one processing step.");
  const config: Record<string, unknown> = { ...step.config, ...values };
  delete config.subject_ids; // the step's own field, below
  return { config, subject_ids: subjects };
}

/** Execution order mirrors `run_pipeline` in `tit/pre/structural.py` exactly. */
/**
 * The stage ids this configuration will run, in `tit.jobs.plans.plan_preprocessing`'s own G1..G6
 * order (FXU1). They are both the plan matrix's columns and the terminal preview's step list, so
 * the two can never disagree about what is about to happen.
 */
export function plannedStageIds(v: PreprocessConfig): string[] {
  const ids: string[] = [];
  if (v.convert_dicom) ids.push("G1");
  if (v.create_m2m) ids.push("G2a");
  if (v.run_fastsurfer) ids.push("G2b");
  if (v.run_freesurfer) ids.push("G2c");
  if (v.run_tissue_analysis) ids.push("G3");
  if (v.run_qsiprep) ids.push("G4");
  if (v.run_qsirecon) ids.push("G5");
  if (v.extract_dti) ids.push("G6");
  if (v.run_tractography) ids.push("G7");
  // No "report" id: a report is an attachment of the stage job that wrote it (charm: G2a, DTI:
  // G6), so it is neither a stage column nor a job (maintainer, 2026-09-07).
  return ids;
}

export function plannedSteps(v: PreprocessConfig): string[] {
  const steps: string[] = [];
  if (v.convert_dicom) steps.push("Convert DICOM to NIfTI");
  if (v.create_m2m) steps.push("SimNIBS charm + subject atlas");
  if (v.run_fastsurfer) steps.push("FastSurfer segmentation");
  if (v.run_freesurfer) steps.push("FreeSurfer reconstruction / subregions");
  if (v.run_tissue_analysis) steps.push("Tissue analysis");
  if (v.run_qsiprep) steps.push("QSIPrep");
  if (v.run_qsirecon) steps.push("QSIRecon");
  if (v.extract_dti) steps.push("Extract DTI tensor for SimNIBS");
  if (v.run_tractography) steps.push("Tractography");
  return steps;
}

/** The primary's label, from the plan: "Run preprocessing" for one subject, "Queue N jobs" past that. */
export function runLabelFor(subjectCount: number, jobCount: number): string {
  if (subjectCount <= 1) return "Run preprocessing";
  return `Queue ${jobCount || subjectCount} job${(jobCount || subjectCount) === 1 ? "" : "s"}`;
}

/** Debounces a value; the Plan panel re-fetches `POST /api/plan/pre` this long after the last edit. */
function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}

function PreprocessPage() {
  const { selection: shellSelection, id: shellSubject } = useSubject();
  const subjectsQuery = useQuery({ queryKey: ["subjects"], queryFn: () => getSubjects() });
  const subjects = useMemo<Subject[]>(() => subjectsQuery.data ?? [], [subjectsQuery.data]);

  // Seeded from the shell's subject spine, then page-owned: the batch table is this page's
  // Tier-1 control and must not re-scope the whole app when a row is unticked.
  // Session-scoped, per page (lane N2): this page unmounts on every navigation, so a plain
  // `useState` here threw the batch selection away every time the user looked at Jobs.
  const [selected, setSelected] = usePageSession<string[]>("subjects", () => shellSelection);
  const [lastShellSubject, setLastShellSubject] = useState(shellSubject);
  if (shellSubject !== lastShellSubject) {
    setLastShellSubject(shellSubject);
    if (shellSubject && !selected.includes(shellSubject)) setSelected([shellSubject, ...selected]);
  }

  const detailQueries = useQueries({
    queries: subjects.map((s) => ({
      queryKey: ["subject-detail", s.id],
      queryFn: () => getSubjectDetail(s.id),
      staleTime: 60_000,
    })),
  });
  // One row model for the shared control: the list row, plus the two booleans (`dwi`, `ct`) that
  // only the per-subject detail carries. A row whose detail has not landed yet simply reads those
  // two columns as missing rather than dropping them, so the table's columns never go ragged.
  const rows = useMemo<SubjectRow[]>(
    () =>
      subjects.map((s, i) => {
        const d = detailQueries[i]?.data;
        return { ...s, has_dwi: d?.has_dwi, has_ct: d?.has_ct };
      }),
    [subjects, detailQueries],
  );

  const policy: ExistingOutputPolicy = "skip";
  const [qsiPrepOpen, setQsiPrepOpen] = useState(false);
  const [qsiReconOpen, setQsiReconOpen] = useState(false);
  const [tractographyOpen, setTractographyOpen] = useState(false);
  const [existingOpen, setExistingOpen] = useState(false);
  const [checking, setChecking] = useState(false);
  const [pinnedJobId, setPinnedJobId] = usePageSession<string | null>("pinnedJob", null);
  // The jobs this Run press started: they keep their log and final status line in the terminal
  // after they finish, instead of the pane emptying itself the moment the run succeeds
  // (maintainer, 2026-09-07). Page-session state, like the pin, so navigating away and back keeps
  // the output; a new Run replaces it.
  const [startedJobIds, setStartedJobIds] = usePageSession<string[]>("startedJobs", []);

  // The checked steps are the user's too (N2). React Hook Form keeps them in its own store, which
  // dies with the component like any other, so the bag seeds `defaultValues` once and a
  // subscription writes every change back. Imperative (`usePageSessionRef`), not `usePageSession`:
  // `form.watch()` returns a fresh object on every render, so mirroring it through React state
  // would re-render on its own output for ever.
  const { read: readConfig, write: writeConfig } = usePageSessionRef<PreprocessConfig>("config");
  const form = useForm<PreprocessConfig>({
    resolver: createAjvResolver<PreprocessConfig>("PreprocessConfig"),
    defaultValues: { ...defaultConfig(), ...readConfig() },
  });
  const preferences = useQuery({ queryKey: ["surfer-settings"], queryFn: getSurferSettings });
  const queryClient = useQueryClient();
  const saveQsi = useMutation({ mutationFn: putSurferSettings,
    onSuccess: (next) => queryClient.setQueryData(["surfer-settings"], next),
    onError: (error) => notify.error(error.message),
  });
  const values = form.watch();
  useEffect(() => {
    const sub = form.watch((v) => writeConfig(v as PreprocessConfig));
    return () => sub.unsubscribe();
  }, [form, writeConfig]);

  // "Open in form" from a plan card: the step's config in this form, Save to plan instead of Run.
  const planStep = usePlanStepEdit({
    snapshot: () => ({ values: form.getValues(), selected }),
    load: (step) => {
      form.reset(preStepValues(step));
      setSelected(step.subjectIds);
    },
    restore: (stash) => {
      form.reset(stash.values);
      setSelected(stash.selected);
    },
  });
  const planActions = usePlanStepActions(planStep, () => preStepEdit(planStep.step!, form.getValues(), selected));

  const submitConfig = useMemo(() => toSubmitConfig(values, selected, policy, preferences.data), [values, selected, policy, preferences.data]);
  const steps = useMemo(() => plannedSteps(values), [values]);
  const stageIds = useMemo(() => plannedStageIds(values), [values]);
  // Columns = every stage this configuration runs, in run order — not only the ones the plan
  // happened to return a job for (FXU1). `stageIds` is a stable string, so the memo is honest.
  const stageColumns: PlanStage[] = useMemo(
    () => stageIds.map((id) => ({ id, label: PRE_STAGE_HEADING[id] ?? id })),
    [stageIds],
  );
  const previewSteps = useMemo(() => stepsFor("pre", stageIds), [stageIds]);
  const planKey = JSON.stringify({ submitConfig, selected });
  const debouncedPlanKey = useDebouncedValue(planKey, 400);

  const planQuery = useQuery({
    queryKey: ["plan-pre", debouncedPlanKey],
    queryFn: () => planPre(submitConfig, selected, false),
    enabled: selected.length > 0 && steps.length > 0,
  });
  const planCurrent = debouncedPlanKey === planKey && !planQuery.isFetching;
  const planData = planQuery.data as PlanResult | undefined;
  // The last plan answered: the scan choice stays on screen while a new plan resolves, instead of
  // vanishing and coming back.
  const [seenPlan, setSeenPlan] = useState<PlanResult | undefined>(undefined);
  if (planData && planData !== seenPlan) setSeenPlan(planData);
  const bidsFilters = (values.bids_filters ?? {}) as BidsFilters;

  // Every page's subject-side blocked wording comes from one function (J3); this page adds only
  // its own second clause. A sourcedata-only subject stays eligible — the DICOM stage is exactly
  // what onboards it (lane FX5) — so this page passes no `eligibility` and can only ever be
  // blocked by an empty selection.
  const blockedReason = subjectsBlockedReason(selected, [])
    ?? (steps.length === 0 ? "Select at least one processing step." : null)
    ?? (preferences.isPending ? "Loading pre-processing preferences…" : preferences.error ? "Could not load pre-processing preferences." : null)
    ?? (values.run_freesurfer && !submitConfig.freesurfer_recon_all && !submitConfig.freesurfer_subregions?.length
      ? "Select at least one FreeSurfer operation." : null)
    // The server refused the plan: its sentence, verbatim, is why Run is blocked (§4.2 rule 8) —
    // while the refused plan is the current one, not one a newer edit is replacing.
    ?? (debouncedPlanKey === planKey ? planFailureReason([{ error: planQuery.error }]) : null)
    ?? (debouncedPlanKey === planKey ? inputsBlockedReason(planData?.resolved?.inputs, planData?.warnings, bidsFilters) : null);

  const plan: PlanModel | null = useMemo(() => {
    if (blockedReason) return null;
    const result = planQuery.data as PlanResult | undefined;
    if (!result) return null;
    return planModelFrom("pre", result, selected, { stages: stageColumns });
  }, [blockedReason, planQuery.data, selected, stageColumns]);

  const submit = useMutation({
    // The policy comes from the decision, not from the page's own control: the shared
    // existing-outputs dialog is what the user just answered, and pressing "Replace and rerun"
    // there has to mean replace even if the segmented control below still says skip.
    mutationFn: (decision: ExistingOutputPolicy) =>
      submitPreGroup(toSubmitConfig(values, selected, decision, preferences.data), selected),
    onSuccess: (result) => {
      // `result.jobs.length` is not one-per-subject: the mock (and the real `plan_preprocessing`
      // DAG it mirrors) expands each subject into one job per configured stage (a report is
      // written by its own stage job, never a job of its own), so it is reported as a job
      // *count* alongside the subject count the user actually chose.
      notify.success(
        selected.length > 1
          ? `Queued preprocessing for ${selected.length} subjects (${result.jobs.length} jobs).`
          : `Queued preprocessing for ${selected[0]}.`,
      );
      // A new run takes the terminal over: drop any explicit pin and follow this press's jobs.
      setPinnedJobId(null);
      setStartedJobIds(result.jobs.map((job) => job.id));
    },
    onError: (error) => notifySubmitError("Could not queue preprocessing.", error),
  });

  function runNow(decision: ExistingOutputPolicy = policy): void {
    submit.mutate(decision);
  }

  async function handleRunClick(): Promise<void> {
    // §4.2 rule 8: the primary stays enabled and pressing it with an unresolvable plan says why,
    // rather than a silently dead button.
    if (blockedReason) {
      notify.error(blockedReason);
      return;
    }
    if (checking) return;
    // One question, one wording, on all four run pages (C3): if anything already has output, the
    // shared dialog asks. The answer is read from disk now, not from the plan on screen: that one
    // can predate a run that just finished or still be resolving, and this page submits "skip", so
    // the server has no reason to refuse and an outdated plan would skip everything silently.
    setChecking(true);
    try {
      const fresh = await queryClient.fetchQuery({
        queryKey: ["plan-pre", planKey],
        queryFn: () => planPre(submitConfig, selected, false),
        staleTime: 0,
      });
      const blocked = inputsBlockedReason(fresh.resolved?.inputs, fresh.warnings, bidsFilters);
      if (blocked) notify.error(blocked);
      else if (fresh.jobs.some((job) => job.exists)) setExistingOpen(true);
      else runNow();
    } catch (error) {
      notifySubmitError("Could not queue preprocessing.", error);
    } finally {
      setChecking(false);
    }
  }

  useRunShortcut(() => void handleRunClick(), !planStep.step);

  const counts = planCounts(plan);
  const digest = plan ? (jobCountLabel(plan) ?? "Resolving the plan…") : (blockedReason ?? "Resolving the plan…");
  const jobCount = plan?.stats.jobs ?? 0;

  return (
    // No page header: the nav rail already says which page this is (DESIGN.md §2.3).
    <PageLayout
      variant="run"
      rightPaneKind="run"
      rightPane={
        <RunPanel
          kind="pre"
          subjects={selected}
          pinnedJobId={pinnedJobId}
          startedJobIds={startedJobIds}
          onPinJob={setPinnedJobId}
          steps={previewSteps}
        />
      }
      actionBar={
        <ActionBar
          digest={digest}
          blocked={!!blockedReason}
          secondary={planStep.step ? planActions.secondary : undefined}
          primary={
            planStep.step ? planActions.primary : <Button
              variant="primary"
              loading={submit.isPending || checking}
              disabled={!!blockedReason}
              onClick={() => void handleRunClick()}
              data-testid="run-button"
              title={blockedReason ?? undefined}
            >
              {runLabelFor(selected.length, jobCount)}
            </Button>
          }
        />
      }
    >
      <RunWork>
        {planStep.step && <PlanStepBanner step={planStep.step} />}
        {/* Subjects (J1/J2): the one shared control, first, on every page that takes subjects.
            Open on mount here because batch selection *is* what this page is for — everywhere
            else it opens on the summary row's disclosure. */}
        <div data-tier="1">
          <SubjectsField
            subjects={rows}
            value={selected}
            onChange={setSelected}
            columns={PRE_COLUMNS}
            mode="per-subject"
            defaultOpen
            fill
            loading={subjectsQuery.isPending}
          />
          {subjectsQuery.error && (
            <InlineError message="Could not load the subject list." onAction={() => void subjectsQuery.refetch()} />
          )}
        </div>

        <PreprocessSteps values={values} onChange={(patch) => Object.entries(patch).forEach(([key,value]) => form.setValue(key as keyof PreprocessConfig, value))} onQsiPrep={() => setQsiPrepOpen(true)} onQsiRecon={() => setQsiReconOpen(true)} onTractography={() => setTractographyOpen(true)} />

        {/* Last, so appearing once a plan finds several scans moves nothing above it. */}
        <InputScans
          inputs={seenPlan?.resolved?.inputs ?? []}
          warnings={seenPlan?.warnings}
          filters={bidsFilters}
          // null, not {}, once nothing is chosen: the config's own "no filter".
          onChange={(next) => form.setValue("bids_filters", Object.keys(next).length ? next : null)}
        />

      </RunWork>

      {tractographyOpen && (
        <TractographyDialog
          open
          onOpenChange={setTractographyOpen}
          subject={selected[0]}
          atlas={values.tractography_atlas ?? "DK40"}
          seeds={values.tractography_seeds ?? 200_000}
          onSave={(atlas, seeds) => {
            form.setValue("tractography_atlas", atlas);
            form.setValue("tractography_seeds", seeds);
          }}
        />
      )}
      <QsiPrepDialog
        open={qsiPrepOpen}
        onOpenChange={setQsiPrepOpen}
        initial={{ ...defaultQsiPrepConfig(), ...(preferences.data?.qsiprep_config ?? values.qsiprep_config) }}
        onSave={(cfg: QsiPrepSettings) => saveQsi.mutate({ qsiprep_config: qsiPrepPreferences(cfg) })}
      />
      <QsiReconDialog
        open={qsiReconOpen}
        onOpenChange={setQsiReconOpen}
        initial={{ ...defaultQsiReconConfig(), ...(preferences.data?.qsi_recon_config ?? values.qsi_recon_config) }}
        onSave={(cfg: QsiReconSettings) => saveQsi.mutate({ qsi_recon_config: qsiReconPreferences(cfg) })}
      />
      <ExistingOutputsDialog
        open={existingOpen}
        onOpenChange={setExistingOpen}
        existing={counts.existing}
        total={counts.jobs}
        noun="pre-processing output"
        busy={submit.isPending}
        {...(planQuery.data ? preRemovals(planQuery.data as PlanResult) : {})}
        stale={!planCurrent}
        onDecide={(decision) => {
          setExistingOpen(false);
          runNow(decision);
        }}
      />
    </PageLayout>
  );
}

const page: PageDef = {
  id: "preprocess",
  title: "Pre-processing",
  purpose: "Convert, segment, and prepare subjects for simulation.",
  navGroup: "pipeline",
  order: 10,
  icon: Workflow,
  Component: withAppDefaults(PreprocessPage),
  enabled: true,
};

export default page;
