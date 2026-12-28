/**
 * Value model for `<RoiPicker>` — mirrors `FlexConfig`'s ROI union
 * (`SphericalROI | AtlasROI | SubcorticalROI`, `contracts/generated/config.schema.json`) but keeps every field
 * editable independently (undefined coordinates while a row is half-typed, empty region lists)
 * rather than forcing a config-shaped value on every keystroke. Build the wire-shaped object with
 * `roiToConfig()` only at submit/plan time.
 *
 * Multiple spheres, or multiple selected regions, are a **union** into one combined target — the
 * same broadcast-to-list semantics `SphericalROI`/`AtlasROI`/`SubcorticalROI` already have
 * server-side (scalar fields become arrays). There is no separate "combine" toggle: selecting more
 * than one row/chip *is* combining, matching flex-search's ROI classes (unlike ex-search's opt-in
 * Combine checkbox for a different config shape).
 */

/**
 * `saved` is the ex/mEx target mechanism (B3 optimizer merge): a named ROI CSV already stored for
 * the subject, picked by name, with a radius and a coordinate space. It is a *fourth* mode of the
 * one picker rather than a second picker, because U7's merged Optimizer must not carry two ROI
 * widgets that disagree about what an ROI is.
 */
export type RoiMode = "spherical" | "cortical" | "subcortical" | "saved" | "mask" | "network";
export type RoiSpace = "subject" | "mni";
export type TissueKind = "GM" | "WM" | "both";

/**
 * One row of a cortical or subcortical region selection. `hemi` is only meaningful for cortical.
 * `id` is the FreeSurfer `.annot` label index (cortical) or the volumetric atlas's voxel label
 * value (subcortical) — `Region.id: integer` per the reconciled `contracts/openapi.yaml`
 * (`AtlasROI.label`/`SubcorticalROI.label` need exactly this integer, not a display string).
 */
export interface RoiRegion {
  id: number;
  name: string;
  hemi?: "lh" | "rh";
}

export interface SphereRow {
  x: number | undefined;
  y: number | undefined;
  z: number | undefined;
  radius: number | undefined;
}

export function emptySphereRow(): SphereRow {
  return { x: undefined, y: undefined, z: undefined, radius: 10 };
}

export interface SphericalRoiValue {
  mode: "spherical";
  spheres: SphereRow[];
  space: RoiSpace;
  volumetric: boolean;
  tissues: TissueKind;
}

export interface CorticalRoiValue {
  mode: "cortical";
  /**
   * Which anatomy the atlas (and the scene pane beside it) is in. Cortical parcellations only
   * exist per subject today, so `"mni"` is carried rather than offered — see `roiSpace`.
   */
  space: RoiSpace;
  /** Atlas id from `GET /api/catalog/atlases?kind=cortical` (e.g. "DK40"). */
  atlas: string | undefined;
  regions: RoiRegion[];
}

export interface SubcorticalRoiValue {
  mode: "subcortical";
  /** Renamed from `atlasSpace` (2026-09-17): every mode now carries one `space`, so the two
   *  Subject | MNI controls (above the pane and inside the picker) read and write one field. */
  space: RoiSpace;
  /** Atlas id from `GET /api/catalog/atlases?kind=subcortical`. */
  atlas: string | undefined;
  regions: RoiRegion[];
  tissues: TissueKind;
}

/**
 * Ex/mEx target: one or more saved ROI CSV names. `combine` unions the selected names into a
 * single run (`ExConfig.roi_names`); unchecked, each selected name is its own run. `radius` is
 * `ExConfig.roi_radius`; `space` is `roi_coordinate_space`.
 */
export interface SavedRoiValue {
  mode: "saved";
  selected: string[];
  combine: boolean;
  radius: number;
  space: RoiSpace;
}

export interface MaskRoiValue {
  mode: "mask";
  path: string;
  space: RoiSpace;
  tissues: TissueKind;
}

/**
 * A white-matter network as the target: seed regions, the edges chosen among them (region-name
 * pairs, never edge ids, which renumber on rebuild), and the mask written from them. Subject space
 * only, and evaluated on white matter. `mask` exists only while it matches the selection: every edit
 * goes through `withNetworkEdit`, which drops it and sets `stale`, which is what disables Run.
 */
export type NetworkHow = "preset" | "region" | "connection" | "strongest";

export interface NetworkRoiValue {
  mode: "network";
  space: "subject";
  seeds: string[];
  pairs: [string, string][];
  minN: number;
  minCount: number;
  name: string;
  /** How it is being chosen (absent: seeds and edges by hand, what a saved target was made with). */
  how?: NetworkHow;
  preset?: string;
  /** The preset keeps same-hemisphere edges by default, and this one has asked for the others. */
  presetSameSide?: boolean;
  includeOpposite?: boolean;
  /** By region: the "to" side; empty means every region the seeds reach. */
  to?: string[];
  /** Strongest here: what the list is ordered by. Unset until the user names one. */
  metric?: string;
  topN?: number;
  /** The user typed the name, so the choice no longer writes it. */
  nameEdited?: boolean;
  mask?: { path: string; fingerprint: string; nEdges: number; nStreamlines: number; nVoxels: number; volumeMm3: number };
  /** A mask was made and the selection has changed since. */
  stale?: boolean;
}

export type RoiValue = MaskRoiValue | SphericalRoiValue | CorticalRoiValue | SubcorticalRoiValue | SavedRoiValue | NetworkRoiValue;

/** `tit.tract.config.Selection`'s name rule. */
const NETWORK_NAME_RE = /^[A-Za-z0-9_-]+$/;

/** Why a chosen network cannot be called this, or `null`: Run refuses it, so every form says it first. */
export function networkNameProblem(name: string): string | null {
  if (name === "") return "Give this network a name.";
  if (!NETWORK_NAME_RE.test(name)) return "Use letters, digits, _ and - only.";
  // Its files would be the whole tractogram's, which a disk that ignores case also calls ALL.
  if (name.toLowerCase() === "all") return `"${name}" is the name of the whole tractogram. Choose another.`;
  return null;
}

/** `tit.server.routes.tract.DEFAULT_MIN_N`: the fewest streamlines a connection on offer has. */
export const DEFAULT_MIN_N = 5;

/** The same target with its selection changed: whatever mask it had no longer describes it. */
export function withNetworkEdit(value: NetworkRoiValue, patch: Partial<NetworkRoiValue>): NetworkRoiValue {
  const { mask: _mask, stale: _stale, ...rest } = value;
  void _mask;
  void _stale;
  return { ...rest, ...patch, ...(value.mask || value.stale ? { stale: true } : {}) };
}

export function emptyRoi(mode: RoiMode, space: RoiSpace = "subject"): RoiValue {
  switch (mode) {
    case "spherical":
      return { mode, spheres: [emptySphereRow()], space, volumetric: false, tissues: "GM" };
    case "cortical":
      return { mode, space, atlas: undefined, regions: [] };
    case "subcortical":
      return { mode, space, atlas: space === "mni" ? undefined : "labeling.nii.gz", regions: [], tissues: "GM" };
    case "mask":
      return { mode, path: "", space, tissues: "GM" };
    case "saved":
      return { mode, selected: [], combine: false, radius: 3.0, space };
    case "network":
      return { mode, space: "subject", seeds: [], pairs: [], minN: DEFAULT_MIN_N, minCount: 1, name: "" };
  }
}

/**
 * The one space the row's ROI is in — every mode carries it, so the two Subject | MNI controls
 * (above the scene pane and inside the ROI picker) are two views of a single value rather than
 * two fields that can disagree (`docs/dev/DECISIONS.md § 2026-09-17`).
 */
export function roiSpace(value: RoiValue): RoiSpace {
  return value.space;
}

/**
 * The same value in *space*, with whatever cannot survive the move dropped.
 *
 * An atlas id and its region labels are space-specific — `labeling.nii.gz` is a subject file and
 * `CIT168_labeling_lateralized_MNI152NLin2009cAsym.nii.gz` is a packaged MNI one — so switching space clears
 * the atlas and its regions. Coordinates, radii, mask paths and saved-ROI names are *reinterpreted*
 * in the new space, which is exactly what the user asking for MNI means, so they are kept.
 * `spaceChangeNote` is the sentence the UI says about what was dropped.
 */
export function withRoiSpace(value: RoiValue, space: RoiSpace): RoiValue {
  if (value.space === space || value.mode === "network") return value;
  if (value.mode === "cortical" || value.mode === "subcortical") {
    return { ...value, space, atlas: undefined, regions: [] } as RoiValue;
  }
  return { ...value, space } as RoiValue;
}

/** One sentence naming what changing to *space* discards, or `null` when nothing is lost. */
export function spaceChangeNote(value: RoiValue, space: RoiSpace): string | null {
  if (value.space === space) return null;
  if (value.mode !== "cortical" && value.mode !== "subcortical") return null;
  if (value.regions.length === 0) return null;
  const where = space === "mni" ? "MNI" : "subject";
  return `${value.atlas ?? "The atlas"} and its ${value.regions.length} selected region(s) have no ${where}-space equivalent, so the selection was cleared.`;
}

/**
 * A sphere the server will accept: three finite coordinates and a positive, finite radius
 * (`AnalyzerConfig.__post_init__`). An input's `min` is only a hint, so this is the gate.
 */
function isSphereComplete(s: SphereRow): boolean {
  const finite = (v: number | undefined): v is number => v !== undefined && Number.isFinite(v);
  return finite(s.x) && finite(s.y) && finite(s.z) && finite(s.radius) && s.radius > 0;
}

/** True once the value has enough to build a valid ROI config (see `roiToConfig`). */
export function isRoiComplete(value: RoiValue): boolean {
  if (value.mode === "network") return value.mask !== undefined;
  if (value.mode === "mask") return /\.nii(\.gz)?$/i.test(value.path.trim());
  if (value.mode === "saved") return value.selected.length > 0;
  if (value.mode === "spherical") return value.spheres.length > 0 && value.spheres.every(isSphereComplete);
  return value.atlas !== undefined && value.regions.length > 0;
}

/** Wire shape for `FlexConfig.roi` / `.non_roi` — the `_type`-discriminated union in schema.json. */
export type RoiConfig =
  | { _type: "SphericalROI"; x: number[]; y: number[]; z: number[]; radius: number[]; use_mni: boolean; volumetric: boolean; tissues: TissueKind }
  | { _type: "AtlasROI"; atlas_path: string[]; label: number[]; hemisphere: string[] }
  | { _type: "SubcorticalROI"; atlas_path: string | string[]; label: number[] | null; tissues: TissueKind; atlas_space: RoiSpace };

/**
 * A cortical/subcortical atlas as returned by the catalog, resolving a region id to the file
 * path(s) `AtlasROI`/`SubcorticalROI` need. Cortical atlases are per-hemisphere `.annot` files —
 * the catalog only advertises the "lh" path (see `RoiPicker.tsx` header comment), so
 * `atlasPathForHemi` derives "rh" from it by convention.
 */
export interface AtlasLookup {
  path: string;
}

function atlasPathForHemi(atlas: AtlasLookup, hemi: "lh" | "rh"): string {
  return atlas.path.replace(/(^|\/)lh\./, `$1${hemi}.`);
}

/**
 * Build the wire-shaped ROI config, or `undefined` while the value is incomplete. An atlas
 * selection follows the same rule as the server's `tit.catalog.region_roi` (the agent's
 * `find_regions`); `tests/fixtures/region_rois.json` pins both.
 */
export function roiToConfig(value: RoiValue, atlasLookup: (atlas: string) => AtlasLookup | undefined): RoiConfig | undefined {
  if (!isRoiComplete(value)) return undefined;
  // `saved` is not a FlexConfig ROI shape — ex/mEx read it through `exTargets()` instead.
  if (value.mode === "saved") return undefined;
  // Tissues fixed to WM: a tract mask filtered to GM would keep only its cortical ends.
  if (value.mode === "network") return { _type: "SubcorticalROI", atlas_path: value.mask!.path, label: null, tissues: "WM", atlas_space: "subject" };
  if (value.mode === "mask") return { _type: "SubcorticalROI", atlas_path: value.path.trim(), label: null, tissues: value.tissues, atlas_space: value.space };
  if (value.mode === "spherical") {
    return {
      _type: "SphericalROI",
      x: value.spheres.map((s) => s.x!),
      y: value.spheres.map((s) => s.y!),
      z: value.spheres.map((s) => s.z!),
      radius: value.spheres.map((s) => s.radius!),
      use_mni: value.space === "mni",
      volumetric: value.volumetric,
      tissues: value.tissues,
    };
  }
  if (value.mode === "cortical") {
    const atlas = value.atlas ? atlasLookup(value.atlas) : undefined;
    if (!atlas) return undefined;
    return {
      _type: "AtlasROI",
      atlas_path: value.regions.map((r) => atlasPathForHemi(atlas, r.hemi ?? "lh")),
      label: value.regions.map((r) => r.id),
      hemisphere: value.regions.map((r) => r.hemi ?? "lh"),
    };
  }
  const atlas = value.atlas ? atlasLookup(value.atlas) : undefined;
  if (!atlas) return undefined;
  return {
    _type: "SubcorticalROI",
    atlas_path: value.regions.map(() => atlas.path),
    label: value.regions.map((r) => r.id),
    tissues: value.tissues,
    atlas_space: value.space,
  };
}
