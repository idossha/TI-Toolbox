/**
 * `/api/tract/*`: a subject's white-matter network as a target (`tit/server/routes/tract.py`).
 * Plain fetch for the binary route because a 202 is normal there, as for the scene payloads
 * (`pages/_shared/scene/api.ts`).
 */
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { useMemo } from "react";
import { api, unwrap } from "../../../api/client";
import type { components } from "../../../api/schema";
import { parseTvsl1 } from "../../../scene/tvsl";
import type { Rgb, SceneLines } from "../../../scene/types";
import type { TractConnection, TractPreset } from "./networkChoice";
import type { NetworkRoiValue } from "./types";

export type TractManifest = components["schemas"]["TractManifest"];
export type TractEdge = components["schemas"]["TractEdge"];
export type TractMask = components["schemas"]["TractMask"];
export type TractMaskRequest = components["schemas"]["TractMaskRequest"];
export type TractRanking = components["schemas"]["TractRanking"];
export type RegionPair = [string, string];

/** `tit/server/routes/tract.py::MAX_EDGES`. */
const MAX_DRAWN_EDGES = 64;
/** Connections on offer beside the chosen ones: more than a dozen is a tangle nobody can click in. */
const MAX_OFFERED_EDGES = 12;
/** Streamlines drawn at once. Past this a bundle is a solid patch and shows less, not more. */
const MAX_DRAWN_STREAMLINES = 700;
/** Lines on offer are grey; the chosen network is coloured by direction (`SceneLines.colors` null). */
export const OFFERED_LINE: Rgb = [0.3, 0.34, 0.42];

export async function getTractManifest(subject: string): Promise<TractManifest> {
  return unwrap(await api.GET("/api/tract/manifest", { params: { query: { subject } } }), "/api/tract/manifest");
}

export async function getTractEdges(subject: string, seeds: string[]): Promise<TractEdge[]> {
  const body = unwrap(await api.GET("/api/tract/edges", { params: { query: { subject, seed: seeds } } }), "/api/tract/edges");
  return body.edges;
}

export async function createTractMask(body: TractMaskRequest): Promise<TractMask> {
  return unwrap(await api.POST("/api/tract/mask", { body }), "/api/tract/mask");
}

export async function getTractPresets(subject: string): Promise<TractPreset[]> {
  return unwrap(await api.GET("/api/tract/presets", { params: { query: { subject } } }), "/api/tract/presets").presets;
}

/** Every connection of a simulation whose whole tractogram was measured, or one measured network's own. */
export async function getTractConnections(subject: string, simulation: string, network?: string): Promise<TractConnection[]> {
  return unwrap(await api.GET("/api/tract/connections", { params: { query: { subject, simulation, network } } }), "/api/tract/connections").connections;
}

export async function getTractMasks(subject: string): Promise<TractMask[]> {
  return unwrap(await api.GET("/api/tract/masks", { params: { query: { subject } } }), "/api/tract/masks").masks;
}

export async function getTractRankings(subject: string, exRun: string): Promise<TractRanking[]> {
  return unwrap(await api.GET("/api/tract/rankings", { params: { query: { subject, ex_run: exRun } } }), "/api/tract/rankings").rankings;
}

/** `{building: true}` on a cold cache; the query polls. `asked` is on a payload held over from another list. */
type StreamPayload = (ReturnType<typeof parseTvsl1> | { building: true }) & { asked?: RegionPair[] };

async function getTractStreamlines(subject: string, pairs: RegionPair[]): Promise<StreamPayload> {
  const query = new URLSearchParams({ subject });
  for (const [a, b] of pairs) query.append("pair", `${a}|${b}`);
  const response = await fetch(`/api/tract/streamlines?${query}`, { credentials: "same-origin" });
  if (response.status === 202) return { building: true };
  if (!response.ok) {
    const error = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(typeof error?.detail === "string" ? error.detail : `Could not load the streamlines (${response.status}).`);
  }
  return parseTvsl1(await response.arrayBuffer());
}

export function useTractManifest(subject: string | undefined): UseQueryResult<TractManifest> {
  return useQuery({
    queryKey: ["tract-manifest", subject],
    queryFn: () => getTractManifest(subject as string),
    enabled: !!subject,
  });
}

export function useTractEdges(subject: string | undefined, seeds: string[], fingerprint: string | null | undefined): UseQueryResult<TractEdge[]> {
  return useQuery({
    queryKey: ["tract-edges", subject, fingerprint, [...seeds].sort()],
    queryFn: () => getTractEdges(subject as string, seeds),
    enabled: !!subject && !!fingerprint && seeds.length > 0,
  });
}

export const samePair = (a: readonly string[], b: readonly string[]): boolean =>
  (a[0] === b[0] && a[1] === b[1]) || (a[0] === b[1] && a[1] === b[0]);

export const edgeKey = (edge: { region_a: string; region_b: string }): string => `${edge.region_a}|${edge.region_b}`;

/**
 * The rows the pane draws. A selected edge is always drawn, up to the server's budget; the largest
 * few of the rest are drawn beside it to click on, and the table lists every one.
 */
export function drawnEdges(edges: readonly TractEdge[], pairs: readonly RegionPair[], onlyPicked = false): TractEdge[] {
  const isPicked = (edge: TractEdge) => pairs.some((pair) => samePair(pair, [edge.region_a, edge.region_b]));
  const picked = edges.filter(isPicked);
  const rest = onlyPicked ? [] : edges.filter((edge) => !isPicked(edge));
  return [...picked, ...rest.slice(0, MAX_OFFERED_EDGES)].slice(0, MAX_DRAWN_EDGES);
}

type Lines = Pick<SceneLines, "positions" | "offsets" | "groups">;

/** The lines at the indices `kept`, in the groups `groupOf` gives them. */
function keepLines(lines: Lines, kept: readonly number[], groupOf: (i: number) => number): Lines {
  const offsets = new Uint32Array(kept.length + 1);
  kept.forEach((i, k) => { offsets[k + 1] = offsets[k]! + lines.offsets[i + 1]! - lines.offsets[i]!; });
  const positions = new Float32Array(offsets[kept.length]! * 3);
  kept.forEach((i, k) => positions.set(lines.positions.subarray(lines.offsets[i]! * 3, lines.offsets[i + 1]! * 3), offsets[k]! * 3));
  return { positions, offsets, groups: Uint32Array.from(kept, groupOf) };
}

/** A payload asked for as `from`, renumbered for the list `to`; connections not in `to` are dropped. */
export function regroupLines(lines: Lines, from: readonly RegionPair[], to: readonly RegionPair[]): Lines {
  const at = from.map((pair) => to.findIndex((other) => samePair(pair, other)));
  const kept = [...lines.groups.keys()].filter((i) => (at[lines.groups[i]!] ?? -1) >= 0);
  return keepLines(lines, kept, (i) => at[lines.groups[i]!]!);
}

/** Every k-th streamline of each group, so a dense network keeps its shape and every connection. */
export function thinLines(lines: Lines, most = MAX_DRAWN_STREAMLINES): Lines {
  const step = Math.ceil(lines.groups.length / most);
  if (step <= 1) return lines;
  const seen = new Map<number, number>();
  const kept: number[] = [];
  lines.groups.forEach((group, i) => {
    const at = seen.get(group) ?? 0;
    if (at % step === 0) kept.push(i);
    seen.set(group, at + 1);
  });
  return keepLines(lines, kept, (i) => lines.groups[i]!);
}

/** The drawn edges' lines, or `null` until there is something to draw. Polls a cold cache. */
export function useTractLines(subject: string | undefined, value: NetworkRoiValue | null, fingerprint: string | null | undefined): {
  lines: SceneLines | null;
  drawn: TractEdge[];
  listed: number;
  building: boolean;
  /** A request is still out, so `lines: null` is not the last word. */
  loading: boolean;
} {
  const edges = useTractEdges(subject, value?.seeds ?? [], fingerprint);
  const pairs = value?.pairs;
  // A preset, a region list or a top-N is already the choice: only by-connection offers the rest.
  const onlyPicked = !!value?.how && value.how !== "connection";
  const minN = value?.minN ?? 1;
  const offered = useMemo(() => (edges.data ?? []).filter((edge) => edge.n >= minN), [edges.data, minN]);
  const drawn = useMemo(() => drawnEdges(offered, pairs ?? [], onlyPicked), [offered, pairs, onlyPicked]);
  const wanted = useMemo(() => drawn.map((edge): RegionPair => [edge.region_a, edge.region_b]), [drawn]);
  const stream = useQuery({
    queryKey: ["tract-streamlines", subject, fingerprint, wanted],
    queryFn: (): Promise<StreamPayload> => getTractStreamlines(subject as string, wanted),
    enabled: !!subject && !!fingerprint && wanted.length > 0,
    refetchInterval: (query) => (query.state.data && "building" in query.state.data ? 1000 : false),
    staleTime: 5 * 60_000,
    // The last list's lines stay up until the new list's land. Its groups number that list, so it comes along.
    placeholderData: (previous, query) =>
      previous && query && query.queryKey[1] === subject && query.queryKey[2] === fingerprint ? { ...previous, asked: query.queryKey[3] as RegionPair[] } : undefined,
  });
  const lines = useMemo<SceneLines | null>(() => {
    const data = stream.data;
    if (!data || "building" in data || !data.groups || drawn.length === 0) return null;
    const colors = drawn.map((edge) => ((pairs ?? []).some((pair) => samePair(pair, [edge.region_a, edge.region_b])) ? null : OFFERED_LINE));
    const held = data.asked ? regroupLines(data as Lines, data.asked, wanted) : (data as Lines);
    if (held.groups.length === 0) return null;
    return { ...thinLines(held), colors, behindFrom: colors.indexOf(OFFERED_LINE) < 0 ? undefined : colors.indexOf(OFFERED_LINE) };
  }, [stream.data, drawn, wanted, pairs]);
  return { lines, drawn, listed: offered.length, building: !!stream.data && "building" in stream.data, loading: edges.isFetching || stream.isFetching };
}
