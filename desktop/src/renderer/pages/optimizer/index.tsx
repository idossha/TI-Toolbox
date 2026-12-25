/**
 * Optimizer — one page for every search, described as a **jobs table** (lane OJ, 2026-09-06).
 *
 * U7 merged `optimizer-flex` and `optimizer-ex` into one page because both ask "where do the
 * electrodes go for this target". What that merge kept from the PyQt tabs was the *shape* of a
 * tab: one page-level subject set, one method segment, one global TARGET / ELECTRODES / COST form.
 * The maintainer's screenshot of it ("No subjects selected", a global Subjects list) came with the
 * ask that closes the gap:
 *
 * > "create something similar logically to the Simulator and Analyzer: choose a subject, then an
 * > optimisation approach (Flex, Ex, mEx…) and configure each job exactly how they want, so users
 * > create a list of jobs and run them."
 *
 * So the page is now the same §4.7 grammar as the other two run pages: **one row is one search**,
 * the row owns its subject, its method, its net or leadfield, its goal, its target and its whole
 * form, and there is nothing global left — per 2.5.0 there never was anything global here, because
 * the "Global Parameters" box was per *tab*, which is per method, which is per row.
 *
 * What did not change: `POST /api/plan/{kind}` per job, `planModelFrom`, the existing-outputs
 * dialog (C3), the disabled-Run grammar (§4.2 rule 8) and the one shared `RoiPicker` — only their
 * scope did, from the page to the row.
 *
 * One deliberate difference from the Simulator: **one Run click is one submission per job kind**,
 * not one submission full stop. `POST /api/jobs/groups` takes a single `kind`
 * (`tit/jobs/plans.py::GROUP_KINDS`), so a table mixing Flex and Ex rows cannot be one group
 * without a server change. The page states this in its own success message rather than pretending
 * otherwise.
 */
import { useEffect, useMemo, useState } from "react";
import { Info, Target, Workflow } from "lucide-react";
import { useMutation, useQueries, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import type { PageDef } from "../../app/registry";
import { ApiError } from "../../api/client";
import { withAppDefaults } from "../../forms/appDefaults";
import { useSubject } from "../../app/subjectContext";
import { usePageSession } from "../../app/pageSession";
import { useJobsStream } from "../../app/jobs/useJobsStream";
import { PageLayout, FormSection, PaneHeaderControls, usePaneController } from "../../ui/Layout";
import { ActionBar } from "../../ui/Chrome";
import { Button, IconButton } from "../../ui/Button";
import { Popover } from "../../ui/Overlay";
import { Callout, EmptyState } from "../../ui/Feedback";
import { notify, notifySubmitError } from "../../ui/Toast";
import { getAtlases, getAtlasRegions, type Atlas, type AtlasLookup, type RoiValue } from "../_shared/roi";
import { PlanStepBanner, usePlanStepActions, usePlanStepEdit, type PlanStepTarget } from "../../app/proposals/stepForm";
import { optStepEdit, optStepRows } from "./planStep";
import { subjectsBlockedReason } from "../_shared/subjects";
import {
  RunPanel,
  RunWork,
  planCounts,
  jobCountLabel,
  ExistingOutputsDialog,
  collisionReason,
  isExistingOutputsConflict,
  mergePlanResults,
  planFailureReason,
  planModelFrom,
  stepsFor,
  submitJobGroup,
  useRunShortcut,
  type GroupKind,
  type PlanKind,
  type PlanModel,
  type PlanResult,
  type PlanStage,
} from "../_shared/run";
import { TargetPreview, type TargetElectrodes } from "../_shared/scene/TargetPreview";
import { BucketLegend } from "../../ui/ChannelLegend";
import {
  POOL_KEY,
  bucketChannels,
  bucketLegendRows,
  exBucketView,
  mexBucketView,
  resolveActiveBucket,
  toggleBucketElectrode,
} from "./buckets";
import { useOpenInViewer } from "../../app/openInViewer";
import { getEegNets, getLeadfields, planFor, submitLeadfieldJob, validateFor, type EegNet, type Leadfield, type LeadfieldElectrode } from "./api";
import { LeadfieldStepDialog, type LeadfieldRequest } from "./LeadfieldStepDialog";
import { electrodesForNet, keepElectrodesOnNet, leadfieldPathFor, defaultNet } from "./nets";
import { OptimizerJobRows, type OptimizerSubject } from "./JobRows";
import { exPlanSentence, type ExPlanCount } from "./cost";
import { automaticRunName, flexOutputFolder, jobsForRow, optimizerOutputClaims, rowFormReason, validateJobs, type OptimizerJobSpec } from "./plan";
import {
  emptyOptimizerRow,
  isRunnableOptimizerRow,
  optimizerJobsSummary,
  OPT_METHOD_LABEL,
  rowJobKind,
  rowPlanKind,
  type OptimizerRow,
  isFlexMethod,
  withRoi,
} from "./rows";
import "./optimizer.css";

/** The plan grid's columns: the three families, counted per subject (`cellDetail="counts"`). */
const PLAN_STAGES: PlanStage[] = [
  { id: "flex", label: "Flex" },
  { id: "ex", label: "Ex" },
  { id: "mex", label: "mEx" },
];

function useDebounced<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return debounced;
}

/**
 * Atlas paths, resolved **per (subject, atlas kind)** from the same query key the picker uses — a
 * cache hit, not a second request.
 *
 * Per subject, not once: an atlas id (`"DK40"`) is the same string for every subject but its path
 * is not (`derivatives/…/sub-<id>/…`). Now that a row names its own subject, a page-wide resolver
 * would point every job at the first row's anatomy — the U16 defect, made per row.
 */
interface AtlasKey {
  subject: string;
  kind: "cortical" | "subcortical";
  space: "subject" | "mni" | undefined;
}

function atlasKeyOf(subject: string, roi: RoiValue): AtlasKey | null {
  if (!subject) return null;
  if (roi.mode === "cortical") return { subject, kind: "cortical", space: undefined };
  if (roi.mode === "subcortical") return { subject, kind: "subcortical", space: roi.space };
  return null;
}

function atlasKeyId(k: AtlasKey): string {
  return `${k.subject}|${k.kind}|${k.space ?? ""}`;
}

/** One query per distinct (subject, kind, space) the table asks about; react-query de-duplicates
 *  the rest, so N rows on one subject cost one request. */
function useAtlasResolver(keys: AtlasKey[]): (subject: string, roi: RoiValue) => (atlas: string) => AtlasLookup | undefined {
  const results = useQueries({
    queries: keys.map((k) => ({
      queryKey: k.kind === "subcortical" ? ["atlases", k.subject, "subcortical", k.space] : ["atlases", k.subject, "cortical"],
      queryFn: () => getAtlases(k.subject, k.kind, k.space),
    })),
  });
  const byId: Record<string, Atlas[] | undefined> = {};
  keys.forEach((k, i) => {
    byId[atlasKeyId(k)] = results[i]?.data;
  });
  return (subject: string, roi: RoiValue) => {
    const key = atlasKeyOf(subject, roi);
    const list = key ? byId[atlasKeyId(key)] : undefined;
    return (atlasId: string) => list?.find((a) => a.id === atlasId);
  };
}

type QueryClient = ReturnType<typeof useQueryClient>;

/**
 * A plan step's rows (`planStep.ts`) with the catalog they are read against: the subject's atlases
 * (to find an ROI's atlas by its path) and its regions' names, under the picker's own query keys.
 */
async function loadStepRows(queryClient: QueryClient, step: PlanStepTarget): Promise<{ rows: OptimizerRow[]; unresolved: boolean }> {
  const subject = step.subjectIds[0] ?? "";
  const atlasLists = await Promise.all(
    ([["cortical", undefined], ["subcortical", "subject"], ["subcortical", "mni"]] as const).map(([kind, space]) =>
      queryClient
        .fetchQuery({
          queryKey: kind === "subcortical" ? ["atlases", subject, kind, space] : ["atlases", subject, kind],
          queryFn: () => getAtlases(subject, kind, space),
        })
        .catch(() => [] as Atlas[]),
    ),
  );
  let unresolved = false;
  const rows = optStepRows(step, atlasLists.flat(), () => (unresolved = true));
  const named = async (roi: RoiValue): Promise<RoiValue> => {
    if ((roi.mode !== "cortical" && roi.mode !== "subcortical") || !roi.atlas) return roi;
    const atlas = roi.atlas;
    const regions = roi.mode === "cortical"
      ? (await Promise.all((["lh", "rh"] as const).map((hemi) => queryClient.fetchQuery({ queryKey: ["atlas-regions", subject, atlas, hemi], queryFn: () => getAtlasRegions(subject, atlas, hemi) }).catch(() => [])))).flat()
      : await queryClient.fetchQuery({ queryKey: ["atlas-regions", subject, atlas, roi.space], queryFn: () => getAtlasRegions(subject, atlas) }).catch(() => []);
    const name = (id: number, hemi?: string) => regions.find((r) => r.id === id && (roi.mode !== "cortical" || (r.hemi ?? hemi) === hemi))?.name;
    return { ...roi, regions: roi.regions.map((r) => ({ ...r, name: name(r.id, r.hemi) ?? r.name })) } as RoiValue;
  };
  const roi = rows[0] ? await named(rows[0].roi) : undefined;
  const nonRoi = rows[0] ? await named(rows[0].nonRoi) : undefined;
  return { rows: rows.map((r) => ({ ...r, roi: roi ?? r.roi, nonRoi: nonRoi ?? r.nonRoi })), unresolved };
}

function OptimizerPage() {
  const navigate = useNavigate();
  const launchViewer = useOpenInViewer();
  const queryClient = useQueryClient();
  const { id: shellSubject, subjects: projectSubjects } = useSubject();
  // Finished leadfield jobs refresh `["leadfields"]` through app/jobs/invalidation.ts.
  const jobsStream = useJobsStream();

  // `usePageSession` for everything the user decided (lane N2): the page unmounts on every
  // navigation, and a table of assembled jobs is exactly the thing a step onto Results must not
  // throw away.
  const [rows, setRows] = usePageSession<OptimizerRow[]>("jobRows", []);
  const [leadfieldJobs, setLeadfieldJobs] = usePageSession<Record<string, string>>("leadfieldJobs", {});
  const [activeRowId, setActiveRowId] = usePageSession<string | null>("activeRow", null);
  /**
   * The bucket the next electrode click in the scene pane fills — "the bucket last focused in the
   * row editor", and E1+ (or the pool) until the user focuses one.
   *
   * Page state rather than row state because it is not part of the search: it is where the user's
   * attention is, it survives the editor dialog closing, and a row that carried it would write it
   * into a config it has no field for.
   */
  const [activeBucket, setActiveBucket] = usePageSession<string | null>("activeBucket", null);
  const [pinnedJobId, setPinnedJobId] = usePageSession<string | null>("pinnedJob", null);
  // The jobs this Run press started: they keep their log and final status line in the terminal
  // after they finish, instead of the pane emptying itself the moment the run succeeds
  // (maintainer, 2026-09-07). Page-session state, like the pin, so navigating away and back keeps
  // the output; a new Run replaces it.
  const [startedJobIds, setStartedJobIds] = usePageSession<string[]>("startedJobs", []);
  /** The open existing-outputs question and its count — from the plan, or from a refetched one. */
  const [confirmExisting, setConfirmExisting] = useState<number | null>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  /** Groups a Run press queued before a later group failed, for that job list: a re-press sends only the rest. */
  const [accepted, setAccepted] = useState<{ sig: string; kinds: GroupKind[]; ids: string[] } | null>(null);
  const scenePane = usePaneController({ pageId: "optimizer", name: "run" });

  // Only subjects with a head model are asked about: `GET /api/catalog/{leadfields,atlases}`
  // answers 404 for a subject with no `m2m_<id>/`, and react-query retries a failure three times.
  const modelled = useMemo(() => projectSubjects.filter((s) => s.has_m2m).map((s) => s.id), [projectSubjects]);

  const netQueries = useQueries({
    queries: modelled.map((id) => ({ queryKey: ["eeg-nets", id], queryFn: () => getEegNets(id), staleTime: 60_000 })),
  });
  const netsBySubject: Record<string, EegNet[] | undefined> = {};
  modelled.forEach((id, i) => {
    netsBySubject[id] = netQueries[i]?.data;
  });

  // Leadfields are only fetched once the table actually has an Ex/mEx row: a 3 GB HDF5 listing is
  // a directory read, but a page with no exhaustive search has nothing to do with the answer.
  const wantsLeadfields = rows.some((r) => r.method === "ex");
  const leadfieldQueries = useQueries({
    queries: modelled.map((id) => ({ queryKey: ["leadfields", id], queryFn: () => getLeadfields(id), enabled: wantsLeadfields, staleTime: 60_000 })),
  });
  const leadfieldsBySubject: Record<string, Leadfield[] | undefined> = {};
  modelled.forEach((id, i) => {
    leadfieldsBySubject[id] = leadfieldQueries[i]?.data;
  });

  // An Ex/mEx row with no net yet takes the subject's first computed leadfield as soon as the
  // listing arrives; with none computed it takes the first EEG net, so the row shows "Generate
  // leadfield" instead of an empty cell the user has to discover.
  const leadfieldsLoaded = modelled.map((id) => (leadfieldsBySubject[id] ? "1" : "0")).join("");
  useEffect(() => {
    const filled = rows.map((r) => {
      if (isFlexMethod(r.method) || !r.subjectId || r.net !== null || !leadfieldsBySubject[r.subjectId]) return r;
      const net = defaultNet(leadfieldsBySubject[r.subjectId], netsBySubject[r.subjectId]);
      return net ? { ...r, net } : r;
    });
    if (filled.some((r, i) => r !== rows[i])) setRows(filled);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, leadfieldsLoaded]);

  // An Ex/mEx row holds only electrodes its net has (`keepElectrodesOnNet`): switching the net —
  // in the table, in the editor's leadfield strip, or by the default above — drops the labels the
  // new net lacks and says which, instead of keeping a job whose leadfield has no field for them.
  // A functional update, so it cannot undo the default-net fill that may land in the same commit.
  const netsLoaded = modelled.map((id) => (netsBySubject[id] ? "1" : "0")).join("");
  useEffect(() => {
    const onNet = (r: OptimizerRow) => keepElectrodesOnNet(r, electrodesForNet(netsBySubject[r.subjectId], r.net));
    const notes = rows.flatMap((r, i) => {
      const { dropped } = onNet(r);
      return dropped.length ? [`Job ${i + 1}: removed ${dropped.join(", ")} — not on ${r.net}.`] : [];
    });
    if (notes.length === 0) return;
    setRows((previous) => previous.map((r) => onNet(r).row));
    notify.info(notes.join(" "));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, netsLoaded]);

  // The page starts with one row on the shell's subject: a table whose first act is "press Add
  // job" would make the page's own subject a thing to discover (the Simulator's own seeding).
  const [seeded, setSeeded] = useState(false);
  if (!seeded && rows.length === 0 && modelled.length > 0) {
    setSeeded(true);
    const first = emptyOptimizerRow({ subjectId: shellSubject && modelled.includes(shellSubject) ? shellSubject : modelled[0] });
    setRows([first]);
    setActiveRowId(first.id);
  }

  const atlasKeys = useMemo(() => {
    const seen = new Map<string, AtlasKey>();
    for (const row of rows) {
      for (const roi of [row.roi, row.nonRoi]) {
        const k = atlasKeyOf(row.subjectId, roi);
        if (k) seen.set(atlasKeyId(k), k);
      }
    }
    return [...seen.values()];
  }, [rows]);
  const atlasFor = useAtlasResolver(atlasKeys);

  const leadfieldFor = (subject: string, net: string | null): string | null =>
    leadfieldPathFor(leadfieldsBySubject[subject], net);
  const hasLeadfield = (row: OptimizerRow): boolean => leadfieldFor(row.subjectId, row.net) !== null;

  const runnableRows = rows.filter((r) => isRunnableOptimizerRow(r, hasLeadfield));
  // Stable identity, so the plan model is not rebuilt on every render: subject ids carry no commas
  // (they are BIDS labels), so the joined string is a faithful key for the list.
  const planSubjectsSig = [...new Set(runnableRows.map((r) => r.subjectId))].join(",");
  const planSubjects = useMemo(() => (planSubjectsSig ? planSubjectsSig.split(",") : []), [planSubjectsSig]);

  /**
   * Every job the table will queue, in row order — the one list the plan, the digest, the count
   * and the submission all read, so none of them can promise a job another does not queue.
   *
   * Derived every render rather than memoized, and then **debounced as a string**: `useQueries`
   * hands back a fresh array each render, so every resolver above it is a fresh closure and a
   * `useMemo` over them could only ever be keyed on a serialisation anyway (the Simulator's
   * `useSimPlan` reached the same conclusion). Debouncing the JSON and parsing it back is what
   * makes `debouncedJobs` stable — a new array identity every 400 ms would re-arm its own timer.
   */
  const jobs = runnableRows.flatMap((row) => jobsForRow(row, { atlas: atlasFor, leadfield: leadfieldFor }));
  const jobsSig = JSON.stringify(jobs);
  const debouncedSig = useDebounced(jobsSig, 400);
  const debouncedJobs = useMemo(() => JSON.parse(debouncedSig) as OptimizerJobSpec[], [debouncedSig]);

  // One `POST /api/plan/{kind}` per job, exactly as the Simulator plans one per (subject, montage)
  // row: a job's config is its own, so it is the only thing that can be planned.
  const planQueries = useQueries({
    queries: debouncedJobs.map((job) => ({
      queryKey: ["plan", job.kind, job.rowId, job.subject, JSON.stringify(job.config), false],
      // A 4xx is the server refusing this config: asking again gives the same answer, later.
      retry: (count: number, error: Error) => !(error instanceof ApiError && error.status >= 400 && error.status < 500) && count < 2,
      queryFn: async () => {
        if (job.stage !== "flex") return { plan: await planFor(job.kind, job.config, [job.subject], false), config: job.config };
        const config = job.config as Record<string, unknown>;
        // Ask the server for this subject's root, then plan the exact destination we will submit.
        const base = await planFor(job.kind, { ...config, output_folder: null }, [job.subject], false);
        const folder = base.jobs[0]?.output_dir;
        if (!folder) throw new Error("The server did not resolve the run folder.");
        const resolved = { ...config, output_folder: flexOutputFolder(folder, String(config.output_folder ?? ""), automaticRunName(job.rowId)) };
        return { plan: await planFor(job.kind, resolved, [job.subject], false), config: resolved };
      },
    })),
  });

  const planResults = planQueries.map((q) => q.data?.plan as PlanResult | undefined);
  /**
   * What the server plan says about each Ex row's count — the only count that knows a minimum
   * electrode distance, which needs the leadfield's positions. A row's plan is read only while it
   * is of that row's configs on screen (a plan's data is keyed by its config, so a refetch of the
   * same config may show), so a stale number never sits beside a new distance.
   */
  const exPlanCounts: Record<string, ExPlanCount> = {};
  for (const row of rows) {
    if (row.method !== "ex" || rowJobKind(row) !== "ex") continue;
    const current = jobs.filter((j) => j.rowId === row.id);
    const i = debouncedJobs.findIndex((j) => j.rowId === row.id);
    const query = planQueries[i];
    const space = planResults[i]?.resolved?.search_space as { n_combinations?: number; n_current_ratios?: number; min_electrode_distance_applied?: boolean } | undefined;
    if (current.length === 0) exPlanCounts[row.id] = { state: "unplannable" };
    else if (i < 0 || !query || JSON.stringify(current) !== JSON.stringify(debouncedJobs.filter((j) => j.rowId === row.id))) exPlanCounts[row.id] = { state: "pending" };
    else if (query.error) exPlanCounts[row.id] = { state: "failed", message: planFailureReason([{ error: query.error }]) ?? "The plan request failed." };
    else if (typeof space?.n_combinations === "number") {
      exPlanCounts[row.id] = {
        state: "counted",
        combinations: space.n_combinations,
        ratios: space.n_current_ratios ?? 0,
        applied: space.min_electrode_distance_applied === true,
        warnings: planResults[i]?.warnings ?? [],
      };
    } else exPlanCounts[row.id] = { state: "pending" };
  }
  const allPlanned = planResults.length > 0 && planResults.every((r) => r !== undefined) && planQueries.every((q) => q.isSuccess && !q.isFetching);
  /** The signature the derived plan objects are keyed on: which queries have answered, and when. */
  const planSig = `${debouncedSig.length}:${planQueries.map((q) => `${q.status}@${q.dataUpdatedAt}`).join("|")}`;

  /** `merged.jobs[i]` → the family column that job belongs in. Built alongside the merge so the
   *  grid's `stageFor` never has to guess a kind back out of an output directory. */
  const stageByJobIndex = useMemo(() => {
    const out: string[] = [];
    debouncedJobs.forEach((job, i) => {
      for (let k = 0; k < (planResults[i]?.jobs.length ?? 0); k++) out.push(job.stage);
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- planResults is a fresh array every render.
  }, [planSig]);

  const merged = useMemo(
    () => (allPlanned ? mergePlanResults(planResults as PlanResult[]) : undefined),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- planResults is a fresh array every render.
    [allPlanned, planSig],
  );

  const subjectsBlocked = subjectsBlockedReason(
    planSubjects,
    planSubjects
      .map((id) => ({ id, reason: projectSubjects.find((s) => s.id === id)?.has_m2m === false ? "no head model (m2m)" : undefined }))
      .filter((b): b is { id: string; reason: string } => !!b.reason),
  );

  /** The row a job came from, as the table numbers it — what every blocked sentence names. */
  const rowNumber = (rowId: string): number => rows.findIndex((r) => r.id === rowId) + 1;
  // What the server said about the planned jobs: the first refusal, in its own words, and the
  // first folder two jobs would both write (one group runs its jobs one after another, so the
  // second would silently replace the first's results).
  const planFailure = planFailureReason(debouncedJobs.map((job, i) => ({ label: `Job ${rowNumber(job.rowId)}`, error: planQueries[i]?.error })));
  const outputCollision = allPlanned ? collisionReason(optimizerOutputClaims(debouncedJobs, planResults, rowNumber)) : null;

  const blockedReason = useMemo<string | null>(() => {
    // §4.7 rule 3: the disabled sentence states the TABLE being empty before it states anything
    // about subjects — an empty table is not a subject problem.
    if (rows.length === 0) return "Add a search job.";
    const staleNetwork = rows.findIndex((row) => row.roi.mode === "network" && row.roi.stale);
    if (staleNetwork >= 0) return `Job ${staleNetwork + 1}: the network changed. Open it and press Use this network.`;
    if (runnableRows.length === 0) return "Complete a job: choose a subject, a target, and (for Ex/mEx) a leadfield.";
    if (subjectsBlocked) return subjectsBlocked;
    for (const [i, row] of runnableRows.entries()) {
      const reason = rowFormReason(row);
      if (reason) return `Job ${rows.indexOf(row) + 1}: ${reason}`;
      void i;
    }
    if (jobs.length === 0) return "No job resolves to a target yet.";
    if (jobsSig === debouncedSig && planFailure) return planFailure;
    if (jobsSig !== debouncedSig || !allPlanned) return "Resolving the run folders…";
    for (const row of runnableRows) {
      // A distance that leaves no montage: the runner would refuse it with this sentence.
      const refusal = row.ex.minElectrodeDistance > 0 ? exPlanSentence(exPlanCounts[row.id]) : null;
      if (refusal) return `Job ${rows.indexOf(row) + 1}: ${refusal}`;
    }
    if (outputCollision) return outputCollision;
    return null;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- exPlanCounts is derived from planSig.
  }, [rows, runnableRows, subjectsBlocked, jobs, jobsSig, debouncedSig, allPlanned, planFailure, outputCollision, planSig]);

  /** The panel's own kind — the family of the first job, which is what its step list describes. */
  const planKind: PlanKind = runnableRows[0] ? rowPlanKind(runnableRows[0]) : "flex";

  const plan: PlanModel | null = useMemo(
    () =>
      merged
        ? planModelFrom(planKind, merged, planSubjects, {
            blockedReason,
            stages: PLAN_STAGES,
            stageFor: (_job, index) => stageByJobIndex[index] ?? "flex",
          })
        : null,
    [merged, planKind, planSubjects, blockedReason, stageByJobIndex],
  );

  const counts = planCounts(plan);
  const digest = plan ? (jobCountLabel(plan) ?? "Resolving the plan…") : (blockedReason ?? "Resolving the plan…");

  /** The (subject, net) whose Generate-leadfield step is open: the user picks its electrode first. */
  const [leadfieldStep, setLeadfieldStep] = useState<LeadfieldRequest | null>(null);
  type LeadfieldSubmit = LeadfieldRequest & { electrode: LeadfieldElectrode; overwrite?: boolean };
  /** A regeneration the server refused (409) pending the existing-outputs answer. */
  const [confirmLeadfield, setConfirmLeadfield] = useState<LeadfieldSubmit | null>(null);
  const generateLeadfield = useMutation({
    mutationFn: ({ subject, net, electrode, overwrite }: LeadfieldSubmit) => submitLeadfieldJob(subject, net, electrode, overwrite),
    onSuccess: (job, { subject, net }) => {
      setLeadfieldJobs((previous) => ({ ...previous, [JSON.stringify([subject, net])]: job.id }));
      notify.success(`Queued: leadfield generation for ${net}`);
      void queryClient.invalidateQueries({ queryKey: ["leadfields", subject] });
    },
    onError: (e, variables) => {
      if (isExistingOutputsConflict(e) && !variables.overwrite) setConfirmLeadfield(variables);
      else notifySubmitError("Could not queue the leadfield job.", e);
    },
  });

  function leadfieldGenerationState(subject: string, net: string | null): string | null {
    if (!net) return null;
    if (generateLeadfield.isPending && generateLeadfield.variables?.subject === subject && generateLeadfield.variables.net === net) return "Queuing…";
    const id = leadfieldJobs[JSON.stringify([subject, net])];
    if (!id) return null;
    const state = jobsStream.jobs[id]?.state;
    if (!state || state === "queued") return "Queued…";
    if (state === "running") return "Generating…";
    if (state === "succeeded" && !leadfieldFor(subject, net)) return "Finishing…";
    return null;
  }

  const submit = useMutation({
    mutationFn: async (policy: "ask" | "skip" | "replace") => {
      const overwriteFlag = policy === "replace";
      if (jobs.length === 0) throw new Error("Complete a job row.");
      // `POST /api/jobs/groups` takes ONE kind (`GROUP_KINDS`), so a mixed table is one group per
      // kind — in kind order, so the message can name them. Everything else about the submission
      // is unchanged: each job travels as its own `subject_configs` entry carrying its own
      // subject, and the server forces each config's `subject_id` to match.
      const byKind = new Map<GroupKind, OptimizerJobSpec[]>();
      if (jobsSig !== debouncedSig || !allPlanned) throw new Error("Wait for the current plan.");
      // Skip queues only the new searches — the server refuses an existing output without
      // `overwrite` — judged from a refetched plan, not the cached one.
      const plans = policy === "skip" ? await refetchPlans() : planQueries;
      for (const [index, job] of jobs.entries()) {
        const planned = plans[index]!.data!;
        if (policy === "skip" && planned.plan.jobs.some((j) => j.will_overwrite)) continue;
        const resolved = { ...job, config: planned.config };
        byKind.set(job.kind, [...(byKind.get(job.kind) ?? []), resolved]);
      }
      const resumed = accepted?.sig === jobsSig ? accepted : null;
      for (const kind of resumed?.kinds ?? []) byKind.delete(kind);
      if (byKind.size === 0) return { jobs: 0, kinds: [], startedIds: [] };

      // Validate EVERY config before anything is queued — not one representative per kind, which
      // let a later row of the same kind through unchecked — and a validate request that fails
      // blocks too, rather than being read as "valid".
      const problems = await validateJobs(
        [...byKind.values()].flat().map((job) => ({ kind: job.kind, config: job.config, label: `Job ${rowNumber(job.rowId)}` })),
        validateFor,
      );
      if (problems.length > 0) {
        setValidationErrors(problems);
        throw new Error("invalid");
      }
      setValidationErrors([]);

      const startedIds: string[] = [...(resumed?.ids ?? [])];
      const queued: GroupKind[] = [];
      for (const [kind, group] of byKind) {
        const subjectIds = [...new Set(group.map((j) => j.subject))];
        try {
          const result = await submitJobGroup(kind, group[0]!.config, subjectIds, {
            subjectConfigs: group.map((j) => ({ subject_id: j.subject, config: j.config })),
            tags: group.length > 1 ? [`${kind}-batch`] : [],
            overwrite: overwriteFlag,
          });
          startedIds.push(...result.jobs.map((job) => job.id));
          queued.push(kind);
        } catch (error) {
          // Earlier groups are queued (not atomic, §7.5): say so, follow them, remember them so a
          // re-press sends only the rest, and re-plan so a flex folder they took is not reused.
          if (queued.length > 0) {
            setAccepted({ sig: jobsSig, kinds: [...(resumed?.kinds ?? []), ...queued], ids: startedIds });
            setPinnedJobId(null);
            setStartedJobIds(startedIds);
            notify.success(`Queued the ${queued.join(", ")} searches; the ${kind} searches were not queued.`);
            void queryClient.invalidateQueries({ queryKey: ["plan"] });
          }
          throw error;
        }
      }
      setAccepted(null);
      return { jobs: [...byKind.values()].reduce((n, group) => n + group.length, 0), kinds: [...byKind.keys()], startedIds };
    },
    onSuccess: async ({ jobs: n, kinds, startedIds }) => {
      if (n === 0) {
        notify.info("Nothing to queue: every selected search already has output.");
        return;
      }
      notify.success(
        n === 1
          ? `Queued: ${OPT_METHOD_LABEL[kinds[0] as keyof typeof OPT_METHOD_LABEL] ?? kinds[0]} search.`
          : `Queued ${n} searches in ${kinds.length} group${kinds.length === 1 ? "" : "s"} (${kinds.join(", ")}).`,
      );
      // A new run takes the terminal over: drop any explicit pin and follow this press's jobs.
      setPinnedJobId(null);
      setStartedJobIds(startedIds);
      await queryClient.invalidateQueries({ queryKey: ["plan"] });
    },
    onError: async (e) => {
      if ((e as Error).message === "invalid") return;
      // The plan the Run press read can lag the disk; the server's refusal asks the question instead.
      if (isExistingOutputsConflict(e)) {
        const fresh = await refetchPlans().catch(() => []);
        const existing = fresh.reduce((n, q) => n + (q.data?.plan.jobs.filter((j) => j.will_overwrite).length ?? 0), 0);
        if (existing > 0) {
          setConfirmExisting(existing);
          return;
        }
      }
      notifySubmitError("Could not queue the search.", e);
    },
  });

  /** Every job's plan, refetched now — what Skip and a refused submission judge the disk by. */
  function refetchPlans() {
    return Promise.all(planQueries.map((q) => q.refetch()));
  }

  // "Open in form" from a plan card: the step's rows in this table, Save to plan instead of Run.
  const planStep = usePlanStepEdit({
    snapshot: () => ({ rows, activeRowId }),
    load: async (step) => {
      const loaded = await loadStepRows(queryClient, step);
      setRows(loaded.rows);
      setActiveRowId(loaded.rows[0]?.id ?? null);
      if (loaded.unresolved) notify.info("The step's target is not in this subject's atlas catalog; choose it again before saving.");
    },
    restore: (stash) => {
      setRows(stash.rows);
      setActiveRowId(stash.activeRowId);
    },
  });
  const planActions = usePlanStepActions(planStep, () => optStepEdit(planStep.step!, rows, { atlas: atlasFor, leadfield: leadfieldFor }));

  function handleRunClick(): void {
    // §4.2 rule 8: the primary stays enabled; pressing it with an unresolvable plan says why.
    if (blockedReason) {
      notify.error(blockedReason);
      return;
    }
    // The one existing-outputs question (C3), unchanged.
    if (counts.existing > 0) {
      setConfirmExisting(counts.existing);
      return;
    }
    submit.mutate("ask");
  }
  useRunShortcut(handleRunClick, !planStep.step);

  const runLabel = jobs.length > 1 ? `Run ${jobs.length} searches` : "Run search";

  const jobSubjects: OptimizerSubject[] = useMemo(() => {
    const anyModel = projectSubjects.some((s) => s.has_m2m);
    return projectSubjects.map((s) => ({
      id: s.id,
      blockedReason: s.has_m2m || !anyModel ? undefined : "no head model (m2m)",
    }));
  }, [projectSubjects]);

  // Cortical targets retain atlas picking; other targets show read-only extents from the form.
  const activeRow = rows.find((r) => r.id === activeRowId) ?? rows[0] ?? null;

  /**
   * The electrode cap the pane draws for the active row, and its buckets as colours.
   *
   * `undefined` for a Flex row or a row with no net: there is no cap to draw and no bucket to
   * click into, so the pane stays the target pane it has always been.
   */
  const paneElectrodes = ((): TargetElectrodes | undefined => {
    if (!activeRow || activeRow.method !== "ex" || !activeRow.net) return undefined;
    const view = activeRow.exPairs === 4 ? mexBucketView(activeRow.mex) : exBucketView(activeRow.ex);
    const bucket = resolveActiveBucket(view, activeBucket);
    return {
      net: activeRow.net,
      channels: bucketChannels(view),
      legend: (
        <BucketLegend buckets={bucketLegendRows(view)} activeKey={bucket} onActivate={setActiveBucket} />
      ),
      onPick: (name: string) => {
        // The row's form is the only owner: the pick is written back through the same object the
        // editor's own selection lists write, and the new colours come back down as `channels`.
        const next = toggleBucketElectrode(view, bucket, name);
        setRows(
          rows.map((r) =>
            r.id !== activeRow.id
              ? r
              : bucket === POOL_KEY
                ? { ...r, ex: { ...r.ex, pool: next[POOL_KEY] ?? [] } }
                : r.exPairs === 4
                  ? { ...r, mex: { ...r.mex, buckets: next } }
                  : { ...r, ex: { ...r.ex, buckets: next } },
          ),
        );
      },
    };
  })();

  function patchActiveRoi(next: RoiValue): void {
    if (!activeRow) return;
    setRows(rows.map((r) => (r.id === activeRow.id ? withRoi(r, next) : r)));
  }

  function openViewer(): void {
    const subject = activeRow?.subjectId;
    if (!subject) return;
    launchViewer({ subject, kind: "subject" });
  }

  return (
    <PageLayout
      className="page-run page-optimizer"
      variant="run"
      paneController={scenePane}
      rightPane={
        <RunPanel
          kind={planKind}
          jobKinds={["flex", "ex", "mex"]}
          subjects={planSubjects}
          pinnedJobId={pinnedJobId}
          startedJobIds={startedJobIds}
          onPinJob={setPinnedJobId}
          steps={stepsFor(planKind)}
          paneControls={<PaneHeaderControls controller={scenePane} />}
          scene={
            <TargetPreview subject={activeRow?.subjectId} roi={activeRow?.roi} onRoiChange={patchActiveRoi} electrodes={paneElectrodes} />
          }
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
              loading={submit.isPending}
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
      <RunWork fill={false}>
        {planStep.step && <PlanStepBanner step={planStep.step} />}
        {/*
         * JOBS: the one table where a run is described, first on the page and `data-tier="1"` (§8 —
         * never closed by the fill controller). It replaces the page-level Subjects table *and* the
         * global TARGET / ELECTRODES / OBJECTIVE / SOLVER sections: every one of those was a
         * property of a search, and a search is a row.
         *
         * Deliberately not a `FormSection` at the top level for the same reason the Simulator's is
         * not: that primitive registers with the fill controller, which was measured to oscillate a
         * page's first table open/closed once later content grew after mount.
         */}
        <div data-tier="1">
          <FormSection
            title="Jobs"
            summary={optimizerJobsSummary(rows, runnableRows)}
            helpSlot={
              <Popover trigger={<IconButton aria-label="About search jobs" icon={<Info size={13} />} variant="ghost" size="sm" />}>
                <div style={{ maxWidth: 360 }} className="text-dense">
                  One row is one search. Each row picks its own subject and its own method — flex over free
                  electrode positions, or an exhaustive two-channel (Ex) or four-pair (mEx) search over a
                  precomputed leadfield — and carries its own target, goal and parameters. To run the same
                  search on another subject, duplicate the row and change its subject: atlas regions and
                  MNI targets carry over, while subject-space spheres, subject-space masks and saved ROIs
                  are cleared, because they belong to the first subject&apos;s head.
                </div>
              </Popover>
            }
          >
            <div style={{ gridColumn: "1 / -1" }}>
              {projectSubjects.length === 0 ? (
                <EmptyState
                  icon={<Workflow size={24} />}
                  message="No subjects in this project yet."
                  actionLabel="Go to Pre-processing"
                  onAction={() => navigate("/preprocess")}
                />
              ) : (
                <OptimizerJobRows
                  subjects={jobSubjects}
                  netsBySubject={netsBySubject}
                  leadfieldsBySubject={leadfieldsBySubject}
                  rows={rows}
                  onRowsChange={setRows}
                  activeRowId={activeRowId}
                  onActiveRowChange={setActiveRowId}
                  onGenerateLeadfield={(subject, net, replaces) => setLeadfieldStep({ subject, net, replaces })}
                  leadfieldGenerationState={leadfieldGenerationState}
                  activeBucket={activeBucket}
                  onActiveBucketChange={setActiveBucket}
                  onOpenViewer={openViewer}
                  exPlanCounts={exPlanCounts}
                />
              )}
            </div>
          </FormSection>
        </div>

        {validationErrors.length > 0 && (
          <Callout kind="danger" title="The server rejected this configuration">
            {validationErrors.map((e) => (
              <span key={e} style={{ display: "block" }}>
                {e}
              </span>
            ))}
          </Callout>
        )}
      </RunWork>

      <LeadfieldStepDialog
        request={leadfieldStep}
        onCancel={() => setLeadfieldStep(null)}
        onConfirm={(request, electrode) => {
          setLeadfieldStep(null);
          generateLeadfield.mutate({ ...request, electrode });
        }}
      />

      <ExistingOutputsDialog
        open={confirmExisting !== null}
        onOpenChange={(open) => { if (!open) setConfirmExisting(null); }}
        existing={confirmExisting ?? 0}
        total={counts.jobs}
        noun="search output"
        busy={submit.isPending}
        onDecide={(decision) => {
          setConfirmExisting(null);
          submit.mutate(decision);
        }}
      />

      <ExistingOutputsDialog
        open={confirmLeadfield !== null}
        onOpenChange={(open) => { if (!open) setConfirmLeadfield(null); }}
        existing={1}
        total={1}
        noun="leadfield output"
        busy={generateLeadfield.isPending}
        onDecide={(decision) => {
          if (decision === "replace" && confirmLeadfield) generateLeadfield.mutate({ ...confirmLeadfield, overwrite: true });
          setConfirmLeadfield(null);
        }}
      />
    </PageLayout>
  );
}

const page: PageDef = {
  id: "optimizer",
  title: "Optimizer",
  purpose: "Search electrode placement for a target ROI — flex, exhaustive, or multipolar.",
  navGroup: "pipeline",
  order: 30,
  icon: Target,
  Component: withAppDefaults(OptimizerPage),
  enabled: true,
};

export default page;
