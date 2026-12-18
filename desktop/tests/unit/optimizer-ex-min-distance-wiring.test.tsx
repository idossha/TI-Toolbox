// @vitest-environment jsdom
/**
 * Optimizer: what the page hands the job table about an Ex row's minimum-distance count
 * (2026-12-17, `ExConfig.min_electrode_distance`).
 *
 * What it pins: the row's `exPlanCounts` entry (what `exCost` renders in the editor's count line
 * and the row summary) is `pending` until the plan of the config on screen answers, then that
 * answer; after a distance change it is `pending` again until the new plan arrives, never the old
 * number; a refused plan is the server's sentence and is not asked again (a 4xx is the server's
 * answer, a 5xx is retried); a plan that could not apply the distance keeps the unfiltered wording
 * with its warning; a distance that leaves no montage blocks Run with the server's sentence.
 *
 * What is mocked: the wire (`api.GET` / `api.POST` of the real client), the panes that draw, and
 * the job table, whose props are captured. Expected values: the plan answers are authored here
 * (`search_space` as `tit/server/routes/plan.py::_plan_ex` shapes it); the unfiltered count is
 * hand arithmetic (a pool of 5 at the single 1:1 split: C(5,4) x 3 = 15 montages). The harness is
 * `optimizer-partial-submit.test.tsx`'s; the count line's own wording is
 * `optimizer-ex-min-distance.test.tsx`.
 *
 * Reproduce: cd desktop && npx vitest run tests/unit/optimizer-ex-min-distance-wiring.test.tsx
 */
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api } from "../../src/renderer/api/client";
import { clearPageSession, sessionSlot, writeSession } from "../../src/renderer/app/pageSession";
import { exCost, type ExPlanCount } from "../../src/renderer/pages/optimizer/cost";
import { defaultExFormState } from "../../src/renderer/pages/optimizer/exConfig";
import { emptyOptimizerRow, type OptimizerRow } from "../../src/renderer/pages/optimizer/rows";
import type { RoiValue } from "../../src/renderer/pages/_shared/roi";

const toast = vi.hoisted(() => ({ error: vi.fn(), success: vi.fn(), info: vi.fn(), blocked: vi.fn() }));
const table = vi.hoisted(() => ({ props: null as null | { rows: unknown[]; onRowsChange: (rows: unknown[]) => void; exPlanCounts?: Record<string, unknown> } }));

vi.mock("../../src/renderer/ui/Toast", async (original) => ({
  ...(await original<object>()),
  notify: toast,
  notifySubmitError: (message: string) => toast.error(message),
}));
vi.mock("../../src/renderer/app/subjectContext", async (original) => ({
  ...(await original<object>()),
  useSubject: () => ({ id: "101", subjects: [{ id: "101", has_m2m: true }] }),
}));
vi.mock("../../src/renderer/app/jobs/useJobsStream", () => ({ useJobsStream: () => ({ jobs: {} }) }));
vi.mock("../../src/renderer/pages/_shared/run", async (original) => ({ ...(await original<object>()), RunPanel: () => null }));
vi.mock("../../src/renderer/pages/_shared/scene/TargetPreview", () => ({ TargetPreview: () => null }));
vi.mock("../../src/renderer/pages/optimizer/JobRows", () => ({
  OptimizerJobRows: (props: NonNullable<typeof table.props>) => {
    table.props = props;
    return null;
  },
}));

const { default: page } = await import("../../src/renderer/pages/optimizer/index");

(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

type Wire = { data?: unknown; error?: unknown; response: Response };
const ok = (data: unknown): Wire => ({ data, response: new Response(null, { status: 200 }) });
const refused = (status: number, detail: string): Wire => ({ error: { detail }, response: new Response(null, { status }) });

const NET = "EEG10-10_UI_Jurak_2007";
const SAVED: RoiValue = { mode: "saved", selected: ["target"], combine: false, radius: 3, space: "subject" } as RoiValue;
const ZERO = "ex-search has no candidate montages to evaluate: min_electrode_distance=90 mm removes every montage";
const WARNING = "search-space count ignores min_electrode_distance=30 mm (the leadfield's electrode positions could not be read: Leadfield file not found: /p/lf.hdf5); this is an upper bound";

/** A plan as `_plan_ex` answers it, with this `search_space` and these warnings. */
function plan(space: { n_combinations: number; min_electrode_distance_applied: boolean }, warnings: string[] = []) {
  return ok({
    jobs: [{ kind: "ex", subject: "101", output_dir: "/p/derivatives/SimNIBS/sub-101/ex-search/run", exists: false, will_overwrite: false }],
    lock_conflicts: [],
    cost: { cpus: 1, mem_gb: 1 },
    warnings,
    resolved: { search_space: { n_current_ratios: 1, ...space } },
  });
}

/** The plan answer for a config's distance; a function returning a promise holds the answer back. */
let answer: (distance: number) => Wire | Promise<Wire>;
let planCalls: number[];
let row: OptimizerRow;
let container: HTMLDivElement;
let root: Root;
let client: QueryClient;

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  for (const fn of Object.values(toast)) fn.mockReset();
  table.props = null;
  planCalls = [];
  vi.spyOn(api, "GET").mockImplementation((async (path: string) =>
    ok(path === "/api/catalog/leadfields" ? [{ net: NET, path: "/p/lf.hdf5", exists: true, size_bytes: 1 }] : [])) as never);
  vi.spyOn(api, "POST").mockImplementation((async (path: string, init: { body: { config: { min_electrode_distance: number } } }) => {
    if (path === "/api/validate/{kind}") return ok({ ok: true, errors: [] });
    if (path === "/api/plan/{kind}") {
      planCalls.push(init.body.config.min_electrode_distance);
      return answer(init.body.config.min_electrode_distance);
    }
    return refused(404, `unexpected POST ${path}`);
  }) as never);

  clearPageSession();
  row = emptyOptimizerRow({
    subjectId: "101",
    method: "ex",
    net: NET,
    roi: SAVED,
    ex: { ...defaultExFormState(), electrodeMode: "all", pool: ["E1", "E2", "E3", "E4", "E5"], minElectrodeDistance: 30 },
  });
  writeSession(sessionSlot("", "jobRows"), [row]);
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  // Retries on by default, so a plan query that is not retried is the page's own decision.
  client = new QueryClient({ defaultOptions: { queries: { retry: 3, retryDelay: 0 } } });
  client.setQueryData(["schema"], true);
  const Page = page.Component;
  act(() =>
    root.render(
      <MemoryRouter>
        <QueryClientProvider client={client}>
          <Page />
        </QueryClientProvider>
      </MemoryRouter>,
    ),
  );
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  client.clear();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

async function settle() {
  for (let i = 0; i < 6; i++) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(500);
    });
  }
}

/** What the page last told the table about the row. */
const count = (): ExPlanCount | undefined => (table.props?.exPlanCounts as Record<string, ExPlanCount> | undefined)?.[row.id];
const line = (distance = 30): string => exCost({ ...row.ex, minElectrodeDistance: distance }, count()).line;

function held(): { wire: Promise<Wire>; release: (w: Wire) => void } {
  let release!: (w: Wire) => void;
  const wire = new Promise<Wire>((resolve) => (release = resolve));
  return { wire, release };
}

it("shows no count before the plan answers, and the plan's count after", async () => {
  const pending = held();
  answer = () => pending.wire;
  await settle();
  expect(planCalls).toEqual([30]);
  expect(count()).toEqual({ state: "pending" });
  expect(line()).toBe("5 electrodes · 15 montages before the 30 mm distance filter · 1 current split · at most 15 iterations");

  pending.release(plan({ n_combinations: 6, min_electrode_distance_applied: true }));
  await settle();
  expect(count()).toEqual({ state: "counted", combinations: 6, ratios: 1, applied: true, warnings: [] });
  expect(line()).toBe("5 electrodes · 6 montages ≥ 30 mm apart · 1 current split · 6 iterations");
});

it("shows no stale count after a distance change until the new plan arrives", async () => {
  const later = held();
  answer = (distance) => (distance === 30 ? plan({ n_combinations: 6, min_electrode_distance_applied: true }) : later.wire);
  await settle();
  expect(count()).toMatchObject({ state: "counted", combinations: 6 });

  const moved = { ...row, ex: { ...row.ex, minElectrodeDistance: 40 } };
  await act(async () => table.props!.onRowsChange([moved]));
  expect(count(), "the 30 mm count is not shown beside 40 mm").toEqual({ state: "pending" });
  await settle();
  expect(planCalls).toEqual([30, 40]);
  expect(count(), "still nothing while the 40 mm plan is out").toEqual({ state: "pending" });

  later.release(plan({ n_combinations: 3, min_electrode_distance_applied: true }));
  await settle();
  expect(count()).toMatchObject({ state: "counted", combinations: 3 });
  expect(line(40)).toBe("5 electrodes · 3 montages ≥ 40 mm apart · 1 current split · 3 iterations");
});

it("shows the server's sentence for a refused plan, and does not ask again", async () => {
  answer = () => refused(422, "min_electrode_distance (mm) must be 0 (off) or more (was -1)");
  await settle();
  expect(count()).toEqual({ state: "failed", message: "min_electrode_distance (mm) must be 0 (off) or more (was -1)" });
  expect(line()).toBe("min_electrode_distance (mm) must be 0 (off) or more (was -1)");
  expect(planCalls, "a 4xx is the server's answer, not a hiccup").toEqual([30]);
});

it("asks again after a server error", async () => {
  answer = () => refused(500, "boom");
  await settle();
  expect(planCalls.length, "a 5xx is retried, so the 4xx rule is not just retries off").toBeGreaterThan(1);
});

it("keeps the unfiltered wording, with the plan's warning, when the plan did not apply the distance", async () => {
  answer = () => plan({ n_combinations: 15, min_electrode_distance_applied: false }, [WARNING]);
  await settle();
  expect(count()).toEqual({ state: "counted", combinations: 15, ratios: 1, applied: false, warnings: [WARNING] });
  expect(line()).toBe(`5 electrodes · 15 montages before the 30 mm distance filter · 1 current split · at most 15 iterations; ${WARNING}`);
});

it("blocks Run with the server's sentence when the distance leaves no montage", async () => {
  answer = () => plan({ n_combinations: 0, min_electrode_distance_applied: true }, [ZERO]);
  await settle();
  const run = document.querySelector<HTMLButtonElement>('[data-testid="run-button"]')!;
  expect(run.disabled).toBe(true);
  expect(run.title).toBe(`Job 1: ${ZERO}`);
});
