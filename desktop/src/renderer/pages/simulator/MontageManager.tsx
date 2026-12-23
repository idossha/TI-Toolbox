import { positionSwatch } from "./freehandPlacement";
import { candidateOriginalPairs, patchCandidateRow, restoreCandidateRow, snapCandidateRow } from "./candidateHandoff";
/**
 * The Simulator's **Jobs table** — one row per job, and the row owns its inputs.
 *
 * Maintainer, 2026-09-06, against a 2.5.0 screenshot of the "Simulation Jobs" cards: *"it's hard
 * to separate users, montages, modes in different jobs. In 2.5.0, within a job users could
 * manipulate the subject, the mode, the montage, the current intensities, and so on. We need that
 * capability."* The v3 page had replaced those cards with a **global** subject set plus a montage
 * list fanned out across it, so a run was a cross-product the user had to hold in their head and
 * could not break: three subjects × two montages was six jobs, and there was no way to say "ernie
 * on F3_F4, 101 on the flex result".
 *
 * So the row is the job again. Its cells are, left to right:
 *
 *   Subject · Source · EEG net · Montage · Pairs · Currents (mA) · actions
 *
 * and the cells that mean different things under different sources change *inside their column*:
 * the widths come from `resolveColumnWidths` and a `<colgroup>`, so switching a row from Montage
 * to Flex result moves nothing anywhere else in the table (the same reservation rule the currents
 * column already used for the TI ↔ mTI switch).
 *
 * What is still global lives on the page: electrodes, conductivity and output fields are
 * properties of the *run*, not of a job, and 2.5.0 had them global too.
 *
 * This file also keeps the montage **editor** (the "New montage" draft card, whose state is lifted
 * to the page so the 3-D pane and the pairs form edit one draft) and the delete confirmation.
 */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type Dispatch, type SetStateAction } from "react";
import { Plus, Pencil, Trash2, X, Copy, SlidersHorizontal } from "lucide-react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Checkbox } from "../../ui/Toggle";
import { Button, IconButton } from "../../ui/Button";
import { AlertDialog, Dialog } from "../../ui/Overlay";
import { Field, TextInput } from "../../ui/Field";
import { Select } from "../../ui/Select";
import { SelectionPicker } from "../../ui/SelectionList";
import { Callout, EmptyState, Skeleton } from "../../ui/Feedback";
import { Card, CardHeader, CardBody } from "../../ui/Layout";
import { ElectrodePairsEditor, type ElectrodePair } from "../../ui/ElectrodePairsEditor";
import { notify } from "../../ui/Toast";
import { NumberInput } from "../../ui/NumberInput";
import { channelCss, channelElectrodes, firstEmptySlot, pairsOnNet } from "../_shared/scene/model";
import { isSafeName, safeNameProblem } from "../_shared/entityNames";
import { deleteFreehand, deleteMontage, getEegNets, getCandidateMapping, getFlexMapping, getFlexRuns, getFreehand, getMontages, putMontage, type FlexRun, type FreehandConfig } from "./api";
import { flexCurrents, FlexResultWarning, FlexSnapWarning, OPTIMIZED, placementsFor, type FlexPlacement } from "./FlexTab";
import { FreehandEditor } from "./FreehandEditor";
import { useFreehandDraft } from "./freehandDraft";
import { isPlaced } from "./freehandPlacement";
import "./simulator-page.css";
import {
  SOURCE_OPTIONS,
  defaultCurrents,
  defaultCurrentsFor,
  emptyRow,
  inferMontageKind,
  isRunnableRow,
  isCustomised,
  isValidPairCount,
  MAX_MTI_CHANNELS,
  newRowId,
  polarityLabel,
  repeatedElectrodes,
  repeatedElectrodesSentence,
  rowCurrents,
  rowPairCount,
  rowProblem,
  type MontageKind,
  type MontageSource,
  type SelectedRow,
} from "./types";
import type { SceneFocus } from "./sceneFocus";

/** A montage as the table addresses it: which net's bucket it lives in, and its pairs. */
export interface CatalogMontage {
  net: string;
  kind: MontageKind;
  name: string;
  pairs: [string, string][];
}

type SavedDefinition = { type: "montage"; net: string; kind: MontageKind; name: string } | { type: "placement"; subject: string; name: string };
const definitionKey = (item: SavedDefinition) => JSON.stringify(item.type === "montage" ? [item.type, item.net, item.kind, item.name] : [item.type, item.subject, item.name]);
const matchesDefinition = (row: SelectedRow, item: SavedDefinition) => item.type === "montage"
  ? row.source === "montage" && row.eegNet === item.net && row.kind === item.kind && row.name === item.name
  : row.source === "freehand" && row.subjectId === item.subject && row.name === item.name;

/** `${kind}:${name}` — the montage `Select`'s option value, since one name can exist in both
 *  buckets of the same net. */
export function montageOptionValue(kind: MontageKind, name: string): string {
  return `${kind}:${name}`;
}

export function parseMontageOptionValue(value: string): { kind: MontageKind; name: string } {
  const cut = value.indexOf(":");
  return { kind: value.slice(0, cut) as MontageKind, name: value.slice(cut + 1) };
}

/* The currents a row shows are the currents its job sends: both are `rowCurrents` (types.ts), which
   `buildSimulationConfig` reads too. Re-exported here for the callers that knew them from here. */
export { currentValues, rowCurrentsCount } from "./types";

/* ------------------------------------------------------------------------------------------------
 * Column widths.
 *
 * The table must never scroll sideways (its container's scrollWidth == clientWidth is asserted),
 * which rules out a pixel colgroup: the actions column is fixed and the four content columns share
 * what is left, resolved to exact pixels that sum to the container.
 *
 * **Why four and not six** (maintainer, 2026-09-06, on a screenshot of the six-column table):
 * *"Montage select truncated to 'Ch…', nets 'BioSemi-128-A1…', Pairs 'E09…'"*. Measured in the app
 * at 1280 with the default pane, the table container is 608px and its content needs
 * `GSN-HydroCel-185` 113px, `VAL_lhipp_flex_focality` 137px, `Flex result` 61px, a subject id 30px
 * — plus 36px of select chrome each (the table's own compact trigger padding, simulator-page.css)
 * and the 96px actions column. Six columns of controls cannot
 * hold that; four can, with 512px to share. So the job is **two lines**: line 1 is what the job
 * *is* (subject, source, net, montage/run) and line 2 is what it will *do* (placement, electrode
 * pairs in full, one current per pair). Line 2 is one `colspan` cell with its own flex layout, so
 * it never has to agree with line 1's column boundaries.
 * --------------------------------------------------------------------------------------------- */

export type ColumnKey = "subject" | "source" | "net" | "montage";

/** The widths a user can set. */
export type StoredColumns = Partial<Record<ColumnKey, number>>;

export interface ColumnWidths {
  subject: number;
  source: number;
  net: number;
  montage: number;
  actions: number;
}

/**
 * Four 28px icon buttons (settings · duplicate · edit · remove), 2px apart, inside a cell with 4px
 * of padding. No slack column: the cell spans both lines of the job and its buttons sit on line 1.
 * (The montage-editor pencil is only on a catalog-montage row, so most rows show three.)
 */
export const ACTIONS_W = 124;

/** Below these a column stops being a control and becomes a sliver. They are *drag* floors, not
 *  the default widths: the defaults below are what keeps real names untruncated. */
export const COLUMN_MIN: Record<ColumnKey, number> = {
  subject: 56,
  source: 84,
  net: 120,
  montage: 156,
};

/** Shares of the resizable area when nothing is stored — the measured widths above, in order:
 *  a subject id, a source label, a net name and a montage or flex-run name, none truncated at the
 *  608px the default 1280 pane gives. */
const COLUMN_DEFAULT_FRACTION = { subject: 0.13, source: 0.2, net: 0.31, montage: 0.36 } as const;

/** New key: the columns are not the ones `tit-sim-jobs-columns-v1` stored. */
export const COLUMNS_STORAGE_KEY = "tit-sim-jobs-columns-v2";

/**
 * Exact pixel widths for a table `container` px wide. Total is always `container`, so a colgroup
 * built from it cannot overflow — that is the invariant, not an arithmetic coincidence.
 */
export function resolveColumnWidths(container: number, stored: StoredColumns): ColumnWidths {
  const avail = Math.max(0, Math.round(container) - ACTIONS_W);
  const keys = ["subject", "source", "net", "montage"] as const;
  const w = {
    subject: 0,
    source: 0,
    net: 0,
    montage: 0,
  };
  for (const k of keys) {
    w[k] = Math.max(COLUMN_MIN[k], Math.round(stored[k] ?? avail * COLUMN_DEFAULT_FRACTION[k]));
  }
  // The montage column absorbs what the others leave, then the shrink walks back up the row, then
  // — when even the minimums do not fit — everything scales and the residue lands on `montage`.
  const total = () => keys.reduce((sum, k) => sum + w[k], 0);
  if (total() !== avail) {
    w.montage = Math.max(COLUMN_MIN.montage, avail - w.subject - w.source - w.net);
  }
  if (total() > avail) {
    let need = total() - avail;
    // The column the user just dragged gives last: a drag that does not fit takes its room from
    // the others first, and only then stops growing.
    for (const k of ["montage", "subject", "source", "net"] as const) {
      const give = Math.min(w[k] - COLUMN_MIN[k], need);
      w[k] -= give;
      need -= give;
      if (need <= 0) break;
    }
  }
  if (total() > avail && total() > 0) {
    const scale = avail / total();
    for (const k of keys) w[k] = Math.max(1, Math.floor(w[k] * scale));
  }
  w.montage = Math.max(1, w.montage + (avail - total()));
  return { ...w, actions: ACTIONS_W };
}

/**
 * What to call the two content columns, given the sources in the table: the majority wins, and a
 * tie (or an empty table) reads as `Montage`, the source a fresh row starts on.
 */
export function headingsFor(sources: MontageSource[]): { pick: string; qualifier: string } {
  const counts = { montage: 0, flex: 0, freehand: 0 };
  for (const s of sources) counts[s] += 1;
  const majority: MontageSource =
    counts.flex > counts.montage && counts.flex >= counts.freehand
      ? "flex"
      : counts.freehand > counts.montage && counts.freehand > counts.flex
        ? "freehand"
        : "montage";
  if (majority === "flex") return { pick: "Flex run", qualifier: "Placement" };
  if (majority === "freehand") return { pick: "Free-hand set", qualifier: "Electrodes" };
  return { pick: "EEG net", qualifier: "Montage" };
}

/** Reads the persisted widths; never throws (storage can be disabled or corrupt). */
export function readStoredColumns(storage: Pick<Storage, "getItem"> | undefined): StoredColumns {
  if (!storage) return {};
  try {
    const raw = storage.getItem(COLUMNS_STORAGE_KEY);
    if (!raw) return {};
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return {};
    const rec = parsed as Record<string, unknown>;
    const out: StoredColumns = {};
    for (const k of ["subject", "source", "net", "montage"] as const) {
      const v = rec[k];
      if (typeof v === "number" && Number.isFinite(v)) out[k] = Math.max(COLUMN_MIN[k], Math.round(v));
    }
    return out;
  } catch {
    return {};
  }
}

export function writeStoredColumns(storage: Pick<Storage, "setItem"> | undefined, cols: StoredColumns): void {
  if (!storage) return;
  try {
    storage.setItem(COLUMNS_STORAGE_KEY, JSON.stringify(cols));
  } catch {
    /* storage disabled or full — the table still resizes, it just forgets. */
  }
}

/** One header boundary. Pointer capture and arrow keys, the same gesture as the pane divider. */
function ColumnHandle({ label, width, onResize }: { label: string; width: number; onResize: (next: number) => void }) {
  return (
    <button
      type="button"
      className="montage-col-handle"
      role="separator"
      aria-orientation="vertical"
      aria-label={`Resize ${label} column`}
      tabIndex={0}
      onPointerDown={(e) => {
        e.preventDefault();
        const startX = e.clientX;
        const startWidth = width;
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        const onMove = (ev: PointerEvent) => onResize(startWidth + (ev.clientX - startX));
        const onUp = () => {
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
        };
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
      }}
      onKeyDown={(e) => {
        if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
        e.preventDefault();
        e.stopPropagation();
        onResize(width + (e.key === "ArrowRight" ? 16 : -16));
      }}
    />
  );
}

/**
 * Line 2's channel list: one group per channel — `[colour dot] E034–E020 [1] mA` — so the current
 * sits **next to the pair it drives** rather than in a separate right-aligned block where nobody
 * could tell which value belonged to which channel (maintainer, 2026-09-06).
 *
 * The dot is the scene's own channel colour (Okabe-Ito, `channelCss`), which is what the 3-D pane's
 * legend and its electrode markers use: "channel 2 is orange" means one thing in this table, in the
 * legend and in the pane.
 */
function ChannelList({ row, onChange }: { row: SelectedRow; onChange: (currents: string) => void }) {
  const values = rowCurrents(row);
  const count = values.length;
  if (count === 0 || !row.name) return null;
  const labels = channelLabels(row, count);
  // A plan's pending flex run with no currents set runs at the run's own: shown empty, not as 1 mA.
  const own = !!row.planFlexStep && !row.currents.trim();
  return (
    <>
      {values.map((v, i) => (
        <span className="job-channel" key={i} data-channel={i}>
          <span className="job-channel-dot" style={{ background: row.xyzPairs ? positionSwatch(i * 2) : channelCss(i) }} aria-hidden />
          <span className="job-channel-pair text-dense" data-cell="pair" title={`Channel ${i + 1}: ${labels[i]}`}>
            {labels[i]}
          </span>
          <NumberInput
            value={own ? undefined : v}
            placeholder={own ? "own" : undefined}
            title={own ? "The flex run's own current" : undefined}
            onValueChange={(next) => onChange(values.map((old, idx) => (idx === i ? (next ?? old) : old)).join(","))}
            step={0.1}
            min={row.candidate ? undefined : 0}
            aria-label={`${row.name || "row"} channel ${i + 1} current (mA)`}
          />
          <span className="montage-unit">mA</span>
        </span>
      ))}
    </>
  );
}

/** What each channel of a row is, in words: its two electrodes by role, or `XYZ`. */
export function channelLabels(row: SelectedRow, count: number): string[] {
  return Array.from({ length: count }, (_, i) => {
    const pair = row.pairs?.[i];
    if (pair) return channelElectrodes(pair, i);
    if (row.xyzPairs?.[i]) return "XYZ";
    return "—";
  });
}

/**
 * The montage being written — the editor's whole state, lifted to the page (SCC).
 *
 * The scene pane places electrodes into exactly these pairs, and a pane that had to reach into a
 * child component's private state could only do it by duplicating them. The page owns one draft;
 * the table and the pane are two editors of it.
 */
export interface MontageDraft {
  name: string;
  pairs: ElectrodePair[];
  /** The bucket an *existing* montage was opened from — a new draft has none and infers it. */
  savedAs?: MontageKind;
  /** The form's EEG net — the net the montage is saved under and the scene draws. */
  net?: string;
  /**
   * The slot the next electrode pick sets (E1+, E1-, E2+, … flattened; absent = E1+) — one cursor
   * for the form and the pane: opening a slot's picker aims the next scene click at it, a pick in
   * either moves it on to the next empty slot, and a change of channels or net that empties slots
   * moves it to the first empty one, in the same update as the pairs.
   */
  slot?: number;
}

/** A saved placement's positions as the row's channel pairs: positions 1–2, 3–4, … */
function xyzPairsOf(config: FreehandConfig | undefined): [[number, number, number], [number, number, number]][] {
  const pairs: [[number, number, number], [number, number, number]][] = [];
  for (let i = 0; config && i + 1 < config.electrode_positions.length; i += 2) {
    const a = config.electrode_positions[i]!;
    const b = config.electrode_positions[i + 1]!;
    pairs.push([[a.x, a.y, a.z], [b.x, b.y, b.z]]);
  }
  return pairs;
}

/** Is this open draft the saved montage `m` (an Edit of it)? Deleting `m` closes only that draft. */
function isDraftOf(draft: MontageDraft | null, m: { net: string; kind: MontageKind; name: string }): boolean {
  return !!draft?.savedAs && draft.savedAs === m.kind && draft.net === m.net && draft.name.trim() === m.name;
}

/** A fresh draft: two empty pairs, the smallest real montage (TI). Its polarity is not a choice —
 *  it follows from how many pairs the user ends up filling in (`inferMontageKind`). */
export function emptyDraft(): MontageDraft {
  return { name: "", pairs: [["", ""], ["", ""]] };
}

/**
 * Why the montage editor's draft cannot be saved, or `null` when it can — the Save button's gate
 * and its tooltip. Each clause is a refusal the server makes (`tit.catalog.put_montage` holds a
 * new name to `is_safe_name`; `SimulationConfig` refuses the pair count) or a physical one: an
 * electrode cannot be its own return, and two channels on one electrode short each other.
 */
export function montageDraftProblem(draft: MontageDraft): string | null {
  const name = draft.name.trim();
  if (!name) return "Name the montage.";
  const badName = safeNameProblem(name, "montage");
  if (badName) return badName;
  if (draft.pairs.some((p) => !p[0] || !p[1])) return "Pick both electrodes (Ek+ and Ek-) of every channel.";
  if (!isValidPairCount(draft.pairs.length)) return `Use exactly 2 channels (standard TI) or an even number of channels from 4 to ${MAX_MTI_CHANNELS}.`;
  const repeated = repeatedElectrodes(draft.pairs);
  if (repeated.length > 0) return repeatedElectrodesSentence(repeated);
  return null;
}

/** A subject as the Subject cell addresses it: its id and whether a simulation can run on it. */
export interface JobSubject {
  id: string;
  /** `undefined` when the subject is usable; otherwise the reason it is not (J3 wording). */
  blockedReason?: string;
}

export interface JobsTableProps {
  /** Every subject in the project, with this page's own readiness verdict. */
  subjects: JobSubject[];
  /** subjectId -> eeg net names it has (from SubjectDetail.eeg_nets). */
  subjectNets: Record<string, string[]>;
  rows: SelectedRow[];
  onRowsChange: (next: SelectedRow[]) => void;
  /** The montage being written, owned by the page and shared with the scene pane. */
  draft: MontageDraft | null;
  onDraftChange: Dispatch<SetStateAction<MontageDraft | null>>;
  /**
   * What the scene draws (`sceneFocus.ts`): the highlighted row, or the open form plus the row it
   * returns to. The page owns it; this table only reports what the user touched.
   */
  focus?: SceneFocus;
  /** The user touched a row (or a control in it); `null` when the table has none left. */
  onFocusRow?: (rowId: string | null) => void;
  /** The user opened or touched the montage or placement form; `rowId` is the row it came from
   *  when that is not the row last touched (Edit on another row). */
  onFocusForm?: (rowId?: string) => void;
  /** Open this row's own settings editor (electrodes · conductivity · output fields). */
  onEditSettings?: (row: SelectedRow) => void;
}

export function JobsTable({
  subjects,
  subjectNets,
  rows,
  onRowsChange,
  draft,
  onDraftChange,
  focus,
  onFocusRow,
  onFocusForm,
  onEditSettings,
}: JobsTableProps) {
  const queryClient = useQueryClient();
  const [mappingCandidateIds, setMappingCandidateIds] = useState<Set<string>>(new Set());
  const montages = useQuery({ queryKey: ["montages"], queryFn: getMontages });

  const usable = useMemo(() => subjects.filter((s) => !s.blockedReason).map((s) => s.id), [subjects]);

  // Flex runs and free-hand configs, per usable subject: a row's Montage cell needs the catalog for
  // *its own* subject, so this is one query each rather than one for the page's "current" subject.
  const flexQueries = useQueries({
    queries: usable.map((id) => ({ queryKey: ["flex-runs", id], queryFn: () => getFlexRuns(id), staleTime: 60_000 })),
  });
  const freehandQueries = useQueries({
    queries: usable.map((id) => ({ queryKey: ["freehand", id], queryFn: () => getFreehand(id), staleTime: 60_000 })),
  });
  /* Derived on every render rather than memoized, the precedent `RunControls.tsx`'s `useSimPlan`
     set: `useQueries` hands back a fresh array each render, so a `useMemo` over it can only be
     keyed on a serialisation — which React Compiler correctly refuses to treat as preserved
     memoization. Both are maps over a project's few subjects. */
  const flexBySubject: Record<string, FlexRun[]> = {};
  const freehandBySubject: Record<string, FreehandConfig[]> = {};
  usable.forEach((id, i) => {
    flexBySubject[id] = flexQueries[i]?.data ?? [];
    freehandBySubject[id] = freehandQueries[i]?.data ?? [];
  });

  const availableNets = useMemo(() => {
    const nets = new Set<string>();
    for (const list of Object.values(subjectNets)) for (const n of list) nets.add(n);
    if (montages.data) for (const n of Object.keys(montages.data.nets)) nets.add(n);
    return [...nets].sort();
  }, [subjectNets, montages.data]);

  const editing = draft;
  const setEditing = onDraftChange;
  const [manageOpen, setManageOpen] = useState(false);
  const [selectedDefinitions, setSelectedDefinitions] = useState<SavedDefinition[]>([]);
  const [bulkTargets, setBulkTargets] = useState<SavedDefinition[] | null>(null);
  function selectDefinition(item: SavedDefinition, selected: boolean) {
    setSelectedDefinitions((items) => selected ? [...items.filter((value) => definitionKey(value) !== definitionKey(item)), item] : items.filter((value) => definitionKey(value) !== definitionKey(item)));
  }
  const [managedNet, setManagedNet] = useState<string | undefined>();
  const [managedSubject, setManagedSubject] = useState<string | undefined>();
  const managementNet = managedNet ?? availableNets[0];
  const managementSubject = managedSubject ?? usable[0];
  const [deletePlacement, setDeletePlacement] = useState<{ subject: string; name: string } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<CatalogMontage | null>(null);
  /*
   * Free-hand placements are authored from this same footer ("New placement"), not from a section
   * of their own (maintainer, 2026-09-06). Only one editor is open at a time; the fact one is open
   * is page-session state so the page comes back as the user left it.
   */
  // The draft itself (open, subject, name, rows) is the page's, not this table's: the 3-D pane
  // writes into the same rows. See `freehandDraft.tsx`.
  const { open: freehandOpen, setOpen: setFreehandOpen, positions: freehandPositions, setSubject: setFreehandSubject } = useFreehandDraft();
  /** The row the scene draws — highlighted only while no form has the scene. */
  const activeId = focus?.on === "row" ? focus.rowId : null;
  /** The row the user last touched, which a new montage starts from and a closed form returns to. */
  const homeRow = rows.find((r) => r.id === focus?.rowId);
  /** A net this project offers, else none: a row's (a candidate's, a flex mapping's) may not be. */
  const offered = (net: string | undefined) => (net && availableNets.includes(net) ? net : undefined);

  const electrodesOf = (net: string | undefined) => ({
    queryKey: ["eeg-net-electrodes", net, usable[0]],
    queryFn: async () => {
      const subject = usable.find((s) => subjectNets[s]?.includes(net!)) ?? usable[0];
      if (!subject || !net) return [] as string[];
      const nets = await getEegNets(subject);
      return nets.find((n) => n.name === net)?.electrodes ?? [];
    },
  });
  const netElectrodes = useQuery({ ...electrodesOf(editing?.net), enabled: !!editing?.net && usable.length > 0 });

  /** Switching the form's net redraws the scene at once, then blanks the draft's electrodes the new
   *  net lacks and aims the cursor at the first empty slot — unless another net was chosen or the
   *  form closed meanwhile. A net whose electrodes cannot be loaded is refused, not half-applied. */
  async function chooseNet(net: string) {
    const previous = editing?.net;
    setEditing((d) => d && { ...d, net });
    try {
      const electrodes = await queryClient.fetchQuery(electrodesOf(net));
      // Applied to the draft as it is when the answer arrives, cached or late, and only if it is
      // still on this net: pairs and cursor in one update.
      setEditing((d) => {
        if (!d || d.net !== net) return d;
        const pairs = pairsOnNet(d.pairs, electrodes);
        return pairs === d.pairs ? d : { ...d, pairs, slot: firstEmptySlot(pairs) };
      });
    } catch (err) {
      setEditing((d) => (d && d.net === net ? { ...d, net: previous } : d));
      notify.error(`Could not load the electrodes of ${net}; the montage stays on ${previous ?? "no net"}.`, err instanceof Error ? err.message : undefined);
    }
  }

  /** Every montage of one net, both buckets, in one list — the Montage cell's options. */
  const montagesOf = useMemo(() => {
    return (net: string | undefined): CatalogMontage[] => {
      if (!net) return [];
      const entry = montages.data?.nets[net];
      if (!entry) return [];
      const of = (kind: MontageKind, bucket: Record<string, string[][]> | undefined) =>
        Object.entries(bucket ?? {}).map(([name, pairs]) => ({
          net,
          kind,
          name,
          pairs: pairs.map((p) => [p[0], p[1]] as [string, string]),
        }));
      return [...of("uni_polar", entry.uni_polar), ...of("multi_polar", entry.multi_polar)];
    };
  }, [montages.data]);

  const saveMontage = useMutation({
    mutationFn: ({ net, kind, name, pairs }: { net: string; kind: MontageKind; name: string; pairs: ElectrodePair[] }) =>
      putMontage(net, kind, name, pairs.map((p) => [p[0], p[1]])),
    onSuccess: (_data, vars) => {
      notify.success(`Saved montage "${vars.name}".`);
      setEditing(null);
      void queryClient.invalidateQueries({ queryKey: ["montages"] });
    },
    onError: (err: unknown) => notify.error("Could not save the montage.", err instanceof Error ? err.message : undefined),
  });

  const removeMontage = useMutation({
    mutationFn: (m: CatalogMontage) => deleteMontage(m.net, m.kind, m.name),
    onSuccess: (_data, m) => {
      notify.success(`Deleted montage "${m.name}".`);
      setDeleteTarget(null);
      selectDefinition({ type: "montage", ...m }, false);
      // Every row that pointed at it goes back to "pick a montage" rather than silently planning a
      // montage that no longer exists.
      onRowsChange(
        rowsRef.current.map((r) =>
          r.source === "montage" && r.eegNet === m.net && r.kind === m.kind && r.name === m.name
            ? { ...r, name: "", kind: undefined, pairs: undefined }
            : r,
        ),
      );
      void queryClient.invalidateQueries({ queryKey: ["montages"] });
    },
    onError: (err: unknown) => notify.error("Could not delete the montage.", err instanceof Error ? err.message : undefined),
  });

  const removePlacement = useMutation({
    mutationFn: ({ subject, name }: { subject: string; name: string }) => deleteFreehand(subject, name),
    onSuccess: (_data, target) => {
      notify.success(`Deleted placement "${target.name}".`);
      setDeletePlacement(null);
      selectDefinition({ type: "placement", ...target }, false);
      onRowsChange(rowsRef.current.map((row) => row.source === "freehand" && row.subjectId === target.subject && row.name === target.name
        ? { ...row, name: "", xyzPairs: undefined, pairs: undefined, kind: undefined }
        : row));
      void queryClient.invalidateQueries({ queryKey: ["freehand", target.subject] });
    },
    onError: (error: unknown) => notify.error("Could not delete the placement.", error instanceof Error ? error.message : undefined),
  });

  const removeSelected = useMutation({
    mutationFn: async (targets: SavedDefinition[]) => {
      const results = await Promise.allSettled(targets.map((item) => item.type === "montage"
        ? deleteMontage(item.net, item.kind, item.name) : deleteFreehand(item.subject, item.name)));
      return { deleted: targets.filter((_, index) => results[index]?.status === "fulfilled"), failed: targets.filter((_, index) => results[index]?.status === "rejected") };
    },
    onSuccess: ({ deleted, failed }) => {
      onRowsChange(rowsRef.current.map((row) => deleted.some((item) => matchesDefinition(row, item)) ? { ...row, name: "", kind: undefined, pairs: undefined, xyzPairs: undefined } : row));
      setSelectedDefinitions(failed);
      void queryClient.invalidateQueries({ queryKey: ["montages"] });
      void queryClient.invalidateQueries({ queryKey: ["freehand"] });
      if (deleted.length) notify.success(`Deleted ${deleted.length} saved definition${deleted.length === 1 ? "" : "s"}.`);
      if (failed.length) notify.error(`${failed.length} definition${failed.length === 1 ? "" : "s"} could not be deleted. They remain selected so you can retry.`);
    },
  });
  const deletingDefinitions = removeSelected.isPending || removeMontage.isPending || removePlacement.isPending;

  // The mapping fetch resolves after other edits may have landed; the continuation must patch the
  // rows as they are then, not as they were when the request went out.
  const rowsRef = useRef(rows);
  useEffect(() => {
    rowsRef.current = rows;
  }, [rows]);

  const patch = useCallback(
    (id: string, next: Partial<SelectedRow>) => onRowsChange(rows.map((r) => (r.id === id ? patchCandidateRow(r, next) : r))),
    [rows, onRowsChange],
  );

  /* ------------------------------------------------------------------ Row edits */

  function setRowSubject(row: SelectedRow, subjectId: string) {
    if (row.planFlexStep) return patch(row.id, { subjectId }); // the plan's run has one name for every subject
    // A montage/net the new subject does not have is not a job — clear back to "pick one" rather
    // than carrying an unrunnable row forward.
    const keepsNet = row.source !== "montage" || !row.eegNet || (subjectNets[subjectId]?.includes(row.eegNet) ?? false);
    patch(row.id, keepsNet && row.source === "montage" ? { subjectId } : { subjectId, name: "", kind: undefined, pairs: undefined, xyzPairs: undefined, eegNet: row.source === "montage" ? row.eegNet : undefined });
  }

  function setRowSource(row: SelectedRow, source: MontageSource) {
    patch(row.id, {
      source,
      name: "",
      kind: undefined,
      pairs: undefined,
      xyzPairs: undefined,
      // The net stays, so Montage → Free-hand → Montage gives the row its net back (a free-hand job
      // never sends it, and a flex run sets its own placement) — as long as it is one of the nets
      // the Montage cell offers (a flex mapping may name it otherwise).
      eegNet: source === "montage" && !netsForSubject(row.subjectId).includes(row.eegNet ?? "") ? undefined : row.eegNet,
      currents: "1.0,1.0",
    });
  }

  function setRowNet(row: SelectedRow, net: string) {
    // The montage belonged to the old net.
    patch(row.id, { eegNet: net, name: "", kind: undefined, pairs: undefined });
  }

  function setRowMontage(row: SelectedRow, value: string) {
    const { kind, name } = parseMontageOptionValue(value);
    const montage = montagesOf(row.eegNet).find((m) => m.kind === kind && m.name === name);
    if (!montage) return;
    patch(row.id, {
      kind: montage.kind,
      name: montage.name,
      pairs: montage.pairs,
      xyzPairs: undefined,
      currents: defaultCurrentsFor(montage.kind, montage.pairs.length),
    });
  }

  /** The placements a flex row can be simulated in, for the row's own subject and run. */
  const runOfRow = (row: SelectedRow) => (flexBySubject[row.subjectId] ?? []).find((r) => r.name === row.name);

  function placementsForRow(row: SelectedRow): FlexPlacement[] {
    const run = runOfRow(row);
    return run ? placementsFor(run) : [];
  }

  /** A flex row's currents are the run's own (optimised split, else its current_mA), editable after. */
  function applyFlexPlacement(row: SelectedRow, placement: FlexPlacement) {
    const numPairs = placement.pairs?.length ?? placement.xyzPairs?.length ?? 0;
    patch(row.id, {
      eegNet: placement.value === OPTIMIZED ? undefined : placement.value,
      pairs: placement.pairs,
      xyzPairs: placement.xyzPairs,
      currents: flexCurrents(runOfRow(row), numPairs),
    });
  }

  /** EEG nets are named by their CSV filename on a real project and by their stem in some
   *  catalogs; a placement's net and the subject's net list must still compare equal. */
  const netStem = (net: string) => net.replace(/\.csv$/, "");

  /**
   * The row's mapped net, whether or not the run was ever mapped onto it.
   *
   * Maintainer, 2026-09-06: *"allow users to choose if they want to run the job with the fully
   * optimised locations or map them to a certain net."* A run only writes
   * `electrode_mapping_<net>.json` for the nets it was already mapped onto, so offering only those
   * would hide most of the subject's caps. The server maps the optimised XYZ onto any net
   * (`tit/sim/montage_sources.py`, Hungarian assignment) and caches the file it writes, so a net
   * picked here resolves to real labels — which is what the row must carry, since `POST /api/jobs`
   * takes a fully-resolved `Montage`.
   */
  async function mapRowToNet(row: SelectedRow, net: string) {
    if (row.candidate && row.source === "flex") {
      const candidate = row.candidate;
      setMappingCandidateIds((ids) => new Set(ids).add(row.id));
      onRowsChange(rowsRef.current.map((current) => current.id === row.id ? { ...current, mappingPending: true } : current));
      try {
        const mapping = await getCandidateMapping(row.subjectId, candidate.run, candidate.id, net);
        const pairs = mapping.pairs.map((pair) => [pair[0]!, pair[1]!] as [string, string]);
        onRowsChange(rowsRef.current.map((current) => current.id === row.id && current.candidate === candidate
          ? snapCandidateRow(current, net, pairs) : current));
      } catch (err) {
        onRowsChange(rowsRef.current.map((current) => current.id === row.id ? { ...current, mappingPending: undefined } : current));
        notify.error("Could not snap this candidate to the cap.", err instanceof Error ? err.message : undefined);
      } finally {
        setMappingCandidateIds((ids) => { const next = new Set(ids); next.delete(row.id); return next; });
      }
      return;
    }
    const known = placementsForRow(row).find((p) => p.value !== OPTIMIZED && netStem(p.value) === netStem(net));
    if (known) {
      applyFlexPlacement(row, known);
      return;
    }
    // Optimistic: the cell shows the net at once, the pairs land when the mapping comes back.
    patch(row.id, { eegNet: net, pairs: undefined, xyzPairs: undefined });
    try {
      const mapping = await queryClient.fetchQuery({
        queryKey: ["flex-mapping", row.subjectId, row.name, net],
        queryFn: () => getFlexMapping(row.subjectId, row.name, net),
        staleTime: 60_000,
      });
      const pairs = (mapping.pairs ?? []).filter((p) => p.length === 2).map((p) => [p[0], p[1]] as [string, string]);
      // A cap whose nearest labels collapse two optimised electrodes onto one is not a placement:
      // the row keeps the net (so the choice is visible) but no electrodes, so it cannot run.
      const repeated = repeatedElectrodes(pairs);
      if (repeated.length > 0) {
        notify.error(`Could not map ${row.name} onto ${net}.`, repeatedElectrodesSentence(repeated));
        return;
      }
      onRowsChange(
        rowsRef.current.map((r) =>
          r.id === row.id && r.eegNet === net
            ? { ...r, pairs, xyzPairs: undefined, currents: flexCurrents(runOfRow(r), pairs.length) }
            : r,
        ),
      );
      void queryClient.invalidateQueries({ queryKey: ["flex-runs", row.subjectId] });
    } catch (err) {
      notify.error(`Could not map ${row.name} onto ${net}.`, err instanceof Error ? err.message : undefined);
    }
  }

  /** Switches a flex row between the optimiser's own coordinates and a net's labels. */
  function setRowPlacementMode(row: SelectedRow, mode: "optimised" | "mapped") {
    if (mode === "optimised") {
      if (row.candidate) {
        onRowsChange(rowsRef.current.map((current) => current.id === row.id ? restoreCandidateRow(current) : current));
        return;
      }
      const free = placementsForRow(row).find((p) => p.value === OPTIMIZED);
      if (free) applyFlexPlacement(row, free);
      return;
    }
    if (row.eegNet) return;
    // The net the run was already mapped onto is the natural first choice; otherwise the subject's
    // first cap, which the server will map on demand.
    const nets = netsForSubject(row.subjectId);
    const mapped = placementsForRow(row).find((p) => p.value !== OPTIMIZED);
    const net = (mapped && nets.find((n) => netStem(n) === netStem(mapped.value))) ?? mapped?.value ?? nets[0];
    if (net) void mapRowToNet(row, net);
  }

  function setRowFlexRun(row: SelectedRow, name: string) {
    const run = (flexBySubject[row.subjectId] ?? []).find((r) => r.name === name);
    const first = run ? placementsFor(run)[0] : undefined;
    const numPairs = first?.pairs?.length ?? first?.xyzPairs?.length ?? 0;
    patch(row.id, {
      name,
      kind: undefined,
      eegNet: first && first.value !== OPTIMIZED ? first.value : undefined,
      pairs: first?.pairs,
      xyzPairs: first?.xyzPairs,
      currents: flexCurrents(run, numPairs),
    });
  }

  function setRowFreehand(row: SelectedRow, name: string) {
    const pairs = xyzPairsOf((freehandBySubject[row.subjectId] ?? []).find((c) => c.name === name));
    patch(row.id, { name, kind: undefined, pairs: undefined, xyzPairs: pairs, currents: defaultCurrents(pairs.length) });
  }

  /** A row holds a copy of its placement's coordinates, so saving over that name re-copies them
   *  (currents kept unless the pair count changed) — else the row runs the old points. */
  function placementSaved(subject: string, config: FreehandConfig) {
    const pairs = xyzPairsOf(config);
    onRowsChange(rowsRef.current.map((row) => row.source === "freehand" && row.subjectId === subject && row.name === config.name
      ? { ...row, xyzPairs: pairs, currents: row.xyzPairs?.length === pairs.length ? row.currents : defaultCurrents(pairs.length) }
      : row));
  }

  function addRow() {
    // A new row is like the job the user has selected — its subject and its net, visible in its own
    // cells — and carries no settings of its own: it runs with the user's defaults (Settings ▸
    // Simulator), so another row's Job settings never leak into it.
    const seed = homeRow ?? rows[rows.length - 1];
    const row = emptyRow(seed?.subjectId || usable[0] || "", "montage", offered(homeRow?.eegNet));
    onRowsChange([...rows, row]);
    onFocusRow?.(row.id);
  }

  function duplicateRow(row: SelectedRow) {
    const at = rows.findIndex((r) => r.id === row.id);
    const copy = { ...row, mappingPending: undefined, id: newRowId() };
    onRowsChange([...rows.slice(0, at + 1), copy, ...rows.slice(at + 1)]);
    onFocusRow?.(copy.id);
  }

  /** Removing the focused row focuses its neighbour. */
  function removeRow(id: string) {
    const at = rows.findIndex((r) => r.id === id);
    if (focus?.rowId === id) onFocusRow?.((rows[at + 1] ?? rows[at - 1])?.id ?? null);
    onRowsChange(rows.filter((r) => r.id !== id));
  }

  /**
   * A brand-new montage starts as a 2-pair draft (adding pairs makes it multi-polar) on the net of
   * the row the user last touched, or on none until the form names one. A draft already open is
   * shown again as it is: no button discards a draft — only its own Cancel does. The placement
   * form steps aside, its draft kept.
   */
  function startNewMontage() {
    setFreehandOpen(false);
    if (!editing) {
      setEditing({ ...emptyDraft(), net: offered(homeRow?.eegNet) });
    }
    onFocusForm?.();
  }

  /** The placement form opens over a montage draft, which waits behind it. A placement with
   *  nothing placed yet starts on the selected job's subject; placed positions keep theirs. */
  function startNewFreehand() {
    if (homeRow && usable.includes(homeRow.subjectId) && !freehandPositions.some(isPlaced)) setFreehandSubject(homeRow.subjectId);
    setFreehandOpen(true);
    onFocusForm?.();
  }

  /** Edit never replaces an open draft: it shows that draft, saying why. */
  const [refusedEdit, setRefusedEdit] = useState<{ draft: MontageDraft; name: string } | null>(null);
  function editMontage(montage: CatalogMontage, rowId: string) {
    setFreehandOpen(false);
    if (editing) {
      setRefusedEdit({ draft: editing, name: montage.name });
      onFocusForm?.();
      return;
    }
    setEditing({ name: montage.name, pairs: montage.pairs.map((p) => [p[0], p[1]] as ElectrodePair), savedAs: montage.kind, net: montage.net });
    onFocusForm?.(rowId);
  }

  const draftKind = editing ? inferMontageKind(editing.pairs.length) : "uni_polar";

  /** The open form has the scene: its card is tinted like a focused row, and scrolled into view —
   *  a draft started by a click on the head may open below the fold. */
  const formFocused = !!focus && focus.on !== "row";
  const formBox = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (formFocused) formBox.current?.querySelector(".card")?.scrollIntoView?.({ block: "nearest" });
  }, [formFocused]);

  /* ------------------------------------------------------------------ Geometry */

  const [tableWidth, setTableWidth] = useState(0);
  const [storedColumns, setStoredColumns] = useState<StoredColumns>(() =>
    readStoredColumns(typeof window === "undefined" ? undefined : window.localStorage),
  );
  const tableBox = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const node = tableBox.current;
    if (!node) return;
    setTableWidth(node.clientWidth);
    const ro = new ResizeObserver(() => setTableWidth(node.clientWidth));
    ro.observe(node);
    return () => ro.disconnect();
  }, [montages.data, availableNets.length]);
  const cols = useMemo(() => resolveColumnWidths(tableWidth, storedColumns), [tableWidth, storedColumns]);
  const setColumn = useCallback((key: ColumnKey, next: number) => {
    setStoredColumns((prev) => {
      const merged = { ...prev, [key]: Math.max(COLUMN_MIN[key], Math.round(next)) };
      writeStoredColumns(typeof window === "undefined" ? undefined : window.localStorage, merged);
      return merged;
    });
  }, []);

  /** Up/Down moves the active row — the one the 3-D pane is drawing. */
  function onTableKeyDown(e: React.KeyboardEvent<HTMLTableElement>) {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    if (rows.length === 0) return;
    e.preventDefault();
    const at = rows.findIndex((r) => r.id === focus?.rowId);
    const next = e.key === "ArrowDown" ? Math.min(rows.length - 1, at + 1) : Math.max(0, (at === -1 ? 0 : at) - 1);
    onFocusRow?.(rows[next]?.id ?? null);
    const row = e.currentTarget.querySelectorAll<HTMLElement>("tbody tr[data-job-row]")[next];
    row?.focus();
  }

  /* ------------------------------------------------------------------ Cells */

  const subjectItems = useMemo(
    () =>
      subjects.map((s) => ({
        id: s.id,
        label: s.id,
        reason: s.blockedReason,
        // Blocked subjects are LISTED with their reason and cannot be picked — the row's own
        // version of the subject grammar's J3 rule, which is why this is a `SelectionPicker` and
        // not a `Select` whose options carry no explanation.
        disabled: !!s.blockedReason,
      })),
    [subjects],
  );

  function montageOptions(net: string | undefined) {
    return montagesOf(net).map((m) => ({
      value: montageOptionValue(m.kind, m.name),
      label: `${m.name} · ${polarityLabel(m.kind)}`,
    }));
  }

  function netsForSubject(subjectId: string): string[] {
    const own = subjectNets[subjectId] ?? [];
    return own.length > 0 ? own : availableNets;
  }

  /** A candidate's run, named by its folder; the full path and the candidate id are the tooltip. */
  function candidateRunCell(candidate: NonNullable<SelectedRow["candidate"]>) {
    return <span className="job-candidate-source" title={`${candidate.run} · Candidate ${candidate.id}`}>
      {candidate.run.split(/[\\/]/).filter(Boolean).at(-1) || "Selected candidate"}
    </span>;
  }

  /**
   * Column 3 — **what you pick first**, whatever the source: a montage row's EEG net, a flex row's
   * run, a free-hand row's saved set. It sits next to Source because it is the choice the rest of
   * the row depends on (maintainer, 2026-09-06: a flex row used to leave this column empty and put
   * its run two columns further right, past a gap).
   */
  function renderPickCell(row: SelectedRow) {
    // An ex/mEx candidate is a net montage: its net goes here, its run in the montage column.
    if (row.candidate && row.source !== "flex") return <span title={row.eegNet}>{row.eegNet ? netStem(row.eegNet) : ""}</span>;
    if (row.candidate) return candidateRunCell(row.candidate);
    if (row.source === "montage") {
      const nets = netsForSubject(row.subjectId);
      return (
        <Select
          value={nets.find((n) => n === row.eegNet)}
          onValueChange={(v) => setRowNet(row, v)}
          options={nets.map((n) => ({ value: n, label: netStem(n) }))}
          placeholder="Choose a net"
          aria-label="EEG net"
        />
      );
    }
    // A plan step's flex step: its run is written when that step runs, so there is nothing to pick.
    if (row.planFlexStep && row.source === "flex") {
      return <span className="job-candidate-source" title={`${row.name}: the run plan step ${row.planFlexStep} writes`}>{row.name} · step {row.planFlexStep}</span>;
    }
    if (row.source === "flex") {
      const runs = flexBySubject[row.subjectId] ?? [];
      return (
        <Select
          value={runs.some((r) => r.name === row.name) ? row.name : undefined}
          onValueChange={(v) => setRowFlexRun(row, v)}
          options={runs.map((r) => ({ value: r.name, label: r.name }))}
          placeholder={runs.length === 0 ? "No flex runs" : "Choose a run"}
          disabled={runs.length === 0}
          aria-label="Flex run"
        />
      );
    }
    const configs = freehandBySubject[row.subjectId] ?? [];
    return (
      <Select
        value={configs.some((c) => c.name === row.name) ? row.name : undefined}
        onValueChange={(v) => setRowFreehand(row, v)}
        options={configs.map((c) => ({ value: c.name, label: c.name }))}
        placeholder={configs.length === 0 ? "No free-hand sets" : "Choose a set"}
        disabled={configs.length === 0}
        aria-label="Free-hand configuration"
      />
    );
  }

  /**
   * Column 4 — **what qualifies that pick**: the montage of the chosen net, or the placement the
   * chosen flex run is simulated in. A free-hand set carries its own coordinates and has no net to
   * qualify it, so the cell is empty rather than holding a control that would do nothing.
   */
  function renderQualifierCell(row: SelectedRow) {
    if (row.candidate && row.source !== "flex") return candidateRunCell(row.candidate);
    if (row.source === "montage") {
      const options = montageOptions(row.eegNet);
      const selected = row.name && row.kind ? montageOptionValue(row.kind, row.name) : undefined;
      return (
        // The polarity chip is on line 2, beside the pairs it describes: the select gets the whole
        // column, which is what a montage name needs to be readable (maintainer's "Ch…").
        <Select
          value={options.some((option) => option.value === selected) ? selected : undefined}
          onValueChange={(v) => setRowMontage(row, v)}
          options={options}
          placeholder={!row.eegNet ? "Choose a net first" : options.length === 0 ? "No montages available" : "Choose a montage"}
          disabled={options.length === 0}
          aria-label="Montage"
        />
      );
    }
    if (row.source !== "flex" || !row.name) return null;
    /*
     * A flex row's placement: the optimiser's own coordinates, or the EEG net its electrodes are
     * mapped onto — **one** select, listing every net the subject has (the server maps on demand),
     * not only the nets the run was pre-mapped to.
     *
     * Why one control and not an `Optimised · Map to net` pair plus a net select: measured in the
     * app at 1280 with the default pane the four line-1 columns share 512px, and the two controls
     * together need 290px in a column that can be ~176px at most without starving the run name
     * beside it. Splitting them across the two lines instead made a flex job a line taller than a
     * montage job. One select keeps every name whole and every job exactly two lines.
     */
    if (row.planFlexStep) {
      // No run yet to map: the choice is only which net the server maps it onto once it exists.
      const nets = netsForSubject(row.subjectId);
      const own = row.eegNet ? nets.find((n) => netStem(n) === netStem(row.eegNet!)) : undefined;
      const extra = row.eegNet && !own ? [{ value: row.eegNet, label: netStem(row.eegNet) }] : [];
      return (
        <Select
          value={own ?? row.eegNet ?? OPTIMIZED}
          onValueChange={(v) => patch(row.id, { eegNet: v === OPTIMIZED ? undefined : v })}
          options={[{ value: OPTIMIZED, label: "The run's own" }, ...nets.map((n) => ({ value: n, label: netStem(n) })), ...extra]}
          aria-label="Placement"
        />
      );
    }
    const options = placementsForRow(row);
    const hasOptimised = !!candidateOriginalPairs(row) || options.some((o) => o.value === OPTIMIZED);
    const nets = netsForSubject(row.subjectId);
    const choices = [
      ...(hasOptimised ? [{ value: OPTIMIZED, label: "Optimised (XYZ)" }] : []),
      ...nets.map((n) => ({ value: n, label: netStem(n) })),
    ];
    if (mappingCandidateIds.has(row.id)) return <Select value="pending" onValueChange={() => {}} options={[{ value: "pending", label: "Snapping to cap…" }]} disabled aria-label="Placement" />;
    const current = row.eegNet ? nets.find((n) => netStem(n) === netStem(row.eegNet!)) : OPTIMIZED;
    return (
      <Select
        value={choices.some((c) => c.value === current) ? current : undefined}
        onValueChange={(v) => (v === OPTIMIZED ? setRowPlacementMode(row, "optimised") : void mapRowToNet(row, v))}
        options={choices}
        placeholder="Placement"
        disabled={mappingCandidateIds.has(row.id)}
        aria-label={mappingCandidateIds.has(row.id) ? "Snapping to cap" : "Placement"}
      />
    );
  }

  const catalogMontageOf = (row: SelectedRow): CatalogMontage | null =>
    row.source === "montage" && row.eegNet && row.kind && row.name
      ? { net: row.eegNet, kind: row.kind, name: row.name, pairs: row.pairs ?? [] }
      : null;

  /**
   * The two content columns hold different controls per source, so their headers name what most of
   * the table's rows actually put there rather than a neutral word ("Selection", "Placement / net")
   * that would be wrong for every row in a single-source table. The columns themselves never move —
   * their widths come from the resolver — so only the words change.
   */
  const headings = useMemo(() => headingsFor(rows.map((r) => r.source)), [rows]);

  const loading = montages.isPending;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
      {usable.length === 0 && subjects.length > 0 && (
        <Callout kind="warning">No subject in this project has a head model — a simulation cannot run yet.</Callout>
      )}
      {loading && <Skeleton height={160} />}
      {montages.error && <Callout kind="danger">Could not load montages.</Callout>}
      {montages.data && availableNets.length === 0 && (
        <EmptyState icon={<Plus size={24} />} message="No EEG nets available in this project." />
      )}
      {montages.data && availableNets.length > 0 && (
        <div className="data-table-container" ref={tableBox} data-testid="sim-jobs-table-container">
          {/* Fixed geometry: an explicit `<colgroup>` plus `table-layout: fixed` (simulator-page.css).
              Nothing a user does to one ROW — its subject, its source, its montage, its polarity —
              may move a cell in another; only a deliberate drag of a header boundary changes a
              COLUMN. The widths come from `resolveColumnWidths`, which always sums to the
              container, so the table cannot scroll sideways at any pane width. */}
          <table className="data-table montage-table sim-jobs-table" onKeyDown={onTableKeyDown} data-testid="sim-jobs-table">
            <colgroup>
              <col style={{ width: tableWidth ? cols.subject : "16%" }} />
              <col style={{ width: tableWidth ? cols.source : "18%" }} />
              <col style={{ width: tableWidth ? cols.net : "30%" }} />
              <col style={{ width: tableWidth ? cols.montage : "26%" }} />
              <col style={{ width: tableWidth ? cols.actions : "10%" }} />
            </colgroup>
            <thead>
              <tr>
                <th data-column="subject">
                  Subject
                  <ColumnHandle label="Subject" width={cols.subject} onResize={(w) => setColumn("subject", w)} />
                </th>
                <th data-column="source">
                  Source
                  <ColumnHandle label="Source" width={cols.source} onResize={(w) => setColumn("source", w)} />
                </th>
                <th data-column="net">
                  {headings.pick}
                  <ColumnHandle label={headings.pick} width={cols.net} onResize={(w) => setColumn("net", w)} />
                </th>
                <th data-column="montage">
                  {headings.qualifier}
                  <ColumnHandle label={headings.qualifier} width={cols.montage} onResize={(w) => setColumn("montage", w)} />
                </th>
                <th data-column="actions" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const montage = catalogMontageOf(row);
                const active = activeId === row.id;
                // Touching the row or any control in it (its pickers' dialogs included: React
                // events bubble out of portals) makes it the scene's focus — except the actions,
                // which act on a row without looking at it (Duplicate focuses its copy).
                const claim = (e: React.SyntheticEvent) => {
                  if (!(e.target as HTMLElement).closest("[data-cell='actions']")) onFocusRow?.(row.id);
                };
                return (
                  <Fragment key={row.id}>
                    <tr
                      data-job-row={row.id}
                      data-subject={row.subjectId || undefined}
                      data-source={row.source}
                      data-montage-row={row.name || ""}
                      data-polarity={row.kind ?? ""}
                      data-runnable={isRunnableRow(row) ? "true" : "false"}
                      data-active={active ? "true" : undefined}
                      aria-selected={active}
                      tabIndex={0}
                      onPointerDown={claim}
                      onDoubleClick={() => onEditSettings?.(row)}
                      onFocus={claim}
                    >
                      <td data-cell="subject">
                        <SelectionPicker
                          mode="single"
                          label="Subject"
                          items={subjectItems}
                          value={row.subjectId ? [row.subjectId] : []}
                          onChange={(v) => v[0] && setRowSubject(row, v[0])}
                          placeholder="Subject"
                          headers={{ label: "Subject", reason: "Why not" }}
                          hideBulk
                          idPrefix={`job-subject-${row.id}`}
                          triggerTestId={`job-subject-${row.id}`}
                        />
                      </td>
                      <td data-cell="source">
                        <Select
                          value={row.source}
                          onValueChange={(v) => setRowSource(row, v as MontageSource)}
                          options={SOURCE_OPTIONS.map((o) => ({ value: o.value, label: o.label }))}
                          aria-label="Source"
                        />
                      </td>
                      <td data-cell="net">{renderPickCell(row)}</td>
                      <td data-cell="montage">{renderQualifierCell(row)}</td>
                      {/* One actions cell for the whole two-line job, its buttons on line 1. */}
                      <td data-cell="actions" className="montage-actions" rowSpan={2}>
                        <div className="montage-actions-row">
                        <IconButton
                          aria-label={`Job settings ${rows.indexOf(row) + 1}`}
                          title="Electrodes, conductivity and output fields for this job"
                          icon={<SlidersHorizontal size={14} />}
                          data-customised={isCustomised(row) ? "true" : undefined}
                          onClick={() => onEditSettings?.(row)}
                        />
                        <IconButton
                          aria-label={`Duplicate job ${rows.indexOf(row) + 1}`}
                          icon={<Copy size={14} />}
                          onClick={() => duplicateRow(row)}
                        />
                        {montage && (
                          <IconButton
                            aria-label={`Edit ${montage.name}`}
                            icon={<Pencil size={14} />}
                            onClick={() => editMontage(montage, row.id)}
                          />
                        )}
                        <IconButton aria-label={`Remove job ${rows.indexOf(row) + 1}`} icon={<X size={14} />} onClick={() => removeRow(row.id)} />
                        </div>
                      </td>
                    </tr>
                    {/*
                      Line 2: what the job will DO, on the same column grid as line 1 — the
                      polarity chip under Source, the placement and the electrode pairs under EEG
                      net, the currents right-aligned to the Montage column's right edge. An
                      unconfigured job says so in one muted line, at the same height, so picking a
                      montage never makes the table jump (maintainer, 2026-09-06).
                    */}
                    <tr data-job-detail={row.id} data-active={active ? "true" : undefined} onPointerDown={claim} onFocus={claim}>
                      {row.name ? (
                        <>
                          <td data-cell="detail-pad" />
                          {/* From the Source column to the Montage column's right edge: a channel
                              names both its electrodes by role ("E1+ E24 · E1- E124"), and a TI
                              job's two channels have to stay on one line. */}
                          <td colSpan={3} data-cell="detail">
                            <div className="job-line2" data-cell="pairs" data-channels={rowPairCount(row)}>
                              {/* Polarity is implied by the channel count; kept as a quiet label, not
                                  a chip competing with the per-channel colours. */}
                              <span className="job-polarity" data-cell="polarity">{polarityLabel(row.kind ?? inferMontageKind(rowPairCount(row)))}</span>
                              <ChannelList row={row} onChange={(currents) => patch(row.id, { currents })} />
                            </div>
                            {rowProblem(row) && (
                              <span className="field-error" role="alert" data-testid="job-row-problem">
                                {rowProblem(row)}
                              </span>
                            )}
                            {row.source === "flex" && !row.candidate && <FlexResultWarning run={runOfRow(row)} />}
                            {row.source === "flex" && !row.candidate && <FlexSnapWarning run={runOfRow(row)} net={row.eegNet} />}
                          </td>
                        </>
                      ) : (
                        <td colSpan={4} data-cell="detail">
                          <div className="job-line2">
                            <span className="job-line2-empty">Channels and currents appear once a montage is chosen</span>
                          </div>
                        </td>
                      )}
                    </tr>
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
        <Button variant="secondary" icon={<Plus size={14} />} disabled={availableNets.length === 0} onClick={addRow}>
          Add job
        </Button>
        <Button variant="secondary" icon={<Plus size={14} />} disabled={availableNets.length === 0 || usable.length === 0} onClick={startNewMontage}>
          New montage
        </Button>
        <Button variant="secondary" icon={<Plus size={14} />} disabled={usable.length === 0} onClick={startNewFreehand}>
          New placement
        </Button>
        <Button variant="secondary" onClick={() => { setSelectedDefinitions([]); setManageOpen(true); }}>Manage montages</Button>
      </div>

      {/* The open form. Touching it gives it the scene back after a row was clicked. */}
      <div
        className="sim-scene-form"
        ref={formBox}
        data-scene-focus={formFocused ? "true" : undefined}
        onPointerDown={() => onFocusForm?.()}
        onFocus={() => onFocusForm?.()}
      >
      {/* Cancel or Save returns the scene to the row — a montage draft behind it stays open. */}
      {freehandOpen && <FreehandEditor subjects={usable} onSaved={placementSaved} onClose={() => { setFreehandOpen(false); onFocusRow?.(focus?.rowId ?? null); }} />}

      {editing && !freehandOpen && (
        <Card>
          <CardHeader title={editing.name ? `Edit montage "${editing.name}"` : "New montage"} />
          <CardBody>
            <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
              {refusedEdit?.draft === editing && (
                <Callout kind="info">Save or cancel this montage before editing &ldquo;{refusedEdit.name}&rdquo;.</Callout>
              )}
              <Field label="EEG net">
                <Select
                  value={editing.net}
                  onValueChange={(net) => void chooseNet(net)}
                  options={availableNets.map((n) => ({ value: n, label: n }))}
                  placeholder="Choose a net"
                />
              </Field>
              <Field label="Montage name" required>
                <TextInput value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} placeholder="e.g. F3_F4" />
                {editing.name.trim() && !isSafeName(editing.name.trim()) && (
                  <span className="field-error" data-testid="montage-name-error">{safeNameProblem(editing.name.trim(), "montage")}</span>
                )}
              </Field>
              {/* Polarity is a readout, not a choice: it follows from the pairs picked. */}
              <Field label="Polarity">
                <div data-testid="montage-draft-polarity" className="montage-cell" style={{ minHeight: 28 }}>
                  <span className="montage-chip-slot" style={{ "--slot": "40px" } as React.CSSProperties}>
                    <span className="chip chip-neutral">{polarityLabel(draftKind)}</span>
                  </span>
                  <span className="field-help">
                    {editing.pairs.length} channels · {draftKind === "uni_polar" ? "uni-polar" : "multi-polar"}
                  </span>
                </div>
              </Field>
              <Field
                label="Channels"
                help="Channel k runs from electrode Ek+ to Ek-. Pick each from the net's labels, or click electrodes on the head in the Scene pane: a click sets the highlighted slot, and clicking a set electrode again clears it."
              >
                {netElectrodes.isFetching && <Skeleton height={32} />}
                {!netElectrodes.isFetching && (
                  <ElectrodePairsEditor
                    mode="net"
                    electrodes={netElectrodes.data ?? []}
                    pairs={editing.pairs}
                    onPairsChange={(pairs) =>
                      // Channels added or removed: the cursor goes to the first empty slot.
                      setEditing((d) => d && { ...d, pairs, slot: pairs.length !== d.pairs.length ? firstEmptySlot(pairs) : d.slot })
                    }
                    activeSlot={formFocused ? (editing.slot ?? 0) : undefined}
                    onActiveSlotChange={(slot) => setEditing((d) => d && { ...d, slot })}
                    pairStep={2}
                    freehandPairs={[]}
                    onFreehandPairsChange={() => {}}
                  />
                )}
                {!isValidPairCount(editing.pairs.length) && (
                  <span className="field-error">Use exactly 2 channels (standard TI) or an even number of channels from 4 to {MAX_MTI_CHANNELS}: 4, 6, 8 … (multi-channel mTI).</span>
                )}
                {repeatedElectrodes(editing.pairs).length > 0 && (
                  <span className="field-error" role="alert" data-testid="montage-repeated-electrodes">
                    {repeatedElectrodesSentence(repeatedElectrodes(editing.pairs))}
                  </span>
                )}
              </Field>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: "var(--space-2)" }}>
                {/* Deleting a catalog entry is an act on the CATALOG, so it lives with the editor
                    rather than in a job row's actions. Only offered for a montage that exists. */}
                {editing.savedAs && editing.net && (
                  <Button
                    variant="secondary"
                    icon={<Trash2 size={14} />}
                    style={{ marginRight: "auto" }}
                    onClick={() => setDeleteTarget({ net: editing.net!, kind: editing.savedAs as MontageKind, name: editing.name.trim(), pairs: [] })}
                  >
                    Delete montage
                  </Button>
                )}
                <Button variant="secondary" onClick={() => setEditing(null)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  loading={saveMontage.isPending}
                  disabled={!editing.net || montageDraftProblem(editing) !== null}
                  title={editing.net ? (montageDraftProblem(editing) ?? undefined) : "Choose an EEG net."}
                  onClick={() => {
                    const net = editing.net;
                    if (!net) return;
                    // An edit that changed a montage's polarity moves buckets: delete the old
                    // entry so the same name cannot exist in both.
                    if (editing.savedAs && editing.savedAs !== draftKind) {
                      void deleteMontage(net, editing.savedAs, editing.name.trim()).catch(() => undefined);
                    }
                    saveMontage.mutate({ net, kind: draftKind, name: editing.name.trim(), pairs: editing.pairs });
                  }}
                >
                  Save montage
                </Button>
              </div>
            </div>
          </CardBody>
        </Card>
      )}
      </div>

      <Dialog open={manageOpen} onOpenChange={setManageOpen} title="Manage montages"
        description="Delete saved definitions. Existing simulation results are kept."
        footer={<><Button variant="destructive" disabled={selectedDefinitions.length === 0 || deletingDefinitions} onClick={() => setBulkTargets([...selectedDefinitions])}>{removeSelected.isPending ? "Deleting…" : `Delete selected (${selectedDefinitions.length})`}</Button><Button onClick={() => setManageOpen(false)}>Done</Button></>}>
        <div data-testid="montage-manager-scroll" style={{ display: "grid", alignContent: "start", gap: "var(--space-4)", height: "min(440px, 55vh)", overflowY: "auto", paddingRight: "var(--space-2)" }}>
          <section>
            <h3 className="card-title">Montages</h3>
            <Field label="EEG net"><Select aria-label="Managed EEG net" value={managementNet ?? ""} options={availableNets.map((net) => ({ value: net, label: net }))} disabled={deletingDefinitions} onValueChange={(value) => { setManagedNet(value); setSelectedDefinitions([]); }} /></Field>
            {montages.isPending ? <p>Loading montages…</p> : montages.isError ? <p>Could not load montages.</p> : montagesOf(managementNet).length === 0 ? <p className="field-help">No saved montages for this net.</p> : montagesOf(managementNet).map((montage) => (
              <div key={`${montage.kind}:${montage.name}`} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "var(--space-2)", paddingBlock: "var(--space-2)" }}>
                <Checkbox aria-label={`Select montage ${montage.name}`} label={`${montage.name} · ${polarityLabel(montage.kind)}`} disabled={deletingDefinitions} checked={selectedDefinitions.some((item) => definitionKey(item) === definitionKey({ type: "montage", ...montage }))} onCheckedChange={(checked) => selectDefinition({ type: "montage", ...montage }, checked)} />
                <IconButton aria-label={`Delete montage ${montage.name}`} icon={<Trash2 size={16} />} disabled={deletingDefinitions} onClick={() => setDeleteTarget(montage)} />
              </div>
            ))}
          </section>
          <section>
            <h3 className="card-title">Freehand placements</h3>
            <Field label="Subject"><Select aria-label="Managed placement subject" value={managementSubject ?? ""} options={usable.map((subject) => ({ value: subject, label: subject }))} disabled={deletingDefinitions} onValueChange={(value) => { setManagedSubject(value); setSelectedDefinitions([]); }} /></Field>
            {freehandQueries[usable.indexOf(managementSubject ?? "")]?.isPending ? <p>Loading placements…</p> : freehandQueries[usable.indexOf(managementSubject ?? "")]?.isError ? <p>Could not load placements.</p> : (freehandBySubject[managementSubject ?? ""] ?? []).length === 0 ? <p className="field-help">No saved placements for this subject.</p> : (freehandBySubject[managementSubject ?? ""] ?? []).map((placement) => (
              <div key={placement.name} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "var(--space-2)", paddingBlock: "var(--space-2)" }}>
                <Checkbox aria-label={`Select placement ${placement.name}`} label={placement.name} disabled={deletingDefinitions} checked={selectedDefinitions.some((item) => definitionKey(item) === definitionKey({ type: "placement", subject: managementSubject!, name: placement.name }))} onCheckedChange={(checked) => selectDefinition({ type: "placement", subject: managementSubject!, name: placement.name }, checked)} />
                <IconButton aria-label={`Delete placement ${placement.name}`} icon={<Trash2 size={16} />} disabled={deletingDefinitions} onClick={() => setDeletePlacement({ subject: managementSubject!, name: placement.name })} />
              </div>
            ))}
          </section>
        </div>
      </Dialog>
      <AlertDialog open={bulkTargets !== null} onOpenChange={(open) => !open && setBulkTargets(null)}
        title={`Delete ${bulkTargets?.length ?? 0} selected definitions?`}
        description="This removes the selected saved montages and placements. Existing simulation results are kept."
        confirmLabel="Delete selected" onConfirm={() => { if (bulkTargets) { setEditing((d) => (bulkTargets.some((item) => item.type === "montage" && isDraftOf(d, item)) ? null : d)); removeSelected.mutate(bulkTargets); } }} />
      <AlertDialog open={deletePlacement !== null} onOpenChange={(open) => !open && setDeletePlacement(null)}
        title={`Delete placement "${deletePlacement?.name ?? ""}"?`}
        description="This removes the saved freehand definition for this subject. Existing simulation results are kept."
        confirmLabel="Delete placement" onConfirm={() => { if (deletePlacement) removePlacement.mutate(deletePlacement); }} />

      <AlertDialog
        open={deleteTarget !== null}
        onOpenChange={(o) => !o && setDeleteTarget(null)}
        title={`Delete montage "${deleteTarget?.name ?? ""}"?`}
        description="This removes the montage definition for this net. Simulations already run from it are unaffected."
        confirmLabel="Delete montage"
        onConfirm={() => {
          if (!deleteTarget) return;
          setEditing((d) => (isDraftOf(d, deleteTarget) ? null : d));
          removeMontage.mutate(deleteTarget);
        }}
      />
    </div>
  );
}
