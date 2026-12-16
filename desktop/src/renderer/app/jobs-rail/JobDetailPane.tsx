/**
 * The selected job's detail, as a PANE — not a modal. `pages/jobs/JobDetailDrawer.tsx` used to
 * open a Radix `Drawer` over the whole window to say what a row already had room to say; plan §1
 * puts it in the right half of whatever surface you are on (the 260px panel, or the full page),
 * so the table stays visible and a second job is one click away.
 *
 * Everything the drawer did survives: the error taxonomy, the definition list, the raw-log tail,
 * artifacts, and cancel / rerun / force / delete behind their `AlertDialog` confirmations.
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Eye, FolderOpen, RotateCw, Square, Trash2, Zap } from "lucide-react";
import { ApiError } from "../../api/client";
import { Button, IconButton } from "../../ui/Button";
import { Callout, DefinitionList, EmptyState, InlineError, Skeleton } from "../../ui/Feedback";
import { Cluster, Stack, Tabs } from "../../ui/Layout";
import { ExistingOutputsDialog } from "../../pages/_shared/run/ExistingOutputsDialog";
import { preRemovals } from "../../pages/preprocess/removals";
import { AlertDialog } from "../../ui/Overlay";
import { Chip, JobStateChip, LivenessBadge } from "../../ui/Status";
import { notify } from "../../ui/Toast";
import {
  cancelJob,
  deleteJob,
  forceJob,
  getJobLog,
  getJobOutputs,
  rerunJob,
  prepareJobRerun,
  type RerunSpec,
  type PlanResult,
  TERMINAL_STATES,
  type JobStatus,
} from "./api";
import { jobSummaryRows } from "./columns";
import { errorLabel, failureReason } from "./format";

import { JobRawLog } from "./JobRawLog";
import { openFolder } from "./reveal";
import { useJobFolder } from "./jobFolder";
import { FileList } from "../../pages/results/preview/views";
import { useOpenInViewer } from "../openInViewer";
import { forgetJob } from "../jobs/useJobsStream";
import { jobFolder, viewerLinkForArtifact } from "./artifacts";
import { bytes } from "../../ui/utils";

type ConfirmKind = "stop" | "force" | "delete";

/** How many lines of the log the Summary tab's console excerpt shows. */
export const EXCERPT_LINES = 40;

/**
 * The Summary excerpt's react-query key. The `live`/`final` segment is load-bearing, not
 * decoration (the Raw log tab's own query carries the same one): when a job reaches a terminal
 * state its 3-second poll simply stops, so without a key change the excerpt froze on whatever the
 * last tick had fetched — up to three seconds BEFORE the job ended, missing its final lines and
 * its traceback, for as long as the pane stayed open. A new key refetches once on `done`, then
 * holds.
 */
export function excerptQueryKey(jobId: string | undefined, finished: boolean): (string | number | undefined)[] {
  return ["job-log", jobId, "excerpt", EXCERPT_LINES, finished ? "final" : "live"];
}

export interface JobDetailPaneProps {
  job: JobStatus | undefined;
  /** Jump the pane to another job (a "waiting on" link, or a deleted job clearing the selection). */
  onOpenJob: (jobId: string | null) => void;
  /** `panel` drops the tabs to fit 260px; `page` shows raw log + artifacts beside the summary. */
  density?: "panel" | "page";
  /**
   * Rendered at the right end of the pane's own header row. The Jobs page passes `ui/Layout`'s
   * `PaneHeaderControls` here (program U13) so the collapse/expand buttons sit in the pane header
   * the user is looking at, rather than in a second header the shell would have to draw above it.
   */
  headerControls?: ReactNode;
}

export function JobDetailPane({ job, onOpenJob, density = "page", headerControls }: JobDetailPaneProps) {
  const queryClient = useQueryClient();
  const [rerunDecision, setRerunDecision] = useState<{ id: string; spec: RerunSpec; existing: number; plan: PlanResult } | null>(null);
  const [checkingRerun, setCheckingRerun] = useState(false);
  const [confirm, setConfirm] = useState<ConfirmKind | null>(null);
  const [tab, setTab] = useState("summary");
  const [now, setNow] = useState(() => Date.now());
  const jobId = job?.id;

  // Reset per-job UI state during render when the selection changes, rather than in an effect
  // (React's documented "adjusting state when a prop changes" pattern).
  const [resetForJobId, setResetForJobId] = useState(jobId);
  if (jobId !== resetForJobId) {
    setResetForJobId(jobId);
    setTab("summary");
    setRerunDecision(null);
  }

  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, []);

  // The Summary tab's own console excerpt (§3.2 finding, B6 → this lane): at `page` density the
  // Summary tab was just the definition list, leaving ~30% of a 736px pane blank — the wireframe's
  // own Jobs design (docs/dev/DESIGN.md §4.10) fills that with the tail of the same
  // log, not a second empty pane the user has to click "Raw log" to see anything in. Fixed at 40
  // lines and always on at `page` density (unlike the Raw log tab's `logTail`, which grows on
  // demand): a live-refetching excerpt for a running job so the pane keeps painting content, not a
  // frozen snapshot from the moment the job was selected.
  const jobFinished = !!job && TERMINAL_STATES.includes(job.state);
  const excerptQuery = useQuery({
    queryKey: excerptQueryKey(jobId, jobFinished),
    queryFn: () => getJobLog(jobId!, EXCERPT_LINES),
    enabled: !!jobId && density === "page",
    refetchInterval: jobFinished ? false : 3000,
  });

  const invalidateJobs = () => queryClient.invalidateQueries({ queryKey: ["jobs"] });

  const stop = useMutation({
    mutationFn: () => cancelJob(jobId!),
    onSuccess: () => {
      notify.success("Stop requested.");
      invalidateJobs();
    },
    onError: (e) => notify.error("Could not stop the job.", e instanceof ApiError ? e.message : String(e)),
  });
  const rerun = useMutation({
    mutationFn: ({ spec, overwrite }: { spec: RerunSpec; overwrite: boolean }) => rerunJob(spec, overwrite),
    onSuccess: (status) => {
      notify.success(`Queued: rerun of ${status.kind} for ${status.subject_ids.join(", ") || "the project"}.`);
      invalidateJobs();
    },
    onError: (e) => notify.error("Could not rerun the job.", e instanceof ApiError ? e.message : String(e)),
  });
  async function checkRerun() {
    if (!jobId) return;
    setCheckingRerun(true);
    try {
      const prepared = await prepareJobRerun(jobId);
      if (prepared.existing > 0) setRerunDecision({ id: jobId, ...prepared });
      else rerun.mutate({ spec: prepared.spec, overwrite: false });
    } catch (error) {
      notify.error("Could not check outputs before rerunning.", error instanceof Error ? error.message : String(error));
    } finally { setCheckingRerun(false); }
  }
  const force = useMutation({
    mutationFn: () => forceJob(jobId!),
    onSuccess: () => {
      notify.success("Forced to a terminal state.");
      invalidateJobs();
    },
    onError: (e) => notify.error("Could not force the job.", e instanceof ApiError ? e.message : String(e)),
  });
  const del = useMutation({
    mutationFn: (id: string) => deleteJob(id),
    onSuccess: async (_, id) => {
      // Cancel stale REST responses before removing the confirmed deletion from both stores.
      await queryClient.cancelQueries({ queryKey: ["jobs"] });
      forgetJob(id);
      queryClient.setQueriesData<JobStatus[]>({ queryKey: ["jobs"], exact: true }, (jobs) => jobs?.filter((item) => item.id !== id));
      queryClient.removeQueries({ queryKey: ["job", id] });
      queryClient.removeQueries({ queryKey: ["job-log", id] });
      if (jobId === id) onOpenJob(null);
      notify.success("Job deleted.");
      void invalidateJobs();
    },
    onError: (e) => notify.error("Could not delete the job.", e instanceof ApiError ? e.message : String(e)),
  });

  // The Artifacts tab lists the job's output folder AS IT IS ON DISK (`GET /api/jobs/{id}/artifacts`),
  // not the handful of files a runner registered: a flex run registers its folder and an ROI scene
  // and writes twenty files. Re-read whenever the job's state or its registered list changes (the
  // folder becomes known with the first registration; a finished run stops changing).
  const outputs = useQuery({
    queryKey: ["job-outputs", jobId, job?.state, job?.artifacts.length ?? 0],
    queryFn: () => getJobOutputs(jobId as string),
    enabled: !!jobId && !!job,
    staleTime: 5_000,
  });
  const files = useMemo(
    () => (outputs.data?.files ?? []).map((f) => ({ path: f.path, kind: f.kind, bytes: f.bytes })),
    [outputs.data],
  );
  // One folder serves the whole tab: the server's answer, else derived from a path the job
  // reported rather than reconstructed from the `code/ti-toolbox/jobs/<id>/` convention.
  const folder = useMemo(() => outputs.data?.folder ?? (job ? jobFolder(job) : null), [outputs.data, job]);
  // The header's folder button: the output folder the server names for the job, else its own folder.
  const target = useJobFolder(job);
  const openInViewer = useOpenInViewer();

  if (!job) {
    return (
      <div className="job-detail" data-testid="job-detail">
        <EmptyState variant="inline" message="Select a job to see its detail and actions." />
      </div>
    );
  }

  const isTerminal = TERMINAL_STATES.includes(job.state);
  const canStop = job.state === "queued" || job.state === "running";
  const canForce = !isTerminal;

  const summary = (
    <Stack gap={2} className="job-detail-tab job-detail-tab-scroll">
      <ErrorTaxonomyPanel job={job} onOpenJob={onOpenJob} />
      <DefinitionList
        entries={[
          ...jobSummaryRows(job, now),
          ["Group", job.group_id ?? "—"],
          ["Created", new Date(job.created_at).toLocaleString()],
          ["Exit code", job.exit_code ?? "—"],
        ]}
      />
      {density === "page" && (
        <div className="job-detail-console" data-testid="job-detail-console">
          <div className="job-detail-console-head text-eyebrow">Console · last {EXCERPT_LINES} lines</div>
          {excerptQuery.isLoading && <Skeleton rows={8} />}
          {excerptQuery.isError && (
            <InlineError message="Could not load the console excerpt." onAction={() => void excerptQuery.refetch()} />
          )}
          {excerptQuery.data !== undefined && (
            <pre className="job-detail-log job-detail-console-body mono text-caption">
              {excerptQuery.data || "(no output yet)"}
            </pre>
          )}
        </div>
      )}
    </Stack>
  );

  return (
    <div className="job-detail" data-testid="job-detail" data-density={density}>
      <div className="job-detail-head">
        <JobStateChip state={job.state} pulse={job.liveness === "active"} />
        <span className="job-detail-title">
          {job.kind} · {job.subject_ids.join(", ") || "project"}
        </span>
        {job.liveness && <LivenessBadge state={job.liveness} />}
        <span className="job-detail-id mono text-caption">id {job.id}</span>
        {/* ONE folder for the whole pane, in its header — the job's output directory
            (derivatives/SimNIBS/.../Simulations/<montage>/ for a sim, the analysis folder for an
            analyzer, the search folder for an optimizer), as the server names it from the start of
            the run (`useJobFolder`). Only a job with no output folder of its own opens
            `code/ti-toolbox/jobs/<id>/`, its bookkeeping record, and the label says so. */}
        {target && (
          <IconButton
            aria-label={target.label}
            title={target.label}
            data-testid="job-detail-reveal"
            icon={<FolderOpen size={14} />}
            onClick={() => openFolder(target.path)}
          />
        )}
        {headerControls}
      </div>

      <div className="job-detail-actions">
        {canStop && (
          <Button variant="secondary" size="sm" icon={<Square size={14} />} onClick={() => setConfirm("stop")}>
            Stop
          </Button>
        )}
        {isTerminal && (
          <Button variant="secondary" size="sm" icon={<RotateCw size={14} />} loading={rerun.isPending || checkingRerun} onClick={() => void checkRerun()}>
            Rerun
          </Button>
        )}
        {canForce && (
          <Button variant="destructive" size="sm" icon={<Zap size={14} />} onClick={() => setConfirm("force")}>
            Force
          </Button>
        )}
        {isTerminal && (
          <Button variant="destructive" size="sm" icon={<Trash2 size={14} />} loading={del.isPending} onClick={() => setConfirm("delete")}>
            Delete
          </Button>
        )}
      </div>

      <div className="job-detail-body">
        {/* The tabs own the pane's remaining height, not just their natural height: the Raw log
             tab is a full console that has to reach the pane's bottom edge (`.job-detail-tabs`).

             At `panel` density this pane used to be the Summary alone, because the 260px panel
             had a Console tab of its own. That tab is gone (`store.ts`), so the panel gets the
             same three tabs the page has — which is what keeps a job's console one click from
             the table you picked the job out of, instead of a screen away. The Summary's 40-line
             console excerpt stays off at this density: it is what fills a 736px page pane, and
             in a 260px panel it would push the definition list off the top. */}
        <div className="job-detail-tabs">
            <Tabs
              value={tab}
              onValueChange={setTab}
              items={[
                { id: "summary", label: "Summary", content: summary },
                { id: "log", label: "Raw log", content: <JobRawLog job={job} /> },
                {
                  id: "artifacts",
                  label: `Artifacts${files.length > 0 ? ` (${files.length})` : ""}`,
                  content: (
                    <div className="job-detail-tab job-detail-tab-scroll">
                      {/* The same `FileList` the Results panes use, so a CSV, JSON, PNG, PDF or
                          HTML artifact previews inline by clicking its name — which is what
                          `View` (a raw file in an OS browser tab) was standing in for, badly.

                          No per-row `Open`: every artifact of a job is in the job's own folder,
                          so N buttons opened one place. One `Open folder` under the list instead
                          (maintainer review). The header keeps its folder icon — it is the same
                          folder and the same action, and a person looking at the tab should not
                          have to travel to the header to find it; the duplication is deliberate. */}
                      {outputs.isError ? (
                        <InlineError message="Could not list the job's outputs." onAction={() => outputs.refetch()} />
                      ) : outputs.isPending ? (
                        <Skeleton rows={3} />
                      ) : (
                        <FileList
                          files={files}
                          rootDir={folder ?? undefined}
                          emptyMessage={folder ? "This folder is empty." : "This job has written no outputs."}
                          rowAction={(f) => {
                            const size = files.find((x) => x.path === f.path)?.bytes;
                            const link = viewerLinkForArtifact(job, f.path);
                            return (
                              <>
                                <span className="text-caption tabular-nums job-artifact-size">{size == null ? "" : bytes(size)}</span>
                                {link && (
                                  <Button
                                    variant="ghost"
                                    size="sm"
                                    icon={<Eye size={13} />}
                                    data-testid={`job-artifact-tetravox-${f.path.split("/").pop()}`}
                                    onClick={() => openInViewer(link)}
                                  >
                                    Open in Tetravox
                                  </Button>
                                )}
                              </>
                            );
                          }}
                        />
                      )}
                      {folder && (
                        <div className="job-detail-artifacts-foot">
                          <Button
                            variant="secondary"
                            size="sm"
                            icon={<FolderOpen size={14} />}
                            data-testid="job-artifacts-open-folder"
                            onClick={() => openFolder(folder)}
                          >
                            Open folder
                          </Button>
                        </div>
                      )}
                    </div>
                  ),
                },
            ]}
          />
        </div>
      </div>

      <ExistingOutputsDialog
        open={rerunDecision?.id === jobId}
        onOpenChange={(open) => { if (!open) setRerunDecision(null); }}
        existing={rerunDecision?.existing ?? 0}
        total={rerunDecision?.existing ?? 0}
        noun="output for this rerun"
        busy={rerun.isPending}
        // Fetched by this Rerun press, so the list is the current one.
        {...(rerunDecision?.spec.kind === "pre" ? preRemovals(rerunDecision.plan) : {})}
        onDecide={(decision) => {
          const selected = rerunDecision;
          setRerunDecision(null);
          if (selected && decision === "replace") rerun.mutate({ spec: selected.spec, overwrite: true });
          else notify.success("Rerun skipped. No job was queued.");
        }}
      />
      <AlertDialog
        open={confirm === "stop"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title="Stop job"
        description={`Stop the ${job.kind} job for ${job.subject_ids.join(", ") || "the project"}? Its process tree will be terminated.`}
        confirmLabel="Stop job"
        onConfirm={() => {
          setConfirm(null);
          stop.mutate();
        }}
      />
      <AlertDialog
        open={confirm === "force"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title="Force to terminal state"
        description="Marks this job failed without waiting for its process — only use this on a job that is stuck or has lost its process. It may leave orphaned work running."
        confirmLabel="Force"
        onConfirm={() => {
          setConfirm(null);
          force.mutate();
        }}
      />
      <AlertDialog
        open={confirm === "delete"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title="Delete job"
        description="Removes this job from the list permanently. Its outputs on disk are not affected."
        confirmLabel="Delete job"
        onConfirm={() => {
          setConfirm(null);
          if (jobId) del.mutate(jobId);
        }}
      />
    </div>
  );
}

/** Error taxonomy (plan §2.5): preflight / lock_wait / budget_wait / runner_failed /
 * oom_suspected / cancelled / skipped / lost / docker_unavailable, plus the last 20 output lines
 * when the server captured them. */
function ErrorTaxonomyPanel({ job, onOpenJob }: { job: JobStatus; onOpenJob: (jobId: string) => void }) {
  if (job.waiting_on && job.waiting_on.length > 0 && job.state === "queued") {
    return (
      <Callout kind="info" title="Waiting">
        {job.waiting_on.map((w) => (
          <Cluster key={w.job_id} gap={2}>
            <Chip kind="warning">{w.key}</Chip>
            <Button variant="ghost" size="sm" icon={<ExternalLink size={12} />} onClick={() => onOpenJob(w.job_id)}>
              View blocking job
            </Button>
          </Cluster>
        ))}
      </Callout>
    );
  }
  if (job.state === "cancelled") {
    return (
      <Callout kind="warning" title="Cancelled">
        {job.error?.message ?? "Cancelled by the user."}
      </Callout>
    );
  }
  if (job.state === "lost") {
    return (
      <Callout kind="danger" title={errorLabel("lost")}>
        The server restarted while this job was running and its process could not be reaccounted for. Rerun it from its
        spec.
      </Callout>
    );
  }
  if (job.error) {
    // One line, not the traceback: the CONSOLE excerpt below is the single place the tail is shown
    // (maintainer, Sep 2026 — the callout used to repeat it verbatim). `failureReason` picks the
    // last meaningful error line of the captured output, else "exited with code N".
    return (
      <Callout kind={job.state === "skipped" ? "warning" : "danger"} title={errorLabel(job.error.type)}>
        <p className="job-detail-reason mono" style={{ margin: 0 }} data-testid="job-detail-reason">
          {failureReason(job.error.last_lines, job.exit_code)}
        </p>
      </Callout>
    );
  }
  return null;
}
