/**
 * A measured white-matter network: its numbers over every streamline, then its connections as a
 * table sorted by any column. The values are the ones the tract job's assess stage wrote; nothing
 * is computed here, and no column is put forward as the one to read.
 */
import { useQuery } from "@tanstack/react-query";
import { DataTable, type DataTableColumn } from "../../ui/DataTable";
import { Callout } from "../../ui/Feedback";
import { getTractConnections, samePair, type TractConnection } from "../_shared/roi";
import type { Analysis } from "./api";
import { formatCount, formatNumber } from "./preview/metrics";

export type NetworkResult = NonNullable<Analysis["network"]>;

/** Three decimals, so a column's digits line up; a value they would round away keeps its own. */
const fixed = (value: number) => (Math.abs(value) >= 0.01 ? value.toFixed(3) : formatNumber(value, 3));

const QUANTITIES = [
  { id: "ti_along_mean", label: "ti_along", unit: "V/m", what: "modulation along the fiber" },
  { id: "ti_max_mean", label: "TI_max", unit: "V/m", what: "largest modulation in any direction" },
  { id: "ti_avg_mean", label: "ti_avg", unit: "V/m", what: "modulation averaged over directions" },
  { id: "align_index", label: "align_index", unit: "", what: "ti_along ÷ ti_avg" },
] as const;

const WHOLE: DataTableColumn<(typeof QUANTITIES)[number] & { median: number; p25: number; p75: number }>[] = [
  { accessorKey: "label", header: "Quantity", enableSorting: false, cell: ({ row }) => <span title={row.original.what}>{row.original.label}{row.original.unit && `, ${row.original.unit}`}</span> },
  { accessorKey: "median", header: "Median", numeric: true, enableSorting: false, cell: ({ row }) => fixed(row.original.median) },
  { accessorKey: "p25", header: "Middle half (IQR)", numeric: true, enableSorting: false, cell: ({ row }) => `${fixed(row.original.p25)} – ${fixed(row.original.p75)}` },
];

const CONNECTIONS: DataTableColumn<TractConnection>[] = [
  {
    id: "connection",
    header: "Connection",
    accessorFn: (edge) => `${edge.region_a} – ${edge.region_b}`,
    // One region per line: side by side they are cut off in the pane.
    cell: ({ row }) => <span className="results-network-pair"><span>{row.original.region_a}</span><span>{row.original.region_b}</span></span>,
  },
  { accessorKey: "n", header: "Lines", numeric: true, cell: ({ row }) => formatCount(row.original.n) },
  ...QUANTITIES.map((q): DataTableColumn<TractConnection> => ({
    accessorKey: q.id,
    // The unit-free ratio's name is the one too long for the pane.
    header: q.id === "align_index" ? "align" : q.label,
    numeric: true,
    cell: ({ row }) => fixed(row.original[q.id]),
  })),
];

/** The network's own edges, in the order the server lists them: one measured before it had a table answers with every edge. */
export function networkConnections(network: NetworkResult, all: readonly TractConnection[]): TractConnection[] {
  return all.filter((edge) => network.pairs.some((pair) => samePair([edge.region_a, edge.region_b], pair as [string, string])));
}

export function NetworkWhole({ network }: { network: NetworkResult }) {
  const rows = QUANTITIES.flatMap((q) => {
    const stats = network.metrics[q.id];
    return stats ? [{ ...q, ...stats }] : [];
  });
  return <DataTable data={rows} columns={WHOLE} emptyMessage="This network has no streamlines." />;
}

export function NetworkConnections({ network, subject, simulation }: { network: NetworkResult; subject: string; simulation: string }) {
  const connections = useQuery({ queryKey: ["tract-connections", subject, simulation, network.name], queryFn: () => getTractConnections(subject, simulation, network.name) });
  if (connections.error) return <Callout kind="danger">{connections.error.message}</Callout>;
  return (
    <div className="results-network-connections">
      <DataTable
        data={networkConnections(network, connections.data ?? [])}
        columns={CONNECTIONS}
        getRowId={(edge) => `${edge.region_a}|${edge.region_b}`}
        emptyMessage={connections.isPending ? "Reading the connections…" : "No connection of this network has streamlines."}
      />
      <p className="field-help">Lines: how many streamlines the connection has. Values are the median over them; fields in V/m, align is align_index.</p>
    </div>
  );
}
