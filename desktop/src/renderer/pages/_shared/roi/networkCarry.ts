/**
 * What a network row's target becomes when the row moves.
 *
 * A network row moved to another subject keeps its definition, as an atlas region does, and takes
 * the connections it has there. (An Optimizer target is a mask in one head, so `roiForSubject`
 * clears it instead.)
 */
import { DEFAULT_TOP_N, pairsFromTo, presetPairs, strongestPairs, type TractConnection } from "./networkChoice";
import type { SubjectChangeResult } from "./subjectChange";
import { getTractConnections, getTractEdges, getTractManifest, getTractPresets } from "./tract";
import { emptyRoi, withNetworkEdit, type NetworkRoiValue } from "./types";

/** "Strongest here" was ranked in one simulation of one subject: anywhere else it is its connections. */
function definitionOf(value: NetworkRoiValue): NetworkRoiValue {
  if (value.how !== "strongest") return value;
  return { ...value, how: "connection", metric: undefined, topN: undefined, nameEdited: true };
}

/** `subject`'s own connections of the same definition, or why there are none. */
async function resolve(value: NetworkRoiValue, subject: string): Promise<NetworkRoiValue> {
  if (!(await getTractManifest(subject)).available) throw new Error("it has no tractography yet.");
  if (value.how === "preset") {
    const preset = (await getTractPresets(subject)).find((p) => p.id === value.preset);
    if (!preset || preset.reason) throw new Error(preset?.reason ?? "it has no such preset.");
    return { ...value, seeds: preset.seeds, pairs: presetPairs(preset, !!value.includeOpposite) };
  }
  if (value.how === "region") {
    const edges = await getTractEdges(subject, value.seeds);
    return { ...value, pairs: pairsFromTo(edges, value.seeds, value.to ?? [], value.minN) };
  }
  // Picked by hand: the same pairs in every subject, so all are kept as long as one is there.
  const edges = await getTractEdges(subject, [...new Set(value.pairs.flat())]);
  const there = edges.some((e) => e.n >= value.minN && value.pairs.some((p) => p.includes(e.region_a) && p.includes(e.region_b)));
  return there ? value : { ...value, pairs: [] };
}

export async function networkForSubject(value: NetworkRoiValue, subject: string): Promise<SubjectChangeResult> {
  try {
    const roi = await resolve(definitionOf(value), subject);
    if (roi.pairs.length > 0) return { roi, note: null };
    throw new Error("it has no streamline of this network.");
  } catch (error) {
    return { roi: emptyRoi("network"), note: `The network ${value.name} was cleared for sub-${subject}: ${(error as Error).message}` };
  }
}

/**
 * "Strongest here" in a row moved to another simulation is that simulation's own top N. One that
 * cannot be ranked clears the choice and says why. Every other way of choosing is the same network in any simulation.
 */
export async function networkForSimulation(value: NetworkRoiValue, subject: string, simulation: string): Promise<SubjectChangeResult> {
  try {
    const rows = await getTractConnections(subject, simulation);
    const pairs = strongestPairs(rows, value.metric as keyof TractConnection, value.topN ?? DEFAULT_TOP_N, value.minN);
    if (pairs.length === 0) throw new Error(`no connection has at least ${value.minN} streamlines.`);
    return { roi: withNetworkEdit(value, { pairs, seeds: [...new Set(pairs.flat())] }), note: null };
  } catch (error) {
    return { roi: withNetworkEdit(value, { pairs: [], seeds: [], metric: undefined }), note: `The network ${value.name} was cleared for ${simulation}: ${(error as Error).message}` };
  }
}
