/**
 * Which raw T1w/T2w a run reads, when a subject has more than one (sessions, acq-, run-).
 *
 * The plan's `resolved.inputs` lists every candidate per subject and scan; `selected: null` with
 * several candidates means the run cannot start until the user picks. A pick writes
 * `bids_filters.{t1w|t2w}` (the fMRIPrep/QSIPrep `--bids-filter-file` shape): the candidate's
 * entities, plus `null` for each entity another candidate has and this one lacks, so the filter
 * matches exactly that choice. One filter applies to every selected subject. A subject the filter
 * selects no single scan for keeps `selected: null` and the server adds its reason to
 * `plan.warnings` (tit.server.routes.plan `_pre_inputs`); that sentence is shown under the row and
 * blocks Run, including for a subject whose only candidate the filter excludes.
 */
import { Button } from "../../ui/Button";
import { Field } from "../../ui/Field";
import { FormSection } from "../../ui/Layout";
import { Select } from "../../ui/Select";
import type { components } from "../../api/schema";

export type PlanInput = components["schemas"]["PlanInput"];
export type ScanType = PlanInput["scan"];
type EntityValue = string | number | (string | number)[] | null;
export type BidsFilter = Record<string, EntityValue>;
export type BidsFilters = Partial<Record<"t1w" | "t2w", BidsFilter>>;

export const SCAN_TYPES: ScanType[] = ["T1w", "T2w"];
export const filterKey = (scan: ScanType) => (scan === "T1w" ? "t1w" : "t2w");

/** BIDS filename order and short keys for the entities a scan's name can carry. */
const ENTITY_SHORT: [string, string][] = [
  ["session", "ses"],
  ["task", "task"],
  ["acquisition", "acq"],
  ["ceagent", "ce"],
  ["reconstruction", "rec"],
  ["direction", "dir"],
  ["run", "run"],
  ["echo", "echo"],
  ["flip", "flip"],
  ["inversion", "inv"],
  ["mtransfer", "mt"],
  ["part", "part"],
  ["chunk", "chunk"],
];
/** Entities every candidate of one scan shares by construction; never part of a choice. */
const IGNORED = new Set(["subject", "suffix", "extension", "datatype"]);

export interface ScanOption {
  key: string;
  label: string;
  filter: BidsFilter;
}

function ownEntities(entities: Record<string, unknown>): Record<string, string | number> {
  return Object.fromEntries(
    Object.entries(entities).filter(([k, v]) => !IGNORED.has(k) && v !== null && v !== undefined),
  ) as Record<string, string | number>;
}

/** `ses-01 · acq-mprage`; a candidate with no entities is the plain `sub-<id>_T1w`. */
export function entityLabel(entities: Record<string, unknown>): string {
  const own = ownEntities(entities);
  const known = ENTITY_SHORT.filter(([k]) => k in own).map(([k, s]) => `${s}-${own[k]}`);
  const rest = Object.keys(own)
    .filter((k) => !ENTITY_SHORT.some(([e]) => e === k))
    .sort()
    .map((k) => `${k}-${own[k]}`);
  return [...known, ...rest].join(" · ") || "plain name";
}

/** Canonical form of a filter, for comparing a stored one against an option's. */
const canonical = (filter: BidsFilter) => JSON.stringify(Object.keys(filter).sort().map((k) => [k, filter[k]]));

/** Subjects whose `scan` the user must choose before the run can start (no filter set yet). */
export function needsChoice(inputs: PlanInput[], scan: ScanType, filters: BidsFilters = {}): string[] {
  if (filters[filterKey(scan)]) return [];
  return inputs.filter((i) => i.scan === scan && i.selected === null && i.candidates.length > 1).map((i) => i.subject);
}

/** The server's sentence for each subject the chosen `scan` filter selects no single image for. */
export function filterProblems(inputs: PlanInput[], scan: ScanType, filters: BidsFilters, warnings: string[]): string[] {
  if (!filters[filterKey(scan)]) return [];
  return inputs
    .filter((i) => i.scan === scan && i.selected === null && i.candidates.length > 0)
    .map(
      (i) =>
        warnings.find((w) => w.startsWith(`sub-${i.subject}`) && w.includes(` ${scan} `)) ??
        `sub-${i.subject}: no ${scan} image matches the chosen scan.`,
    );
}

/** The distinct choices among subjects with more than one candidate of `scan`. */
export function scanOptions(inputs: PlanInput[], scan: ScanType): ScanOption[] {
  const entitySets = inputs
    .filter((i) => i.scan === scan && i.candidates.length > 1)
    .flatMap((i) => i.candidates.map((c) => ownEntities(c.entities)));
  const names = new Set(entitySets.flatMap((e) => Object.keys(e)));
  const options = new Map<string, ScanOption>();
  for (const entities of entitySets) {
    const label = entityLabel(entities);
    if (options.has(label)) continue;
    const filter: BidsFilter = { ...entities };
    for (const name of names) if (!(name in filter)) filter[name] = null;
    options.set(label, { key: canonical(filter), label, filter });
  }
  return [...options.values()];
}

/** The option a stored filter picked; a filter no current option matches gets one of its own. */
function withCurrent(options: ScanOption[], current: BidsFilter | undefined): { options: ScanOption[]; value: string | undefined } {
  if (!current) return { options, value: undefined };
  const key = canonical(current);
  if (options.some((o) => o.key === key)) return { options, value: key };
  return { options: [...options, { key, label: entityLabel(current), filter: current }], value: key };
}

/** Why Run must wait: the server's sentence for a choice that fails, else the scans to choose. */
export function inputsBlockedReason(inputs: PlanInput[] | undefined, warnings: string[] = [], filters: BidsFilters = {}): string | null {
  const rows = inputs ?? [];
  const problem = SCAN_TYPES.flatMap((scan) => filterProblems(rows, scan, filters, warnings))[0];
  if (problem) return problem;
  const open = SCAN_TYPES.filter((scan) => needsChoice(rows, scan, filters).length > 0);
  return open.length ? `Choose which ${open.join(" and ")} to use under Input scans.` : null;
}

export function InputScans({
  inputs,
  warnings = [],
  filters,
  onChange,
}: {
  inputs: PlanInput[];
  /** The plan's warnings: where the server says why a chosen scan fails for a subject. */
  warnings?: string[];
  filters: BidsFilters;
  onChange: (next: BidsFilters) => void;
}) {
  const rows = SCAN_TYPES.filter((scan) => filters[filterKey(scan)] || needsChoice(inputs, scan).length > 0);
  if (rows.length === 0) return null;
  return (
    <div data-tier="1" data-testid="input-scans">
      <FormSection title="Input scans">
        {rows.map((scan) => {
          const key = filterKey(scan);
          const { options, value } = withCurrent(scanOptions(inputs, scan), filters[key]);
          const problems = filterProblems(inputs, scan, filters, warnings);
          const error = problems.length > 1 ? `${problems[0]} (+${problems.length - 1} more)` : problems[0];
          return (
            <Field key={scan} label={scan} error={error}>
              <div className="run-checkbox-row">
                <Select
                  aria-label={`${scan} scan`}
                  value={value}
                  placeholder="Choose…"
                  invalid={!value || !!error}
                  options={options.map((o) => ({ value: o.key, label: o.label }))}
                  onValueChange={(picked) => {
                    const option = options.find((o) => o.key === picked);
                    if (option) onChange({ ...filters, [key]: option.filter });
                  }}
                />
                {value && (
                  <Button
                    size="sm"
                    variant="ghost"
                    data-testid={`input-scans-clear-${key}`}
                    onClick={() => {
                      const next = { ...filters };
                      delete next[key];
                      onChange(next);
                    }}
                  >
                    Clear
                  </Button>
                )}
              </div>
            </Field>
          );
        })}
      </FormSection>
    </div>
  );
}
