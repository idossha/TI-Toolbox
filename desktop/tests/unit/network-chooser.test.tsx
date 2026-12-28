// @vitest-environment jsdom
/**
 * What the network form says about a choice: why nothing is chosen, a count only over rows it has,
 * and a name that cannot be used where the reader is, not in a closed section.
 *
 * The connections are authored here and served in place of `/api/tract/*`; each expected sentence is
 * read off them by hand.
 *
 * Run: npx vitest run tests/unit/network-chooser.test.tsx
 */
import React, { act, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../src/renderer/api/client";
import { NetworkChooser } from "../../src/renderer/pages/_shared/roi/NetworkChooser";
import { emptyRoi, type NetworkRoiValue } from "../../src/renderer/pages/_shared/roi/types";

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const HIP = "Left-Hippocampus";
const EDGES = [
  { edge_id: 0, region_a: HIP, region_b: "lh.insula", n: 40, share: 0.4 },
  { edge_id: 1, region_a: HIP, region_b: "rh.frontalpole", n: 2, share: 0.02 },
];
const server = vi.hoisted(() => ({ presets: null as Error | null, connections: null as Error | null }));
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => ({ jobs: {} }) }));
vi.mock("../../src/renderer/pages/_shared/roi/tract", async (original) => ({
  ...(await original<object>()),
  getTractPresets: vi.fn(async () => {
    if (server.presets) throw server.presets;
    return [];
  }),
  getTractConnections: vi.fn(async () => {
    if (server.connections) throw server.connections;
    return EDGES.map((e) => ({ ...e, ti_max_mean: 1, ti_along_mean: 1, ti_avg_mean: 1, align_index: 1 }));
  }),
}));

let unmount = () => {};
afterEach(() => {
  unmount();
  server.presets = null;
  server.connections = null;
});

async function open(patch: Partial<NetworkRoiValue>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  client.setQueryData(["tract-manifest", "S1"], { available: true, atlas: "DK40", regions: [], fingerprint: "f" });
  client.setQueryData(["tract-edges", "S1", "f", [HIP]], EDGES);
  const seen: { value: NetworkRoiValue } = { value: { ...(emptyRoi("network") as NetworkRoiValue), ...patch } };
  const Form = () => {
    const [value, setValue] = useState(seen.value);
    return <NetworkChooser value={value} onChange={(next) => { seen.value = next as NetworkRoiValue; setValue(seen.value); }} subject="S1" simulation="M1" nameLabel="Name" />;
  };
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => root.render(<QueryClientProvider client={client}><Form /></QueryClientProvider>));
  await act(async () => new Promise((resolve) => setTimeout(resolve, 0)));
  unmount = () => {
    act(() => root.unmount());
    host.remove();
  };
  const text = (id: string) => host.querySelector(`[data-testid="${id}"]`)?.textContent ?? null;
  return { seen, host, count: () => text("network-count"), nameProblem: () => host.querySelector('[data-testid="network-name-problem"]') };
}

it.each<[string, Partial<NetworkRoiValue>, string]>([
  ["no region", { how: "region" }, "Nothing chosen yet."],
  ["regions no connection of enough streamlines joins", { how: "region", seeds: [HIP], to: ["rh.frontalpole"] }, "No connection with at least 5 streamlines joins these regions."],
  ["a region whose connections are all smaller", { how: "region", seeds: [HIP], minN: 500 }, "No connection of these regions has at least 500 streamlines."],
  ["the same, by connection", { how: "connection", seeds: [HIP], minN: 500 }, "No connection of these regions has at least 500 streamlines."],
  ["a region and no connection of it", { how: "connection", seeds: [HIP] }, "No connection chosen yet."],
  ["a ranking none is large enough for", { how: "strongest", metric: "ti_max_mean", minN: 500 }, "No connection has at least 500 streamlines."],
  ["a choice", { how: "region", seeds: [HIP] }, "1 connection · 40 streamlines"],
])("says what the choice gives: %s", async (_what, patch, says) => {
  const { count } = await open(patch);
  await vi.waitFor(() => expect(count()).toBe(says));
});

it("a preset list that fails says so, with no empty table and no claim that nothing is chosen", async () => {
  server.presets = new Error("network.npz cannot be read");
  const { host, count } = await open({ how: "preset" });
  await vi.waitFor(() => expect(host.textContent).toContain("network.npz cannot be read"));
  expect(host.querySelector('[data-testid="network-presets"]')).toBeNull();
  expect(count()).toBeNull();
});

it("connections that cannot be ranked here are no top N here, and are not counted", async () => {
  server.connections = new ApiError(404, "/api/tract/connections", "The connections of M1 cannot be ordered: the whole tractogram has not been measured in this simulation.");
  const { seen, count, host } = await open({ how: "strongest", metric: "ti_max_mean", topN: 1, seeds: [HIP, "lh.insula"], pairs: [[HIP, "lh.insula"]], name: "top_1_by_ti_max_mean" });
  await vi.waitFor(() => expect(host.querySelector('[data-testid="network-strongest-empty"]')).not.toBeNull());
  expect(count()).toBeNull();
  expect(seen.value.pairs).toEqual([]);
});

it.each([["my net!", /letters, digits/], ["all", /whole tractogram/], ["", /a name/]])("a name that cannot be used (%j) is said outside the closed Advanced section", async (name, why) => {
  const { nameProblem, host } = await open({ how: "connection", seeds: [HIP], pairs: [[HIP, "lh.insula"]], name, nameEdited: true });
  expect(host.querySelector<HTMLDetailsElement>('[data-testid="network-more"]')!.open).toBe(false);
  expect(nameProblem()!.textContent).toMatch(why);
  expect(nameProblem()!.closest("details")).toBeNull();
});

it("a name nobody needs yet is not complained about", async () => {
  expect((await open({ how: "region" })).nameProblem()).toBeNull();
});
