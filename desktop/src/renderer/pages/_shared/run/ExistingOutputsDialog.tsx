/**
 * The one existing-outputs decision, for all four run pages (plan §1-C, C3).
 *
 * 2.5.0 asked the question once, in one wording, with three answers: **Skip** the jobs whose output
 * is already there, **Replace** them, or **Cancel**. v3 had grown four different versions of it —
 * the Simulator a two-button "Overwrite existing simulation outputs?", Pre-processing a "Replace
 * existing outputs?" gated behind a segmented control the user had to have set first, the Optimizer
 * a bare `confirm`-shaped alert, the Analyzer none at all — and two of them offered no way to run
 * the *rest* of the batch, which is the answer people actually want: run the four that are new and
 * leave the two that are done.
 *
 * So it is one component, and Skip is the default (the safe answer, and the one that makes a
 * re-pressed Run finish a partly-completed batch). `onDecide` hands the page a policy rather than a
 * boolean, so the page's own submit call keeps deciding what "replace" means for its job kind.
 *
 * A page that knows exactly what Replace deletes (pre-processing: `PlanJob.removes`/`keeps`) passes
 * `removes`, and the dialog becomes the irreversible-deletion confirmation listing it, by subject and
 * step. Without `removes` it is the plain question above, unchanged.
 */
import { ApiError } from "../../../api/client";
import { Button } from "../../../ui/Button";
import { Dialog } from "../../../ui/Overlay";
import "./run.css";

export type ExistingOutputsDecision = "skip" | "replace";

/** One path Replace permanently deletes, with the step that deletes it. */
export interface OutputRemoval {
  subject: string;
  step: string;
  path: string;
  /** User content inside a folder ("ROIs/ (3 files)"). */
  contains: string[];
  /** A short qualifier shown beside the step (conversion swaps only once the new file exists). */
  note?: string;
}

/** `items` grouped by `key`, in first-seen order. */
function groupBy<T>(items: T[], key: (item: T) => string): [string, T[]][] {
  const groups = new Map<string, T[]>();
  for (const item of items) groups.set(key(item), [...(groups.get(key(item)) ?? []), item]);
  return [...groups];
}

/**
 * The server's refusal to replace outputs without confirmation (`tit/server/overwrite_policy.py`:
 * HTTP 409 on a job submission). A page's pre-check reads a cached, debounced plan that can lag the
 * disk — a run that just finished, a plan still resolving — so this refusal, not the pre-check, is
 * what finally decides that the dialog opens instead of an error toast.
 */
export function isExistingOutputsConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409;
}

export function ExistingOutputsDialog({
  open,
  onOpenChange,
  /** How many of the planned jobs already have output. */
  existing,
  /** How many jobs the batch has in total — "2 of 6" is the sentence that makes the choice easy. */
  total,
  /** "simulation", "optimization", "analysis", "pre-processing" — what the outputs are. */
  noun = "output",
  onDecide,
  busy,
  removes,
  keeps = [],
  stale = false,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  existing: number;
  total: number;
  noun?: string;
  onDecide: (decision: ExistingOutputsDecision) => void;
  busy?: boolean;
  /** What Replace permanently deletes. Given (even empty), the dialog lists it instead of a count. */
  removes?: OutputRemoval[];
  /** Existing files no policy touches, listed under "Kept". */
  keeps?: string[];
  /** The plan behind `removes` is being re-resolved: Replace waits for the current list. */
  stale?: boolean;
}) {
  const rest = Math.max(0, total - existing);
  const listed = removes !== undefined;
  const deleting = (removes?.length ?? 0) > 0;
  const bySubject = groupBy(removes ?? [], (r) => r.subject);
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={deleting ? "Permanently delete existing outputs?" : "Some outputs already exist"}
      description={
        deleting
          ? "These files will be deleted before the rerun and can't be recovered, even if the rerun fails."
          : `${existing} of ${total} planned job${total === 1 ? "" : "s"} already ${existing === 1 ? "has" : "have"} ` +
            `${noun} on disk.` +
            (rest > 0 ? ` The other ${rest} ${rest === 1 ? "job" : "jobs"} will run either way.` : "")
      }
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)} data-testid="existing-outputs-cancel">
            Cancel
          </Button>
          <Button
            variant={deleting ? "destructive" : "secondary"}
            loading={busy || (listed && stale)}
            onClick={() => onDecide("replace")}
            data-testid="existing-outputs-replace"
          >
            {deleting ? "Delete and rerun" : "Replace and rerun"}
          </Button>
          {/* The default: it is the safe answer, and it is what finishes a partly-completed batch. */}
          <Button variant="primary" loading={busy} onClick={() => onDecide("skip")} data-testid="existing-outputs-skip">
            {rest > 0 ? `Skip ${existing}, run ${rest}` : "Skip them"}
          </Button>
        </>
      }
    >
      {listed ? (
        <div className="existing-outputs-list" data-testid="existing-outputs-detail">
          {!deleting && <p className="field-help">Nothing is deleted.</p>}
          {bySubject.map(([subject, items]) => (
            <section key={subject} data-subject={subject}>
              {bySubject.length > 1 && <h3 className="existing-outputs-subject">{subject}</h3>}
              {groupBy(items, (r) => r.step).map(([step, paths]) => (
                <div key={step} className="existing-outputs-step">
                  <div className="existing-outputs-step-label">
                    {step}
                    {paths[0]?.note && ` · ${paths[0].note}`}
                  </div>
                  <ul>
                    {paths.map((r) => (
                      <li key={r.path}>
                        <code>{r.path}</code>
                        {r.contains.length > 0 && (
                          <ul className="existing-outputs-contains">
                            {r.contains.map((c) => <li key={c}>{c}</li>)}
                          </ul>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </section>
          ))}
          {keeps.length > 0 && (
            <section data-testid="existing-outputs-keeps">
              <h3 className="existing-outputs-subject">Kept</h3>
              <ul>
                {keeps.map((path) => (
                  <li key={path}>
                    <code>{path}</code>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      ) : (
        <p className="field-help" data-testid="existing-outputs-detail">
          Skipping leaves the existing {noun} untouched. Replacing overwrites {existing === 1 ? "it" : "them"}; this cannot be
          undone.
        </p>
      )}
    </Dialog>
  );
}
