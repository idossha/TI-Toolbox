/**
 * The 3D pane of a `network` target: the chosen streamlines coloured by direction, in a see-through
 * brain where only the regions they join are tinted. Regions are chosen in the form; a click on a
 * line toggles that connection. The pane holds nothing: `value` is the row's, and an edit goes back
 * through `withChoice` exactly as the form's do, so the target is named the same either way.
 */
import { useCallback, useMemo, type ReactNode } from "react";
import { useTractLines, useTractManifest, samePair, type RegionPair } from "../roi/tract";
import { withChoice } from "../roi/networkChoice";
import { withNetworkEdit, type NetworkRoiValue, type RoiValue } from "../roi/types";
import { DIRECTIONS } from "../../../scene/palette";
import { ScenePane } from "./ScenePane";
import { useSceneRegions } from "./queries";
import type { SceneRegionRef } from "./model";

const regionName = (region: { name: string; hemi?: string | null }): string => (region.hemi ? `${region.hemi}.${region.name}` : region.name);

export function NetworkPane({ subject, value, onChange, openMask, cortexSwitch }: {
  subject: string | undefined;
  value: NetworkRoiValue;
  onChange?: (value: RoiValue) => void;
  openMask?: ReactNode;
  cortexSwitch?: boolean;
}) {
  const manifest = useTractManifest(subject);
  const atlas = manifest.data?.atlas ?? null;
  const legend = useSceneRegions(subject ?? null, atlas);
  const { lines, drawn, listed, building, loading } = useTractLines(subject, value, manifest.data?.fingerprint);

  // The pane speaks atlas rows ({id, name, hemi}); the target speaks the network's region names. A
  // subcortical end has no row, and so no tint: a subject's scene has a cortex surface and no other.
  const connected = useMemo<SceneRegionRef[]>(() => {
    const ends = new Set(value.pairs.flat());
    return (legend.data?.legend ?? []).flatMap((row) =>
      ends.has(regionName(row)) ? [{ id: row.id, name: row.name, hemi: (row.hemi ?? undefined) as "lh" | "rh" | undefined }] : [],
    );
  }, [legend.data, value.pairs]);
  const onLinePick = useCallback(
    (group: number) => {
      const edge = drawn[group];
      if (!edge || edge.n < value.minN) return;
      const pair: RegionPair = [edge.region_a, edge.region_b];
      const on = value.pairs.some((p) => samePair(p, pair));
      onChange?.(withChoice(value, { how: "connection", pairs: on ? value.pairs.filter((p) => !samePair(p, pair)) : [...value.pairs, pair] }, withNetworkEdit));
    },
    [drawn, value, onChange],
  );
  const lineLabel = useCallback(
    (group: number) => {
      const edge = drawn[group];
      return edge ? `${edge.region_a} – ${edge.region_b} · n ${edge.n}` : null;
    },
    [drawn],
  );

  // A ready-made or ranked network is chosen in the form: a click here would quietly unmake it.
  const byConnection = !value.how || value.how === "connection";
  const note = !manifest.data?.available
    ? "No network yet: this subject's head is shown for orientation."
    : building
      ? "Preparing this network's streamlines…"
      : !lines
        ? value.pairs.length === 0
          ? "Choose a network to see it here."
          : loading
            ? "Loading this network's streamlines…"
            : "This network's streamlines could not be drawn."
        : byConnection
          ? `Click a line to add or remove that connection. ${listed > drawn.length ? "Only the largest are drawn; the list has them all." : "Grey ones are not chosen."}`
          : drawn.length < value.pairs.length
            ? `Your network, drawn with ${drawn.length} of its ${value.pairs.length} connections.`
            : "Your network. Point at a line to see which regions it joins.";

  return (
    <div className="scene-pane-wrap" data-testid="scene-pane-wrap" data-target="network">
      <ScenePane
        mode="target"
        subject={subject}
        atlas={atlas}
        atlasLocked
        cortexSwitch={cortexSwitch}
        tinted={connected}
        lines={lines}
        linesKey={
          lines?.colors.includes(null) ? (
            <p className="scene-pane-hint" data-testid="network-direction-key">
              {DIRECTIONS.map(([color, label]) => (
                <span key={color} className="scene-direction">
                  <span className="scene-legend-swatch" style={{ background: color }} aria-hidden />
                  {label}
                </span>
              ))}
            </p>
          ) : null
        }
        onLinePick={onChange && byConnection ? onLinePick : undefined}
        lineLabel={lineLabel}
        note={note}
        toolbarLead={openMask}
      />
    </div>
  );
}
