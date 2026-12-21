/**
 * What a pre-processing Replace would delete and keep, read from the plan the server answered
 * (`PlanJob.removes`/`keeps`, written by the same function the runner deletes with). Shared by the
 * page's Run and the jobs rail's Rerun, so both confirm the same list.
 */
import type { OutputRemoval, PlanResult } from "../_shared/run";

/** Plan-matrix column headings (short), one per `tit.jobs.plans.plan_preprocessing` stage tag. */
export const PRE_STAGE_HEADING: Record<string, string> = {
  G1: "dicom",
  G2a: "charm",
  G2b: "fastsurfer",
  G2c: "freesurfer",
  G3: "tissue",
  G4: "qsiprep",
  G5: "qsirecon",
  G6: "dti",
  G7: "tractography",
};

/** The dialog's step names: the words of the page's own step checkboxes. */
export const PRE_STAGE_STEP: Record<string, string> = {
  G1: "Convert DICOM to NIfTI",
  G2a: "SimNIBS charm",
  G2b: "FastSurfer segmentation",
  G2c: "FreeSurfer",
  G3: "Tissue analyzer",
  G4: "QSIPrep",
  G5: "QSIRecon",
  G6: "Extract DTI tensor",
  G7: "Tractography",
};

export function preRemovals(result: PlanResult): { removes: OutputRemoval[]; keeps: string[] } {
  const stages = result.resolved?.stages;
  const aligned = Array.isArray(stages) && stages.length === result.jobs.length;
  const removes: OutputRemoval[] = [];
  const keeps: string[] = [];
  result.jobs.forEach((job, i) => {
    const tag = aligned ? stages[i]?.tags?.[0] : job.stage;
    const step = (tag && PRE_STAGE_STEP[tag]) ?? job.label ?? "output";
    // Conversion writes the new file first and swaps it in, so its old file outlives a failure.
    const note = tag === "G1" ? "replaced once the new file is written" : undefined;
    for (const r of job.removes ?? []) removes.push({ subject: job.subject, step, path: r.path, contains: r.contains, note });
    keeps.push(...(job.keeps ?? []));
  });
  return { removes, keeps };
}
