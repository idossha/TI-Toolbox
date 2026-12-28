/**
 * REST calls for the jobs component family (rail / panel / page) and the Host tab. They live
 * beside the components that make them rather than in the shared `api/client.ts`, which is owned
 * across many lanes — the same reason `pages/results/api.ts` and `pages/viewer/api.ts` exist.
 *
 * `JobStatus`/`JobEvent` are re-exported from `app/jobs/types` (the shared `/ws/jobs` store's
 * types), not re-derived from `components["schemas"]` — this page merges a REST `GET /api/jobs`
 * page with that store's live map (`app/jobs/README.md`), and the two must be the exact same
 * type to merge without a cast at every call site. `app/jobs/types.ts::JobStatus` is now a direct
 * alias of `components["schemas"]["JobStatus"]` (its own header comment: the nullability mismatch
 * PARITY.md gap 7 flagged — `T | null` vs `T | undefined` — is resolved by aliasing rather than
 * re-deriving), so the REST calls below need no cast any more; the ones this file used to carry
 * are gone.
 */
import { api, unwrap } from "../../api/client";
import type { components } from "../../api/schema";
import type { JobEvent, JobState, JobStatus } from "../jobs/types";

export type PlanResult = components["schemas"]["PlanResult"];

export type { JobEvent, JobState, JobStatus } from "../jobs/types";
export type JobKind = components["schemas"]["JobKind"];
export type Subject = components["schemas"]["Subject"];

/**
 * Every `JobKind` in the v1 contract, for the kind filter's option list. A plain array because a
 * generated type cannot be spread into a value; `tests/unit/job-vocabulary-contract.test.ts` holds
 * it equal to the `JobKind` enum in `contracts/openapi.yaml` and to `tit/jobs/spec.py::JOB_KINDS`.
 */
export const JOB_KINDS: JobKind[] = [
  "pre",
  "sim",
  "flex",
  "flex_adaptive",
  "flex_multi_threshold",
  "ex",
  "mex",
  "leadfield",
  "analyzer",
  "stats",
  "source",
  "tract",
  "blender",
  "nifti_average",
  "nilearn",
  "project_init",
  "tools",
];

export const JOB_STATES: JobState[] = ["queued", "running", "succeeded", "failed", "cancelled", "skipped", "lost"];

export const TERMINAL_STATES: JobState[] = ["succeeded", "failed", "cancelled", "skipped", "lost"];

export async function listJobs(filters: { state?: JobState; subject?: string; kind?: JobKind } = {}): Promise<JobStatus[]> {
  return unwrap(await api.GET("/api/jobs", { params: { query: filters } }), "/api/jobs");
}

/**
 * Full event history for a job — the console's backlog, merged with the socket's live tail.
 *
 * `since` is INCLUSIVE and the contract's minimum is 0 (`tit/jobs/tailer.py::read_events` keeps
 * every event with `seq >= since`), so `since: 0` is "from the start". It used to default to `-1`,
 * which the mock server happened to accept (it filtered `seq > since`) but the real server rejects
 * with HTTP 422 — every console reading a real job therefore got no backlog at all, and a job that
 * had already finished (so nothing is streamed over `/ws/jobs` either) showed an empty terminal.
 */
export async function getJobEvents(id: string, since = 0): Promise<JobEvent[]> {
  return unwrap(await api.GET("/api/jobs/{id}/events", { params: { path: { id }, query: { since } } }), `/api/jobs/${id}/events`);
}

export type JobOutputs = components["schemas"]["JobOutputs"];

/** The job's output folder as it is on disk — the Artifacts tab's one source (`GET /api/jobs/{id}/artifacts`). */
export async function getJobOutputs(id: string): Promise<JobOutputs> {
  return unwrap(await api.GET("/api/jobs/{id}/artifacts", { params: { path: { id } } }), `/api/jobs/${id}/artifacts`);
}

/**
 * The one folder the job's results live in (`GET /api/jobs/{id}`'s `output_dir`), or `null` when
 * the server names none: a pre-processing stage or a several-montage simulation with no folder of
 * its own, a folder the run has not created yet, or a server older than the field. The server
 * resolves it (`tit/server/job_outputs.py`) with the same resolver the run pages' plan uses, so
 * the renderer never rebuilds a path convention.
 */
export async function getJobOutputDir(id: string): Promise<string | null> {
  const detail = unwrap(await api.GET("/api/jobs/{id}", { params: { path: { id } } }), `/api/jobs/${id}`);
  return detail.output_dir ?? null;
}

/** What the job was submitted with; its status names only its kind and subjects. */
export async function getJobSpec(id: string): Promise<{ config: unknown }> {
  return unwrap(await api.GET("/api/jobs/{id}", { params: { path: { id } } }), `/api/jobs/${id}`).spec;
}

export async function getJobLog(id: string, tail?: number): Promise<string> {
  return unwrap(
    await api.GET("/api/jobs/{id}/log", { params: { path: { id }, query: tail ? { tail } : {} }, parseAs: "text" }),
    `/api/jobs/${id}/log`,
  );
}

export async function cancelJob(id: string): Promise<JobStatus> {
  return unwrap(await api.POST("/api/jobs/{id}/cancel", { params: { path: { id } } }), `/api/jobs/${id}/cancel`);
}

export type RerunSpec = components["schemas"]["JobSpec"];

/** Read the old spec, but never inherit its destructive decision or execution dependencies. */
export function withRerunPolicy(spec: RerunSpec, overwrite: boolean): RerunSpec {
  function config(value: unknown): unknown {
    if (Array.isArray(value)) return value.map(config);
    if (!value || typeof value !== "object") return value;
    return Object.fromEntries(Object.entries(value).map(([key, field]) => [key,
      ["overwrite", "replace_existing_outputs"].includes(key) ? overwrite
        : key === "skip_existing_outputs" ? !overwrite : config(field),
    ]));
  }
  return { kind: spec.kind, config: config(spec.config) as RerunSpec["config"], subject_ids: spec.subject_ids, tags: spec.tags, overwrite };
}

export async function prepareJobRerun(id: string, client = api): Promise<{ spec: RerunSpec; existing: number; plan: PlanResult }> {
  const detail = unwrap(await client.GET("/api/jobs/{id}", { params: { path: { id } } }), `/api/jobs/${id}`);
  const spec = withRerunPolicy(detail.spec as unknown as RerunSpec, false);
  if (spec.kind === "project_init" || spec.kind === "tools") throw new Error("This job has no output preview. Use its original run page to start it again.");
  const plan = unwrap(await client.POST("/api/plan/{kind}", {
    params: { path: { kind: spec.kind } }, body: { config: spec.config, subject_ids: spec.subject_ids, overwrite: false },
  }), `/api/plan/${spec.kind}`);
  return { spec, existing: plan.jobs.filter((job) => job.exists).length, plan };
}

export async function rerunJob(spec: RerunSpec, overwrite: boolean, client = api): Promise<JobStatus> {
  return unwrap(await client.POST("/api/jobs", { body: withRerunPolicy(spec, overwrite) }), "/api/jobs");
}

export async function forceJob(id: string): Promise<JobStatus> {
  return unwrap(await api.POST("/api/jobs/{id}/force", { params: { path: { id } } }), `/api/jobs/${id}/force`);
}

export async function deleteJob(id: string): Promise<void> {
  const { response } = await api.DELETE("/api/jobs/{id}", { params: { path: { id } } });
  if (!response.ok) throw new Error(`DELETE /api/jobs/${id} failed with HTTP ${response.status}`);
}

export async function getSubjects(): Promise<Subject[]> {
  return unwrap(await api.GET("/api/catalog/subjects"), "/api/catalog/subjects").subjects;
}

/**
 * Submit a synthetic job against the mock's fake job engine (dev-only "Submit test job" button —
 * see PARITY.md). `__mock_fast`/`__mock_fail` are mock-only escape hatches on the config body; a
 * real `tit.server` ignores unknown keys the same way `deserialize_config` ignores unrelated dict
 * entries, so this stays harmless once wired to the real backend. The cast is deliberate: this
 * body is not a valid `SimulationConfig`.
 */
export async function submitTestJob(subjectId = "ernie", fail = false): Promise<JobStatus> {
  const body = {
    kind: "sim" as const,
    config: { __mock_fast: true, __mock_fail: fail } as unknown as components["schemas"]["SimulationConfig"],
    subject_ids: [subjectId],
    tags: ["dev-test"],
  };
  return unwrap(await api.POST("/api/jobs", { body }), "/api/jobs");
}
