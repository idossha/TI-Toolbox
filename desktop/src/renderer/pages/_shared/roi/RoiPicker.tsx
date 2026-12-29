/**
 * Shared ROI picker for the Optimizer (flex, ex and mEx rows) and the Analyzer. Ported from the
 * v2.5.0 `tit/gui/components/roi_picker.py` (`ROIPickerWidget`; removed in v3.0.0).
 *
 * Three modes, one at a time via `modes`: spherical (a table of x/y/z/radius rows — multiple rows
 * union into one combined target, except in the Analyzer: see `analyzer`), cortical (a FreeSurfer `.annot` atlas + region chips, searched
 * by name), subcortical (a volumetric atlas, Subject/MNI space, region chips, tissue compartment).
 * Multi-selecting regions/spheres *is* combining — flex-search's ROI classes take a region/sphere
 * list natively (see `types.ts`), unlike ex-search's separate Combine toggle.
 *
 * `GET /api/catalog/atlases/regions` returns `Region { id: integer, name, hemi: "lh"|"rh"|null }`
 * (reconciled fix:contract 2026-08-27 — was `id: string | number` with no `hemi`); `id` is exactly
 * the FreeSurfer `.annot` label index / volumetric atlas voxel label `AtlasROI.label` /
 * `SubcorticalROI.label` need, and cortical `hemi` is that region's own hemisphere
 * (`tit/catalog.py::atlas_regions` returns `{id: <annot label index>, name, hemi}` per hemisphere).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Compass, Info, Plus, Target, Trash2 } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { uploadMask } from "./api";
import { Field, TextInput } from "../../../ui/Field";
import { NumberInput } from "../../../ui/NumberInput";
import { Select } from "../../../ui/Select";
import { Combobox } from "../../../ui/Combobox";
import { SelectionPicker, type SelectionItem } from "../../../ui/SelectionList";
import { Checkbox } from "../../../ui/Toggle";
import { SegmentedControl } from "../../../ui/SegmentedControl";
import { regionKey } from "../scene/model";
import { useGuideRegions } from "../scene/queries";
import { Button, IconButton } from "../../../ui/Button";
import { Skeleton, Callout } from "../../../ui/Feedback";
import { Dialog, AlertDialog, Popover } from "../../../ui/Overlay";
import { CoordinateInput, type Coordinate } from "../../../ui/CoordinateInput";
import { notify } from "../../../ui/Toast";
import { getAtlases, getAtlasRegions, getRois, saveRoi, deleteRoi, type Roi } from "./api";
import { NetworkChooser } from "./NetworkChooser";
import { NetworkPanel } from "./NetworkPanel";
import "./roi.css";
import {
  emptyRoi,
  emptySphereRow,
  spaceChangeNote,
  withRoiSpace,
  type RoiMode,
  type RoiRegion,
  type RoiSpace,
  type RoiValue,
  type TissueKind,
} from "./types";

const TISSUE_OPTIONS = [
  { value: "GM", label: "Gray matter (GM)" },
  { value: "WM", label: "White matter (WM)" },
  { value: "both", label: "GM + WM (both)" },
];

const SPACE_OPTIONS = [
  { value: "subject", label: "Subject" },
  { value: "mni", label: "MNI" },
];

/**
 * The Subject | MNI segmented control, bound to the ROI's own `space`.
 *
 * There are **two** of these on a targeting page — one above the scene pane, one inside the ROI
 * picker's panel — and they are deliberately the same component reading and writing the same
 * `RoiValue.space`, so they cannot drift. The failure that prevents: a user sets MNI above the
 * pane, the picker still says Subject, and the job runs on whichever field the config builder
 * happened to read.
 */
export function RoiSpaceControl({ value, onChange, label = "Space", disabled, id }: {
  value: RoiValue;
  onChange: (value: RoiValue) => void;
  label?: string;
  disabled?: boolean;
  id?: string;
}) {
  return (
    <SegmentedControl
      aria-label={label}
      data-testid={id}
      value={value.space}
      disabled={disabled}
      options={SPACE_OPTIONS}
      onValueChange={(next) => {
        const space = next as RoiSpace;
        if (space === value.space) return;
        const note = spaceChangeNote(value, space);
        onChange(withRoiSpace(value, space));
        if (note) notify.info(note);
      }}
    />
  );
}

/** Canonical ROI-type order across every picker on the site (DESIGN QA vocabulary pass).
 *  `saved` leads because it is the ex/mEx default; it is absent from flex's `modes`, so flex's
 *  own order (cortical, subcortical, spherical) is unchanged. */
const MODE_ORDER: RoiMode[] = ["saved", "cortical", "subcortical", "spherical", "mask", "network"];
const MODE_LABEL: Record<RoiMode, string> = {
  mask: "NIfTI mask",
  network: "Network",
  saved: "Saved",
  cortical: "Cortical",
  subcortical: "Subcortical",
  spherical: "Spherical",
};

/**
 * The region key comes from the **scene model**, not from a second copy here (N3).
 *
 * `<ScenePane>` and this picker edit the SAME list — a 3D click and a chip in the form are one
 * selection, in both directions — and they compare regions with one function to make that true
 * rather than merely intended. Two identical-looking key functions is how a region ends up
 * selected in the pane and absent from the config that runs.
 */

export interface RoiPickerProps {
  value: RoiValue;
  onChange: (value: RoiValue) => void;
  modes: RoiMode[];
  subject: string | undefined;
  /** Seeds the space for a freshly-created value; the value's own `space` field is the source of
   *  truth once set (see `types.ts`), and it is what both Subject | MNI controls write. */
  space?: RoiSpace;
  disabled?: boolean;
  /** Renders "Open T1 in viewer" in spherical mode; omit to hide it (e.g. for a non-ROI picker
   *  that never needs its own viewer launcher). The picker stays presentational — the host page
   *  owns the ViewSpec/job call. */
  onOpenViewer?: () => void;
  /** `saved` mode only: mEx never unions selected ROIs (its run path has no combined mode), so
   *  the Optimizer hides the checkbox on that method rather than showing a dead control. */
  allowCombine?: boolean;
  /**
   * The Analyzer's job settings. Its row owns the tissue (Job settings ▸ Space options), and the
   * page runs one analysis per sphere (`AnalyzerConfig` has one center) and per region unless the
   * row's Combine box is ticked, so the picker hides its own tissue and volumetric controls, which
   * the Analyzer never reads, and does not promise a union.
   */
  analyzer?: boolean;
  /** The simulation being analyzed: a network can then be chosen as its strongest connections. */
  simulation?: string;
}

export function RoiPicker({ value, onChange, modes, subject, space = "subject", disabled, onOpenViewer, allowCombine, analyzer = false, simulation }: RoiPickerProps) {
  function setMode(mode: RoiMode) {
    if (mode === value.mode) return;
    // The row's own space survives a mode change: `space` is a property of the target the user is
    // describing, not of the way they are describing it. The prop only seeds a fresh value.
    onChange(emptyRoi(mode, value.space ?? space));
  }

  return (
    <div className="roi-picker" style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
      {modes.length > 1 && (
        <SegmentedControl
          aria-label="ROI type"
          value={value.mode}
          onValueChange={(v) => setMode(v as RoiMode)}
          options={MODE_ORDER.filter((m) => modes.includes(m)).map((m) => ({ value: m, label: MODE_LABEL[m] }))}
        />
      )}
      {value.mode === "spherical" && (
        <SphericalPanel value={value} onChange={onChange} disabled={disabled} onOpenViewer={onOpenViewer} analyzer={analyzer} />
      )}
      {value.mode === "cortical" && <CorticalPanel value={value} onChange={onChange} subject={subject} disabled={disabled} analyzer={analyzer} />}
      {/* Ex/mEx (the pickers that offer saved ROIs) score every leadfield element inside the label:
          ExConfig/MExConfig carry no tissue, so a Tissue type select there would be dropped. */}
      {value.mode === "subcortical" && <SubcorticalPanel value={value} onChange={onChange} subject={subject} disabled={disabled} analyzer={analyzer} showTissues={!analyzer && !modes.includes("saved")} />}
      {value.mode === "mask" && <MaskPanel value={value} onChange={onChange} disabled={disabled} subject={subject} showTissues={!analyzer && modes.includes("spherical")} />}
      {/* An analysis reads the fibres themselves, so it needs no mask. */}
      {value.mode === "network" && (analyzer
        ? (
          <div className="roi-network" style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            <NetworkChooser value={value} onChange={onChange} subject={subject} simulation={simulation} disabled={disabled} nameLabel="Name" nameHelp="Letters, digits, _ and -. What Results calls this analysis." />
          </div>
        )
        : <NetworkPanel value={value} onChange={onChange} subject={subject} disabled={disabled} />)}
      {value.mode === "saved" && <SavedPanel value={value} onChange={onChange} subject={subject} disabled={disabled} allowCombine={allowCombine} />}
    </div>
  );
}

function AddRoiDialog({
  open,
  onOpenChange,
  onSave,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSave: (roi: Roi) => void;
}) {
  const [name, setName] = useState("");
  const [coord, setCoord] = useState<Coordinate>({ x: 0, y: 0, z: 0 });
  const [space, setSpace] = useState<RoiSpace>("subject");
  const canSave = name.trim().length > 0 && coord.x !== undefined && coord.y !== undefined && coord.z !== undefined;
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Add new ROI"
      description="Coordinates in RAS millimeters."
      footer={
        <>
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={!canSave}
            onClick={() => {
              onSave({ name: name.trim(), x: coord.x ?? 0, y: coord.y ?? 0, z: coord.z ?? 0, space });
              setName("");
              setCoord({ x: 0, y: 0, z: 0 });
              onOpenChange(false);
            }}
          >
            Save ROI
          </Button>
        </>
      }
    >
      <div className="form-grid">
        <Field label="ROI name" htmlFor="add-roi-name" required>
          <TextInput id="add-roi-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. L_Insula_target" />
        </Field>
        <Field label="Coordinates">
          <CoordinateInput value={coord} onValueChange={setCoord} space={space} onSpaceChange={(s) => setSpace(s as RoiSpace)} />
        </Field>
      </div>
    </Dialog>
  );
}

/**
 * The ex/mEx target list: saved ROI CSVs for this subject, each selectable, plus the radius,
 * coordinate space and the "combine into one target" union flag. Fetches and mutates
 * `/api/catalog/rois` itself, exactly as the atlas panels fetch their atlases — the caller passes
 * a subject, not a data set.
 */
function SavedPanel({
  value,
  onChange,
  subject,
  disabled,
  allowCombine = true,
}: {
  value: Extract<RoiValue, { mode: "saved" }>;
  onChange: (v: RoiValue) => void;
  subject: string | undefined;
  disabled?: boolean;
  allowCombine?: boolean;
}) {
  const queryClient = useQueryClient();
  const [addOpen, setAddOpen] = useState(false);
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);

  const rois = useQuery({
    queryKey: ["rois", subject],
    queryFn: () => getRois(subject as string),
    enabled: subject !== undefined,
  });

  const add = useMutation({
    mutationFn: (roi: Roi) => saveRoi(subject as string, roi),
    onSuccess: () => {
      notify.success("ROI saved.");
      void queryClient.invalidateQueries({ queryKey: ["rois", subject] });
    },
    onError: () => notify.error("Could not save the ROI."),
  });
  const remove = useMutation({
    mutationFn: (name: string) => deleteRoi(subject as string, name),
    onSuccess: (_data, name) => {
      notify.success("ROI removed.");
      onChange({ ...value, selected: value.selected.filter((n) => n !== name) });
      void queryClient.invalidateQueries({ queryKey: ["rois", subject] });
    },
    onError: () => notify.error("Could not remove the ROI."),
  });

  function toggle(name: string, on: boolean) {
    onChange({ ...value, selected: on ? [...value.selected, name] : value.selected.filter((n) => n !== name) });
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
      {rois.isFetching && <Skeleton height={64} />}
      {rois.error && <Callout kind="danger">Could not load saved ROIs for this subject.</Callout>}
      {!rois.isFetching && !rois.error && (
        <div className="roi-picker-list" role="group" aria-label="Saved ROIs">
          {(rois.data ?? []).map((r) => (
            <label key={r.name} className="roi-saved-row">
              <Checkbox checked={value.selected.includes(r.name)} onCheckedChange={(on) => toggle(r.name, on)} disabled={disabled} />
              <Target size={12} aria-hidden />
              <span className="text-dense mono">{r.name}</span>
              <span className="field-help tabular">
                {r.x.toFixed(1)}, {r.y.toFixed(1)}, {r.z.toFixed(1)} mm ({r.space})
              </span>
              <IconButton
                aria-label={`Remove ROI ${r.name}`}
                icon={<Trash2 size={12} />}
                variant="ghost"
                size="sm"
                disabled={disabled}
                onClick={() => setPendingDelete(r.name)}
              />
            </label>
          ))}
          {(rois.data ?? []).length === 0 && <p className="field-help">No saved ROIs for this subject yet.</p>}
        </div>
      )}
      <div className="form-grid">
        <Field label="Radius" help="Radius of the spherical target used for field extraction.">
          <NumberInput
            value={value.radius}
            onValueChange={(v) => onChange({ ...value, radius: v ?? 3.0 })}
            unit="mm"
            min={1}
            max={10}
            step={0.5}
            disabled={disabled}
          />
        </Field>
        <Field label="Space" help="Space of the saved ROI centres. MNI centres are transformed to subject space before the search runs.">
          <SegmentedControl
            aria-label="Coordinate space"
            value={value.space}
            onValueChange={(v) => onChange({ ...value, space: v as RoiSpace })}
            options={SPACE_OPTIONS}
          />
        </Field>
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)", flexWrap: "wrap" }}>
        <Button variant="ghost" size="sm" icon={<Plus size={14} />} disabled={disabled || subject === undefined} onClick={() => setAddOpen(true)}>
          Add ROI
        </Button>
        {allowCombine && (
          <Checkbox
            checked={value.combine}
            onCheckedChange={(on) => onChange({ ...value, combine: on })}
            disabled={disabled}
            label="Combine selected ROIs into one target"
          />
        )}
      </div>
      <AddRoiDialog open={addOpen} onOpenChange={setAddOpen} onSave={(roi) => add.mutate(roi)} />
      <AlertDialog
        open={pendingDelete !== null}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        title="Delete ROI"
        description={`Delete "${pendingDelete}"? This cannot be undone.`}
        confirmLabel="Delete ROI"
        onConfirm={() => {
          if (pendingDelete) remove.mutate(pendingDelete);
          setPendingDelete(null);
        }}
      />
    </div>
  );
}

/** The Region(s) help: several regions are a union, except in the Analyzer, where the row's
 *  Combine box decides. */
function regionsHelp(analyzer: boolean, union: string): string {
  return analyzer ? "Combine regions into one ROI (below) measures them together; off, each region is its own analysis." : union;
}

function SphericalPanel({
  value,
  onChange,
  disabled,
  onOpenViewer,
  analyzer,
}: {
  value: Extract<RoiValue, { mode: "spherical" }>;
  onChange: (v: RoiValue) => void;
  disabled?: boolean;
  onOpenViewer?: () => void;
  analyzer: boolean;
}) {
  function updateRow(i: number, patch: Partial<(typeof value.spheres)[number]>) {
    onChange({ ...value, spheres: value.spheres.map((s, idx) => (idx === i ? { ...s, ...patch } : s)) });
  }
  function removeRow(i: number) {
    onChange({ ...value, spheres: value.spheres.filter((_, idx) => idx !== i) });
  }
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "var(--space-2)" }}>
        <Field label="Space" help="Space the coordinates below are given in. MNI coordinates are transformed into this subject's anatomy before the search runs.">
          <SegmentedControl
            aria-label="Coordinate space"
            value={value.space}
            onValueChange={(v) => onChange({ ...value, space: v as RoiSpace })}
            options={SPACE_OPTIONS}
          />
        </Field>
        {onOpenViewer && (
          <Button variant="secondary" size="sm" icon={<Compass size={14} />} disabled={disabled} onClick={onOpenViewer}>
            Open T1 in viewer
          </Button>
        )}
      </div>
      <div className="scroll-x">
        <table className="data-table roi-sphere-table">
          <thead>
            <tr>
              <th>X (mm)</th>
              <th>Y (mm)</th>
              <th>Z (mm)</th>
              <th>Radius (mm)</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {value.spheres.map((row, i) => (
              <tr key={i}>
                <td>
                  <NumberInput value={row.x} onValueChange={(v) => updateRow(i, { x: v })} step={0.1} disabled={disabled} aria-label={`Sphere ${i + 1} X`} />
                </td>
                <td>
                  <NumberInput value={row.y} onValueChange={(v) => updateRow(i, { y: v })} step={0.1} disabled={disabled} aria-label={`Sphere ${i + 1} Y`} />
                </td>
                <td>
                  <NumberInput value={row.z} onValueChange={(v) => updateRow(i, { z: v })} step={0.1} disabled={disabled} aria-label={`Sphere ${i + 1} Z`} />
                </td>
                <td>
                  <NumberInput value={row.radius} onValueChange={(v) => updateRow(i, { radius: v })} step={1} min={0.1} disabled={disabled} aria-label={`Sphere ${i + 1} radius`} />
                </td>
                <td>
                  <IconButton aria-label={`Remove sphere ${i + 1}`} icon={<Trash2 size={14} />} disabled={disabled} onClick={() => removeRow(i)} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Button variant="ghost" size="sm" icon={<Plus size={14} />} disabled={disabled} onClick={() => onChange({ ...value, spheres: [...value.spheres, emptySphereRow()] })}>
        Add sphere
      </Button>
      <p className="field-help">
        {analyzer ? "Each row is a sphere, analyzed as its own job." : "Each row is a sphere. Multiple rows union into one combined target."}
      </p>
      {/* One line: the option, the (i) that explains it, and the compartment it applies to
          (maintainer, 2026-09-06). The sentence this replaces was the whole explanation printed as
          a checkbox label, which wrapped to three lines in any dialog and still had to be read in
          full before the checkbox could be understood. */}
      {!analyzer && <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
        <Checkbox
          checked={value.volumetric}
          onCheckedChange={(v) => onChange({ ...value, volumetric: v })}
          disabled={disabled}
          label="Volumetric evaluation"
        />
        <Popover
          trigger={
            <button type="button" className="field-help-trigger" aria-label="Help">
              <Info size={12} aria-hidden />
            </button>
          }
        >
          <div className="field-help-popover">
            <div className="field-help-popover-title">Volumetric evaluation</div>
            Evaluate the field on the volume tetrahedra inside the ROI instead of on the cortical surface.
          </div>
        </Popover>
        {value.volumetric && (
          <Select
            value={value.tissues}
            onValueChange={(v) => onChange({ ...value, tissues: v as TissueKind })}
            options={TISSUE_OPTIONS}
            disabled={disabled}
            aria-label="Volumetric tissue"
          />
        )}
      </div>}
    </div>
  );
}

function CorticalPanel({
  value,
  onChange,
  subject,
  disabled,
  analyzer,
}: {
  value: Extract<RoiValue, { mode: "cortical" }>;
  onChange: (v: RoiValue) => void;
  subject: string | undefined;
  disabled?: boolean;
  analyzer: boolean;
}) {
  const atlases = useQuery({
    queryKey: ["atlases", subject, "cortical", value.space],
    queryFn: () => getAtlases(subject as string, "cortical", value.space),
    enabled: subject !== undefined,
  });
  const lhRegions = useQuery({
    queryKey: ["atlas-regions", subject, value.atlas, "lh"],
    queryFn: () => getAtlasRegions(subject as string, value.atlas as string, "lh"),
    enabled: subject !== undefined && value.atlas !== undefined,
  });
  const rhRegions = useQuery({
    queryKey: ["atlas-regions", subject, value.atlas, "rh"],
    queryFn: () => getAtlasRegions(subject as string, value.atlas as string, "rh"),
    enabled: subject !== undefined && value.atlas !== undefined,
  });

  const options = useMemo(() => {
    // `r.hemi` is the region's own authoritative hemisphere (Region schema; `null` is allowed
    // there), so the per-hemisphere query context is the fallback.
    const lh = (lhRegions.data ?? []).map((r) => ({ value: `lh:${r.id}`, label: `L · ${r.name}`, region: { id: r.id, name: r.name, hemi: (r.hemi ?? "lh") as "lh" | "rh" } }));
    const rh = (rhRegions.data ?? []).map((r) => ({ value: `rh:${r.id}`, label: `R · ${r.name}`, region: { id: r.id, name: r.name, hemi: (r.hemi ?? "rh") as "lh" | "rh" } }));
    return [...lh, ...rh];
  }, [lhRegions.data, rhRegions.data]);

  /**
   * The atlas colour of each region, for the row's swatch.
   *
   * It comes from the *guide* legend rather than from `GET /api/catalog/atlases/regions`, which
   * carries no colour: the 3D pane on the same page has already fetched exactly this under exactly
   * this react-query key, so the picker reads it out of the cache and issues no request of its own.
   * `legend[].id` is the `.annot` row index within the hemisphere, which is what `regionKey` keys
   * on, so the swatch beside a row and the patch the pane paints are the same colour by
   * construction. No guide atlas, no colour, no swatch — the rows read exactly as before.
   */
  const guideLegend = useGuideRegions(value.atlas ?? null);
  const swatches = useMemo(() => {
    const out = new Map<string, string>();
    for (const row of guideLegend.data?.legend ?? []) {
      if (typeof row.color === "string" && /^#[0-9a-fA-F]{6}$/.test(row.color)) {
        out.set(`${row.hemi}:${row.id}`, row.color.toLowerCase());
      }
    }
    return out;
  }, [guideLegend.data]);

  const selectedKeys = value.regions.map(regionKey);
  const regionItems: SelectionItem[] = options.map((o) => ({
    id: o.value,
    label: o.label,
    search: o.label,
    ...(swatches.get(o.value) ? { swatch: swatches.get(o.value) as string } : {}),
  }));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
      <Field label="Space" help="Which anatomy the atlas and the 3D pane are in. The same control sits above the pane; both write the row's one space.">
        <RoiSpaceControl value={value} onChange={onChange} label="Atlas space" id="roi-picker-space" disabled={disabled} />
      </Field>
      {value.space === "mni" && (atlases.data ?? []).length === 0 && !atlases.isLoading && (
        <Callout kind="info">Every atlas TI-Toolbox ships in MNI space is a label volume (see <code>resources/atlas/manifest.json</code>), including the Glasser HCP-MMP1.0 cortical parcellation. Choose Subcortical to target them, or switch back to Subject for this subject&rsquo;s own surface parcellations.</Callout>
      )}
      <Field label="Atlas" required help="FreeSurfer surface atlas (.annot) whose parcellation the regions below come from.">
        {/* First load only: a background refetch (a finished job invalidates ["atlases"]) must not
            unmount an atlas dropdown the user has open. */}
        {atlases.isLoading ? (
          <Skeleton height={32} />
        ) : (
          <Combobox
            value={value.atlas}
            onValueChange={(atlas) => onChange({ ...value, atlas, regions: [] })}
            options={(atlases.data ?? []).map((a) => ({ value: a.id, label: a.name }))}
            placeholder="Select an atlas…"
            searchPlaceholder="Search atlases…"
            disabled={disabled || subject === undefined}
          />
        )}
      </Field>
      <Field label="Region(s)" required help={`${regionsHelp(analyzer, "Multiple regions union into one combined target.")} Search by name; the picker lists both hemispheres.`}>
        {/* One grammar (plan C1): an atlas has 68-360 regions, so this is the same list the subject
            table and the ex buckets are — filter, ⇧-range over neighbouring regions, All · None,
            `N of M selected` — rather than a chip combobox that could only add one region per
            popover and truncated the answer to two chips. */}
        <SelectionPicker
          items={regionItems}
          value={selectedKeys}
          onChange={(keys) => {
            const byKey = new Map<string, RoiRegion>(options.map((o) => [o.value, o.region]));
            onChange({ ...value, regions: keys.map((k) => byKey.get(k)).filter((r): r is RoiRegion => r !== undefined) });
          }}
          label="Regions"
          title="Choose regions"
          headers={{ label: "Region" }}
          filterPlaceholder="Filter regions…"
          idPrefix="roi-region"
          placeholder={value.atlas ? "Add region…" : "Select an atlas first"}
          disabled={disabled || value.atlas === undefined}
        />
      </Field>
      {(lhRegions.error || rhRegions.error) && <Callout kind="danger">Could not load regions for this atlas.</Callout>}
    </div>
  );
}

function SubcorticalPanel({
  value,
  onChange,
  subject,
  disabled,
  analyzer,
  showTissues,
}: {
  value: Extract<RoiValue, { mode: "subcortical" }>;
  onChange: (v: RoiValue) => void;
  subject: string | undefined;
  disabled?: boolean;
  analyzer: boolean;
  showTissues: boolean;
}) {
  const atlases = useQuery({
    queryKey: ["atlases", subject, "subcortical", value.space],
    queryFn: () => getAtlases(subject as string, "subcortical", value.space),
    enabled: subject !== undefined,
  });
  // The subject-space default, labeling.nii.gz, exists only once charm wrote segmentation/ (sub-ernie
  // has none): an atlas this subject does not list is shown as unchosen, not asked for its regions.
  const atlas = atlases.data?.some((a) => a.id === value.atlas) ? value.atlas : undefined;
  const regions = useQuery({
    queryKey: ["atlas-regions", subject, atlas, value.space],
    queryFn: () => getAtlasRegions(subject as string, atlas as string),
    enabled: subject !== undefined && atlas !== undefined,
  });
  const options = (regions.data ?? []).map((r) => ({ value: String(r.id), label: r.name, region: { id: r.id, name: r.name } }));
  const selectedKeys = value.regions.map((r) => String(r.id));
  const regionItems: SelectionItem[] = options.map((o) => ({ id: o.value, label: o.label, search: o.label }));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
      <Field label="Space" help="Space the volume atlas is defined in. An MNI atlas is transformed into this subject's anatomy before the search runs. The same control sits above the 3D pane; both write the row's one space.">
        <RoiSpaceControl value={value} onChange={onChange} label="Atlas space" id="roi-picker-space" disabled={disabled} />
      </Field>
      {showTissues && <Field label="Tissue type" help="Tissue compartment(s) to include when evaluating the volume ROI.">
        <Select value={value.tissues} onValueChange={(v) => onChange({ ...value, tissues: v as TissueKind })} options={TISSUE_OPTIONS} disabled={disabled} />
      </Field>}
      <Field label="Volume atlas" required help="Volumetric atlas whose labels the regions below come from.">
        {/* First load only: a background refetch (a finished job invalidates ["atlases"]) must not
            unmount an atlas dropdown the user has open. */}
        {atlases.isLoading ? (
          <Skeleton height={32} />
        ) : (
          <Combobox
            value={atlas}
            onValueChange={(next) => onChange({ ...value, atlas: next, regions: [] })}
            options={(atlases.data ?? []).map((a) => ({ value: a.id, label: a.name }))}
            placeholder="Select a volume atlas…"
            searchPlaceholder="Search atlases…"
            disabled={disabled || subject === undefined}
          />
        )}
      </Field>
      <Field label="Region(s)" required help={regionsHelp(analyzer, "Multiple regions union into one combined target (e.g. both hippocampi).")}>
        {/* One grammar (plan C1): an atlas has 68-360 regions, so this is the same list the subject
            table and the ex buckets are — filter, ⇧-range over neighbouring regions, All · None,
            `N of M selected` — rather than a chip combobox that could only add one region per
            popover and truncated the answer to two chips. */}
        <SelectionPicker
          items={regionItems}
          value={selectedKeys}
          onChange={(keys) => {
            const byKey = new Map<string, RoiRegion>(options.map((o) => [o.value, o.region]));
            onChange({ ...value, regions: keys.map((k) => byKey.get(k)).filter((r): r is RoiRegion => r !== undefined) });
          }}
          label="Regions"
          title="Choose regions"
          headers={{ label: "Region" }}
          filterPlaceholder="Filter regions…"
          idPrefix="roi-region"
          placeholder={atlas ? "Add region…" : "Select an atlas first"}
          disabled={disabled || atlas === undefined}
        />
      </Field>
      {regions.error && <Callout kind="danger">Could not load regions for this atlas.</Callout>}
    </div>
  );
}

function MaskPanel({ value, onChange, disabled, subject, showTissues }: {
  value: Extract<RoiValue, { mode: "mask" }>;
  onChange: (value: RoiValue) => void;
  disabled?: boolean;
  subject?: string;
  showTissues: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const activeUpload = useRef<AbortController | null>(null);
  useEffect(() => () => activeUpload.current?.abort(), []);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string>();
  async function importFile(file: File) {
    if (!subject || disabled || activeUpload.current) return;
    if (!/\.nii(?:\.gz)?$/i.test(file.name)) {
      setError("Choose a .nii or .nii.gz NIfTI mask.");
      return;
    }
    const controller = new AbortController();
    activeUpload.current = controller;
    setUploading(true);
    setError(undefined);
    try {
      const path = await uploadMask(file, subject, controller.signal);
      if (controller.signal.aborted) return;
      onChange({ ...value, path });
    } catch (e) {
      if (controller.signal.aborted) return;
      setError(e instanceof Error ? e.message : "Could not import the mask.");
    } finally {
      if (!controller.signal.aborted) setUploading(false);
      if (activeUpload.current === controller) activeUpload.current = null;
    }
  }
  return <div className="form-grid form-grid--single">
    <Field label="NIfTI mask" required help="Positive voxels form the target. Drop or import a local .nii or .nii.gz file, or enter a path accessible to the server.">
      <div className="roi-mask-file" onDragOver={(event) => {
        event.preventDefault();
        event.dataTransfer.dropEffect = disabled || uploading || !subject ? "none" : "copy";
      }} onDrop={(event) => {
        event.preventDefault();
        event.stopPropagation();
        if (disabled || uploading || !subject) return;
        if (event.dataTransfer.files.length !== 1) {
          setError("Drop one .nii or .nii.gz NIfTI mask.");
          return;
        }
        const file = event.dataTransfer.files[0];
        if (file) void importFile(file);
      }}>
        <TextInput value={value.path} disabled={disabled || uploading} aria-label="Imported mask" placeholder="Drop a NIfTI mask or enter its path…" onChange={(event) => {
          setError(undefined);
          onChange({ ...value, path: event.target.value });
        }} />
        <Button disabled={disabled || uploading || !subject} onClick={() => input.current?.click()}>{uploading ? "Importing…" : "Import…"}</Button>
        <input ref={input} type="file" accept=".nii,.gz,application/gzip,application/x-gzip" aria-label="Import NIfTI mask" hidden disabled={disabled || uploading || !subject} onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file) void importFile(file);
        }} />
      </div>
    </Field>
    <Field label="Mask space">
      <SegmentedControl aria-label="Mask space" value={value.space} options={SPACE_OPTIONS} disabled={disabled || uploading} onValueChange={(space) => onChange({ ...value, space: space as RoiSpace })} />
    </Field>
    {showTissues && <Field label="Tissue type">
      <Select value={value.tissues} onValueChange={(tissues) => onChange({ ...value, tissues: tissues as TissueKind })} options={TISSUE_OPTIONS} disabled={disabled || uploading} />
    </Field>}
    <p className="field-help">Subject masks are used directly. MNI masks are transformed using this subject’s m2m registration.</p>
    {error && <Callout kind="danger">{error}</Callout>}
  </div>;
}
