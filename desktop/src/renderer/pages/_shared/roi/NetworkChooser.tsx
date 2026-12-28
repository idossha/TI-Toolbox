/**
 * Choosing a network, for every page that needs one: a preset, by region, by connection, or the
 * strongest connections of a simulation. All four write region-name pairs into one
 * `NetworkRoiValue`, which the 3D pane draws (`NetworkPane`) and a click there edits. No edge is
 * called strong or recommended: counts and medians are stated, and a top-N is ordered by the metric
 * the user names.
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { ApiError } from "../../../api/client";
import { getJobSpec } from "../../../app/jobs-rail/api";
import { isRunning } from "../../../app/jobs-rail/model";
import { useJobsStream } from "../../../app/jobs/useJobsStream";
import { Button } from "../../../ui/Button";
import { Callout, Skeleton } from "../../../ui/Feedback";
import { Field, TextInput } from "../../../ui/Field";
import { NumberInput } from "../../../ui/NumberInput";
import { SegmentedControl } from "../../../ui/SegmentedControl";
import { Select } from "../../../ui/Select";
import { SelectionList, SelectionPicker, type SelectionItem } from "../../../ui/SelectionList";
import { notify, notifySubmitError } from "../../../ui/Toast";
import { Checkbox } from "../../../ui/Toggle";
import { submitJobGroup } from "../run/jobGroups";
import {
  autoNetworkName,
  buildNetworkAssessConfig,
  CONNECTION_METRICS,
  DEFAULT_TOP_N,
  HOW_LABELS,
  measuresWholeTractogram,
  pairsFromTo,
  pairTotals,
  presetPairs,
  presetTotals,
  removedSentence,
  samePairSet,
  strongestPairs,
  withChoice,
  type TractConnection,
  type TractPreset,
} from "./networkChoice";
import { edgeKey, getTractConnections, getTractPresets, samePair, useTractEdges, useTractManifest, type RegionPair, type TractEdge } from "./tract";
import { TractJobDialog } from "./TractJobDialog";
import { DEFAULT_MIN_N, networkNameProblem, withNetworkEdit, type NetworkHow, type NetworkRoiValue, type RoiValue } from "./types";

const count = (n: number): string => n.toLocaleString("en-US");
/** The two answers measuring fixes (never measured, out of date), in the words `tit/server/routes/tract.py`
 *  opens both with; a simulation that does not exist is a 404 of its own. */
const canBeMeasured = (error: Error): boolean => error instanceof ApiError && error.status === 404 && error.message.includes("cannot be ordered");

/** The tract job "Strongest here" reads: ranking every connection takes the whole tractogram. */
function MeasureEveryConnection({ subject, simulation, disabled }: { subject: string; simulation: string; disabled?: boolean }) {
  const { jobs } = useJobsStream();
  const active = Object.values(jobs).filter((job) => job.kind === "tract" && isRunning(job) && job.subject_ids.includes(subject));
  const specs = useQueries({ queries: active.map((job) => ({ queryKey: ["job", job.id, "spec"], queryFn: () => getJobSpec(job.id), staleTime: Infinity })) });
  const submit = useMutation({
    // An out-of-date measurement is replaced: this button is only shown when there is no current one.
    mutationFn: () => submitJobGroup("tract", buildNetworkAssessConfig(subject, simulation), [subject], { overwrite: true }),
    onSuccess: () => notify.success(`Queued: every connection of sub-${subject} in ${simulation}.`),
    onError: (error) => notifySubmitError("The job was not queued.", error),
  });
  // The one just queued counts before its spec is read, and any other until its spec says otherwise:
  // the same job must not be queued twice.
  const own = submit.data?.jobs[0];
  const measuring = specs.some((spec) => !spec.data || measuresWholeTractogram(spec.data.config, simulation)) || (!!own && isRunning(jobs[own.id] ?? own));
  return (
    <>
      <Button variant="secondary" size="sm" disabled={disabled || submit.isPending || measuring} onClick={() => submit.mutate()} data-testid="network-measure-all">
        Measure every connection
      </Button>
      <p className="field-help">
        {measuring
          ? "The job for this is queued or running. When it is done, choose here what to order the connections by."
          : "One job reads the fields along the whole tractogram. It takes several minutes, and is needed again only after the simulation or the tractography changes."}
      </p>
    </>
  );
}

export function NetworkChooser({ value, onChange, subject, simulation, disabled, nameLabel, nameHelp, advanced, extra }: {
  value: NetworkRoiValue;
  onChange: (value: RoiValue) => void;
  subject: string | undefined;
  /** Offers "Strongest here", which reads this simulation's whole-tractogram measurement. */
  simulation?: string;
  disabled?: boolean;
  /** The name field of a choice that keeps one, as a mask does; a dated render has none. */
  nameLabel?: string;
  nameHelp?: string;
  /** The page's own seldom-changed settings, shown under Advanced with the chooser's. */
  advanced?: ReactNode;
  /** One more way in, beside the four (the user's own file). A subject with no network has only this. */
  extra?: { label: string; active: boolean; onSelect: () => void; content: ReactNode };
}) {
  const manifest = useTractManifest(subject);
  const fingerprint = manifest.data?.fingerprint;
  // The preset list opens first. A choice without `how` was saved before it was recorded, or by a script.
  const how = value.how ?? (value.seeds.length > 0 || value.pairs.length > 0 ? "connection" : "preset");
  const edges = useTractEdges(subject, value.seeds, fingerprint);
  const presets = useQuery({
    queryKey: ["tract-presets", subject, fingerprint],
    queryFn: () => getTractPresets(subject as string),
    enabled: !!fingerprint && how === "preset",
  });
  const connections = useQuery({
    queryKey: ["tract-connections", subject, simulation],
    queryFn: () => getTractConnections(subject as string, simulation as string),
    enabled: !!subject && !!simulation && how === "strongest",
    retry: false,
  });
  const [jobOpen, setJobOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);

  const edit = (patch: Partial<NetworkRoiValue>) => onChange(withChoice(value, { how, ...patch }, withNetworkEdit));
  const list = useMemo(() => edges.data ?? [], [edges.data]);

  // By region and strongest are rules, not rows: the pairs follow the answer whenever it changes.
  const derived = useMemo<RegionPair[] | null>(() => {
    if (how === "region" && edges.data) return pairsFromTo(edges.data, value.seeds, value.to ?? [], value.minN);
    // Connections that cannot be ranked here are not its top N.
    if (how === "strongest" && connections.error) return [];
    if (how === "strongest" && connections.data && value.metric) {
      return strongestPairs(connections.data, value.metric as keyof TractConnection, value.topN ?? DEFAULT_TOP_N, value.minN);
    }
    return null;
  }, [how, edges.data, connections.data, connections.error, value.seeds, value.to, value.minN, value.metric, value.topN]);
  useEffect(() => {
    if (!derived || samePairSet(derived, value.pairs)) return;
    const patch: Partial<NetworkRoiValue> = { pairs: derived };
    // The pane lists edges by seed: a top-N's seeds are simply the regions it joins.
    if (how === "strongest") patch.seeds = [...new Set(derived.flat())];
    edit(patch);
    // `value` and `onChange` are fresh every render; the fact to react to is the derived list.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [derived]);

  const regionItems = useMemo<SelectionItem[]>(
    () => (manifest.data?.regions ?? []).map((r) => ({ id: r.name, label: r.name, detail: r.cortical ? "cortical" : "subcortical", search: r.name })),
    [manifest.data],
  );
  const edgeItems = useMemo<SelectionItem[]>(
    () =>
      list.filter((edge) => edge.n >= value.minN).map((edge) => ({
        id: edgeKey(edge),
        label: `${edge.region_a} – ${edge.region_b}`,
        search: `${edge.region_a} ${edge.region_b}`,
        value: edge,
      })),
    [list, value.minN],
  );
  const selectedKeys = useMemo(
    () => list.filter((edge) => value.pairs.some((p) => samePair(p, [edge.region_a, edge.region_b]))).map(edgeKey),
    [list, value.pairs],
  );
  const presetItems = useMemo<SelectionItem[]>(
    () =>
      (presets.data ?? []).map((preset) => ({
        id: preset.id,
        // The reason sits under the name: a column of its own is cut off in a narrow form.
        label: preset.reason ? (
          <>
            {preset.label}
            <span className="field-help" style={{ display: "block", whiteSpace: "normal" }}>{preset.reason}</span>
          </>
        ) : (
          preset.label
        ),
        search: `${preset.label} ${preset.id}`,
        value: preset,
        disabled: !!preset.reason,
        data: { state: preset.reason ? "unavailable" : "available" },
      })),
    [presets.data],
  );

  if (!subject) return <p className="field-help">Choose a subject first.</p>;
  if (manifest.isPending) return <Skeleton height={64} />;
  if (manifest.error) return <Callout kind="danger">{manifest.error.message}</Callout>;

  // S0: no network yet.
  if (!manifest.data?.available) {
    const canRun = manifest.data?.qsiprep_available || manifest.data?.tractogram_available;
    return (
      <div className="roi-network" data-testid="network-unavailable" data-state="S0">
        <Callout kind="info">
          No tractography for sub-{subject}.{" "}
          {canRun
            ? "Run tractography to target its network."
            : "It needs QSIPrep output first (Pre-processing page, Diffusion)."}
        </Callout>
        <Button variant="secondary" size="sm" disabled={!canRun || disabled} onClick={() => setJobOpen(true)} data-testid="network-build">
          Run tractography…
        </Button>
        <TractJobDialog open={jobOpen} onOpenChange={setJobOpen} subjects={[subject]} />
        {extra && (extra.active ? extra.content : <Button variant="secondary" size="sm" disabled={disabled} onClick={extra.onSelect}>{extra.label}</Button>)}
      </div>
    );
  }

  const data = manifest.data;
  const chosenPreset = presets.data?.find((p) => p.id === value.preset);
  // The rows the choice is counted over; until they are in, or if they failed, nothing is counted.
  const rows = how === "strongest" ? (connections.error ? undefined : connections.data) : edges.data;
  const totals =
    how === "preset"
      ? chosenPreset && presetTotals(chosenPreset, !!value.includeOpposite)
      : rows && pairTotals(rows, value.pairs);
  const nameProblem = nameLabel && value.pairs.length > 0 ? networkNameProblem(value.name) : null;
  const sameSideOnly = how === "preset" && !!chosenPreset?.same_side && !value.includeOpposite;
  const howOptions: { value: string; label: string }[] = (["preset", "region", "connection", ...(simulation ? (["strongest"] as const) : [])] as NetworkHow[]).map((option) => ({ value: option, label: HOW_LABELS[option] }));
  if (extra) howOptions.push({ value: "extra", label: extra.label });

  const setHow = (next: string) => {
    if (next === "extra") return extra?.onSelect();
    // Another way of choosing starts empty: what the last one chose is not what this one says.
    const fresh: Partial<NetworkRoiValue> = { how: next as NetworkHow, preset: undefined, seeds: [], to: [], pairs: [], metric: undefined };
    if (next === "strongest") fresh.topN = value.topN ?? DEFAULT_TOP_N;
    // A preset takes every edge of its set; anything else starts from the same floor as a target.
    if (value.how === "preset") fresh.minN = DEFAULT_MIN_N;
    if (extra?.active) extra.onSelect();
    edit(fresh);
  };

  const enough = `at least ${count(value.minN)} streamline${value.minN === 1 ? "" : "s"}`;
  /** Why nothing is chosen, or `null` when a message beside it says so already or the rows are not in. */
  const nothing = ((): string | null => {
    if (how === "preset") return presets.error ? null : "Nothing chosen yet.";
    if (how === "strongest") {
      if (connections.error) return null;
      if (!value.metric) return "Nothing chosen yet.";
      return rows ? `No connection has ${enough}.` : null;
    }
    if (value.seeds.length === 0) return "Nothing chosen yet.";
    if (!rows || edges.error) return null;
    if (edgeItems.length === 0) return `No connection of these regions has ${enough}.`;
    return how === "connection" ? "No connection chosen yet." : `No connection with ${enough} joins these regions.`;
  })();
  const chosen = totals ? `${count(totals.edges)} connection${totals.edges === 1 ? "" : "s"} · ${count(totals.streamlines)} streamlines${sameSideOnly ? " · same hemisphere only" : ""}` : null;
  const says = value.pairs.length === 0 ? nothing : chosen;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }} data-testid="network-chooser" data-how={extra?.active ? "extra" : how}>
      {data.qc_passed === false && <Callout kind="warning">This tractography failed its frame check: its fibres may not line up with the head.</Callout>}
      <SegmentedControl aria-label="Choose the network" value={extra?.active ? "extra" : how} onValueChange={setHow} options={howOptions} disabled={disabled} />

      {extra?.active ? (
        extra.content
      ) : (
        <>
          {how === "preset" && (
            <Field label="Network" help="Ready-made sets of atlas regions, not an anatomical claim. What each holds depends on the tractography.">
              {presets.error ? <Callout kind="danger">{presets.error.message}</Callout> : <SelectionList
                items={presetItems}
                value={value.preset ? [value.preset] : []}
                mode="single"
                onChange={(keys) => {
                  const preset = presets.data?.find((p) => p.id === keys[0]);
                  if (!preset) return;
                  // One streamline is an edge of this set: minN would otherwise hide it from the mask.
                  edit({ preset: preset.id, presetSameSide: preset.same_side, seeds: preset.seeds, pairs: presetPairs(preset, !!value.includeOpposite), minN: 1 });
                }}
                toggleOnRowClick
                label="Networks"
                headers={{ label: "Network" }}
                columns={[
                  { id: "edges", header: "Connections", numeric: true, cell: (item) => count(presetTotals(item.value as TractPreset, !!value.includeOpposite).edges) },
                ]}
                idPrefix="network-preset"
                testId="network-presets"
                hideBulk
                hideBadge
                hideFilter
                loading={presets.isPending}
                emptyMessage="No ready-made network for this subject."
                maxHeight={340}
              />}
            </Field>
          )}

          {(how === "region" || how === "connection") && (
            <Field
              label={how === "region" ? "From" : "Regions"}
              required
              help={how === "region" ? "One region is enough: without a To, every connection it has." : "Choose regions here; their connections are listed below."}
            >
              <SelectionPicker
                items={regionItems}
                value={value.seeds}
                onChange={(seeds) => edit({ seeds, pairs: value.pairs.filter((p) => seeds.some((s) => p.includes(s))) })}
                label="Regions"
                title={how === "region" ? "Choose the From regions" : "Choose the regions"}
                headers={{ label: "Region", detail: "Kind" }}
                filterPlaceholder="Filter regions…"
                idPrefix="network-seed"
                placeholder={how === "region" ? "Add a region…" : "Add a region…"}
                triggerTestId="network-seeds"
                disabled={disabled}
              />
            </Field>
          )}

          {how === "region" && (
            <Field label="To" help="Empty means every region the From regions reach.">
              <SelectionPicker
                items={regionItems}
                value={value.to ?? []}
                onChange={(to) => edit({ to })}
                label="Regions"
                title="Choose the To regions"
                headers={{ label: "Region", detail: "Kind" }}
                filterPlaceholder="Filter regions…"
                idPrefix="network-to"
                placeholder="Every region reached"
                triggerTestId="network-to"
                disabled={disabled}
              />
            </Field>
          )}

          {how === "region" && edges.error && <Callout kind="danger">{edges.error.message}</Callout>}

          {how === "connection" && value.seeds.length > 0 && (
            <Field label="Connections" required help="Largest first. Streamline counts depend on the tractography and are not connection strengths.">
              {edges.error ? (
                <Callout kind="danger">{edges.error.message}</Callout>
              ) : (
                <SelectionList
                  items={edgeItems}
                  value={selectedKeys}
                  onChange={(keys) => {
                    const byKey = new Map(list.map((edge) => [edgeKey(edge), edge] as const));
                    const pairs = keys.map((key) => byKey.get(key)).filter((e): e is TractEdge => !!e).map((e): RegionPair => [e.region_a, e.region_b]);
                    edit({ pairs });
                  }}
                  toggleOnRowClick
                  label="Connections"
                  headers={{ label: "Between" }}
                  columns={[
                    { id: "n", header: "Streamlines", numeric: true, cell: (item) => count((item.value as TractEdge).n) },
                  ]}
                  filterPlaceholder="Filter connections…"
                  idPrefix="network-edge"
                  testId="network-edges"
                  loading={edges.isPending}
                  emptyMessage="No connection of these regions has enough streamlines."
                  maxHeight={220}
                />
              )}
            </Field>
          )}

          {how === "strongest" && (
            connections.error ? (
              <div data-testid="network-strongest-empty" style={{ display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
                <Callout kind="info">{connections.error.message}</Callout>
                {simulation && canBeMeasured(connections.error) && <MeasureEveryConnection subject={subject} simulation={simulation} disabled={disabled} />}
              </div>
            ) : (
              <div className="form-grid">
                <Field label="Ordered by" required help="Whichever you name. None is suggested, and none means more than the others do." htmlFor="network-metric">
                  <Select id="network-metric" value={value.metric} onValueChange={(metric) => edit({ metric })} options={CONNECTION_METRICS.map((m) => ({ value: String(m.value), label: m.label }))} placeholder="Choose a metric" disabled={disabled} />
                </Field>
                <Field label="Connections" help="How many, from the top of that order.">
                  <NumberInput value={value.topN ?? DEFAULT_TOP_N} min={1} step={1} disabled={disabled} onValueChange={(v) => edit({ topN: Math.max(1, Math.round(v ?? DEFAULT_TOP_N)) })} />
                </Field>
              </div>
            )
          )}

          {says && (
            <p className="field-help tabular" data-testid="network-count" data-streamlines={totals?.streamlines ?? 0}>
              {says}
            </p>
          )}
          {/* Out here because the section with the field can be closed. */}
          {nameProblem && <p className="field-error" role="alert" data-testid="network-name-problem">{nameLabel} (under Advanced): {nameProblem}</p>}

          <details data-testid="network-more" open={moreOpen} onToggle={(e) => setMoreOpen(e.currentTarget.open)}>
            <summary className="field-help">Advanced</summary>
            <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)", paddingTop: "var(--space-2)" }}>
              {how === "preset" && chosenPreset?.same_side && (
                <div>
                  <Checkbox
                    checked={!!value.includeOpposite}
                    disabled={disabled}
                    onCheckedChange={(includeOpposite) => edit({ includeOpposite, pairs: presetPairs(chosenPreset, includeOpposite) })}
                    label="Include opposite-hemisphere connections"
                  />
                  {!value.includeOpposite && <p className="field-help" data-testid="network-removed">{removedSentence(chosenPreset)}</p>}
                </div>
              )}
              {how !== "preset" && (
                <Field label="Fewest streamlines" help="A connection with fewer is not listed.">
                  <NumberInput value={value.minN} min={1} step={1} disabled={disabled}
                    onValueChange={(v) => {
                      const minN = Math.max(1, Math.round(v ?? 1));
                      const keep = value.pairs.filter((p) => { const e = list.find((row) => samePair(p, [row.region_a, row.region_b])); return !e || e.n >= minN; });
                      edit({ minN, pairs: keep });
                    }} />
                </Field>
              )}
              {advanced}
              {nameLabel && <Field label={nameLabel} required help={nameHelp} htmlFor="network-mask-name">
                <TextInput id="network-mask-name" data-testid="network-mask-name" value={value.name} disabled={disabled} placeholder="Named after the network"
                  onChange={(e) => {
                    const typed = e.target.value;
                    // Clearing the field hands the name back to the choice.
                    onChange(withNetworkEdit(value, typed === "" ? { name: autoNetworkName(value), nameEdited: false } : { name: typed, nameEdited: true }));
                  }} />
              </Field>}
              <p className="field-help" data-testid="network-summary">
                Whole tractography ({data.atlas}): {count(data.n_edges ?? 0)} connections, {count(data.n_streamlines ?? 0)} streamlines, {((data.frac_both_ends_assigned ?? 0) * 100).toFixed(1)} % with both ends labelled.
              </p>
            </div>
          </details>
        </>
      )}
    </div>
  );
}
