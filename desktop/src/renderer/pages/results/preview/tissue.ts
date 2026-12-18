/**
 * A subject's tissue analysis (`tissue_analysis.json`, written by `tit/pre/tissue_analyzer.py` and
 * served whole by `GET /api/catalog/tissue-analysis`) as the strings the Results pane renders.
 * Pure, so the rounding is a unit test (`tests/unit/results-tissue.test.ts`) and not a screenshot.
 */
import type { Artifact, TissueAnalysis } from "../api";
import { formatDate, trimNumber, type SummaryRow } from "./simulation";

export type TissueRecord = NonNullable<TissueAnalysis["record"]>;

/** One row of the "Volume and thickness" table, every cell already formatted with no unit: the
 * column headers carry the units. */
export interface TissueRow {
  tissue: string;
  volume: string;
  median: string;
  mean: string;
}

const mm = (value: number): string => value.toFixed(2);

export function tissueHeader(record: TissueRecord): SummaryRow[] {
  const rows: SummaryRow[] = [];
  if (record.voxel_size_mm.length > 0) {
    rows.push({ label: "Voxel size", value: `${record.voxel_size_mm.map(trimNumber).join(" × ")} mm` });
  }
  rows.push({ label: "Toolbox version", value: record.toolbox_version });
  const created = formatDate(record.created);
  if (created) rows.push({ label: "Created", value: created });
  rows.push({ label: "Input", value: record.input, mono: true });
  return rows;
}

/** One row per tissue, in the record's order. A tissue with no medial voxels has no thickness. */
export function tissueRows(record: TissueRecord): TissueRow[] {
  return record.tissues.map((t) => {
    const th = t.thickness_mm;
    return {
      tissue: t.name,
      volume: t.volume_cm3.toFixed(1),
      median: th ? `${mm(th.median)} (${mm(th.q1)}–${mm(th.q3)})` : "—",
      mean: th ? `${mm(th.mean)} ± ${mm(th.sd)}` : "—",
    };
  });
}

/** How thickness was measured and over which region, in the record's own words. */
export function tissueMethodNote(record: TissueRecord): string | undefined {
  const parts = [record.method.thickness, record.method.region].filter(
    (s): s is string => typeof s === "string" && s.trim() !== "",
  );
  return parts.length > 0 ? parts.join(" ") : undefined;
}

/** The thumbnails: the summary figure, else (a run of the older layout) one PNG per tissue. */
export function tissueFigures(t: TissueAnalysis): Artifact[] {
  if (t.figure) return [{ path: t.figure, kind: "image", label: "Tissue thickness" }];
  return t.record ? [] : t.legacy_figures;
}

/** The file rows. The figure is a thumbnail already, so it is not listed twice. */
export function tissueFiles(t: TissueAnalysis): Artifact[] {
  const out: Artifact[] = [];
  if (t.table) out.push({ path: t.table, kind: "csv", label: "Summary table" });
  if (t.record) out.push({ path: `${t.path.replace(/\/+$/, "")}/tissue_analysis.json`, kind: "json", label: "Summary JSON" });
  if (t.thickness_map) out.push({ path: t.thickness_map, kind: "nifti", label: "Thickness map" });
  return out;
}

/** Only the older one-folder-per-tissue layout is present: no record and no summary figure. */
export function isLegacyOnly(t: TissueAnalysis): boolean {
  return !t.record && !t.figure && t.legacy_figures.length > 0;
}
