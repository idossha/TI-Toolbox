// Mock tit.server implementing contracts/openapi.yaml completely, from fixtures under
// desktop/tests/fixtures/. Plain Node http + the `ws` package; ES modules; no new dependencies.
//
// Auth (same as the real server, v0 rules carried unchanged into v1):
//   - /api/health and GET /auth/session are public; every other route needs
//     `Authorization: Bearer <token>` or the `tit_session` cookie minted by /auth/session.
//   - POST /auth/logout (cookie or bearer) forgets the session id and clears the cookie (204).
//   - /ws/system and /ws/jobs accept the cookie or ?token=, and a present Origin must match Host.
//
// Fake job engine: POST /api/jobs (or /api/jobs/groups) creates a job that moves
// queued -> running -> succeeded/failed/cancelled, emitting stage/progress/log/artifact/result/exit
// Events with increasing `seq`. Two mock-only escape hatches on the request `config`:
//   - `config.__mock_fail === true`   -> the job ends in `failed` instead of `succeeded`.
//   - `config.__mock_fast === true`   -> the run timeline takes ~300-500ms instead of ~6-10s
//   - `config.__mock_log_lines = N`   -> N extra log lines up front, for specs that need a log
//                                        taller than the pane showing it (jobs.spec.ts's Raw log).
//                                        (used by the contract self-test so it doesn't sleep).
//
// "/" serves out/renderer if built, so the real bundle can be exercised end to end. Port 8790
// by default; override with --port=NNNN, TIT_MOCK_PORT, or (for the renderer's own dev proxy)
// TIT_MOCK_HOST.
import { createServer } from "node:http";
import { appendFileSync, createReadStream, existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { createHash, randomBytes } from "node:crypto";
import { basename, dirname, extname, join, normalize, resolve as resolvePath, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { WebSocketServer } from "ws";

const here = dirname(fileURLToPath(import.meta.url));
const fixturesDir = join(here, "..", "fixtures");
const rendererDir = join(here, "..", "..", "out", "renderer");
const repoRoot = join(here, "..", "..", "..");

function argPort() {
  const flag = process.argv.find((a) => a === "--port" || a.startsWith("--port="));
  if (!flag) return undefined;
  if (flag.includes("=")) return Number(flag.split("=")[1]);
  const i = process.argv.indexOf(flag);
  return Number(process.argv[i + 1]);
}
const PORT = argPort() ?? Number(process.env.TIT_MOCK_PORT ?? 8790);
const HOST = process.env.TIT_MOCK_HOST ?? "127.0.0.1";
const TOKEN = process.env.TIT_MOCK_TOKEN ?? "mock-token";
const WS_INTERVAL_MS = Number(process.env.TIT_MOCK_WS_INTERVAL_MS ?? 2000);
// Real-bytes mode for the in-app (Tetravox) viewer: TIT_MOCK_DATA_ROOT points at a directory of
// real volumes/meshes on the host (e.g. .../derivatives/SimNIBS/sub-ernie). GET/HEAD
// /api/files/raw/<absolute host path without its leading slash> then streams the real file, so an
// e2e run can feed the engine actual NIfTI/msh bytes. Unset (CI default) => the route 404s, which
// keeps contract.test.ts's exact path-coverage assertion meaningful without shipping large
// binary fixtures.
const DATA_ROOT = process.env.TIT_MOCK_DATA_ROOT ? resolvePath(process.env.TIT_MOCK_DATA_ROOT) : "";
// ------------------------------------------------------------------------------------ fixtures
const loadJson = (name) => JSON.parse(readFileSync(join(fixturesDir, name), "utf8"));
const fixturePath = (...parts) => join(fixturesDir, ...parts);

const subjects = loadJson("subjects.json");
const subjectDetails = loadJson("subject_details.json");
const simulations = loadJson("simulations.json");
const version = loadJson("version.json");
const capabilities = loadJson("capabilities.json");
const project = loadJson("project.json");
const FIXTURE_HOST_PATH = project.host_path;
const montageListSeed = loadJson("montage_list.json");
const atlases = loadJson("atlases.json");
const atlasRegions = loadJson("atlas_regions.json");
const leadfields = loadJson("leadfields.json");
const flexRuns = loadJson("flex_runs.json");
const exRuns = loadJson("ex_runs.json");
const analyses = loadJson("analyses.json");
const reports = loadJson("reports.json");
// Mutable: a finished group network analysis adds its folder; `/api/__mock/reset` restores the fixture.
let groupCatalog = loadJson("group_catalog.json");
const groupStatsDetail = loadJson("group_stats_detail.json");
const simulationFigures = loadJson("simulation_figures.json");
// Mutable: a finished assess job adds its simulation; `/api/__mock/reset` restores the fixture.
let simulationNetworks = loadJson("simulation_networks.json");
// `tissue_analysis.json` as `tit/pre/tissue_analyzer.py` writes it; ernie is the one analysed subject.
const tissueRecord = loadJson("tissue_analysis.json");
const overviewSmall = loadJson("overview.json");
const roisSeed = loadJson("rois_seed.json");
const freehandSeed = loadJson("freehand_seed.json");
const notesSeed = loadJson("notes_seed.json");
const settingsSeed = loadJson("settings_seed.json");

const PROJECT_ROOT = project.container_path; // "/mnt/example"
const NET_SIZES = { "GSN-HydroCel-185": 185, "EGI_template": 256 };
const CONFIG_NAMES = [
  "SimulationConfig",
  "Montage",
  "FlexConfig",
  "ExConfig",
  "MExConfig",
  "AnalyzerConfig",
  "PreprocessConfig",
  "QSIPrepConfig",
  "QSIReconConfig",
  "GroupComparisonConfig",
  "CorrelationConfig",
  "SourceConfig",
  "LeadfieldConfig",
  "BlenderMontageConfig",
  "BlenderVectorConfig",
  "BlenderRegionConfig",
];

// mutable, in-memory (reset on restart) stores seeded from the fixtures above
const montages = structuredClone(montageListSeed.nets); // { net: { uni_polar_montages, multi_polar_montages } }
const rois = structuredClone(roisSeed);
const freehand = structuredClone(freehandSeed);
let notes = structuredClone(notesSeed);
let settingsStore = structuredClone(settingsSeed);
// The process table is htop-shaped since 2026-09-07: everything, busiest first, with the toolbox
// keyword match kept as `relevant` and an `owner` that gates the UI's stop affordance. So the
// fixture carries owned rows (a job, a kernel), unowned system rows, and a zombie.
const processes = [
  { pid: 4231, ppid: 40, name: "simnibs_python", cmdline: "simnibs_python -m tit.sim /mnt/example/code/ti-toolbox/jobs/0001/spec.json", cpu_percent: 0, rss: 1.8 * 1024 ** 3, started: Date.now() / 1000 - 600, status: "running", threads: 8, relevant: true, owner_kind: "job", owner_id: "job-0001", owner_label: "sim · ernie" },
  { pid: 4310, ppid: 40, name: "charm", cmdline: "charm 101 T1.nii.gz --forceqform", cpu_percent: 0, rss: 3.2 * 1024 ** 3, started: Date.now() / 1000 - 3600, status: "running", threads: 4, relevant: true, owner_kind: "job", owner_id: "job-0002", owner_label: "pre · 101" },
  { pid: 4402, ppid: 41, name: "python3.11", cmdline: "python3.11 -m ipykernel_launcher -f /tmp/kernel-4402.json", cpu_percent: 0, rss: 420 * 1024 ** 2, started: Date.now() / 1000 - 1800, status: "sleeping", threads: 6, relevant: false, owner_kind: "kernel", owner_id: "k-9f2c", owner_label: "kernel k-9f2c" },
  { pid: 118, ppid: 1, name: "gmsh", cmdline: "gmsh -3 -optimize_netgen mesh.geo", cpu_percent: 0, rss: 740 * 1024 ** 2, started: Date.now() / 1000 - 240, status: "running", threads: 2, relevant: true, owner_kind: null, owner_id: null, owner_label: "" },
  { pid: 1, ppid: 0, name: "tini", cmdline: "/sbin/tini -- /opt/tit/entrypoint.sh", cpu_percent: 0, rss: 2 * 1024 ** 2, started: Date.now() / 1000 - 300000, status: "sleeping", threads: 1, relevant: false, owner_kind: null, owner_id: null, owner_label: "" },
  { pid: 9021, ppid: 4231, name: "meshfix", cmdline: "meshfix skin.off --no-clean", cpu_percent: 0, rss: 96 * 1024 ** 2, started: Date.now() / 1000 - 90, status: "zombie", threads: 0, relevant: false, owner_kind: "job", owner_id: "job-0001", owner_label: "sim · ernie" },
];

// Thirty-four filler processes so the mock exercises the case the layout is actually built for:
// a process table with more rows than fit, scrolling INSIDE its panel while the page itself does
// not scroll. Deterministic (no Math.random in the shape) so `system.spec.ts` can count them.
const FILLER_NAMES = ["bash", "sshd", "cron", "rsyslogd", "dbus-daemon", "node", "postgres", "nginx", "awk", "sed", "tail"];
for (let i = 0; i < 34; i += 1) {
  processes.push({
    pid: 200 + i,
    ppid: 1,
    name: FILLER_NAMES[i % FILLER_NAMES.length],
    cmdline: `${FILLER_NAMES[i % FILLER_NAMES.length]} --worker ${i}`,
    cpu_percent: 0,
    rss: (4 + (i % 7)) * 1024 ** 2,
    started: Date.now() / 1000 - 1000 - i,
    status: i % 9 === 0 ? "sleeping" : "running",
    threads: 1 + (i % 3),
    relevant: false,
    owner_kind: null,
    owner_id: null,
    owner_label: "",
  });
}

const siblingContainers = [
  { id: "9f2c1a4b7de0", name: "qsiprep-sub-101", image: "pennlinc/qsiprep:0.22.0", state: "running", status: "Up 4 minutes" },
  { id: "44b7de09f2c1", name: "qsirecon-sub-101", image: "pennlinc/qsirecon:0.23.2", state: "exited", status: "Exited (0) 2 hours ago" },
];

// ---------------------------------------------------------------------------- overview projects
// R1's gate needs two mock PROJECTS, not two fixtures of the same size: the point of
// `GET /api/catalog/overview` is that the page's request count does not grow with the project, and
// a 3-subject project cannot show that. `overview.json` is the small one (the same three subjects
// every other fixture here describes); the large one is generated deterministically from it, 30
// subjects wide, and deliberately spends its rows on every PresenceState -- `partial` (DICOMs
// staged, never converted), `pending` (a job running right now) and `failed` (its last one did
// not) included, since those are exactly the states the old two-state booleans could not say.
// Switch between them with `POST /api/__mock/project {"subjects": 3 | 30}`.
const STATE_CYCLE = ["present", "absent", "partial", "pending", "failed"];

function makeLargeOverview(n = 30) {
  const at = (i, offset) => STATE_CYCLE[(i + offset) % STATE_CYCLE.length];
  const subjects = Array.from({ length: n }, (_, i) => {
    const id = `S${String(i + 1).padStart(3, "0")}`;
    const m2m = i % 4 === 3 ? "absent" : "present";
    const leadfields = i % 3 === 0 ? ["GSN-HydroCel-185"] : [];
    const simulations = i % 5;
    return {
      id,
      raw: i % 7 === 6 ? "partial" : "present",
      fastsurfer: at(i, 0),
      freesurfer: at(i, 2),
      m2m,
      dwi: at(i, 1),
      ct: at(i, 3),
      leadfield: leadfields.length ? "present" : at(i, 4),
      eeg_net: "present",
      leadfields,
      eeg_nets: ["GSN-HydroCel-185"],
      counts: { simulations, optimizations: i % 3, analyses: i % 2 },
      readiness: [
        { stage: "preprocess", ready: true, reason: null },
        { stage: "simulator", ready: m2m === "present", reason: m2m === "present" ? null : "no head model" },
        {
          stage: "optimizer",
          ready: m2m === "present" && leadfields.length > 0,
          reason: m2m === "present" ? (leadfields.length ? null : "no leadfield") : "no head model",
        },
        { stage: "analyzer", ready: simulations > 0, reason: simulations > 0 ? null : "no simulations" },
      ],
    };
  });
  const have = (fn) => subjects.filter(fn).length;
  return {
    subjects,
    totals: {
      subjects: subjects.length,
      simulations: subjects.reduce((n2, s2) => n2 + s2.counts.simulations, 0),
      optimizations: subjects.reduce((n2, s2) => n2 + s2.counts.optimizations, 0),
      analyses: subjects.reduce((n2, s2) => n2 + s2.counts.analyses, 0),
      coverage: [
        { id: "raw", have: have((s2) => s2.raw === "present"), total: subjects.length },
        { id: "recon", have: have((s2) => s2.fastsurfer === "present" || s2.freesurfer === "present"), total: subjects.length },
        { id: "m2m", have: have((s2) => s2.m2m === "present"), total: subjects.length },
        { id: "dwi", have: have((s2) => s2.dwi === "present"), total: subjects.length },
        { id: "leadfield", have: have((s2) => s2.leadfield === "present" || s2.leadfield === "partial"), total: subjects.length },
      ],
    },
  };
}

const overviewProjects = { 3: overviewSmall, 30: makeLargeOverview(30) };
let overview = overviewProjects[3];

// ------------------------------------------------------------------------------------- helpers
const startedAt = Date.now();
const sessions = new Set();
const nowIso = () => new Date().toISOString();

function cookies(req) {
  const out = {};
  for (const part of (req.headers.cookie ?? "").split(";")) {
    const i = part.indexOf("=");
    if (i > 0) out[part.slice(0, i).trim()] = decodeURIComponent(part.slice(i + 1).trim());
  }
  return out;
}
function bearerAuthed(req) {
  return (req.headers.authorization ?? "") === `Bearer ${TOKEN}`;
}
function cookieAuthed(req) {
  const sid = cookies(req).tit_session;
  return !!(sid && sessions.has(sid));
}
function authed(req, url) {
  if (bearerAuthed(req)) return true;
  if (cookieAuthed(req)) return true;
  if (url && url.searchParams.get("token") === TOKEN) return true;
  return false;
}
// Mirrors tit/server/auth.py's `_cookie_csrf_ok` (ra_14 finding #7 / rb_12 mock-parity gap): a
// cookie alone is enough for a safe method, but a state-changing request must additionally prove
// same-origin via `Origin` (matching Host) or `Sec-Fetch-Site: same-origin` — otherwise a
// same-site-but-different-origin page could ride the session cookie into a mutation. Bearer/query
// `?token=` auth is exempt, same as the real server (a script proves it isn't a browser CSRF).
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);
function cookieCsrfOk(req) {
  const origin = req.headers.origin;
  if (origin !== undefined) {
    try {
      return new URL(origin).host === req.headers.host;
    } catch {
      return false;
    }
  }
  const sfs = req.headers["sec-fetch-site"];
  if (sfs !== undefined) return sfs === "same-origin";
  return false; // neither header present -- can't prove same-origin, so don't trust it
}
function json(res, status, body, extraHeaders = {}) {
  const data = JSON.stringify(body);
  res.writeHead(status, { "content-type": "application/json; charset=utf-8", "content-length": Buffer.byteLength(data), ...extraHeaders });
  res.end(data);
}
function text(res, status, body, contentType = "text/plain; charset=utf-8", extraHeaders = {}) {
  res.writeHead(status, { "content-type": contentType, "content-length": Buffer.byteLength(body), ...extraHeaders });
  res.end(body);
}
function noContent(res, extraHeaders = {}) {
  res.writeHead(204, extraHeaders);
  res.end();
}
/** Same-origin WebSocket policy: absent Origin (curl/tests) is fine; a present one must match Host. */
function originAllowed(req) {
  const origin = req.headers.origin;
  if (origin === undefined) return true;
  try {
    return new URL(origin).host === req.headers.host;
  } catch {
    return false;
  }
}
function startSession(res) {
  const sid = randomBytes(16).toString("hex");
  sessions.add(sid);
  res.writeHead(303, { location: "/", "set-cookie": `tit_session=${sid}; HttpOnly; SameSite=Strict; Path=/` });
  res.end();
}
function readBody(req) {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", (c) => (data += c));
    req.on("end", () => {
      if (!data) return resolve({});
      try {
        resolve(JSON.parse(data));
      } catch {
        resolve({});
      }
    });
    req.on("error", reject);
  });
}
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".json": "application/json", ".map": "application/json", ".woff2": "font/woff2", ".wasm": "application/wasm" };
function serveStatic(res, pathname) {
  if (!existsSync(join(rendererDir, "index.html"))) {
    res.writeHead(200, { "content-type": "text/html; charset=utf-8" });
    res.end("<!doctype html><title>mock tit.server</title><p>Renderer not built. Run <code>npm run build</code> in desktop/ and reload.</p>");
    return;
  }
  const rel = normalize(pathname === "/" ? "/index.html" : pathname).replace(/^(\.\.[/\\])+/, "");
  const file = join(rendererDir, rel);
  if (!file.startsWith(rendererDir) || !existsSync(file) || !statSync(file).isFile()) {
    res.writeHead(404, { "content-type": "text/plain" });
    res.end("not found");
    return;
  }
  res.writeHead(200, { "content-type": MIME[extname(file)] ?? "application/octet-stream" });
  createReadStream(file).pipe(res);
}

// --- system snapshot generator (random walk so charts move) ---
//
// This mirrors the FULL 2026-09-07 payload (contracts/CHANGES.md), not the subset the old Host
// tab read. A mock that answered only the required fields would let the System page's e2e pass
// on the degraded rendering of every optional one, which is precisely the rendering that must
// NOT be what a person normally sees.
const CPU_COUNT = 12;
let cpu = 12;
let memPercent = 41;
let perCore = Array.from({ length: CPU_COUNT }, () => 10 + Math.random() * 20);
let netSent = 4 * 1024 ** 3;
let netRecv = 19 * 1024 ** 3;
function walk(value, amplitude) {
  return Math.min(100, Math.max(0, value + (Math.random() - 0.5) * amplitude));
}
function snapshot() {
  cpu = walk(cpu, 12);
  // Capped so `free` below stays positive: past 79 % the used/cache/buffers/free bar has no free
  // segment, which system.spec.ts met when a long run walked this far (2026-11-05, 3 of 4 segments).
  memPercent = Math.min(75, walk(memPercent, 2));
  perCore = perCore.map((v) => walk(v, 25));
  netSent += Math.round(Math.random() * 2 * 1024 ** 2);
  netRecv += Math.round(Math.random() * 6 * 1024 ** 2);
  const total = 32 * 1024 ** 3;
  const used = Math.round((total * memPercent) / 100);
  const cached = Math.round(total * 0.18);
  const buffers = Math.round(total * 0.03);
  const swapTotal = 4 * 1024 ** 3;
  const swapUsed = Math.round(swapTotal * 0.12);
  return {
    ts: Date.now() / 1000,
    cpu_percent: Number(cpu.toFixed(1)),
    cpu_count: CPU_COUNT,
    cpu_per_core: perCore.map((v) => Number(v.toFixed(1))),
    load_avg: [1.42, 1.1, 0.98],
    uptime_s: 3 * 86400 + 4 * 3600 + 12 * 60,
    mem: {
      total,
      available: total - used,
      used,
      percent: Number(memPercent.toFixed(1)),
      free: total - used - cached - buffers,
      cached,
      buffers,
    },
    swap: { total: swapTotal, used: swapUsed, free: swapTotal - swapUsed, percent: 12 },
    disk: { total: 1000 * 1024 ** 3, free: 412 * 1024 ** 3, percent: 58.8, path: "/mnt/example" },
    disk_docker: { total: 500 * 1024 ** 3, free: 88 * 1024 ** 3, percent: 82.4, path: "/var/lib/docker" },
    own: { pid: 41, cpu_percent: 3.2, rss: 210 * 1024 ** 2 },
    kernels: 1,
    net: { bytes_sent: netSent, bytes_recv: netRecv },
    containers: siblingContainers,
    docker: {
      reachable: true,
      latency_ms: 3.4,
      version: "27.3.1",
      api_version: "1.47",
      error: "",
      df: {
        images_size: 61 * 1024 ** 3,
        images_count: 7,
        images_reclaimable: 24 * 1024 ** 3,
        containers_size: 812 * 1024 ** 2,
        containers_count: 3,
        volumes_size: 9 * 1024 ** 3,
        volumes_count: 4,
        volumes_reclaimable: 2 * 1024 ** 3,
        build_cache_size: 3 * 1024 ** 3,
      },
      own: {
        id: "e086e5826ed6",
        name: "ti-toolbox-tit-1",
        image: "idossha/ti-toolbox:3.0.0",
        image_id: "sha256:9c1f2a7b4de0",
        state: "running",
        status: "running",
        health: "healthy",
        started_at: "2026-09-04T08:12:44.113Z",
        restarts: 0,
        cpu_limit: 8,
        mem_limit: 24 * 1024 ** 3,
        mounts: [
          { source: "/Users/example/projects/000", destination: "/mnt/example", mode: "rw" },
          { source: "/var/run/docker.sock", destination: "/var/run/docker.sock", mode: "rw" },
        ],
      },
      containers: siblingContainers,
      images: [
        { repo_tag: "idossha/ti-toolbox:3.0.0", size: 19 * 1024 ** 3 },
        { repo_tag: "pennlinc/qsiprep:0.22.0", size: 14 * 1024 ** 3 },
        { repo_tag: "pennlinc/qsirecon:0.23.2", size: 12 * 1024 ** 3 },
        { repo_tag: "nipreps/mriqc:24.0.2", size: 9 * 1024 ** 3 },
      ],
      warnings: ["24 GB of unused images — `docker image prune` would reclaim it"],
    },
    // Equal to what is sent: the table shows everything, so its header prints a plain count
    // rather than "N of M". A real server truncates only past PROCESS_LIMIT (64).
    process_total: processes.length,
    processes: processes.map((p) => ({
      ...p,
      cpu_percent: Number((Math.random() * 100).toFixed(1)),
      rss: Math.round(p.rss),
      mem_percent: Number(((p.rss / (32 * 1024 ** 3)) * 100).toFixed(1)),
    })),
  };
}

// ------------------------------------------------------------------------------- tiny CSV I/O
function parseCsv(raw) {
  const lines = raw.replace(/\r\n/g, "\n").trim().split("\n");
  const columns = lines[0].split(",");
  const rows = lines.slice(1).map((line) =>
    line.split(",").map((cell) => {
      if (cell === "true") return true;
      if (cell === "false") return false;
      if (cell !== "" && !Number.isNaN(Number(cell))) return Number(cell);
      return cell;
    }),
  );
  return { columns, rows };
}
const analysisSummaryCsv = parseCsv(readFileSync(fixturePath("analysis_summary.csv"), "utf8"));

// ---------------------------------------------------------------------------- jailed file access
// "Jailed to the project directory": a requested path must live under PROJECT_ROOT with no `..`.
const EXT_FALLBACK = {
  ".png": { file: fixturePath("artifacts", "sample.png"), contentType: "image/png" },
  ".csv": { file: fixturePath("artifacts", "sample.csv"), contentType: "text/csv; charset=utf-8" },
  ".pdf": { file: fixturePath("artifacts", "sample.pdf"), contentType: "application/pdf" },
  ".json": { file: fixturePath("artifacts", "sample.json"), contentType: "application/json" },
  ".txt": { file: fixturePath("artifacts", "sample.txt"), contentType: "text/plain; charset=utf-8" },
  ".log": { file: fixturePath("artifacts", "sample.log"), contentType: "text/plain; charset=utf-8" },
};
/** Explicit virtual-path -> local-fixture-file registry, populated as catalog fixtures load. */
const artifactRegistry = new Map();
function registerArtifact(virtualPath, file, contentType) {
  if (virtualPath) artifactRegistry.set(virtualPath, { file, contentType });
}
for (const list of Object.values(simulationFigures)) {
  for (const f of list) registerArtifact(f.path, fixturePath("artifacts", "sample.png"), "image/png");
}
for (const { renders } of Object.values(simulationNetworks)) {
  for (const r of renders) registerArtifact(r.path, fixturePath("artifacts", "sample.png"), "image/png");
}
for (const a of groupStatsDetail.artifacts) {
  if (a.kind === "pdf") registerArtifact(a.path, fixturePath("artifacts", "sample.pdf"), "application/pdf");
  if (a.kind === "text") registerArtifact(a.path, fixturePath("artifacts", "sample.txt"), "text/plain; charset=utf-8");
  if (a.kind === "log") registerArtifact(a.path, fixturePath("artifacts", "sample.log"), "text/plain; charset=utf-8");
}
for (const subject of Object.keys(analyses)) {
  for (const sim of Object.keys(analyses[subject])) {
    for (const a of analyses[subject][sim]) {
      registerArtifact(a.csv, fixturePath("analysis_summary.csv"), "text/csv; charset=utf-8");
      registerArtifact(a.json, fixturePath("artifacts", "sample.json"), "application/json");
      if (a.pdf) registerArtifact(a.pdf, fixturePath("artifacts", "sample.pdf"), "application/pdf");
    }
  }
}
for (const subject of Object.keys(flexRuns)) {
  for (const run of flexRuns[subject]) {
    for (const a of run.artifacts ?? []) {
      registerArtifact(a.path, fixturePath("artifacts", a.kind === "image" ? "sample.png" : "sample.json"), a.kind === "image" ? "image/png" : "application/json");
    }
  }
}
for (const subject of Object.keys(exRuns)) {
  for (const kind of ["ex", "mex"]) {
    for (const run of exRuns[subject]?.[kind] ?? []) {
      for (const a of run.artifacts ?? []) {
        registerArtifact(a.path, fixturePath("artifacts", a.kind === "image" ? "sample.png" : "sample.csv"), a.kind === "image" ? "image/png" : "text/csv; charset=utf-8");
      }
    }
  }
}
/**
 * The run manifests the Results preview reads through `GET /api/files/text` (program U14): a
 * simulation's `documentation/config.json`, a flex run's `summary.txt` and
 * `electrode_positions.json`, an ex/mEx run's `run_config.json`. These are the real files from the
 * maintainer's Dataset 000 (`tests/fixtures/preview/`, paths rewritten to this mock's own project
 * root), so the page is exercised against the shapes it will meet, not against invented ones.
 */
for (const subject of Object.keys(simulations)) {
  for (const sim of simulations[subject]) {
    registerArtifact(`${sim.path}/documentation/config.json`, fixturePath("preview", "simulation_config.json"), "application/json");
  }
}
for (const subject of Object.keys(flexRuns)) {
  for (const run of flexRuns[subject]) {
    registerArtifact(`${run.path}/summary.txt`, fixturePath("preview", "flex_summary.txt"), "text/plain; charset=utf-8");
    registerArtifact(`${run.path}/electrode_positions.json`, fixturePath("preview", "electrode_positions.json"), "application/json");
  }
}
for (const subject of Object.keys(exRuns)) {
  for (const kind of ["ex", "mex"]) {
    for (const run of exRuns[subject]?.[kind] ?? []) {
      registerArtifact(`${run.path}/run_config.json`, fixturePath("preview", "ex_run_config.json"), "application/json");
    }
  }
}

/** `GET /api/catalog/tissue-analysis` for a subject `subjects.json` lists (`tit/catalog.py::tissue_analysis`). */
function tissueAnalysisFor(id) {
  const path = `${PROJECT_ROOT}/derivatives/ti-toolbox/tissue_analysis/sub-${id}`;
  if (id !== "ernie") return { path, record: null, figure: null, thickness_map: null, table: null, legacy_figures: [] };
  return {
    path,
    record: tissueRecord,
    figure: `${path}/${tissueRecord.files.figure}`,
    thickness_map: `${path}/${tissueRecord.files.thickness_map}`,
    table: `${path}/${tissueRecord.files.table}`,
    legacy_figures: [],
  };
}
registerArtifact(`${tissueAnalysisFor("ernie").path}/tissue_analysis.json`, fixturePath("tissue_analysis.json"), "application/json");
registerArtifact(tissueAnalysisFor("ernie").table, fixturePath("tissue_analysis.csv"), "text/csv");

// reports.json and the pages under fixtures/reports/ are generated by dev/regen_mock_reports.py:
// the real generators' HTML, listed by the real `tit.catalog.reports`. An id is `<sid>/<stem>`
// (`tit.catalog.find_report_path`), so its page is `fixtures/reports/<sid>/<stem>.html`.
const REPORT_HTML = {};
for (const subject of Object.keys(reports)) {
  for (const r of reports[subject]) {
    REPORT_HTML[r.id] = fixturePath("reports", `${r.id}.html`);
    registerArtifact(r.path, REPORT_HTML[r.id], "text/html; charset=utf-8");
  }
}
// tit/server/routes/files.py::REPORT_CSP, byte for byte (contract.test.ts reads it from that source).
const REPORT_CSP =
  "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:; sandbox allow-scripts";

function resolveJailed(rawPath) {
  if (typeof rawPath !== "string" || !rawPath) return { notFound: true };
  const normalized = normalize(rawPath).replace(/\\/g, "/");
  if (normalized.includes("..") || !(normalized === PROJECT_ROOT || normalized.startsWith(`${PROJECT_ROOT}/`))) {
    return { jailed: true };
  }
  const explicit = artifactRegistry.get(rawPath) ?? artifactRegistry.get(normalized);
  if (explicit) return explicit;
  const fallback = EXT_FALLBACK[extname(normalized).toLowerCase()];
  if (fallback) return fallback;
  return { notFound: true };
}
function tailLines(str, tail) {
  if (!tail) return str;
  const lines = str.replace(/\r\n/g, "\n").split("\n");
  return lines.slice(Math.max(0, lines.length - tail)).join("\n");
}

// ---------------------------------------------------------------------------- catalog handlers
function subjectDetail(id) {
  const base = subjects.subjects.find((s) => s.id === id);
  const extra = subjectDetails[id];
  if (!base || !extra) return null;
  // A warped cap is a file in the subject's eeg_positions, so it is one of its nets, as on the real
  // server (`tit/catalog.py::subject_detail` lists `pm.list_eeg_caps`). The launch reset clears it.
  const warped = [...(capsWarped.get(id) ?? [])].filter((name) => !extra.eeg_nets.map(capFileName).includes(name));
  return { ...base, ...extra, eeg_nets: [...extra.eeg_nets, ...warped] };
}
function montagesResponse() {
  const nets = {};
  for (const [net, data] of Object.entries(montages)) {
    nets[net] = { uni_polar: data.uni_polar_montages ?? {}, multi_polar: data.multi_polar_montages ?? {} };
  }
  return { nets };
}
const MONTAGE_KIND_KEY = { uni_polar: "uni_polar_montages", multi_polar: "multi_polar_montages" };
function electrodesFor(net) {
  const n = NET_SIZES[String(net).replace(/\.csv$/, "")] ?? 128;
  return Array.from({ length: n }, (_, i) => `E${i + 1}`);
}
function regionsFor(atlasId, hemi) {
  const entry = atlasRegions[atlasId];
  if (!entry) return null;
  // Cortical (per-hemisphere .annot) atlases: id is that hemisphere's own label index, hemi is
  // "lh"/"rh". Subcortical/volumetric atlases ("both"): id is the voxel label value, hemi is null.
  if (entry.both) return entry.both.map((r) => ({ id: r.id, name: r.name, hemi: null }));
  const hemis = hemi && hemi !== "both" ? [hemi] : ["lh", "rh"];
  const out = [];
  for (const h of hemis) {
    for (const r of entry[h] ?? []) out.push({ id: r.id, name: r.name, hemi: h });
  }
  return out;
}

// -------------------------------------------------------------------------- validate / plan
const PER_SUBJECT_KINDS = new Set(["pre", "sim", "flex", "flex_adaptive", "flex_multi_threshold", "ex", "mex", "leadfield", "analyzer", "source", "blender", "tract"]);
function validateConfig(kind, config) {
  const cfg = config && typeof config === "object" ? config : {};
  const errors = [];
  if (kind === "analyzer" && cfg.mode === "group") {
    // AnalyzerConfig.mode="group" runs run_group_analysis over subject_ids, not subject_id.
    if (!(Array.isArray(cfg.subject_ids) && cfg.subject_ids.length)) {
      errors.push({ path: "subject_ids", message: "subject_ids is required in group mode" });
    }
  } else if (PER_SUBJECT_KINDS.has(kind) && !cfg.subject_id) {
    errors.push({ path: "subject_id", message: "subject_id is required" });
  }
  // `leadfield_hdf`, not `eeg_net`: neither `ExConfig` nor `MExConfig` HAS an `eeg_net` field
  // (that is a `FlexConfig` mapping option — tit/opt/config.py), so the rule this replaces refused
  // every valid ex/mEx config. It went unnoticed while the Optimizer only validated flex configs
  // before submitting; the jobs table validates one config per kind, which is what found it.
  if ((kind === "ex" || kind === "mex") && !cfg.leadfield_hdf) {
    errors.push({ path: "leadfield_hdf", message: "leadfield_hdf is required" });
  }
  if ((kind === "flex" || kind === "flex_adaptive" || kind === "flex_multi_threshold") && !cfg.roi) {
    errors.push({ path: "roi", message: "roi is required" });
  }
  if (kind === "sim" && !(Array.isArray(cfg.montages) && cfg.montages.length)) {
    errors.push({ path: "montages", message: "at least one montage is required" });
  }
  for (const s of (kind === "tract" && cfg.assess?.selections) || []) {
    if ((s.kind ?? "all") !== "all" && takesWholeName(s.name)) errors.push({ path: "assess.selections", message: wholeNameRefusal(s.name) });
  }
  return { ok: errors.length === 0, errors };
}
/**
 * The folder an analyzer run of `cfg` writes for one subject: `tit.server.routes.plan._analysis_dir`,
 * i.e. `PathManager.analysis_output_dir` -- `Simulations/<sim>/Analyses/<Mesh|Voxel>/<roi><variant>`
 * (tit/paths.py). AnalyzerConfig has no run name: the ROI, field and tissue name the folder.
 * `fixtures/contracts/analyzer_plans.json` (the real route's answers, `dev/make_contract_fixtures.py`)
 * holds this to the real grammar through `contract.test.ts`, and `fixtures/analyses.json` is the
 * real catalog listing of the folders it names, so this plan and this mock's catalog agree.
 */
const NAME_UNSAFE = /[^A-Za-z0-9._ -]+/g; // tit/paths.py _NAME_UNSAFE
const md5 = (text) => createHash("md5").update(text).digest("hex");
/** Python's `f"{x:.2f}"`: an exact binary tie (an odd multiple of 1/8) rounds to even, where
 *  `toFixed` rounds it away from zero (0.125 -> "0.12", not "0.13"). */
function pyFixed2(x) {
  if (!(Number.isInteger(x * 8) && !Number.isInteger(x * 4))) return x.toFixed(2);
  const down = Math.floor(Math.abs(x) * 100);
  return `${x < 0 ? "-" : ""}${((down % 2 === 0 ? down : down + 1) / 100).toFixed(2)}`;
}
/** Python's `str(float(r))` for an ordinary radius: 5 -> "5.0", 7.5 -> "7.5". */
const pyFloat = (r) => (Number.isInteger(r) ? r.toFixed(1) : String(r));
/** `PathManager._atlas_name_clean`. */
function atlasNameClean(atlas) {
  let s = String(atlas || "unknown_atlas").split("/").pop();
  const ext = [".nii.gz", ".nii", ".mgz"].find((e) => s.endsWith(e));
  if (ext) s = s.slice(0, -ext.length);
  return s.replaceAll("+", "_").replaceAll(".", "_");
}
/** `tit.analyzer.masks.analysis_region_key`: the requested names, each once, joined by `+`. */
function analysisRegionKey(region) {
  const names = (Array.isArray(region) ? region : [region]).filter((r) => r !== null && r !== undefined && String(r) !== "").map(String);
  return [...new Set(names)].join("+");
}
/** `PathManager.cortical_analysis_name`. */
function corticalAnalysisName(region, atlas) {
  const atlasClean = atlasNameClean(atlas);
  if (!region) return `whole_head_${atlasClean}`;
  const value = region.trim();
  const h = md5(value).slice(0, 8);
  if (value.includes("+")) return `cortical_${value.split("+").length}regions_${atlasClean}_${h}`;
  const safe = value.replace(NAME_UNSAFE, "_");
  return safe !== value ? `cortical_${safe}_${atlasClean}_${h}` : `cortical_${value}_${atlasClean}`;
}
/** `PathManager.analysis_variant_suffix`: another field, and in voxel space another tissue. */
function analysisVariantSuffix(space, field, tissue) {
  const parts = [];
  if (field && field !== "TI_max" && field !== "mTI_max") parts.push(String(field));
  const t = String(tissue || "GM").trim().toUpperCase();
  if (String(space).toLowerCase() === "voxel" && t !== "GM") parts.push(t === "BOTH" ? "both" : t);
  return parts.map((p) => `_${p}`).join("");
}
/** `_plan_group_network`: each subject's tract/ folder, then the group's own (subject ""). */
const isGroupNetwork = (kind, cfg) => kind === "analyzer" && cfg?.analysis_type === "network";
function groupNetworkDir(cfg, job) {
  job ??= {};
  return cfg.output_dir ?? (job.groupDir ??= `${PROJECT_ROOT}/derivatives/ti-toolbox/group_analysis/${cfg.simulation}_network_${cfg.network?.name}_${networkStamp()}`);
}
function groupNetworkFiles(cfg, job) {
  const dir = groupNetworkDir(cfg, job);
  return [
    { path: `${dir}/group_summary.csv`, kind: "csv", label: "group summary" },
    { path: `${dir}/group_connections.csv`, kind: "csv", label: "group connections" },
    { path: `${dir}/group_comparison.pdf`, kind: "pdf", label: "group comparison" },
  ];
}
function analyzerOutputDir(subject, cfg) {
  if (isGroupNetwork("analyzer", cfg)) return subject ? `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}/Simulations/${cfg.simulation}/tract` : groupNetworkDir(cfg);
  // A single-subject run with an output folder writes there; a group run never hands it down.
  if (cfg.output_dir && cfg.mode !== "group") return cfg.output_dir;
  const space = cfg.space ?? "mesh";
  const coordSpace = cfg.coordinate_space ?? "subject";
  const type = cfg.analysis_type ?? "spherical"; // AnalyzerConfig's default
  let name;
  if (type === "spherical") {
    // No centre or radius: AnalyzerConfig refuses the config (the real route answers 422), so
    // there is no folder to name.
    if (!Array.isArray(cfg.center) || cfg.center.length !== 3 || cfg.radius == null) return "";
    const [x, y, z] = cfg.center;
    name = `sphere_x${pyFixed2(x)}_y${pyFixed2(y)}_z${pyFixed2(z)}_r${pyFloat(cfg.radius)}${String(coordSpace).toUpperCase() === "MNI" ? "_MNI" : "_subject"}`;
  } else if (type === "mask") {
    if (!cfg.mask_path) return "";
    // `mask_region_name`: a mask belongs to no atlas.
    const stem = String(cfg.mask_path).split("/").pop().replace(/\.gz$/, "").replace(/\.nii$/, "");
    const digest = createHash("sha256").update(`${cfg.mask_path}:${coordSpace}`).digest("hex").slice(0, 10);
    name = `mask_${stem}_${coordSpace}_${digest}`.replace(NAME_UNSAFE, "_");
  } else {
    name = corticalAnalysisName(analysisRegionKey(cfg.region), cfg.atlas);
    if (type === "subcortical") name = `sub${name}`;
  }
  const sim = [`${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}/Simulations`, cfg.simulation].filter(Boolean).join("/");
  return `${sim}/Analyses/${String(space).toLowerCase() === "mesh" ? "Mesh" : "Voxel"}/${name}${analysisVariantSuffix(space, cfg.field, cfg.tissue_type)}`;
}
function outputDirFor(kind, subject, config) {
  const base = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}`;
  const cfg = config && typeof config === "object" ? config : {};
  const name = cfg.name || cfg.run_name || "NewRun";
  switch (kind) {
    case "pre":
      return `${base}/m2m_${subject}`;
    // B3/FXU1: `buildSimulationConfig` cannot set `name`/`run_name` (SimulationConfig is
    // `additionalProperties: false`), so every montage would plan into one "NewRun" column and the
    // Simulator's matrix would have a single column instead of one per montage (DESIGN.md §4.5).
    case "sim":
      return `${base}/Simulations/${(cfg.montages && cfg.montages[0] && (cfg.montages[0].name || cfg.montages[0].id)) || name}`;
    case "flex":
    case "flex_adaptive":
    case "flex_multi_threshold":
      return cfg.output_folder || `${base}/flex-search/${name}`;
    case "ex":
      return `${base}/ex-search/${name}`;
    case "mex":
      return `${base}/m-ex-search/${name}`; // PathManager.m_ex_search
    case "leadfield":
      return `${base}/leadfields/${cfg.eeg_net || "GSN-HydroCel-185"}`;
    case "analyzer":
      return analyzerOutputDir(subject, cfg);
    // The group kinds and the four export modes plan exactly where the real
    // `tit/server/routes/plan.py` does: `tests/fixtures/plan_output_dirs.json` (written from the
    // real route by `dev/gen_plan_output_dirs.py`) holds both to one table, through
    // `tests/mock-server/plan-output-dirs.test.ts`.
    case "stats":
      return `${PROJECT_ROOT}/derivatives/ti-toolbox/stats/${statsTypeDir(cfg)}/${cfg.analysis_name}`;
    case "source":
      return `${base}/forward`;
    case "tract":
      return isTractAssess(cfg) ? `${base}/Simulations/${cfg.assess.simulations?.[0]}/tract` : `${base}/tractography`;
    // The 3D visual exporter's four modes are all kind="blender", discriminated by the config's
    // own `_type` -- and each writes somewhere different under visual_exports
    // (tit/blender/*_exporter.py). One "blender/NewRun" for all four would have made the Plan card
    // say the same wrong path for every mode.
    case "blender": {
      // As `_blender_output_dir`: an `output_dir` already on the config always wins; a config
      // without `_type` never gets here (the plan route refuses it, as the real one does);
      // regions and vectors are simulation-scoped, so without a simulation there is no folder
      // to name ("").
      const explicit = String(cfg.output_dir ?? "").trim();
      if (explicit) return explicit;
      const veBase = `${PROJECT_ROOT}/derivatives/ti-toolbox/visual_exports/sub-${subject}`;
      const type = cfg._type;
      if (type === "SubcorticalConfig") return `${veBase}/sub-cortical`;
      if (type === "MontageConfig") return `${veBase}/montage_publication`;
      const sim = String(cfg.simulation_name ?? "").trim();
      if (!sim) return "";
      if (type === "VectorConfig") return `${veBase}/${sim}/vectors`;
      if (type === "TractVisualConfig") return `${veBase}/${sim}/networks/${networkStamp()}`;
      if (type === "RegionConfig") return `${veBase}/${sim}/${String(cfg.format ?? "stl").toLowerCase()}`;
      return "";
    }
    case "nifti_average":
      return `${PROJECT_ROOT}/derivatives/ti-toolbox/nifti_average/${cfg.output_name}`;
    case "nilearn":
      // NilearnConfig.subdir_name defaults to "nilearn_visuals" (tit/plotting/nilearn/config.py).
      return `${PROJECT_ROOT}/derivatives/ti-toolbox/nilearn_visuals/${cfg.subdir_name ?? "nilearn_visuals"}`;
    default:
      return `${base}/${kind}/${name}`;
  }
}
/** `stats` is one kind for two classes; without a `_type` the server builds GroupComparisonConfig. */
/** `_plan_tract`: an assess-only job plans `Simulations/<sim>/tract` and replaces only its bundles. */
/** `tit.tract.config.Selection`: `all` in any case is the whole tractogram's name. */
const takesWholeName = (name) => String(name).toLowerCase() === "all";
const wholeNameRefusal = (name) => `Selection name '${name}' is the whole tractogram's: choose another`;
function isTractAssess(cfg) {
  return Array.isArray(cfg?.stages) && cfg.stages.includes("assess") && !!cfg.assess;
}
/** No selection, or one of kind "all": the whole tractogram is measured, which alone writes `edges.json`. */
function assessesWhole(cfg) {
  const selections = cfg.assess?.selections ?? [{ kind: "all" }];
  return !cfg.assess?.own_network && (selections.length === 0 || selections.some((s) => (s.kind ?? "all") === "all"));
}
function assessReplaces(subject, cfg) {
  const key = `${subject}/${cfg.assess?.simulations?.[0]}`;
  const outputs = simulationNetworks[key];
  if (cfg.assess?.own_network) return !!outputs?.own_assessed?.includes(cfg.assess.own_network);
  const names = (cfg.assess?.selections ?? [{ name: "all" }]).map((s) => s.name);
  // An out-of-date `edges.json` is on disk all the same.
  return !!outputs && (names.some((name) => outputs.networks.includes(name)) || (assessesWhole(cfg) && (outputs.has_edges || tractOutdated.has(key))));
}
/** `tit.tract.group.needs_replacing`: an up-to-date network of this definition is read as it is. */
function networkNeedsReplacing(subject, cfg) {
  const outputs = simulationNetworks[`${subject}/${cfg.simulation}`];
  const { name, preset, include_opposite, regions_from, regions_to = [], min_streamlines = 1, pairs: picked } = cfg.network ?? {};
  if (!outputs?.networks.includes(name)) return false;
  const known = TRACT_PRESETS.find((p) => p.id === preset);
  const joins = (a, b) => regions_from.includes(a) && (!regions_to.length || regions_to.includes(b));
  const wanted = known
    ? [...known.pairs, ...(include_opposite ? known.opposite_pairs : [])]
    : regions_from?.length
      ? TRACT_EDGES.filter((e) => joins(e.region_a, e.region_b) || joins(e.region_b, e.region_a)).map((e) => [e.region_a, e.region_b])
      : (picked ?? []);
  const key = (pairs) => pairs.filter(([a, b]) => tractEdge(a, b)?.n >= min_streamlines).map((p) => [...p].sort().join("|")).sort().join();
  const held = outputs.assessed.find((a) => a.name === name && a.current);
  return !held || key(held.pairs) !== key(wanted);
}
/** `tit.blender.tract_publication.network_output_dir`: the time now, as an ex-search run's folder is named. */
function networkStamp(now = new Date()) {
  const two = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}${two(now.getMonth() + 1)}${two(now.getDate())}_${two(now.getHours())}${two(now.getMinutes())}${two(now.getSeconds())}`;
}
/** `resolve_network_setup`'s answer in the shape the Plan reads, from the mock's own edge counts. */
function mockNetworkSetup(cfg) {
  const selection = cfg.selection;
  const n = selection.pairs.reduce((sum, [a, b]) => sum + (tractEdge(a, b)?.n ?? 0), 0);
  const overrides = cfg.overrides ?? {};
  const preset = TRACT_PRESETS.find((p) => p.id === cfg.preset);
  const held = preset?.same_side && !preset.opposite_pairs.some(([a, b]) => selection.pairs.some((p) => p.includes(a) && p.includes(b)));
  return {
    values: { highlight_regions: selection.regions, lateral_side: -1, max_streamlines: 8000, tube_radius_mm: 0.09, vmax_v_per_m: null, iso_shell_percentile: 95, ...overrides },
    reasons: { lateral_side: "The left side holds more of its ends." },
    overridden: Object.keys(overrides).sort(),
    n_streamlines: n,
    n_drawn: n,
    opposite_removed: held ? { n_kept: preset.n_streamlines, n_with_opposite: preset.n_streamlines + preset.n_opposite, n_removed: preset.n_opposite, right_thalamus_to_left_cortex: preset.right_thalamus_to_left_cortex, left_thalamus_to_right_cortex: preset.left_thalamus_to_right_cortex } : null,
  };
}
function statsTypeDir(cfg) {
  return cfg._type === "CorrelationConfig" ? "correlation" : "group_comparison";
}
/** Kinds planned once for the whole project (`subject: ""`), like the real `_plan_stats`. */
const PROJECT_LEVEL_KINDS = new Set(["stats", "nifti_average", "nilearn"]);
/** Kinds whose real plan sets `will_overwrite = exists`: their runners replace the folder, so the
 *  submit route answers 409 without an explicit overwrite (`tit/server/overwrite_policy.py`).
 *  In this mock only a stats or nilearn run (the group catalog fixture lists them), an analysis
 *  (the analyses fixture lists them) or a tract assess (`simulation_networks.json`) can exist; it has
 *  no nifti_average run and no export folder, so those two kinds never plan an overwrite. */
const REPLACES_WHEN_EXISTS_KINDS = new Set(["stats", "nifti_average", "nilearn", "blender", "analyzer", "tract"]);
function existsForFixture(kind, subject, config) {
  const cfg = config && typeof config === "object" ? config : {};
  // The group catalog fixture is this mock's project: a stats run exists when the catalog lists its
  // analysis_name under its type, a nilearn folder when it lists its subdir_name.
  if (kind === "stats") return (groupCatalog.stats ?? []).some((s) => s.name === cfg.analysis_name && s.type === statsTypeDir(cfg));
  if (kind === "nilearn") return (groupCatalog.nilearn ?? []).some((s) => s.name === (cfg.subdir_name ?? "nilearn_visuals"));
  if (kind === "analyzer") {
    if (isGroupNetwork(kind, cfg)) return networkNeedsReplacing(subject, cfg);
    // The catalog fixture is this mock's project: the folder exists when it lists an analysis there.
    const dir = analyzerOutputDir(subject, cfg);
    return !!dir && Object.values(analyses[subject] ?? {}).some((list) => list.some((a) => dirname(a.csv) === dir));
  }
  // One leadfield per subject and net: the catalog fixture says which exist.
  if (kind === "leadfield") return (leadfields[subject] ?? []).some((l) => l.net === cfg.eeg_net && l.exists);
  // `_plan_tract`: the files an assess writes, not the `tract/` folder every network shares.
  if (kind === "tract") return isTractAssess(cfg) && assessReplaces(subject, cfg);
  // `_plan_blender`: each tract render has a folder of its own.
  if (kind === "blender" && cfg._type === "TractVisualConfig") return false;
  const name = cfg.name || cfg.run_name;
  if (!name) return false;
  if (kind === "sim") return (simulations[subject] ?? []).some((s) => s.name === name);
  if (kind === "flex" || kind === "flex_adaptive" || kind === "flex_multi_threshold") return (flexRuns[subject] ?? []).some((r) => r.name === name);
  if (kind === "ex") return (exRuns[subject]?.ex ?? []).some((r) => r.run_name === name);
  if (kind === "mex") return (exRuns[subject]?.mex ?? []).some((r) => r.run_name === name);
  return false;
}
const COST_TABLE = {
  pre: { cpus: 4, mem_gb: 16 },
  sim: { cpus: 4, mem_gb: 8 },
  flex: { cpus: 8, mem_gb: 16 },
  flex_adaptive: { cpus: 8, mem_gb: 16 },
  flex_multi_threshold: { cpus: 8, mem_gb: 16 },
  ex: { cpus: 8, mem_gb: 12 },
  mex: { cpus: 12, mem_gb: 16 },
  leadfield: { cpus: 8, mem_gb: 24 },
  analyzer: { cpus: 2, mem_gb: 4 },
  stats: { cpus: 4, mem_gb: 8 },
  source: { cpus: 2, mem_gb: 6 },
  tract: { cpus: 8, mem_gb: 16 },
  blender: { cpus: 1, mem_gb: 4 },
  nifti_average: { cpus: 2, mem_gb: 6 },
  nilearn: { cpus: 2, mem_gb: 6 },
};
/** The machine the mock claims to be: 12 emulated cores, like the maintainer's dev container. */
const MOCK_SYSTEM = { cpus: 12, emulated: true, factor: 3.0 };
/** A small mirror of `tit/jobs/eta.py`'s model — enough that the numbers MOVE with the inputs the
 *  real one reads (electrodes in the cap, pairs, subjects), which is what the specs assert. */
function etaFor(kind, n, cfg) {
  const count = Math.max(1, n);
  const config = cfg && typeof cfg === "object" ? cfg : {};
  if (kind === "leadfield") {
    const net = String(config.eeg_net ?? "").replace(/\.csv$/, "");
    const electrodes = NET_SIZES[net];
    if (!electrodes) return null;
    return Math.round((2.0 + 0.276 * electrodes) * 10) / 10;
  }
  if (kind === "sim") {
    const montages = Array.isArray(config.montages) ? config.montages : [];
    const pairs = montages.reduce((t, m) => t + (Array.isArray(m?.electrode_pairs) ? m.electrode_pairs.length : 2), 0) || 2;
    return Math.round((2.2 + 1.7 * pairs) * count * 10) / 10;
  }
  if (kind === "ex" || kind === "mex") return 14.0 * count;
  if (kind === "flex" || kind === "flex_adaptive" || kind === "flex_multi_threshold") return 25.0 * count;
  if (kind === "pre") return 50.0 * count;
  return null;
}
function costFor(kind, n, cfg) {
  const base = COST_TABLE[kind] ?? { cpus: 2, mem_gb: 4 };
  const count = Math.max(1, n);
  return {
    cpus: base.cpus * count,
    mem_gb: base.mem_gb * Math.max(1, Math.ceil(count / 2)),
    eta_minutes: etaFor(kind, count, cfg),
    system: MOCK_SYSTEM,
  };
}
/** Resolve one MontageSources entry (flex run pick or freehand stim-config) against the fixtures,
 * one output row per (subject, source) pair -- matches PlanResolved.montages's contract note. */
function resolveMontageSources(montageSources, ids) {
  const ms = montageSources && typeof montageSources === "object" ? montageSources : {};
  const resolved = [];
  for (const src of ms.flex ?? []) {
    for (const subject of src.subject ? [src.subject] : ids) {
      const run = (flexRuns[subject] ?? []).find((r) => r.name === src.run);
      resolved.push({
        source: "flex",
        subject,
        run: src.run,
        electrode_type: src.electrode_type ?? null,
        eeg_net: src.eeg_net ?? run?.manifest?.eeg_net ?? null,
        electrodes: run?.manifest?.electrodes ?? null,
        found: !!run,
      });
    }
  }
  for (const src of ms.freehand ?? []) {
    for (const subject of src.subject ? [src.subject] : ids) {
      const entry = (freehand[subject] ?? []).find((f) => f.name === src.name);
      resolved.push({
        source: "freehand",
        subject,
        name: src.name,
        type: entry?.type ?? null,
        electrode_positions: entry?.electrode_positions ?? null,
        found: !!entry,
      });
    }
  }
  return resolved;
}
function resolvedFor(kind, config, montageSources, ids) {
  const cfg = config && typeof config === "object" ? config : {};
  if (kind === "blender" && cfg._type === "TractVisualConfig") {
    const metric = cfg.metric ?? "ti_along";
    return {
      planned_outputs: [...[metric, ...(cfg.extra_metrics ?? [])].flatMap((colour) => [...(cfg.stills === false ? [] : [`${colour}.png`]), ...(cfg.turntable ? [`${colour}_turntable.mp4`] : [])]), ...(cfg.export_blend ? ["network.blend"] : [])],
      ...(cfg.export_blend ? { blend_size_mb: 40 } : {}),
      ...(cfg.selection ? { network_setup: mockNetworkSetup(cfg) } : {}),
    };
  }
  if (kind === "sim") {
    const montages = [...(Array.isArray(cfg.montages) ? cfg.montages : []), ...resolveMontageSources(montageSources, ids)];
    return montages.length ? { montages } : null;
  }
  if (["flex", "flex_adaptive", "flex_multi_threshold"].includes(kind)) {
    return { montages: Array.isArray(cfg.montages) && cfg.montages.length ? cfg.montages : [{ source: "flex", note: "resolved at run time from the flex-search DE result" }] };
  }
  if (kind === "ex") return { search_space: exSearchSpace(cfg) };
  if (kind === "mex") return { search_space: { n_combinations: distinctTuples(cfg.electrodes ?? {}, MEX_KEYS) } };
  return null;
}
// ---- the runner's search-space count, as `_plan_ex` / `_plan_mex` answer it -------------------
// Ports of `tit.opt.ex.logic` (generate_current_ratios, count_combinations) and
// `tit.opt.mex.logic.count_multipolar_combinations` (bucket mode). Held to the brute-force table
// `tests/fixtures/ex_search_counts.json` by `tests/mock-server/plan-output-dirs.test.ts`, so a
// mock e2e asserting a count asserts the real one. ExConfig defaults: 2.0 mA, 0.5 mA step. The
// mock has no leadfield positions, so `min_electrode_distance` is never applied to the count.
const EX_KEYS = ["e1_plus", "e1_minus", "e2_plus", "e2_minus"];
const MEX_KEYS = [...EX_KEYS, "e3_plus", "e3_minus", "e4_plus", "e4_minus"];
function exSearchSpace(cfg) {
  const total = Number(cfg.total_current ?? 2.0);
  const step = Number(cfg.current_step ?? 0.5);
  // No channel limit is the single balanced split (generate_current_ratios), its own mirror.
  const limit = cfg.channel_limit ?? null;
  const splits = limit === null ? (total > 0 && step > 0 ? 1 : 0) : exCurrentSplits(total, step, limit);
  const electrodes = cfg.electrodes ?? {};
  const first = Math.min(limit ?? 0, total - step);
  const last = first - (splits - 1) * step;
  const mirror = splits === 0 || limit === null || Math.abs(last - (total - first)) <= 1e-9;
  let montages;
  if (electrodes._type === "PoolElectrodes") {
    // A physical montage: 4 distinct electrodes split into two pairs 3 ways (TI ignores channel
    // polarity), in both channel orders only when the split list is not its own mirror.
    montages = choose(new Set(electrodes.electrodes ?? []).size, 4) * 3 * (mirror ? 1 : 2);
  } else {
    montages = bucketMontages(electrodes, !mirror);
  }
  return { n_combinations: montages * splits, n_current_ratios: splits, min_electrode_distance_applied: false };
}
/** Splits of `generate_current_ratios`: channel 1 from the limit down by `step`, both in [step, limit]. */
function exCurrentSplits(total, step, limit) {
  if (!(total > 0) || !(step > 0) || !(limit > 0)) return 0;
  const maximum = Math.min(limit, total - step);
  const minimum = Math.max(total - limit, step);
  return Math.max(0, Math.floor((maximum - minimum + step * 0.01) / step) + 1);
}
function choose(n, k) {
  if (n < k) return 0;
  let result = 1;
  for (let i = 0; i < k; i++) result = (result * (n - i)) / (i + 1);
  return Math.round(result);
}
/** One electrode per bucket, all different (`_distinct_product`); a repeated label is one electrode. */
/** Port of `bucketMontages` (renderer `optimizer/cost.ts`): physical montages of the Ex bucket product. */
function bucketMontages(buckets, bothOrders) {
  const pairs = (plus = [], minus = []) => {
    const out = new Set();
    for (const p of plus) for (const m of minus) if (p !== m) out.add([p, m].sort().join("\0"));
    return out;
  };
  const disjoint = (a, b) => {
    const degB = new Map();
    for (const q of b) for (const e of q.split("\0")) degB.set(e, (degB.get(e) ?? 0) + 1);
    let count = a.size * b.size;
    for (const p of a) {
      for (const e of p.split("\0")) count -= degB.get(e) ?? 0;
      if (b.has(p)) count += 1;
    }
    return count;
  };
  const r1 = pairs(buckets.e1_plus, buckets.e1_minus);
  const r2 = pairs(buckets.e2_plus, buckets.e2_minus);
  if (bothOrders) return disjoint(r1, r2);
  const both = new Set([...r1].filter((p) => r2.has(p)));
  return disjoint(r1, r2) - disjoint(both, both) / 2;
}
function distinctTuples(buckets, keys) {
  const where = new Map();
  keys.forEach((key, position) => {
    for (const e of new Set(buckets[key] ?? [])) where.set(e, [...(where.get(e) ?? []), position]);
  });
  let ways = new Map([[0, 1]]);
  for (const positions of where.values()) {
    const next = new Map(ways);
    for (const [mask, count] of ways) {
      for (const position of positions) {
        if (mask & (1 << position)) continue;
        next.set(mask | (1 << position), (next.get(mask | (1 << position)) ?? 0) + count);
      }
    }
    ways = next;
  }
  return ways.get((1 << keys.length) - 1) ?? 0;
}
/** Where each pre-processing stage writes, mirroring `tit/server/routes/plan.py::_pre_stage_output_dir`. */
function preStageOutputDir(tag, subject) {
  const derivs = `${PROJECT_ROOT}/derivatives`;
  switch (tag) {
    case "G1":
      return `${PROJECT_ROOT}/sub-${subject}`;
    case "G2a":
      return `${derivs}/SimNIBS/sub-${subject}/m2m_${subject}`;
    case "G2b":
      return `${derivs}/fastsurfer/sub-${subject}`;
    case "G2c":
      return `${derivs}/freesurfer/sub-${subject}`;
    case "G3":
      return `${derivs}/ti-toolbox/tissue_analysis/sub-${subject}`;
    case "G4":
      return `${derivs}/qsiprep/sub-${subject}`;
    case "G5":
      return `${derivs}/qsirecon/sub-${subject}`;
    case "G6":
      return `${derivs}/SimNIBS/sub-${subject}/dti`;
    case "G7":
      return `${derivs}/SimNIBS/sub-${subject}/tractography`;
    default:
      return `${derivs}/ti-toolbox/reports/sub-${subject}`;
  }
}
/** Which stage outputs the subject fixtures already have — what makes the matrix a mix of chips. */
function preStageExists(tag, subject) {
  const s = (subjects.subjects ?? []).find((x) => x.id === subject);
  if (!s) return false;
  switch (tag) {
    case "G1":
      return !!s.has_raw;
    case "G2a":
      return !!s.has_m2m;
    case "G2b":
      return !!s.has_fastsurfer;
    case "G7":
      // ernie is the subject with a network (`/api/jobs/preflight` below).
      return subject === "ernie";
    default:
      return false;
  }
}

/**
 * What a pre-processing Replace deletes and keeps for one existing stage output (`PlanJob.removes`/
 * `keeps`, project-relative). ernie's T1w has a DICOM source and its T2w does not, so conversion
 * lists one of each; ernie's head model holds user ROIs and a DTI tensor charm did not write, and
 * ernie's tractography lists the files a rerun overwrites.
 */
function preRemovesKeeps(tag, subject) {
  const anat = (scan) => `sub-${subject}/anat/sub-${subject}_${scan}.nii.gz`;
  if (tag === "G1") return subject === "ernie" ? { removes: [{ path: anat("T1w"), contains: [] }], keeps: [anat("T2w")] } : { removes: [], keeps: [anat("T1w")] };
  if (tag === "G2a") {
    const contains = subject === "ernie" ? ["ROIs/ (3 files)", "DTI_coregT1_tensor.nii.gz"] : [];
    return { removes: [{ path: `derivatives/SimNIBS/sub-${subject}/m2m_${subject}`, contains }], keeps: [] };
  }
  if (tag === "G2b") return { removes: [{ path: `derivatives/fastsurfer/sub-${subject}`, contains: [] }], keeps: [] };
  if (tag === "G7") {
    // The files track + network overwrite (tit.tract.config.stage_files), never the folder.
    const names = ["tractogram.trx", "qc.json", "tractogram_acpc.tck", "network.npz", "connectome_count.npz", "network.json"];
    return { removes: names.map((name) => ({ path: `derivatives/SimNIBS/sub-${subject}/tractography/${name}`, contains: [] })), keeps: [] };
  }
  return { removes: [], keeps: [] };
}

/**
 * `resolved.inputs` for kind=pre (tit.bids): one entry per subject and anatomical scan. Plain
 * names by default; `POST /api/__mock/bids {"ambiguous": true}` gives ernie and 101 session/acq
 * variants instead, so the page must ask (101's single T2w lets a filter exclude a subject's only
 * candidate). `bids_filters` is honoured the way pybids queries are: `null` = the entity must be
 * absent. As in the real `_pre_inputs`: only scans a selected step reads are listed, `candidates`
 * ignore the filter, and a filter that selects no single image leaves `selected: null` and adds
 * the reason to `warnings` (200, not an error).
 */
let mockAmbiguousScans = false;
const AMBIGUOUS_SCANS = {
  ernie: { T1w: [{ session: "01", acquisition: "mprage" }, { session: "02", acquisition: "mprage" }, { session: "02" }], T2w: [{ session: "01" }, { session: "02" }] },
  101: { T1w: [{ session: "01", acquisition: "mprage" }, { session: "02" }], T2w: [{ session: "01" }] },
};
function bidsMatches(entities, filter) {
  return Object.entries(filter ?? {}).every(([k, v]) =>
    v === null ? !(k in entities) : Array.isArray(v) ? v.map(String).includes(String(entities[k])) : String(entities[k]) === String(v),
  );
}
function preInputs(cfg, ids, warnings) {
  const readsT1w = cfg.create_m2m || cfg.run_fastsurfer || (cfg.run_freesurfer && cfg.freesurfer_recon_all !== false) || cfg.run_qsiprep || cfg.extract_dti;
  const scans = [readsT1w && "T1w", cfg.create_m2m && "T2w"].filter(Boolean);
  const inputs = [];
  for (const subject of ids) {
    const row = (subjects.subjects ?? []).find((x) => x.id === subject);
    if (!row?.has_raw) continue;
    for (const scan of scans) {
      const variants = (mockAmbiguousScans && AMBIGUOUS_SCANS[subject]?.[scan]) || (scan === "T1w" ? [{}] : []);
      const candidates = variants.map((entities) => {
        const ses = entities.session ? `ses-${entities.session}` : "";
        const name = [`sub-${subject}`, ses, entities.acquisition ? `acq-${entities.acquisition}` : "", scan].filter(Boolean).join("_");
        return { path: [`sub-${subject}`, ses, "anat", `${name}.nii.gz`].filter(Boolean).join("/"), entities };
      });
      const key = scan.toLowerCase();
      const filter = cfg.bids_filters?.[key];
      const matching = filter ? candidates.filter((c) => bidsMatches(c.entities, filter)) : candidates;
      const plain = !filter && matching.find((c) => Object.keys(c.entities).length === 0);
      const selected = plain ? plain.path : matching.length === 1 ? matching[0].path : null;
      // tit.bids.select_anat's two sentences; a filter's failure is news, plain ambiguity the picker's.
      if (filter && !matching.length) warnings.push(`sub-${subject}: no ${scan} image matches bids_filters.${key} ${JSON.stringify(filter)}; the subject has ${candidates.map((c) => c.path).join(", ")}.`);
      else if (filter && !selected) warnings.push(`sub-${subject} has ${matching.length} ${scan} images and none is selected: ${matching.map((c) => c.path).join(", ")}. Choose one with bids_filters.${key}.`);
      inputs.push({ subject, scan, selected, candidates });
    }
  }
  return inputs;
}

function planFor(kind, config, subjectIds, overwrite, montageSources) {
  const cfg = config && typeof config === "object" ? config : {};
  const ids = subjectIds && subjectIds.length ? subjectIds : cfg.subject_id ? [cfg.subject_id] : [];
  // kind=pre is a STAGE dag, not one job per subject: `tit/server/routes/plan.py::_plan_pre`
  // returns one PlanJob per (subject, stage) and appends an aligned `resolved.stages[]` carrying
  // each job's tags. The mock now does the same, so the Plan grid is a real subject x stage matrix
  // here rather than a single `m2m` column (FXU1).
  if (kind === "pre") {
    const stages = planPreprocessingStages(cfg);
    const tags = [];
    const jobsPre = [];
    for (const subject of ids) {
      for (const stage of stages) {
        const output_dir = preStageOutputDir(stage.tag, subject);
        const exists = preStageExists(stage.tag, subject);
        jobsPre.push({ kind, subject, output_dir, exists, will_overwrite: exists && !!overwrite, ...(exists ? preRemovesKeeps(stage.tag, subject) : { removes: [], keeps: [] }) });
        tags.push({ tags: [stage.tag], label: `sub-${subject}:${stage.tag}` });
      }
      // No report row: a report is an attachment of the job that produced it, never a plan
      // row, a job, or a CPU/MEM/ETA contribution (mirrors tit.jobs.plans.plan_preprocessing).
    }
    const conflictsPre = [];
    for (const subject of ids) {
      for (const job of jobRegistry.values()) {
        if (job.status.state === "running" && job.status.kind === kind && job.status.subject_ids.includes(subject)) {
          conflictsPre.push({ key: `${kind}:${subject}`, held_by: job.status.id, kind, subject, started_at: job.status.started_at ?? job.status.created_at });
        }
      }
    }
    const warningsPre = [];
    // GUI-voice sentences (DESIGN.md §6 rule 8, checklist item 9), not CLI-flag phrasing — this
    // names the actual control (preprocess's "Existing outputs" radio, `index.tsx`'s
    // `ExistingOutputPolicy`), which is what a reader would otherwise have to guess at.
    if (jobsPre.some((j) => j.exists && !j.will_overwrite))
      warningsPre.push("Output already exists. Running will ask you to confirm the overwrite.");
    if (jobsPre.some((j) => j.will_overwrite)) warningsPre.push("Existing output will be replaced.");
    return { jobs: jobsPre, lock_conflicts: conflictsPre, cost: costFor(kind, ids.length, cfg), warnings: warningsPre, resolved: { stages: tags, inputs: preInputs(cfg, ids, warningsPre) } };
  }
  const planned = PROJECT_LEVEL_KINDS.has(kind) ? [""] : isGroupNetwork(kind, cfg) ? [...ids, ""] : ids;
  const jobsPlan = planned.map((subject) => {
    const output_dir = outputDirFor(kind, subject, cfg);
    const exists = existsForFixture(kind, subject, cfg);
    // `_plan_leadfield`: a leadfield is replaced when its config asks to compute (`overwrite`).
    const replaces = kind === "leadfield" ? !!cfg.overwrite : REPLACES_WHEN_EXISTS_KINDS.has(kind) || !!overwrite;
    return { kind, subject, output_dir, exists, will_overwrite: exists && replaces };
  });
  const lock_conflicts = [];
  for (const subject of ids) {
    for (const job of jobRegistry.values()) {
      if (job.status.state === "running" && job.status.kind === kind && job.status.subject_ids.includes(subject)) {
        lock_conflicts.push({ key: `${kind}:${subject}`, held_by: job.status.id, kind, subject, started_at: job.status.started_at ?? job.status.created_at });
      }
    }
  }
  const warnings = [];
  // GUI-voice sentences (DESIGN.md §6 rule 8, checklist item 9), not CLI-flag phrasing. Shared
  // across every non-"pre" kind (sim/flex/ex/mex/analyzer/stats/nilearn/nifti_average), whose
  // confirm-button wording varies ("Overwrite and run", "Run analysis", …) — naming the mechanism
  // (the run-time confirmation) rather than one kind's specific button label keeps this true for
  // all of them.
  // `_plan_blender`'s sentence for an export whose folder `_blender_output_dir` cannot name yet.
  if (kind === "blender" && jobsPlan.some((j) => !j.output_dir)) warnings.push("This export's output directory cannot be resolved from the configuration yet.");
  if (jobsPlan.some((j) => j.exists && !j.will_overwrite)) warnings.push("Output already exists. Running will ask you to confirm the overwrite.");
  if (jobsPlan.some((j) => j.will_overwrite)) warnings.push("Existing output will be replaced.");
  // `_plan_ex` when it cannot read the leadfield's electrode positions: the mock has none.
  const distance = Number(cfg.min_electrode_distance ?? 0);
  if (kind === "ex" && distance > 0) {
    warnings.push(`search-space count ignores min_electrode_distance=${distance} mm (the leadfield's electrode positions could not be read: the mock server has no leadfields); this is an upper bound`);
  }
  return { jobs: jobsPlan, lock_conflicts, cost: costFor(kind, ids.length, cfg), warnings, resolved: resolvedFor(kind, cfg, montageSources, ids) };
}

// ---------------------------------------------------------------------------------- ViewSpec
/** Parse an undeclared `?percentile=lo,hi` convenience param (e.g. "95,99.9"); `null` if absent
 * or malformed. Not part of openapi.yaml's declared query parameters for this route -- a
 * mock-only hook so ViewLayer.percentile has a real, exercisable path end to end (the actual
 * voxel-intensity math this would need against a real NIfTI is server-side work per
 * pages/viewer/PARITY.md; this mock resolves it with a fixed, deterministic formula instead). */
/** basename -> real file, indexed once under TIT_MOCK_DATA_ROOT (unset => always empty). */
let dataRootIndex = null;
function dataRootFiles() {
  if (dataRootIndex) return dataRootIndex;
  dataRootIndex = new Map();
  if (!DATA_ROOT) return dataRootIndex;
  const walk = (dir, depth) => {
    if (depth > 6) return;
    let entries;
    try {
      entries = readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      const full = join(dir, entry.name);
      if (entry.isDirectory()) walk(full, depth + 1);
      else if (entry.isFile() && !dataRootIndex.has(entry.name)) dataRootIndex.set(entry.name, full);
    }
  };
  walk(DATA_ROOT, 0);
  return dataRootIndex;
}
/** With TIT_MOCK_DATA_ROOT set, point a fixture layer at the real file of the same basename, so
 * the scene's /api/files/raw URLs actually stream bytes. Unset => the layer is untouched. */
function dataRootLayer(layer) {
  if (!DATA_ROOT) return layer;
  const index = dataRootFiles();
  const real = index.get(basename(layer.path));
  if (!real) return layer;
  const lut = layer.lut && layer.lut.includes("/") ? index.get(basename(layer.lut)) ?? null : layer.lut;
  return { ...layer, path: real, lut };
}

function parsePercentileParam(q) {
  const raw = q.get("percentile");
  if (!raw) return null;
  const [lo, hi] = raw.split(",").map(Number);
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return null;
  return { lo, hi };
}
/** Resolve a heat-overlay layer's cal_min/cal_max from a requested percentile window -- a layer's
 * cal_min/cal_max are always the final absolute numbers a viewer applies, per ViewLayer's own
 * description, whether the caller asked via percentile or (the default here) explicit values. */
function resolvePercentileLayer(layer, percentile) {
  if (!percentile || layer.colormap !== "heat") return layer;
  const ceiling = 0.5; // matches this mock's fixed heat-overlay range (cal_max: 0.5) elsewhere
  return { ...layer, percentile, cal_min: Number(((percentile.lo / 100) * ceiling).toFixed(3)), cal_max: Number(((percentile.hi / 100) * ceiling).toFixed(3)) };
}
function buildViewSpec(kind, q) {
  const subject = q.get("subject") ?? "ernie";
  const space = q.get("space") ?? "subject";
  const field = q.get("field") ?? "TI_max";
  const base = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}`;
  const layers = [];
  if (kind === "custom") {
    const path = q.get("path") ?? `${base}/T1.nii.gz`;
    layers.push({ path, kind: path.endsWith(".msh") ? "label" : "volume", colormap: "grayscale", opacity: 1, visible: true, cal_min: null, cal_max: null, lut: null, percentile: null });
  } else {
    layers.push({ path: `${base}/m2m_${subject}/T1.nii.gz`, kind: "volume", colormap: "grayscale", opacity: 1, visible: true, cal_min: null, cal_max: null, lut: null, percentile: null });
    if (kind === "subject") {
      // R5's optional `atlas`: absent keeps the previous behaviour (the server picks
      // labeling.nii.gz), a named atlas is overlaid instead -- so the atlas the request asked for
      // is visible in the scene the client gets back, which is what the Viewer's e2e asserts on.
      const atlas = q.get("atlas");
      layers.push({
        path: atlas ? `${base}/m2m_${subject}/segmentation/${atlas}.nii.gz` : `${base}/m2m_${subject}/segmentation/labeling.nii.gz`,
        kind: "volume",
        colormap: "lut",
        opacity: 0.7,
        visible: true,
        cal_min: null,
        cal_max: null,
        lut: null,
        percentile: null,
      });
    }
    if (kind === "simulation" || kind === "analysis") {
      const sim = q.get("simulation") ?? "Thalamus";
      layers.push({
        path: `${base}/Simulations/${sim}/${field.startsWith("m") ? "mTI" : "TI"}/${space}_overlays/${subject}_${field}${space === "mni" ? "_MNI" : ""}.nii.gz`,
        kind: "volume",
        colormap: "heat",
        opacity: 0.7,
        visible: true,
        cal_min: 0,
        cal_max: 0.5,
        lut: null,
        percentile: null,
      });
    }
    if (kind === "analysis") {
      const atlas = q.get("roi") ?? "DK40";
      layers.push({ path: `${base}/m2m_${subject}/segmentation/lh.${atlas}.annot`, kind: "label", colormap: "lut", opacity: 0.5, visible: false, cal_min: null, cal_max: null, lut: "FreeSurferColorLUT", percentile: null });
    }
    if (kind === "group") {
      layers.length = 0;
      layers.push({ path: "/ti-toolbox/resources/atlas/MNI152_T1_1mm.nii.gz", kind: "volume", colormap: "grayscale", opacity: 1, visible: true, cal_min: null, cal_max: null, lut: null, percentile: null });
      layers.push({ path: `${PROJECT_ROOT}/derivatives/group/analyses/group_avg_${field}.nii.gz`, kind: "volume", colormap: "heat", opacity: 0.7, visible: true, cal_min: 0, cal_max: 0.5, lut: null, percentile: null });
    }
  }
  const percentile = parsePercentileParam(q);
  const resolvedLayers = layers.map((l) => dataRootLayer(resolvePercentileLayer(l, percentile)));
  const specSpace = kind === "group" ? "mni" : space;
  return { space: specSpace, layers: resolvedLayers, scene: sceneFor(specSpace, resolvedLayers, null) };
}

// ------------------------------------------------------------------------------ Tetravox scene
// Mirror of tit/viewspec.py's Tetravox ViewSpec v2 builder (to_tetravox_viewspec) -- see that
// module's docstring for why every field here is what it is (no per-file camera fit, no
// percentile-window escape hatch, DatasetRef.path/.absPath both the same /api/files/raw URL).
// Kept a deliberately close 1:1 port so a spec asserting on scene shape reads the same against
// this mock and the real server.
const MESH_EXTS = [".msh", ".gii"];
function sceneStem(name) {
  return name.replace(/\.(nii\.gz|nii|msh|gii|mgz)$/, "");
}
function sceneIsMesh(path) {
  const lowered = path.toLowerCase();
  return MESH_EXTS.some((e) => lowered.endsWith(e));
}
function sceneRole(path, colormap) {
  const name = basename(path).toLowerCase();
  if (sceneIsMesh(path)) return "mesh";
  if (colormap === "lut") return name.startsWith("electrode_overlay") ? "electrodes" : "atlas";
  if (colormap === "heat" || colormap === "jet") return "field";
  return "base";
}
/** Field name guessed from a mesh or field-volume basename; see tit/viewspec.py's
 * _scene_field_name (same guess, used for both a mesh's colour-by field and a curated
 * volume display name -- FX3 item 3 / qa-neuro-researcher-notes.md #4). */
function sceneFieldName(name) {
  const lowered = name.toLowerCase();
  if (lowered.includes("magne") || lowered.includes("tdcs")) return "magnE";
  if (lowered.includes("normal")) return "TI_normal";
  if (lowered.includes("mti")) return "mTI_max";
  if (lowered.includes("ti")) return "TI_max";
  return null;
}
/** Curated layer name for the inspector's Layers list; 1:1 port of
 * tit/viewspec.py's _scene_display_name -- see that function's docstring for the reasoning
 * (raw pipeline basenames like "grey_Thalamus_TI_subject_TI_max" gave a viewer no
 * explanation of what a layer was). The dataset's own `name` (the real basename) is
 * untouched -- only this curated layer name changes. */
function sceneDisplayName(name, role, fieldName) {
  const stem = sceneStem(name);
  const lowered = stem.toLowerCase();

  if (role === "electrodes") return "Electrodes";
  if (role === "atlas") return "Atlas";
  if (role === "base" && (lowered === "t1" || lowered.startsWith("t1_"))) return "T1";

  if (role === "mesh" || role === "field") {
    let region = null;
    if (lowered.startsWith("grey_")) region = "GM";
    else if (lowered.startsWith("white_")) region = "WM";

    if (role === "mesh") {
      const regionLabel = region ?? "Mesh";
      return fieldName ? `${regionLabel} mesh · ${fieldName}` : `${regionLabel} mesh (tags)`;
    }
    if (fieldName) return region ? `${region} · ${fieldName} (volume)` : `${fieldName} (volume)`;
  }

  return stem;
}
function rawUrlFor(path) {
  return `/api/files/raw/${String(path).replace(/^\/+/, "").split("/").map(encodeURIComponent).join("/")}`;
}
function sceneSidecarRef(path) {
  const url = rawUrlFor(path);
  return { path: url, absPath: url };
}
const DEFAULT_SLICES = ["axial", "coronal", "sagittal"].map((mode, i) => ({
  id: mode,
  mode,
  normal: [[0, 0, 1], [0, -1, 0], [-1, 0, 0]][i],
  up: [[0, 1, 0], [0, 0, 1], [0, 0, 1]][i],
  camera: { center: [0, 0], mmPerPx: 0.6 },
}));
const DEFAULT_VIEW3D = {
  id: "view3d",
  camera: { target: [0, 0, 0], distance: 350, rotation: [0, 0, 0, 1], fovYDeg: 35, orthographic: false, near: 1, far: 1400 },
  showSlicePlanes: false,
};
const DEFAULT_ANNOTATIONS = { orientationLabels: true, cornerInfo: true, conventionBadge: true, scaleBar: true, colorbars: true, crosshair: true, orientationCube: true };
const DEFAULT_BACKGROUND = [0.058823529411764705, 0.06666666666666667, 0.08627450980392157, 1];
const ZERO_THRESHOLD = { lo: null, hi: null, symmetric: false, mode: "clamp", softEdge: 0 };

/**
 * A field layer's `[Scale, Threshold]`, mirroring `tit/viewspec.py::_volume_window`.
 *
 * `cal_min`/`cal_max` reach here already resolved to the p95/p99.9 window, so the heat scale spans
 * exactly them and the threshold floors at `cal_min` with `mode: "hide"` — everything below the
 * 95th percentile transparent, rather than a wash of low colour over the whole head (maintainer,
 * 2026-09-07). `mid` is the midpoint of the visible window so the ramp spans it.
 */
function volumeScaleAndThreshold(role, calMin, calMax) {
  if (role === "field") {
    const min = calMin ?? 0, max = calMax ?? 1;
    return [
      { kind: "heat", min, mid: (min + max) / 2, max, truncate: false, inverse: false, negative: "hide" },
      { lo: min, hi: null, symmetric: false, mode: "hide", softEdge: 0 },
    ];
  }
  return [{ kind: "linear", lo: calMin ?? 0, hi: calMax ?? 1 }, { ...ZERO_THRESHOLD }];
}
function meshScaleAndThreshold(fieldBounds) {
  const [lo, hi] = fieldBounds ?? [0, 1];
  return [{ kind: "linear", lo, hi }, { lo, hi: null, symmetric: false, mode: "clamp", softEdge: 0 }];
}

function sceneFor(space, layers, cursorIn) {
  const cursor = Array.isArray(cursorIn) && cursorIn.length === 3 ? cursorIn.map(Number) : [0, 0, 0];
  let fieldBounds = null;
  for (const layer of layers) {
    if (sceneIsMesh(layer.path)) continue;
    if (sceneRole(layer.path, layer.colormap) !== "field") continue;
    if (layer.cal_min != null && layer.cal_max != null) {
      fieldBounds = [layer.cal_min, layer.cal_max];
      break;
    }
  }

  const datasets = [];
  const sceneLayers = [];
  layers.forEach((layer, i) => {
    const path = layer.path;
    const name = basename(path);
    const role = sceneRole(path, layer.colormap);
    const isMesh = role === "mesh";
    const isLabel = layer.colormap === "lut" && !isMesh;
    const visible = layer.visible !== false;
    const fieldName = role === "mesh" || role === "field" ? sceneFieldName(name) : null;

    const sidecars = {};
    if (layer.lut && layer.lut.includes("/")) sidecars.lut = sceneSidecarRef(layer.lut);
    if (isMesh) {
      const opt = `${path}.opt`;
      const local = DATA_ROOT && opt.startsWith(DATA_ROOT + sep) ? opt : null;
      if (local && existsSync(local)) sidecars.opt = sceneSidecarRef(opt);
    }
    const datasetId = `ds${i}`;
    const url = rawUrlFor(path);
    const dataset = { id: datasetId, kind: isMesh ? "mesh" : "volume", name, path: url, absPath: url, fingerprint: "" };
    if (Object.keys(sidecars).length) dataset.sidecars = sidecars;
    datasets.push(dataset);

    // The file's own basename, exactly as on disk (maintainer, 2026-09-07: "please do not change
    // the name of the files that we load into the viewer"). `sceneDisplayName` is still ported
    // below because the composition tree labels its *choices* with it -- but never a layer.
    const base = { id: `L${i}`, datasetId, name, visible, opacity: layer.opacity ?? 1, pickable: true, showColorbar: true };
    if (isMesh) {
      const [scale, threshold] = meshScaleAndThreshold(fieldBounds);
      sceneLayers.push({
        ...base,
        kind: "mesh",
        colorMode: fieldName ? "field" : "solid",
        solidColor: [0.78, 0.78, 0.8, 1],
        field: fieldName ? { source: "elm", name: fieldName, component: "mag" } : null,
        colormap: "jet",
        scale,
        threshold,
        tagStyle: {},
        edges: { surface: false, caps: false },
        edgeColor: [0, 0, 0, 1],
        edgeWidthPx: 1,
        flatShading: false,
        faceMode: "cull",
        clip: { planes: [{ plane: { normal: [1, 0, 0], offset: cursor[0] }, enabled: true, followCursor: true }], caps: true, capColorMode: "inherit" },
        contoursIn2D: name.toLowerCase().startsWith("grey_"),
        contourWidthPx: 1,
        fillIn2D: true,
      });
    } else {
      sceneLayers.push({
        ...base,
        kind: "volume",
        volumeIndex: 0,
        colormap: role === "field" ? "turbo" : "gray",
        ...(() => {
          const [scale, threshold] = volumeScaleAndThreshold(role, layer.cal_min, layer.cal_max);
          return { scale, threshold };
        })(),
        interpolation: isLabel ? "nearest" : "linear",
        labelMode: "fill",
        outlineWidthPx: isLabel ? 2 : 1,
        showIn3D: isLabel,
        precision: "auto",
      });
    }
  });

  // A layout that reserves a 3D pane and a mesh nobody can see is an empty 3D pane. The layout
  // below gives the mesh a pane precisely *because* the scene has one, so the two must agree
  // (`tit/viewspec.py`, same comment).
  const meshLayers = sceneLayers.filter((l) => l.kind === "mesh");
  if (meshLayers.length > 0 && !meshLayers.some((l) => l.visible)) meshLayers[0].visible = true;

  const visibleIds = sceneLayers.filter((l) => l.visible).map((l) => l.id);
  const activeLayerId = visibleIds[0] ?? sceneLayers[0]?.id ?? null;
  const hasMesh = sceneLayers.some((l) => l.kind === "mesh");

  return {
    version: 2,
    datasets,
    layers: sceneLayers,
    activeLayerId,
    // NOT a 1:1 port: the real server fits every pane and the 3D camera to the scene's world
    // bounding box, read from each NIfTI's affine (`tit/viewspec.py::_fit_mm_per_px`). This mock
    // serves no NIfTI headers, so there is nothing here to measure and the engine defaults stand.
    // The fit is therefore asserted against the real server only (`tests/e2e/real/viewer-open`).
    slices: DEFAULT_SLICES.map((s) => ({ ...s, camera: { ...s.camera } })),
    view3d: { ...DEFAULT_VIEW3D, camera: { ...DEFAULT_VIEW3D.camera } },
    layout: hasMesh ? { kind: "3d+1", cells: ["view3d", "axial"] } : { kind: "2x2", cells: ["axial", "coronal", "sagittal", "view3d"] },
    cursor,
    radiological: false,
    background: [...DEFAULT_BACKGROUND],
    lighting: { ambient: 0.25, headlight: true },
    annotations: { ...DEFAULT_ANNOTATIONS },
    transparency: { mode: "twoPhase" },
  };
}

// ------------------------------------------------------------------------------------ job engine
const TERMINAL = new Set(["succeeded", "failed", "cancelled", "skipped", "lost"]);
const jobRegistry = new Map(); // id -> { spec, status, events: Event[], timers: Timeout[], cancelled }
const wsJobClients = new Set(); // Set<{ ws, subs: Map<jobId, sinceSeq> }>

function makeJobId() {
  return `job_${randomBytes(6).toString("hex")}`;
}
function stagesFor(kind) {
  switch (kind) {
    case "pre":
      // Matches the real server's stage tags (`tit/jobs/plans.py` G2a/G2b/G3): "charm" (SimNIBS
      // charm), "fastsurfer" (FastSurfer segmentation, the FreeSurfer recon-all replacement — see
      // `describePreStageDir`'s "(legacy)" fallback for the older, non-FastSurfer backend), "tissue".
      return ["charm", "fastsurfer", "tissue"];
    case "sim":
      return ["mesh", "fem_solve", "combine", "report"];
    case "flex":
    case "flex_adaptive":
    case "flex_multi_threshold":
      return ["init", "evaluate", "converge"];
    case "ex":
    case "mex":
      return ["enumerate", "evaluate", "rank"];
    case "leadfield":
      return ["prepare", "solve", "save"];
    case "analyzer":
      return ["load", "roi_stats", "report"];
    case "stats":
      return ["permute", "cluster", "report"];
    case "source":
      return ["forward", "project"];
    case "tract":
      return ["track", "network"];
    case "blender":
      return ["render"];
    case "nifti_average":
      return ["average"];
    case "nilearn":
      return ["render"];
    case "project_init":
      return ["project_init"];
    case "tools":
      return ["run"];
    default:
      return ["run"];
  }
}
const LOGGER_FOR = {
  pre: "tit.pre.pipeline",
  sim: "tit.sim.simulator",
  flex: "tit.opt.flex.flex",
  flex_adaptive: "tit.opt.flex.flex",
  flex_multi_threshold: "tit.opt.flex.flex",
  ex: "tit.opt.ex.ex_search",
  mex: "tit.opt.mex.mex",
  leadfield: "tit.opt.leadfield",
  analyzer: "tit.analyzer.analyzer",
  stats: "tit.stats",
  source: "tit.source",
  tract: "tit.tract",
  blender: "tit.blender",
  // The loggers those runners stream (tit/stats/nifti_average.py, tit/plotting/nilearn/__main__.py).
  nifti_average: "tit.stats.nifti_average",
  nilearn: "tit.plotting.nilearn",
  project_init: "tit.project_init",
  // internal-only JobKind (tit/jobs/spec.py::JOB_KINDS): an arbitrary module run as a "tools" job.
  tools: "tit.jobs.runner",
};
function loggerFor(kind) {
  return LOGGER_FOR[kind] ?? "tit.jobs.runner";
}
/** `YYYYMMDD_HHMMSS` of an ISO time, the stamp `common.write_report` puts in a report's name. */
function reportStamp(iso) {
  const d = new Date(iso ?? Date.now());
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}${p(d.getUTCMonth() + 1)}${p(d.getUTCDate())}_${p(d.getUTCHours())}${p(d.getUTCMinutes())}${p(d.getUTCSeconds())}`;
}
function buildArtifacts(job) {
  const subject = job.status.subject_ids[0] ?? "ernie";
  const base = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}`;
  const id = job.status.id;
  switch (job.status.kind) {
    case "sim":
      return [
        // `common.write_report`: `<reports>/sub-<id>/simulation_report_<YYYYMMDD>_<HHMMSS>.html`.
        { path: `${PROJECT_ROOT}/derivatives/ti-toolbox/reports/sub-${subject}/simulation_report_${reportStamp(job.status.created_at)}.html`, kind: "report", label: "Simulation report" },
        { path: `${base}/Simulations/mock_${id}/TI/mesh/${subject}_TI.msh`, kind: "mesh", label: "TI mesh" },
      ];
    case "flex":
    case "flex_adaptive":
    case "flex_multi_threshold":
      return [{ path: `${base}/flex-search/mock_${id}/manifest.json`, kind: "manifest", label: "Flex-search manifest" }];
    case "ex":
    case "mex":
      return [{ path: `${base}/${job.status.kind === "mex" ? "m-ex" : "ex"}-search/mock_${id}/final_output.csv`, kind: "table", label: "Final output" }];
    case "analyzer": {
      if (isGroupNetwork("analyzer", job.spec.config)) return groupNetworkFiles(job.spec.config, job);
      // The five files a real mesh-space analyzer run writes, in the order the maintainer's
      // screenshot showed them. The mesh and its `.opt` sidecar are what the Artifacts tab's
      // "Open in Tetravox" rule is decided on, so the mock has to carry both or the e2e is
      // asserting a button against a list that could never produce it.
      // Where the plan put it (an unnameable config -- no sphere centre -- keeps a per-job folder).
      const dir = analyzerOutputDir(subject, job.spec.config ?? {}) || `${base}/Simulations/mock/Analyses/Mesh/mock_${id}`;
      return [
        { path: `${dir}/analysis.json`, kind: "json", label: "Analysis" },
        { path: `${dir}/histogram_histogram.pdf`, kind: "pdf", label: "Histogram" },
        { path: `${dir}/results.csv`, kind: "csv", label: "Summary" },
        { path: `${dir}/roi_overlay.msh`, kind: "mesh", label: "ROI overlay" },
        { path: `${dir}/roi_overlay.msh.opt`, kind: "txt", label: "ROI overlay options" },
      ];
    }
    case "pre":
      // The charm stage copies SimNIBS's own report into the subject's report folder and records
      // it as an artifact of its job (tit.pre.charm.copy_charm_report).
      return [
        { path: `${base}/m2m_${subject}/m2m_${subject}.log`, kind: "log", label: "Preprocessing log" },
        { path: `${PROJECT_ROOT}/derivatives/ti-toolbox/reports/sub-${subject}/charm_report.html`, kind: "report", label: "Head model (charm) report" },
      ];
    case "project_init":
      return [{ path: `${PROJECT_ROOT}/dataset_description.json`, kind: "manifest", label: "Project manifest" }];
    default:
      return [{ path: `${base}/${job.status.kind}/mock_${id}/output`, kind: job.status.kind, label: "Output" }];
  }
}
function emitEvent(job, partial) {
  const ev = { seq: job.events.length, ts: Date.now() / 1000, ...partial };
  job.events.push(ev);
  for (const client of wsJobClients) {
    if (client.subs.has(job.status.id) && client.ws.readyState === client.ws.OPEN) {
      client.ws.send(JSON.stringify({ type: "event", job_id: job.status.id, event: ev }));
    }
  }
  return ev;
}
function broadcastJob(job) {
  const payload = JSON.stringify({ type: "job", job: job.status });
  for (const client of wsJobClients) {
    if (client.ws.readyState === client.ws.OPEN) client.ws.send(payload);
  }
  // A finished job may be what an approved plan's next step waits on (advanceProposals).
  if (TERMINAL.has(job.status.state)) queueMicrotask(() => advanceProposals(job.status.id));
}
function lastLogLines(job, n) {
  return job.events
    .filter((e) => e.type === "log")
    .slice(-n)
    .map((e) => e.msg);
}
function clearJobTimers(job) {
  for (const t of job.timers) clearTimeout(t);
  job.timers = [];
}
function finishJob(job) {
  if (job.cancelled || TERMINAL.has(job.status.state)) return;
  const cfg = job.spec.config && typeof job.spec.config === "object" ? job.spec.config : {};
  const artifacts = buildArtifacts(job);
  // One flat-field "artifact" event per produced file, then a single "result" event carrying the
  // runner's arbitrary structured payload (outputs) plus the accumulated artifact list -- matches
  // contracts/events.schema.json's target shape (Event: artifact.{path,kind,label} flat, both
  // required; result.outputs required, result.artifacts optional).
  for (const a of artifacts) emitEvent(job, { type: "artifact", path: a.path, kind: a.kind, label: a.label });
  const outputs = Object.fromEntries(artifacts.map((a, i) => [a.kind || `artifact_${i}`, a.path]));
  emitEvent(job, { type: "result", outputs, artifacts });
  if (cfg.__mock_fail === true) {
    // A realistic Python traceback, so the failed-job fixture exercises the Summary tab's one-line
    // reason (`failureReason` in app/jobs-rail/format.ts) against frames it must skip.
    for (const msg of [
      "Traceback (most recent call last):",
      '  File "/opt/tit/sim/__main__.py", line 42, in <module>',
      "    main()",
      '  File "/opt/tit/sim/runner.py", line 88, in main',
      "    cfg = SimulationConfig(**payload)",
      "          ^^^^^^^^^^^^^^^^^^^^^^^^^^^",
      "TypeError: SimulationConfig.__init__() missing 2 required positional arguments: 'subject_id' and 'montages'",
    ]) {
      emitEvent(job, { type: "log", level: "error", logger: loggerFor(job.status.kind), msg });
    }
    emitEvent(job, { type: "exit", code: 1 });
    job.status.exit_code = 1;
    job.status.state = "failed";
    job.status.error = { type: "runner_failed", message: "synthetic failure requested via config.__mock_fail", last_lines: lastLogLines(job, 10) };
  } else {
    emitEvent(job, { type: "exit", code: 0 });
    job.status.exit_code = 0;
    job.status.state = "succeeded";
    if (job.status.kind === "tract" && isTractAssess(cfg)) {
      for (const sim of cfg.assess.simulations ?? []) {
        const key = `${cfg.subject_id}/${sim}`;
        const earlier = simulationNetworks[key] ?? { networks: [], assessed: [], has_edges: false, renders: [] };
        const selections = cfg.assess.selections ?? [];
        simulationNetworks[key] = {
          own_assessed: [...new Set([...(earlier.own_assessed ?? []), ...(cfg.assess.own_network ? [cfg.assess.own_network] : [])])],
          networks: [...new Set([...earlier.networks, ...selections.map((s) => s.name)])].sort(),
          assessed: [
            ...earlier.assessed.filter((a) => !selections.some((s) => s.name === a.name)),
            ...selections.filter((s) => s.pairs?.length).map((s) => ({ name: s.name, pairs: s.pairs, n_streamlines: s.pairs.reduce((sum, [a, b]) => sum + (tractEdge(a, b)?.n ?? 0), 0), current: true })),
          ],
          has_edges: earlier.has_edges || assessesWhole(cfg),
          renders: earlier.renders,
        };
        if (assessesWhole(cfg)) tractOutdated.delete(key);
        tractTables.set(key, { ...tractTables.get(key), ...Object.fromEntries(selections.filter((s) => s.pairs?.length).map((s) => [s.name, s.pairs])) });
      }
    }
    if (isGroupNetwork(job.status.kind, cfg)) {
      const path = groupNetworkDir(cfg, job);
      const made = { name: basename(path), path, created: nowIso(), artifacts: artifacts.map((a) => ({ ...a })) };
      groupCatalog = { ...groupCatalog, group_analyses: [made, ...groupCatalog.group_analyses] };
    }
    if (job.status.kind === "blender" && cfg._type === "TractVisualConfig" && (cfg.selection || cfg.own_network)) {
      const key = `${cfg.subject_id}/${cfg.simulation_name}`;
      const earlier = simulationNetworks[key] ?? { networks: [], assessed: [], has_edges: false, renders: [] };
      const network = `${networkStamp()}_${job.status.id ?? job.id}`;
      const label = `${cfg.own_network ? `${cfg.own_network}.tck` : (cfg.preset ?? (cfg.selection?.regions ?? []).slice(0, 2).join(", "))} · 2026-11-06 12:00:00`;
      const made = [cfg.metric ?? "ti_along", ...(cfg.extra_metrics ?? [])].map((colour) => {
        const name = `${colour}.png`;
        return { path: `/mnt/example/derivatives/ti-toolbox/visual_exports/sub-${cfg.subject_id}/${cfg.simulation_name}/networks/${network}/${name}`, name, kind: "image", modified_at: nowIso(), label, network, colour, view: "" };
      });
      simulationNetworks[key] = { ...earlier, renders: [...made, ...earlier.renders] };
    }
  }
  job.status.finished_at = nowIso();
  job.status.progress = { stage: "done", i: 1, n: 1, pct: 100 };
  job.status.liveness = null;
  job.status.artifacts = artifacts;
  broadcastJob(job);
  tick();
}
// The real manager samples CPU %/RSS over the job's process tree once a second and keeps the
// running peak and mean in the record (JobStatus.cpu_percent_peak/_avg, rss_peak/_avg). The mock
// does the same on every progress tick, with a multi-core reading a solver would produce, so the
// Jobs table shows `peak · avg` rows rather than dashes.
function sampleResources(job) {
  const cpus = (COST_TABLE[job.status.kind] ?? { cpus: 2 }).cpus;
  const cpu = Number((cpus * (55 + Math.random() * 45)).toFixed(1));
  const rss = Math.round((0.6 + Math.random() * 0.8) * 1024 ** 3);
  const n = (job._samples = (job._samples ?? 0) + 1);
  const st = job.status;
  st.cpu_percent = cpu;
  st.rss = rss;
  st.cpu_percent_peak = Math.max(st.cpu_percent_peak ?? 0, cpu);
  st.rss_peak = Math.max(st.rss_peak ?? 0, rss);
  st.cpu_percent_avg = Number((((st.cpu_percent_avg ?? 0) * (n - 1) + cpu) / n).toFixed(1));
  st.rss_avg = Math.round(((st.rss_avg ?? 0) * (n - 1) + rss) / n);
  broadcastJob(job);
}
function runTimeline(job) {
  const cfg = job.spec.config && typeof job.spec.config === "object" ? job.spec.config : {};
  const stages = (job.status.kind === "tract" && cfg.stages) || stagesFor(job.status.kind);
  const totalMs = cfg.__mock_fast === true ? 300 + Math.random() * 200 : 6000 + Math.random() * 4000;
  const perStage = totalMs / stages.length;
  const timers = [];
  const subjectLabel = job.status.subject_ids.join(",") || "(no subject)";
  // `__mock_log_lines` (see the file header): a log longer than any pane, emitted at once, so a
  // spec can prove a console really scrolls rather than hoping the stage lines overflow.
  const filler = Number(cfg.__mock_log_lines ?? 0);
  for (let i = 0; i < filler; i++) {
    timers.push(
      setTimeout(
        () =>
          emitEvent(job, {
            type: "log",
            level: "info",
            logger: loggerFor(job.status.kind),
            msg: `filler line ${i + 1} of ${filler} (${subjectLabel})`,
          }),
        10,
      ),
    );
  }
  stages.forEach((stage, si) => {
    const stageStart = si * perStage;
    timers.push(setTimeout(() => emitEvent(job, { type: "stage", stage }), stageStart));
    const nProg = 4;
    for (let i = 1; i <= nProg; i++) {
      const t = stageStart + (perStage * i) / nProg;
      const pct = Math.round(((si + i / nProg) / stages.length) * 100);
      timers.push(
        setTimeout(() => {
          job.status.progress = { stage, i, n: nProg, pct };
          sampleResources(job);
          emitEvent(job, { type: "progress", stage, i, n: nProg, pct });
        }, t),
      );
    }
    // A real stage writes tens of lines, not one (FXU1: the run page's Terminal is measured on the
    // populated state, and one line per stage made a live console look emptier than the last
    // run's log file it replaces). Four detail lines per stage, then the completion line.
    const detail = ["reading inputs", "resources: 4 CPU, 16 GB", "working…", "writing outputs"];
    detail.forEach((what, di) => {
      timers.push(
        setTimeout(
          () =>
            emitEvent(job, {
              type: "log",
              level: di === 2 && si % 3 === 1 ? "warning" : "info",
              logger: loggerFor(job.status.kind),
              msg: `${stage}: ${what} (${subjectLabel})`,
            }),
          stageStart + (perStage * (di + 1)) / 6,
        ),
      );
    });
    timers.push(
      setTimeout(() => emitEvent(job, { type: "log", level: "info", logger: loggerFor(job.status.kind), msg: `${stage}: complete for ${subjectLabel}` }), stageStart + perStage * 0.9),
    );
  });
  // Cancellation tests control the terminal transition instead of racing CI startup speed.
  if (cfg.__mock_hold !== true) timers.push(setTimeout(() => finishJob(job), totalMs + 100));
  job.timers = timers;
}
// One job per product (tit.jobs.scheduler.PRODUCT_OF): at most one Preprocess, Simulator, Optimizer
// or Analyzer job runs at a time, whatever group or submission it came from.
const PRODUCT_OF = {
  pre: "preprocessing",
  sim: "simulator",
  flex: "optimizer",
  flex_adaptive: "optimizer",
  flex_multi_threshold: "optimizer",
  ex: "optimizer",
  mex: "optimizer",
  leadfield: "optimizer",
  analyzer: "analyzer",
};

// A job stays `queued` for as long as `isReady()` below finds ANY blocker: an unfinished `after`
// dependency, a same-(kind,subject) job still `running` (the P7 "one job of a kind per subject"
// exclusivity `isReady` enforces for every kind, not only the heavy ones), or a running job of
// the same product. All three blockers are themselves jobs, and every job that ever reaches
// `running` is *itself* bounded -- `runTimeline`'s own final timer calls `finishJob` at
// `totalMs + 100`, at most 10 100 ms after it started -- so under one spec file's own traffic a
// queued job unblocks within a few multiples of that.
//
// The defect this guards (critic, 2026-09-04, `docs/dev/DECISIONS.md § 2026-09-04 (Scene service and retained pages)` §5a/§7.2):
// `npx playwright test` starts exactly one `tests/mock-server/server.mjs` process for the WHOLE
// invocation (`playwright.config.ts`'s `webServer`, `workers: 1`) and every spec FILE shares it, so
// a job an earlier file created and never itself drove to a terminal state -- no assertion in that
// file waited for it, and nothing cancelled it -- keeps its exclusivity slot for the rest of the
// run. A later, unrelated file (`layout.spec.ts`, which submits no job of its own) then sees that
// leftover as its OWN page's live job, measured forcing the right pane to the Terminal tab instead
// of Scene on all four run pages and blowing the L5a dead-space budget by up to 11 points; lane SUB
// independently hit the same class as a spurious "1 wait" clause in `optimizer.spec.ts`. Threads on
// a shared server are not something a fixture reset can be relied on here either (see this lane's
// own notes for why one was not wired in): a bound on the wait itself, enforced once, centrally, is
// what makes it true regardless of which spec files a run happens to include or their order.
//
// The bound is `QUEUE_WATCHDOG_MS`, checked in `tick()` below: a `queued` job that has been waiting
// longer than this is cancelled (reusing `cancelJob`, the same terminal transition a user's Cancel
// button drives) rather than left to wait indefinitely. The value is derived, not guessed, from the
// slowest legitimate same-file chain this mock models: `planPreprocessingStages`'s deepest DAG is
// five levels (G1 -> G4 -> G5 -> G6 -> report), each level up to a ~10 100 ms `runTimeline` in the
// worst case (`Math.random()` at its max) -- ~50 500 ms end to end -- so 90 000 ms clears that with
// ~40 s of margin while staying far below the minutes a leaked job would otherwise survive into a
// later file. `TIT_MOCK_QUEUE_WATCHDOG_MS` overrides it so `server.test.ts` can prove the mechanism
// in milliseconds rather than actually waiting 90 real seconds.
const QUEUE_WATCHDOG_MS = Number(process.env.TIT_MOCK_QUEUE_WATCHDOG_MS ?? 90_000);

function isReady(job) {
  const waitingOn = [];
  for (const depId of job.spec.after ?? []) {
    const dep = jobRegistry.get(depId);
    if (!dep) continue;
    if (["failed", "cancelled", "lost"].includes(dep.status.state)) return { skip: true };
    if (!TERMINAL.has(dep.status.state)) waitingOn.push({ key: `after:${depId}`, job_id: depId });
  }
  for (const other of jobRegistry.values()) {
    if (other === job || other.status.state !== "running") continue;
    if (other.status.kind !== job.status.kind) continue;
    if (job.status.subject_ids.some((s) => other.status.subject_ids.includes(s))) {
      waitingOn.push({ key: `${job.status.kind}:${job.status.subject_ids.join(",")}`, job_id: other.status.id });
    }
  }
  const product = PRODUCT_OF[job.status.kind];
  if (product) {
    const busy = [...jobRegistry.values()].find((j) => j !== job && j.status.state === "running" && PRODUCT_OF[j.status.kind] === product);
    if (busy) waitingOn.push({ key: `product:${product}`, job_id: busy.status.id });
  }
  if (waitingOn.length) return { wait: waitingOn };
  return { ready: true };
}
function startRunning(job) {
  job.status.state = "running";
  job.status.started_at = nowIso();
  job.status.liveness = "active";
  job.status.waiting_on = [];
  broadcastJob(job);
  runTimeline(job);
}
function tick() {
  for (const job of jobRegistry.values()) {
    if (job.status.state !== "queued") continue;
    const r = isReady(job);
    if (r.skip) {
      job.status.state = "skipped";
      job.status.finished_at = nowIso();
      job.status.error = { type: "DependencyFailed", message: "a required job did not succeed", last_lines: [] };
      broadcastJob(job);
    } else if (r.wait) {
      if (Date.now() - job._createdAtMs >= QUEUE_WATCHDOG_MS) {
        emitEvent(job, {
          type: "log",
          level: "warning",
          logger: "mock.watchdog",
          msg: `cancelled: queued longer than ${QUEUE_WATCHDOG_MS}ms behind ${r.wait.map((w) => w.key).join(", ")} (stale job, most likely left behind by an earlier spec file)`,
        });
        cancelJob(job);
        continue;
      }
      job.status.waiting_on = r.wait;
    } else {
      job.status.waiting_on = [];
      startRunning(job);
    }
  }
}
setInterval(tick, 400);

function createJob({ kind, config, subject_ids, after = [], tags = [], overwrite = false, group_id = null, startImmediately = false, created_by = "gui" }) {
  const id = makeJobId();
  const job = {
    // Raw ms, sibling to (never inside) `status` -- `status` is sent verbatim over the wire
    // (`GET /api/jobs`, `jobToDetail`) and the contract test (`contract.test.ts`) checks its shape
    // against `contracts/openapi.yaml`; a field the schema does not declare would fail it.
    // `status.created_at` is the ISO string clients see; this is the same instant, kept as a number
    // so the watchdog in `tick()` can compare it every 400ms without re-parsing a string.
    _createdAtMs: Date.now(),
    spec: { kind, config: config ?? {}, subject_ids: subject_ids ?? [], after, tags, overwrite },
    status: {
      id,
      kind,
      state: "queued",
      subject_ids: subject_ids ?? [],
      group_id,
      created_at: nowIso(),
      started_at: null,
      finished_at: null,
      progress: null,
      liveness: null,
      waiting_on: [],
      exit_code: null,
      error: null,
      artifacts: [],
      cpu_percent: null,
      rss: null,
      cpu_percent_peak: null,
      cpu_percent_avg: null,
      rss_peak: null,
      rss_avg: null,
      created_by,
      // The real server records where the runner's log file is written (`JobStatus.log_path` in
      // contracts/openapi.yaml), and the UI's "Open job folder" fallback exists only when it is
      // set -- so the mock sets it too, at the path `tit.jobs` uses.
      log_path: `${PROJECT_ROOT}/derivatives/ti-toolbox/logs/${(subject_ids ?? []).length === 1 ? `sub-${subject_ids[0]}` : "group"}/${kind}_${id}.log`,
    },
    events: [],
    timers: [],
    cancelled: false,
  };
  jobRegistry.set(id, job);
  if (startImmediately) {
    startRunningViewer(job);
  } else {
    broadcastJob(job);
    tick();
  }
  return job;
}
/** Viewer jobs (Freeview/Gmsh) launch instantly and stay `running` until cancelled/forced. */
function startRunningViewer(job) {
  job.status.state = "running";
  job.status.started_at = nowIso();
  job.status.liveness = "active";
  broadcastJob(job);
  emitEvent(job, { type: "log", level: "info", logger: "tit.viewers", msg: `launched ${job.status.kind} for ${job.spec.tags.join(",") || "viewer"}` });
}
function cancelJob(job) {
  if (TERMINAL.has(job.status.state)) return job.status;
  clearJobTimers(job);
  job.cancelled = true;
  job.status.state = "cancelled";
  job.status.finished_at = nowIso();
  job.status.liveness = null;
  job.status.waiting_on = [];
  emitEvent(job, { type: "exit", code: -15 }); // SIGTERM, tit.jobs.runner's cancel signal
  broadcastJob(job);
  tick();
  return job.status;
}
function forceJob(job) {
  if (TERMINAL.has(job.status.state)) return job.status;
  clearJobTimers(job);
  job.cancelled = true;
  job.status.state = "failed";
  job.status.exit_code = null;
  job.status.error = { type: "Forced", message: "forced to a terminal state without waiting for the process", last_lines: lastLogLines(job, 5) };
  job.status.finished_at = nowIso();
  job.status.liveness = null;
  emitEvent(job, { type: "exit", code: -9 }); // SIGKILL, tit.jobs.runner's escalation after cancel's grace period
  broadcastJob(job);
  tick();
  return job.status;
}
/**
 * `tit/server/job_outputs.py::job_output_dir`: the folder the job's results live in, or null.
 * The runner's own `dir` artifact first; else the folder the plan names for the job's spec
 * (`outputDirFor`, held to the real plan route by `plan-output-dirs.test.ts`) for a kind whose
 * folder the config fixes -- a flex search or an ex/mEx search left to name its own run is
 * unknown until it reports -- else the directory of the first registered file. The mock has no
 * filesystem, so a planned folder always "exists".
 */
const RUN_FOLDER_FIELD = { flex: "output_folder", flex_adaptive: "output_folder", flex_multi_threshold: "output_folder", ex: "run_name", mex: "run_name" };
function mockOutputDir(job) {
  const { kind, config, subject_ids } = job.spec;
  const registered = job.status.artifacts.filter((a) => a.path);
  const dir = registered.find((a) => a.kind === "dir");
  if (dir) return dir.path;
  const named = !RUN_FOLDER_FIELD[kind] || (config && config[RUN_FOLDER_FIELD[kind]]);
  // Several montages are several folders: no single one to open.
  const several = kind === "sim" && Array.isArray(config?.montages) && config.montages.length > 1;
  const planned = named && !several && kind !== "project_init" && kind !== "tools" ? outputDirFor(kind, subject_ids?.[0] ?? "", config) : "";
  if (planned) return planned;
  const first = registered[0]?.path;
  return first ? first.slice(0, first.lastIndexOf("/")) : null;
}
function jobToDetail(job) {
  return { spec: job.spec, status: job.status, artifacts: job.status.artifacts, output_dir: mockOutputDir(job) };
}

// ------------------------------------------------------------------------------------- schema
function loadSchemaJson() {
  const real = join(repoRoot, "contracts", "generated", "config.schema.json");
  if (existsSync(real)) {
    try {
      return JSON.parse(readFileSync(real, "utf8"));
    } catch {
      /* fall through to placeholder */
    }
  }
  const $defs = {};
  for (const name of CONFIG_NAMES) $defs[name] = { type: "object", additionalProperties: true, description: `placeholder for ${name} (contracts/generated/config.schema.json not yet generated)` };
  return { $defs };
}

/**
 * kind -> the `contracts/generated/config.schema.json` `$defs` name whose `required` list a submitted config must
 * satisfy. Only the kinds whose real runner calls `deserialize_config(<Class>, data)` with no
 * fallback are listed -- for those, a missing required field is not a warning, it is a
 * `TypeError: <Class>.__init__() missing N required positional arguments` minutes into the run
 * (the regression this check exists for: the Simulator POSTed a `sim` config with no
 * `subject_id`/`montages` and the mock happily accepted it, so e2e stayed green while the real
 * backend died). `tit/jobs/config_check.py` is the real server's half of this.
 */
const SCHEMA_DEF_FOR_KIND = {
  sim: "SimulationConfig",
  flex: "FlexConfig",
  flex_adaptive: "FlexConfig",
  flex_multi_threshold: "FlexConfig",
  ex: "ExConfig",
  mex: "MExConfig",
  tract: "TractConfig",
};

/**
 * Required-field errors for one submitted config, or `[]`.
 *
 * A config carrying a `__mock_*` escape hatch (`__mock_fast`, `__mock_fail`) is exempt: those are
 * this mock's own synthetic jobs, deliberately not real configs, and the real server rejects them
 * with a 422 too. Nothing the app builds from a page's form ever carries one, so the exemption
 * cannot hide a real regression.
 */
function schemaRequiredErrors(kind, config) {
  const name = SCHEMA_DEF_FOR_KIND[kind];
  if (!name) return [];
  const cfg = config && typeof config === "object" ? config : {};
  if (Object.keys(cfg).some((k) => k.startsWith("__mock_"))) return [];
  const def = (loadSchemaJson().$defs ?? {})[name];
  const required = Array.isArray(def?.required) ? def.required : [];
  return required
    .filter((field) => cfg[field] === undefined || cfg[field] === null || (Array.isArray(cfg[field]) && cfg[field].length === 0))
    .map((field) => `${field} is required`);
}

// ------------------------------------------------------------------------------------- routing
// `/:name` matches one segment; `/*name` (only ever as the last piece) matches the rest of the
// path including slashes -- FastAPI's `{path:path}`, which /api/files/raw/{path} needs.
function compileRoute(pattern) {
  const keys = [];
  const body = pattern
    .replace(/\/:([A-Za-z_]+)/g, (_, k) => (keys.push(k), "/([^/]+)"))
    .replace(/\/\*([A-Za-z_]+)$/, (_, k) => (keys.push(k), "/(.+)"));
  return { regex: new RegExp(`^${body}$`), keys };
}
const routeTable = [];
function route(method, pattern, handler) {
  routeTable.push({ method, ...compileRoute(pattern), handler });
}
function params(matcher, pathname) {
  const m = matcher.regex.exec(pathname);
  if (!m) return null;
  const out = {};
  matcher.keys.forEach((k, i) => (out[k] = decodeURIComponent(m[i + 1])));
  return out;
}

// --- system / auth (v0, unchanged) ---
route("GET", "/api/version", (ctx) => json(ctx.res, 200, version));
route("GET", "/api/capabilities", (ctx) => json(ctx.res, 200, capabilities));
route("GET", "/api/project", (ctx) => json(ctx.res, 200, project));
// The mock project already holds ernie, so the once-per-project "Add example data?" chooser never
// fires against it; PATCH merges like tit.project_init.update_project_status.
// The fresh-project fixture: `TIT_MOCK_NO_PROJECT_STATUS=1`, or `POST /api/__mock/project-status
// {"missing": true}` at run time, makes GET answer 404 the way a project with no
// project_status.json on disk does — the case the chooser must still fire in.
const NO_PROJECT_STATUS = process.env.TIT_MOCK_NO_PROJECT_STATUS === "1";
let projectStatus = NO_PROJECT_STATUS
  ? {}
  : { example_subjects: ["ernie"], example_subject_prompted: true };
let projectStatusMissing = NO_PROJECT_STATUS;
let exampleInstalledIds = new Set(NO_PROJECT_STATUS ? [] : ["ernie/headmodel"]);
const exampleErrors = {};

// Mirrors tit/examples/catalog.json: two datasets, each with an independently downloadable nifti
// and headmodel part. Sizes are the real ones so the chooser's "564 MB" is the number a user will
// actually see.
const exampleDatasets = [
  {
    id: "ernie", title: "Ernie — SimNIBS example subject",
    description: "The SimNIBS example head: a real adult T1 and T2, and the charm head model built from them.",
    source: "SimNIBS example dataset", source_url: "https://github.com/simnibs/example-dataset",
    licence: "CC BY-NC 4.0", subject: "ernie", bytes: 627045804,
    parts: [
      { id: "ernie/nifti", dataset: "ernie", part: "nifti", title: "Raw MRI", meaning: "Raw T1/T2 — needs pre-processing", subject: "ernie", bytes: 35424659, files: [] },
      { id: "ernie/headmodel", dataset: "ernie", part: "headmodel", title: "Head model", meaning: "Head model — ready for optimizer, simulator, analyzer", subject: "ernie", bytes: 591621145, files: [] },
    ],
  },
  {
    id: "mni152", title: "MNI152 template",
    description: "The MNI152 standard-space template head: its T1, and the charm head model built from it — a standard-space head for group-level or atlas-driven work.",
    source: "SimNIBS example dataset", source_url: "https://github.com/simnibs/example-dataset",
    licence: "CC BY-NC 4.0", subject: "MNI152", bytes: 477129122,
    parts: [
      { id: "mni152/nifti", dataset: "mni152", part: "nifti", title: "Raw MRI", meaning: "Raw T1 — needs pre-processing", subject: "MNI152", bytes: 14915970, files: [] },
      { id: "mni152/headmodel", dataset: "mni152", part: "headmodel", title: "Head model", meaning: "Head model — ready for optimizer, simulator, analyzer", subject: "MNI152", bytes: 462213152, files: [] },
    ],
  },
];
const exampleParts = exampleDatasets.flatMap((d) => d.parts);
route("GET", "/api/project/status", (ctx) =>
  projectStatusMissing
    ? json(ctx.res, 404, { detail: "project_status.json not found" })
    : json(ctx.res, 200, projectStatus),
);
route("PATCH", "/api/project/status", async (ctx) => {
  projectStatus = { ...projectStatus, ...((await ctx.body()) ?? {}) };
  projectStatusMissing = false; // PATCH creates the file, as tit.project_init does.
  json(ctx.res, 200, projectStatus);
});
route("POST", "/api/project/init", async (ctx) => {
  await ctx.body();
  const job = createJob({ kind: "project_init", config: {}, subject_ids: [] });
  json(ctx.res, 201, job.status);
});
// Example data is NOT a job: `GET` reports each sample's disk state plus the live progress of the
// single in-flight fetch, and `POST` starts one and returns at once. The mock simulates the
// download as a few ticks so the renderer's poll loop (and the e2e) sees progress then Installed.
let exampleDownload = null; // { id, received, total }
const exampleQueue = []; // parts waiting their turn behind the running one
function exampleStatusOf(part) {
  const running = exampleDownload?.id === part.id;
  return {
    id: part.id,
    dataset: part.dataset,
    part: part.part,
    installed: exampleInstalledIds.has(part.id),
    bytes: part.bytes,
    downloading: !!running,
    queued: exampleQueue.includes(part.id),
    received: running ? exampleDownload.received : 0,
    total: running ? exampleDownload.total : 0,
    error: exampleErrors[part.id] ?? null,
  };
}
route("GET", "/api/example-data", (ctx) => {
  // Advance the simulated download one step per poll, so progress is deterministic.
  if (exampleDownload) {
    exampleDownload.received = Math.min(
      exampleDownload.total,
      exampleDownload.received + Math.ceil(exampleDownload.total / 3),
    );
    if (exampleDownload.received >= exampleDownload.total) {
      exampleInstalledIds.add(exampleDownload.id);
      const next = exampleQueue.shift();
      const part = next && exampleParts.find((p) => p.id === next);
      exampleDownload = part ? { id: part.id, received: 0, total: part.bytes } : null;
    }
  }
  json(ctx.res, 200, {
    datasets: exampleDatasets,
    status: exampleParts.map(exampleStatusOf),
  });
});
route("POST", "/api/example-data/:dataset_id/:part_id", (ctx) => {
  const id = `${ctx.params.dataset_id}/${ctx.params.part_id}`;
  const part = exampleParts.find((p) => p.id === id);
  if (!part) return json(ctx.res, 422, { detail: "unknown dataset or part" });
  const force = ctx.url.searchParams.get("force") === "true";
  if (force) exampleInstalledIds.delete(part.id);
  // One at a time: a POST while another runs queues the part, it does not start a second.
  if (!exampleDownload) {
    delete exampleErrors[part.id];
    if (force || !exampleInstalledIds.has(part.id)) {
      exampleDownload = { id: part.id, received: 0, total: part.bytes };
    }
  } else if (exampleDownload.id !== part.id && !exampleQueue.includes(part.id)) {
    delete exampleErrors[part.id];
    exampleQueue.push(part.id);
  }
  json(ctx.res, 200, exampleStatusOf(part));
});
route("GET", "/api/catalog/subjects", (ctx) => json(ctx.res, 200, subjects));
route("GET", "/api/catalog/simulations", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!subject) return json(ctx.res, 422, { detail: "subject is required" });
  if (!(subject in simulations)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, { simulations: simulations[subject] });
});
route("GET", "/api/catalog/simulations/:name", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!subject) return json(ctx.res, 422, { detail: "subject is required" });
  const sim = (simulations[subject] ?? []).find((s) => s.name === ctx.params.name);
  if (!sim) return json(ctx.res, 404, { detail: "unknown subject or simulation" });
  json(ctx.res, 200, sim);
});
route("GET", "/api/system", (ctx) => json(ctx.res, 200, snapshot()));
// `GET /api/system/storage` — the project's own disk usage, by kind. Realistic numbers (a real
// two-subject project with leadfields and a few flex runs), and `scanning` flips to true for one
// response after `?refresh=true` so the page's "scanning…" state is exercised by the e2e.
const storageKinds = [
  { kind: "flex_search", label: "Flex search", bytes: 181 * 1024 ** 3, files: 4120 },
  { kind: "simulations", label: "Simulations", bytes: 42 * 1024 ** 3, files: 860 },
  { kind: "head_models", label: "Head models", bytes: 9.4 * 1024 ** 3, files: 562 },
  { kind: "leadfields", label: "Leadfields", bytes: 7.4 * 1024 ** 3, files: 42 },
  { kind: "dwi", label: "Diffusion (QSIPrep/QSIRecon)", bytes: 3.1 * 1024 ** 3, files: 1904 },
  { kind: "sourcedata", label: "Source data (DICOM)", bytes: 1.6 * 1024 ** 3, files: 2906 },
  { kind: "analyses", label: "Analyses", bytes: 780 * 1024 ** 2, files: 88 },
  { kind: "surfaces", label: "Surface reconstruction", bytes: 620 * 1024 ** 2, files: 782 },
  { kind: "reports", label: "Reports", bytes: 340 * 1024 ** 2, files: 250 },
  { kind: "toolbox", label: "Toolbox state", bytes: 210 * 1024 ** 2, files: 3524 },
  { kind: "other", label: "Other", bytes: 90 * 1024 ** 2, files: 61 },
].map((k) => ({ ...k, bytes: Math.round(k.bytes) }));
let storageScanning = false;
route("GET", "/api/system/storage", (ctx) => {
  const refresh = ctx.url.searchParams.get("refresh") === "true";
  if (refresh) storageScanning = true;
  const wasScanning = storageScanning;
  storageScanning = false;
  json(ctx.res, 200, {
    project_dir: "/mnt/example",
    total_bytes: storageKinds.reduce((n, k) => n + k.bytes, 0),
    total_files: storageKinds.reduce((n, k) => n + k.files, 0),
    scanned_at: Date.now() / 1000 - 180,
    duration_s: 42.7,
    scanning: wasScanning,
    partial: false,
    kinds: storageKinds,
    largest: [
      { name: "sub-101 · Flex search", kind: "flex_search", bytes: 122 * 1024 ** 3 },
      { name: "sub-ernie · Flex search", kind: "flex_search", bytes: 59 * 1024 ** 3 },
      { name: "sub-101 · Simulations", kind: "simulations", bytes: 27 * 1024 ** 3 },
    ],
  });
});
route("POST", "/api/system/terminate", async (ctx) => {
  const body = await ctx.body();
  const idx = processes.findIndex((p) => p.pid === body.pid);
  if (idx === -1) return json(ctx.res, 404, { detail: "no such process" });
  processes.splice(idx, 1);
  noContent(ctx.res);
});

// --- catalog (v1) ---
route("GET", "/api/catalog/subjects/:id", (ctx) => {
  const detail = subjectDetail(ctx.params.id);
  if (!detail) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, detail);
});
// --- run logs (FXU1) ---------------------------------------------------------------------------
// A run page's Terminal shows, when no job of its kind is live, the LAST log file of that kind for
// the current subject (DESIGN.md §4.6 rule 5). The real server has no catalog route for that yet —
// reported as a `tit/server` follow-up — so this mock defines the shape the renderer codes against
// and a 404 elsewhere simply falls through to the page's "What will run" panel.
//
// File names follow the real runners exactly: `tit/pre/utils.py::build_logger`
// (`<step>_<ts>.log`), `tit/sim/utils.py` (`Simulator_<ts>.log`), `tit/opt/{flex,ex,mex}`
// (`flex_search_ / ex_search_ / m_ex_search_<ts>.log`) and `tit/analyzer/analyzer.py`
// (`analyzer_<simulation>_<ts>.log`), all under `derivatives/ti-toolbox/logs/sub-<id>/`.
// The tracked fixture bodies live under `fixtures/run_logs/*.txt`: this repository ignores
// `*.log` globally, and the mock must be reproducible from a fresh checkout rather than from
// ignored local files.
const LOG_SEEDS = {
  pre: [{ name: "preprocess_20260827_084102.log", fixture: "preprocess.txt", modified: "2026-08-27T09:16:33Z" }],
  sim: [{ name: "Simulator_20260828_140211.log", fixture: "simulator.txt", modified: "2026-08-28T14:12:05Z" }],
  flex: [{ name: "flex_search_20260829_101500.log", fixture: "flex.txt", modified: "2026-08-29T10:44:31Z" }],
  ex: [{ name: "ex_search_20260830_090000.log", fixture: "ex.txt", modified: "2026-08-30T09:22:40Z" }],
  mex: [{ name: "m_ex_search_20260830_150000.log", fixture: "mex.txt", modified: "2026-08-30T15:30:05Z" }],
  analyzer: [{ name: "analyzer_Thalamus_20260831_112000.log", fixture: "analyzer.txt", modified: "2026-08-31T11:20:48Z" }],
};
const logCatalog = new Map(); // `${subject}:${kind}` -> entries, newest first
for (const subject of (subjects.subjects ?? []).map((s) => s.id)) {
  for (const [kind, seeds] of Object.entries(LOG_SEEDS)) {
    const entries = seeds.map((seed) => {
      const file = fixturePath("run_logs", seed.fixture);
      const path = `${PROJECT_ROOT}/derivatives/ti-toolbox/logs/sub-${subject}/${seed.name}`;
      registerArtifact(path, file, "text/plain; charset=utf-8");
      return { path, name: seed.name, kind, modified: seed.modified, size: statSync(file).size };
    });
    logCatalog.set(`${subject}:${kind}`, entries);
  }
}
route("GET", "/api/catalog/logs", (ctx) => {
  const q = ctx.url.searchParams;
  const subject = q.get("subject") ?? "";
  const kinds = (q.get("kind") ?? "").split(",").map((k) => k.trim()).filter(Boolean);
  const out = [];
  for (const kind of kinds.length ? kinds : Object.keys(LOG_SEEDS)) {
    out.push(...(logCatalog.get(`${subject}:${kind}`) ?? []));
  }
  out.sort((a, b) => (a.modified < b.modified ? 1 : -1));
  const limit = Number(q.get("limit")) || 20;
  json(ctx.res, 200, out.slice(0, limit));
});
route("GET", "/api/catalog/montages", (ctx) => json(ctx.res, 200, montagesResponse()));
route("PUT", "/api/catalog/montages/:net/:kind/:name", async (ctx) => {
  const { net, kind, name } = ctx.params;
  const key = MONTAGE_KIND_KEY[kind] ?? kind;
  const body = await ctx.body();
  montages[net] ??= { uni_polar_montages: {}, multi_polar_montages: {} };
  montages[net][key][name] = body.pairs ?? [];
  json(ctx.res, 200, montages[net][key][name]);
});
route("DELETE", "/api/catalog/montages/:net/:kind/:name", (ctx) => {
  const { net, kind, name } = ctx.params;
  const key = MONTAGE_KIND_KEY[kind];
  const bucket = montages[net]?.[key];
  if (!bucket || !(name in bucket)) return json(ctx.res, 404, { detail: "unknown montage" });
  delete bucket[name];
  noContent(ctx.res);
});
route("GET", "/api/catalog/eeg-nets", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const detail = subjectDetail(subject);
  if (!detail) return json(ctx.res, 404, { detail: "unknown subject" });
  json(
    ctx.res,
    200,
    detail.eeg_nets.map((name) => ({ name, electrodes: electrodesFor(name), n: NET_SIZES[name] ?? 128 })),
  );
});
route("GET", "/api/catalog/atlases", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const entry = atlases[subject];
  if (!entry) return json(ctx.res, 404, { detail: "unknown subject" });
  const space = ctx.url.searchParams.get("space");
  const kind = ctx.url.searchParams.get("kind");
  let list = kind ? entry[kind] ?? [] : [...entry.cortical, ...entry.subcortical];
  if (space) list = list.filter((a) => a.space === space);
  json(ctx.res, 200, list);
});
route("GET", "/api/catalog/atlases/regions", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const atlas = ctx.url.searchParams.get("atlas");
  if (!subjectDetail(subject)) return json(ctx.res, 404, { detail: "unknown subject" });
  const regions = regionsFor(atlas, ctx.url.searchParams.get("hemi"));
  if (!regions) return json(ctx.res, 404, { detail: "unknown atlas" });
  json(ctx.res, 200, regions);
});
// The agent plugin's region search (tit.catalog.find_regions); the app never calls it, so the mock
// only answers with the shape: no matches.
route("GET", "/api/catalog/regions", (ctx) => {
  if (!subjectDetail(ctx.url.searchParams.get("subject"))) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, []);
});
// The sub-cortical exporter's label browser. A handful of real FreeSurfer aseg ids, with the
// voxel counts that make the list readable — enough to prove the picker writes chosen *ids* into
// `SubcorticalConfig.labels`, which is the only thing a mock can honestly prove here.
const NIFTI_LABELS = [
  { id: 10, name: "Left-Thalamus", n_voxels: 7421 },
  { id: 11, name: "Left-Caudate", n_voxels: 3610 },
  { id: 17, name: "Left-Hippocampus", n_voxels: 4188 },
  { id: 49, name: "Right-Thalamus", n_voxels: 7305 },
  { id: 53, name: "Right-Hippocampus", n_voxels: 4260 },
];
route("GET", "/api/catalog/nifti/labels", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!subjectDetail(subject)) return json(ctx.res, 404, { detail: "unknown subject" });
  const path = ctx.url.searchParams.get("path");
  // The server jails `path` to the project and 404s anything outside it; the mock reproduces the
  // shape of that answer, not the resolution itself.
  if (path && !path.includes("/derivatives/") && !path.includes("/m2m")) {
    return json(ctx.res, 404, { detail: "no readable label volume" });
  }
  json(ctx.res, 200, NIFTI_LABELS);
});
route("GET", "/api/catalog/rois", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in rois)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, rois[subject]);
});
route("POST", "/api/catalog/rois", async (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in rois)) return json(ctx.res, 404, { detail: "unknown subject" });
  const roi = await ctx.body();
  rois[subject] = rois[subject].filter((r) => r.name !== roi.name);
  rois[subject].push(roi);
  json(ctx.res, 201, roi);
});
route("DELETE", "/api/catalog/rois/:name", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const bucket = rois[subject];
  if (!bucket) return json(ctx.res, 404, { detail: "unknown subject" });
  const before = bucket.length;
  rois[subject] = bucket.filter((r) => r.name !== ctx.params.name);
  if (rois[subject].length === before) return json(ctx.res, 404, { detail: "unknown roi" });
  noContent(ctx.res);
});
route("GET", "/api/catalog/leadfields", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in leadfields)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, leadfields[subject]);
});
route("GET", "/api/catalog/flex-runs", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in flexRuns)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, flexRuns[subject]);
});
/**
 * `GET /api/catalog/flex-runs/:run/mapping` — the run's electrodes as one net's labels. The real
 * server maps the optimiser's XYZ onto *any* net the subject has (Hungarian assignment,
 * `tit/sim/montage_sources.py`) and caches the result beside the run; this mock returns the
 * precomputed mapping when the fixture has one and otherwise takes the first four electrodes of
 * the net, which is all a UI test can tell apart.
 */
route("GET", "/api/catalog/flex-runs/:run/mapping", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const net = ctx.url.searchParams.get("eeg_net");
  const run = (flexRuns[subject] ?? []).find((r) => r.name === ctx.params.run);
  if (!run) return json(ctx.res, 404, { detail: "unknown run" });
  const detail = subjectDetail(subject);
  if (!net || !detail?.eeg_nets.some((n) => n.replace(/\.csv$/, "") === net.replace(/\.csv$/, ""))) return json(ctx.res, 404, { detail: "unknown net" });
  const stem = (n) => n.replace(/\.csv$/, "");
  const known = (run.mappings ?? []).find((m) => stem(m.eeg_net) === stem(net));
  if (known) return json(ctx.res, 200, known);
  const labels = electrodesFor(net);
  const pairs = [];
  for (let i = 0; i + 1 < labels.length && pairs.length < 2; i += 2) pairs.push([labels[i], labels[i + 1]]);
  json(ctx.res, 200, { eeg_net: net, pairs });
});
route("GET", "/api/catalog/ex-runs", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const entry = exRuns[subject];
  if (!entry) return json(ctx.res, 404, { detail: "unknown subject" });
  const kind = ctx.url.searchParams.get("kind");
  json(ctx.res, 200, kind ? entry[kind] ?? [] : [...entry.ex, ...entry.mex]);
});
// Authored asymmetric candidate fixture: scalable pagination without generated science fields.
// Ids follow the real grammar per kind: a flex history's own candidate ids (`trial-<n>` here), and
// `ex-<row index>` for ex/mEx (`tit.opt.candidate_catalog._ex_rows`).
const candidateFixture = JSON.parse(readFileSync(join(fixturesDir, "optimization_candidates.json"), "utf8"));
// An ex/mEx row carries its `final_output.csv` row (`csv`), in the columns the real server answers for
// that kind (fixtures/contracts/candidate_detail_<kind>.json). The montages and numbers are authored
// (a distinct first electrode per row, ex splits 0.5-1.5 mA), so every column sorts apart.
function mockExCandidate(subject, kind, index) {
  const base = candidateDetails[kind].candidate;
  const electrode = (n) => `E${String((n % 185) + 1).padStart(3, "0")}`;
  const pairs = base.pairs.map((_, p) => [electrode(7 * index + 2 * p), electrode(7 * index + 2 * p + 1)]);
  const ch1 = (5 + (index % 11)) / 10, ch2 = (15 - (index % 11)) / 10;
  const suffix = kind === "ex" ? `_I1-${ch1.toFixed(1)}mA_I2-${ch2.toFixed(1)}mA` : base.csv.Montage.match(/_I-[\d.]+mA$/)[0];
  const roi = 0.1 + ((index * 17) % 60) / 400, gm = 0.08 + ((index * 23) % 60) / 1000, carrier = 0.9 + ((index * 29) % 60) / 100;
  const values = {
    Montage: pairs.map((pair) => pair.join("_")).join(" <> ") + suffix, Current_Ch1_mA: ch1.toFixed(1), Current_Ch2_mA: ch2.toFixed(1),
    TImax_ROI: 0.3 + ((index * 37) % 60) / 100, TImean_ROI: roi, TImean_GM: gm, Focality: roi / gm, Composite_Index: (roi * roi) / gm,
    HFpeak_Focality: carrier, TI_Selectivity: roi / gm / carrier,
  };
  const csv = Object.fromEntries(Object.keys(base.csv).map((column) => [column, typeof values[column] === "number" ? values[column].toFixed(4) : values[column]]));
  return { ...base, id: `ex-${index}`, objective: Number(csv.Composite_Index), csv, pairs, currents_mA: kind === "ex" ? [ch1, ch2] : base.currents_mA, comparison_key: `${subject}:${kind}:authored-domain` };
}
function mockCandidates(ctx) {
  const subject = ctx.url.searchParams.get("subject");
  const kind = ctx.url.searchParams.get("kind");
  if (!(subject in flexRuns) || !["flex", "ex", "mex"].includes(kind)) return null;
  return Array.from({ length: 60 }, (_, index) => kind === "flex" ? {
    ...candidateFixture.candidates[index % 2], id: `trial-${index + 1}`,
    comparison_key: `${subject}:${kind}:authored-domain`,
  } : mockExCandidate(subject, kind, index));
}
// What the real `candidate_detail` resolves for each kind, generated by
// dev/make_contract_fixtures.py from a synthetic project: flex replays the recorded poses and
// carrier currents, ex/mEx a net montage at the CSV's currents. The request's own subject, run and
// candidate are stamped in the way the server derives them: the montage is
// `candidate_<sha256("<kind>/<run>/<id>")[:16]>` and its provenance names the request.
const candidateDetails = Object.fromEntries(
  ["flex", "ex", "mex"].map((kind) => [kind, loadJson(join("contracts", `candidate_detail_${kind}.json`)).response]),
);
function candidateMontageName(kind, run, id) {
  return `candidate_${createHash("sha256").update(`${kind}/${run}/${id}`).digest("hex").slice(0, 16)}`;
}
route("GET", "/api/catalog/optimization-candidates", (ctx) => {
  const rows = mockCandidates(ctx);
  if (!rows) return json(ctx.res, 404, { detail: "unknown subject or kind" });
  const sort = ctx.url.searchParams.get("sort") ?? "roi_mean";
  const direction = ctx.url.searchParams.get("descending") === "false" ? 1 : -1;
  // As `list_candidates`: an ex/mEx CSV column (Montage as text), the objective, or a metric.
  const value = (row) => sort === "objective" ? row.objective : row.csv && sort in row.csv ? (sort === "Montage" ? row.csv.Montage : Number(row.csv[sort])) : row.metrics[sort] ?? 0;
  rows.sort((a, b) => { const x = value(a), y = value(b); return direction * (x < y ? -1 : x > y ? 1 : 0); });
  const offset = Math.max(0, Number(ctx.url.searchParams.get("offset") ?? 0));
  const limit = Math.max(1, Math.min(100, Number(ctx.url.searchParams.get("limit") ?? 50)));
  json(ctx.res, 200, { candidates: rows.slice(offset, offset + limit), total: rows.length, legacy: false });
});
route("GET", "/api/catalog/optimization-candidates/:candidate", (ctx) => {
  const candidate = mockCandidates(ctx)?.find((row) => row.id === ctx.params.candidate);
  if (!candidate) return json(ctx.res, 404, { detail: "unknown candidate" });
  const kind = ctx.url.searchParams.get("kind");
  const run = ctx.url.searchParams.get("run");
  const config = structuredClone(candidateDetails[kind].simulation_config);
  config.subject_id = ctx.url.searchParams.get("subject");
  const montage = config.montages[0];
  montage.name = candidateMontageName(kind, run, candidate.id);
  montage.provenance = { ...montage.provenance, kind, run, candidate_id: candidate.id };
  json(ctx.res, 200, { candidate, simulation_config: config });
});
route("GET", "/api/catalog/optimization-candidates/:candidate/mapping", (ctx) => {
  const candidate = candidateFixture.candidates.find((row) => row.id === ctx.params.candidate);
  if (!candidate) return json(ctx.res, 404, { detail: "unknown candidate" });
  const positions = candidate.positions;
  json(ctx.res, 200, { eeg_net: ctx.url.searchParams.get("eeg_net"), pairs: [["E020", "E074"], ["E101", "E133"]], optimized_positions: positions, mapped_positions: positions, distances: [0, 0, 0, 0] });
});
// The pictures a simulation saved of itself (`tit/catalog.py::simulation_figures`): the montage
// visualisation under `<sim>/<TI|mTI>/montage_imgs/<name>_highlighted_visualization.png`.
route("GET", "/api/catalog/simulations/:name/figures", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const sim = (simulations[subject] ?? []).find((s) => s.name === ctx.params.name);
  if (!sim) return json(ctx.res, 404, { detail: "unknown subject or simulation" });
  json(ctx.res, 200, simulationFigures[`${subject}/${ctx.params.name}`] ?? []);
});
route("GET", "/api/catalog/simulations/:name/networks", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const sim = (simulations[subject] ?? []).find((s) => s.name === ctx.params.name);
  if (!sim) return json(ctx.res, 404, { detail: "unknown subject or simulation" });
  const networks = simulationNetworks[`${subject}/${ctx.params.name}`] ?? { networks: [], assessed: [], has_edges: false, renders: [] };
  json(ctx.res, 200, { own_assessed: [], ...networks });
});
route("GET", "/api/catalog/analyses", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const simulation = ctx.url.searchParams.get("simulation");
  if (!(subject in simulations)) return json(ctx.res, 404, { detail: "unknown subject" });
  if (!simulations[subject].some((s) => s.name === simulation)) return json(ctx.res, 404, { detail: "unknown simulation" });
  const stats = (median) => ({ median, p25: median * 0.8, p75: median * 1.2 });
  const measured = (simulationNetworks[`${subject}/${simulation}`]?.assessed ?? []).map(({ name, pairs, n_streamlines }) => {
    const network = { name, pairs, n_streamlines };
    const dir = `/mnt/example/derivatives/SimNIBS/sub-${subject}/Simulations/${simulation}/tract`;
    return {
      name: `tract__${network.name}`, space: "subject", analysis_space: null, field: "", roi: network.name,
      csv: `${dir}/${network.name}.csv`, json: `${dir}/summary.json`, msh: null, nifti: null, pdf: null,
      figures: [{ path: `${dir}/${network.name}_histogram.png`, kind: "image", label: "histogram" }], scene: `${dir}/${network.name}.tetravox.json`,
      network: { ...network, metrics: { ti_along_mean: stats(0.1), ti_max_mean: stats(0.3), ti_avg_mean: stats(0.2), align_index: stats(0.5) } },
    };
  });
  json(ctx.res, 200, [...(analyses[subject]?.[simulation] ?? []), ...measured]);
});
route("GET", "/api/catalog/analyses/:name/summary", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const simulation = ctx.url.searchParams.get("simulation");
  const list = analyses[subject]?.[simulation] ?? [];
  if (!list.some((a) => a.name === ctx.params.name)) return json(ctx.res, 404, { detail: "unknown analysis" });
  json(ctx.res, 200, analysisSummaryCsv);
});
route("GET", "/api/catalog/reports", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in reports)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, reports[subject]);
});
route("GET", "/api/catalog/tissue-analysis", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!subjects.subjects.some((s) => s.id === subject)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, tissueAnalysisFor(subject));
});
route("GET", "/api/catalog/freehand", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in freehand)) return json(ctx.res, 404, { detail: "unknown subject" });
  json(ctx.res, 200, freehand[subject]);
});
route("PUT", "/api/catalog/freehand/:name", async (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in freehand)) return json(ctx.res, 404, { detail: "unknown subject" });
  const cfg = await ctx.body();
  cfg.name = ctx.params.name;
  freehand[subject] = freehand[subject].filter((f) => f.name !== ctx.params.name);
  freehand[subject].push(cfg);
  json(ctx.res, 200, cfg);
});
route("DELETE", "/api/catalog/freehand/:name", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!(subject in freehand)) return json(ctx.res, 404, { detail: "unknown subject" });
  const index = freehand[subject].findIndex((entry) => entry.name === ctx.params.name);
  if (index < 0) return json(ctx.res, 404, { detail: "unknown placement" });
  freehand[subject].splice(index, 1);
  noContent(ctx.res);
});
route("GET", "/api/catalog/group", (ctx) => json(ctx.res, 200, groupCatalog));
// One group-statistics run's detail (`tit/catalog.py::group_stats_detail`). The `?empty=1` variant
// is the failed-run state the Results pane must be able to explain: a directory holding nothing
// but a log, and the reason from that log.
route("GET", "/api/catalog/group/stats/:name", (ctx) => {
  const type = ctx.url.searchParams.get("type");
  if (!groupCatalog.stats.some((s) => s.name === ctx.params.name && s.type === type))
    return json(ctx.res, 404, { detail: "unknown group-statistics run" });
  if (ctx.url.searchParams.get("empty") === "1") {
    const log = groupStatsDetail.artifacts.find((a) => a.kind === "log");
    return json(ctx.res, 200, {
      ...groupStatsDetail,
      status: "empty",
      reason:
        "Analysis failed: No voxel could be tested. Every voxel with data has zero within-group variance.",
      results: [],
      clusters: null,
      artifacts: [log],
    });
  }
  json(ctx.res, 200, groupStatsDetail);
});
route("GET", "/api/catalog/notes", (ctx) => json(ctx.res, 200, notes));
route("PUT", "/api/catalog/notes", async (ctx) => {
  const body = await ctx.body();
  notes = { text: body.text ?? "", updated_at: nowIso() };
  json(ctx.res, 200, notes);
});
// R1: the Overview page's one aggregate read. Deliberately the ONLY route this page needs -- a
// spec counting requests here is counting the whole page.
route("GET", "/api/catalog/overview", (ctx) => json(ctx.res, 200, overview));
route("GET", "/api/catalog/project-summary", (ctx) => {
  const now = new Date().toISOString();
  json(ctx.res, 200, {
    identity: { name: "Example project", path: "/projects/example", created_at: null },
    storage: { state: "ready", total_bytes: 30 * 1024 ** 3, derivatives: [{ name: "SimNIBS", bytes: 20 * 1024 ** 3 }, { name: "freesurfer", bytes: 5 * 1024 ** 3 }], other_bytes: 5 * 1024 ** 3, scanned_at: now },
    activity: { days: [{ date: now.slice(0, 10), count: 3 }], recent: [{ id: "overview-recent", kind: "sim", state: "succeeded", subject_ids: ["ernie"], created_at: now }], last_activity_at: now, history_since: now },
  });
});


// ---------------------------------------------------------------------------------- scene (v1)
// The six `GET /api/scene/*` routes (plan of record `docs/dev/DECISIONS.md § 2026-09-04 (Scene service and retained pages)` §2.1). They
// exist here for two reasons, each with the failure it prevents:
//
//  - `contract.test.ts` asserts that every operation the contract declares is exercised against
//    this server. Six declared-but-unimplemented paths made that gate red for three lanes.
//  - The run pages' scene pane must be drivable offscreen without the dev container, so the mock
//    serves the SAME `TVSC1` fixtures lane SCB's renderer tests read
//    (`tests/fixtures/scene/{skin,gm}.tvsc`) rather than a second, hand-written encoding that
//    could disagree with the format.
//
// `gm.tvsc` is served for BOTH `part=gm` and the labels payload, which is not a shortcut: the
// labels payload is defined as the gm positions plus their labels, and serving one file makes the
// alignment the client checks (same vertex count, same first and last vertex) true by construction
// — exactly as the real server derives its labels from the bytes it served for `gm`.
const SCENE_PARTS = { skin: "skin.tvsc", gm: "gm.tvsc" };
const sceneFile = (name) => readFileSync(fixturePath("scene", name));

/** Header + positions of a TVSC1 payload — enough for the manifest's counts and the bbox. */
function readTvscHead(buf) {
  const view = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  const vertexCount = view.getUint32(8, true);
  const indexCount = view.getUint32(12, true);
  const box = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
  for (let v = 0; v < vertexCount; v += 1) {
    for (let axis = 0; axis < 3; axis += 1) {
      const value = view.getFloat32(32 + v * 12 + axis * 4, true);
      if (value < box[axis]) box[axis] = value;
      if (value > box[axis + 3]) box[axis + 3] = value;
    }
  }
  return { vertexCount, triangles: indexCount / 3, bytes: buf.byteLength, bbox: box };
}
const sceneParts = Object.fromEntries(
  Object.entries(SCENE_PARTS).map(([id, file]) => {
    const bytes = sceneFile(file);
    return [id, { bytes, head: readTvscHead(bytes) }];
  }),
);
const sceneBbox = [0, 1, 2, 3, 4, 5].map((i) =>
  i < 3
    ? Math.min(...Object.values(sceneParts).map((p) => p.head.bbox[i]))
    : Math.max(...Object.values(sceneParts).map((p) => p.head.bbox[i])),
);
/**
 * `focus_bbox` — what a pane frames rather than what the scene contains, computed the way
 * `tit/scene/build.py::focus_bbox` computes it: every part's box with its floor raised to the
 * lowest **gm** vertex. On the real subjects that cuts the neck off (sub-ernie's skin reaches
 * z = -128.9 mm against -50.7 for grey matter); on these ellipsoid fixtures it cuts the bottom of
 * the larger shell off, which is enough for the pane's plumbing to be exercised offscreen.
 */
const sceneFocusFloorZ = sceneParts.gm.head.bbox[2];
const scenePartFocus = (part) => [
  part.bbox[0],
  part.bbox[1],
  Math.max(part.bbox[2], sceneFocusFloorZ),
  part.bbox[3],
  part.bbox[4],
  part.bbox[5],
];
const sceneFocusBbox = [
  sceneBbox[0],
  sceneBbox[1],
  Math.max(sceneBbox[2], sceneFocusFloorZ),
  sceneBbox[3],
  sceneBbox[4],
  sceneBbox[5],
];

/** The `gm.tvsc` fixture bands its vertices into exactly 32 labels (lane SCB's generator). */
const SCENE_LABEL_COUNT = 32;
function sceneLegendFor(atlasId) {
  const rows = regionsFor(atlasId, "both");
  if (!rows) return null;
  return rows.slice(0, SCENE_LABEL_COUNT).map((r, i) => ({
    label: i + 1,
    id: r.id,
    hemi: r.hemi ?? (i % 2 === 0 ? "lh" : "rh"),
    name: r.name,
    color: `#${(((i + 1) * 0x3b7f4d) & 0xffffff).toString(16).padStart(6, "0")}`,
  }));
}
function sceneCorticalAtlases(subject) {
  return (atlases[subject]?.cortical ?? []).filter((a) => sceneLegendFor(a.id));
}
/**
 * Electrode positions on the skin fixture's own ellipsoid, by a deterministic Fibonacci spiral —
 * so a marker really does land on the surface the pane draws, which is what makes a click test
 * meaningful. The semi-axes come from the served payload's bbox, never from a second constant.
 */
function sceneElectrodePositions(names) {
  const r = [0, 1, 2].map((i) => (sceneParts.skin.head.bbox[i + 3] - sceneParts.skin.head.bbox[i]) / 2);
  const golden = Math.PI * (3 - Math.sqrt(5));
  return names.map((name, i) => {
    // Upper hemisphere only: an EEG net has no electrodes under the chin.
    const z = 1 - (i / Math.max(1, names.length)) * 0.9;
    const radius = Math.sqrt(Math.max(0, 1 - z * z));
    const theta = golden * i;
    return { name, world: [r[0] * radius * Math.cos(theta), r[1] * radius * Math.sin(theta), r[2] * z] };
  });
}

/**
 * The 404 `detail` every `/api/scene/*` route answers a subject-level problem with, or `null` when
 * there is none — the same two sentences, in the same order, as
 * `tit/server/routes/scene.py::_scene_subject`.
 *
 * Why it is copied rather than approximated: until 2026-09-04 all six routes here answered
 * `"Unknown subject: <id>"`, which is what the real server used to say and stopped saying in the
 * same round (lane FIX-B). A mock that keeps yesterday's wording lets a spec be written against a
 * sentence the product no longer sends, and that spec then passes for ever without having been
 * true (`docs/dev/DECISIONS.md § 2026-09-04 (Scene service and retained pages)` O2).
 *
 * Both branches are data-driven off `subjects.json`'s own `has_m2m`, so they follow the fixtures
 * rather than a second list. The shipped fixture set has no subject without a head model —
 * `TIT_MOCK_SUBJECTS_NO_M2M` (comma-separated ids) is how a test reaches that branch without
 * adding a fourth subject to a fixture five other suites count.
 */
const MOCK_NO_M2M = new Set(
  (process.env.TIT_MOCK_SUBJECTS_NO_M2M ?? "").split(",").map((s) => s.trim()).filter(Boolean),
);
/** "101" before "ernie" before "MNI152" — `tit.paths.natural_key`'s order, which is the order the
 *  real server lists ids in. */
function naturalCompare(a, b) {
  const split = (s) => s.split(/(\d+)/).filter(Boolean);
  const [xa, xb] = [split(a), split(b)];
  for (let i = 0; i < Math.max(xa.length, xb.length); i += 1) {
    const l = xa[i];
    const r = xb[i];
    if (l === undefined) return -1;
    if (r === undefined) return 1;
    const ln = /^\d+$/.test(l);
    const rn = /^\d+$/.test(r);
    if (ln && rn) {
      if (Number(l) !== Number(r)) return Number(l) - Number(r);
    } else if (ln !== rn) {
      return ln ? -1 : 1;
    } else if (l.toLowerCase() !== r.toLowerCase()) {
      return l.toLowerCase() < r.toLowerCase() ? -1 : 1;
    }
  }
  return 0;
}
function sceneSubjectProblem(subject) {
  const row = subjects.subjects.find((s) => s.id === subject);
  if (!row || !subjectDetails[subject]) {
    const known = subjects.subjects.map((s) => s.id).sort(naturalCompare).join(", ");
    return `This project has no subject '${subject}'. It has: ${known || "no subjects at all"}.`;
  }
  if (row.has_m2m === false || MOCK_NO_M2M.has(subject)) {
    return (
      `${subject} has no head model yet: m2m_${subject}/ does not exist. ` +
      `Run Pre-processing (charm) on ${subject} to create it.`
    );
  }
  return null;
}

route("GET", "/api/scene/manifest", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const detail = subjectDetail(subject);
  json(
    ctx.res,
    200,
    {
      subject,
      space: "subject-ras",
      bbox: sceneBbox,
      focus_bbox: sceneFocusBbox,
      parts: Object.entries(sceneParts).map(([id, part]) => ({
        id,
        kind: "surface",
        triangles: part.head.triangles,
        vertices: part.head.vertexCount,
        bytes: part.head.bytes,
        fingerprint: `mock-${id}-${part.head.vertexCount}`,
        url: `/api/scene/surface?subject=${encodeURIComponent(subject)}&part=${id}`,
        simplified: false,
        within_budget: true,
        max_deviation_mm: 0,
        bbox: part.head.bbox,
        focus_bbox: scenePartFocus(part.head),
      })),
      nets: (detail.eeg_nets ?? []).map((name) => ({
        name,
        electrodes: NET_SIZES[name] ?? 128,
        url: `/api/scene/electrodes?subject=${encodeURIComponent(subject)}&net=${encodeURIComponent(name)}`,
      })),
      atlases: sceneCorticalAtlases(subject).map((a) => ({
        id: a.id,
        hemispheres: a.hemispheres ?? ["lh", "rh"],
        regions: (sceneLegendFor(a.id) ?? []).length,
        url: `/api/scene/regions?subject=${encodeURIComponent(subject)}&atlas=${encodeURIComponent(a.id)}`,
      })),
      volumes: [
        {
          id: "labeling",
          url: `/api/files/raw${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}/m2m_${subject}/segmentation/labeling.nii.gz`,
        },
      ],
      cache: { state: "ready", built_ms: 0 },
    },
    { "x-scene-cache": "hit", "x-scene-build-ms": "0" },
  );
});

function sceneTvsc(ctx, bytes, etag) {
  const headers = {
    etag,
    "cache-control": "private, max-age=0, must-revalidate",
    "x-scene-cache": "hit",
    "x-scene-build-ms": "0",
  };
  if ((ctx.req.headers["if-none-match"] ?? "") === etag) {
    ctx.res.writeHead(304, headers);
    return ctx.res.end();
  }
  ctx.res.writeHead(200, { "content-type": "application/octet-stream", "content-length": bytes.byteLength, ...headers });
  ctx.res.end(bytes);
}

route("GET", "/api/scene/surface", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const part = ctx.url.searchParams.get("part");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const entry = sceneParts[part];
  if (!entry) return json(ctx.res, 404, { detail: `Unknown scene part '${part}'; expected one of gm, skin` });
  sceneTvsc(ctx, entry.bytes, `"mock-${part}"`);
});

route("GET", "/api/scene/labels", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const atlas = ctx.url.searchParams.get("atlas");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  if (!sceneLegendFor(atlas)) {
    const available = sceneCorticalAtlases(subject).map((a) => a.id).join(", ");
    return json(ctx.res, 404, { detail: `${subject} has no cortical atlas '${atlas}'; available: ${available}` });
  }
  sceneTvsc(ctx, sceneParts.gm.bytes, `"mock-labels-${atlas}"`);
});

route("GET", "/api/scene/regions", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const atlas = ctx.url.searchParams.get("atlas");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const legend = sceneLegendFor(atlas);
  if (!legend) {
    const available = sceneCorticalAtlases(subject).map((a) => a.id).join(", ");
    return json(ctx.res, 404, { detail: `${subject} has no cortical atlas '${atlas}'; available: ${available}` });
  }
  json(ctx.res, 200, {
    atlas,
    subject,
    aligned_to: "gm",
    vertices: sceneParts.gm.head.vertexCount,
    radius_mm: 3.0,
    labelled_fraction: 1,
    legend,
    url: `/api/scene/labels?subject=${encodeURIComponent(subject)}&atlas=${encodeURIComponent(atlas)}`,
    cache: { state: "ready", built_ms: 0 },
  });
});

route("GET", "/api/scene/electrodes", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const net = ctx.url.searchParams.get("net");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const detail = subjectDetail(subject);
  // The real route takes a net's file name (`net in pm.list_eeg_caps(subject)`), a warped cap's
  // included; the fixture's stem spelling is still taken for the pages that send it.
  if (!(detail.eeg_nets ?? []).includes(net) && !capsOnSubject(subject).has(net)) return json(ctx.res, 404, { detail: `${subject} has no EEG net file '${net}'` });
  const names = electrodesFor(net);
  json(ctx.res, 200, {
    net,
    space: "subject-ras",
    electrodes: sceneElectrodePositions(names),
    reference: sceneElectrodePositions(["ref"]).map((e) => ({ ...e, name: "Cz" })),
    fiducials: sceneElectrodePositions(["Nz", "LPA", "RPA"]),
  });
});

// Target previews use a separate read-only embed. The mock checks its wiring and replacement;
// actual mask generation and anatomical alignment are covered by backend/real-library tests.
route("POST", "/api/scene/target-preview", async (ctx) => {
  const { subject, roi } = (await ctx.body()) ?? {};
  if (!subject || !roi || !["mask", "subcortical", "spherical", "saved"].includes(roi.kind)) {
    return json(ctx.res, 422, { detail: "A subject and a supported target are required." });
  }
  const scene = sceneFor("subject", [
    { path: `/mock/${subject}/T1.nii.gz`, colormap: "grayscale", visible: true, opacity: 1 },
    { path: `/mock/${subject}/${roi.kind}-target.nii.gz`, colormap: "lut", visible: true, opacity: 0.7 },
  ], null);
  json(ctx.res, 200, { scene, note: "Target extent in subject space; analysis/search applies its tissue and mesh settings." });
});

// ---------------------------------------------------------------------------------- tract (v1)
// `tit/server/routes/tract.py`, on one authored network for `ernie`. `101` has QSIPrep and no
// network (the empty state's action); every other subject has neither. Mock-only:
// `POST /api/__mock/tract {"subjects": ["ernie", "101"]}` gives others the same network, for a
// group analysis, and `{"outdated": "ernie/Thalamus"}` changes that simulation after everything
// measured in it, and `{"leftover": "ernie/Thalamus/<name>"}` leaves the `.trx` of a cancelled job
// there, with nothing recorded of it; `/api/__mock/reset` takes all of it back.
let tractSubjects = new Set(["ernie"]);
/** Simulations whose whole-tractogram measurement is older than the simulation. */
const tractOutdated = new Set();
/** `<simulation>/tract/<network>.csv`: each network's own table, by simulation then name. */
const tractTables = new Map();
route("POST", "/api/__mock/tract", async (ctx) => {
  const { subjects, outdated, leftover } = (await ctx.body()) ?? {};
  if (subjects || !(outdated || leftover)) tractSubjects = new Set(subjects ?? ["ernie"]);
  if (outdated) {
    // `catalog.simulation_networks` leaves out an out-of-date `all` and marks the others not current.
    const was = simulationNetworks[outdated];
    if (was.has_edges) tractOutdated.add(outdated);
    simulationNetworks[outdated] = { ...was, networks: was.networks.filter((name) => name !== "all"), assessed: was.assessed.map((a) => ({ ...a, current: false })), has_edges: false };
  }
  if (leftover) {
    const [subject, simulation, name] = leftover.split("/");
    const key = `${subject}/${simulation}`;
    const was = simulationNetworks[key];
    simulationNetworks[key] = { ...was, networks: [...new Set([...was.networks, name])].sort(), assessed: was.assessed.filter((a) => a.name !== name) };
  }
  json(ctx.res, 200, { subjects: [...tractSubjects] });
});
const TRACT_REGIONS = [
  { name: "lh.insula", cortical: true },
  { name: "lh.precentral", cortical: true },
  { name: "Left-Thalamus-Proper", cortical: false },
  { name: "Brain-Stem", cortical: false },
  { name: "Right-Thalamus-Proper", cortical: false },
];
const TRACT_EDGES = [
  { region_a: "lh.precentral", region_b: "Brain-Stem", n: 600 },
  { region_a: "lh.insula", region_b: "Left-Thalamus-Proper", n: 300 },
  { region_a: "lh.precentral", region_b: "Left-Thalamus-Proper", n: 95 },
  { region_a: "lh.insula", region_b: "lh.precentral", n: 3 },
  { region_a: "Right-Thalamus-Proper", region_b: "lh.precentral", n: 12 },
].map((edge, edge_id) => ({ edge_id, ...edge, share: edge.n / 998 }));
const tractMasks = new Map(); // `${subject}/${name}` -> TractMask
const TRACT_FINGERPRINT = "mock-tract-fingerprint";
function tractSubjectProblem(res, subject) {
  if (subjectDetail(subject)) return false;
  json(res, 404, { detail: `This project has no subject '${subject}'.` });
  return true;
}
const tractEdge = (a, b) => TRACT_EDGES.find((e) => (e.region_a === a && e.region_b === b) || (e.region_a === b && e.region_b === a));
route("GET", "/api/tract/manifest", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  if (!tractSubjects.has(subject)) return json(ctx.res, 200, { available: false, qsiprep_available: subject === "101", tractogram_available: false, regions: [] });
  json(ctx.res, 200, { available: true, qsiprep_available: true, tractogram_available: true, atlas: "DK40", n_streamlines: 1000, n_edges: TRACT_EDGES.length, frac_both_ends_assigned: 0.998, qc_passed: true, fingerprint: TRACT_FINGERPRINT, regions: TRACT_REGIONS });
});
route("GET", "/api/tract/edges", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  if (!tractSubjects.has(subject)) return json(ctx.res, 404, { detail: `sub-${subject} has no network yet.` });
  const seeds = ctx.url.searchParams.getAll("seed");
  const unknown = seeds.filter((s) => !TRACT_REGIONS.some((r) => r.name === s));
  if (unknown.length || seeds.length === 0) return json(ctx.res, 422, { detail: `Unknown region(s): ${unknown.join(", ")}` });
  json(ctx.res, 200, { edges: TRACT_EDGES.filter((e) => seeds.includes(e.region_a) || seeds.includes(e.region_b)) });
});
// `tit/tract/presets.py::resolve_preset`'s answer on the authored network above: one same-side set
// with an opposite edge, one that is never filtered, one with absent labels, one with no streamline.
const noOpposite = { opposite_pairs: [], n_opposite: 0, right_thalamus_to_left_cortex: 0, left_thalamus_to_right_cortex: 0 };
const TRACT_PRESETS = [
  { id: "posterior_thalamocortical", label: "Posterior thalamocortical", seeds: ["Left-Thalamus-Proper", "Right-Thalamus-Proper"], same_side: true, pairs: [["lh.precentral", "Left-Thalamus-Proper"]], n_edges: 1, n_streamlines: 95, opposite_pairs: [["Right-Thalamus-Proper", "lh.precentral"]], n_opposite: 12, right_thalamus_to_left_cortex: 12, left_thalamus_to_right_cortex: 0, missing: [], reason: null },
  { id: "precentral_brainstem", label: "Precentral-brainstem", seeds: ["Brain-Stem"], same_side: false, pairs: [["lh.precentral", "Brain-Stem"]], n_edges: 1, n_streamlines: 600, ...noOpposite, missing: [], reason: null },
  { id: "cingulate_cortical", label: "Cingulate-cortical", seeds: [], same_side: false, pairs: [], n_edges: 0, n_streamlines: 0, ...noOpposite, missing: ["lh.posteriorcingulate"], reason: "These labels are not in this network: lh.posteriorcingulate" },
  { id: "amygdala_cortical", label: "Amygdala-cortical", seeds: ["Left-Amygdala"], same_side: false, pairs: [], n_edges: 0, n_streamlines: 0, ...noOpposite, missing: [], reason: "0 streamlines join these regions in this network." },
];
const ownNetworks = new Map();
/** `tit/tract/own.py`: a name must be a streamline file, an empty body is refused, "shifted" stands for a file in another space. */
route("GET", "/api/tract/own", (ctx) => json(ctx.res, 200, { networks: ownNetworks.get(ctx.url.searchParams.get("subject")) ?? [] }));
route("POST", "/api/tract/own", async (ctx) => {
  const name = ctx.url.searchParams.get("name") ?? "";
  const subject = ctx.url.searchParams.get("subject");
  const stem = name.replace(/\.(trx|tck|trk)$/i, "");
  if (stem === name) return json(ctx.res, 422, { detail: `${name} is not a streamline file: choose a .trx, .tck or .trk file.` });
  if (stem.includes("shifted")) return json(ctx.res, 422, { detail: "Only 0.0% of this file's points fall inside this head model's brain (at least 95% is needed; 0.0% are inside the head)." });
  const record = {
    name: stem, source_filename: name, file: name, sha256: "0", atlas: "DK40", n_streamlines: 100, n_both_ends_labelled: 90, n_unlabelled: 10,
    unlabelled_means: "an end more than 3 mm from any DK40 region",
    checks: { coordinates: "read as world RAS mm, not transformed", n_streamlines: 100, n_points: 5000, fraction_points_in_brain: 1, fraction_points_in_head: 1, minimum_fraction_in_brain: 0.95, checked_against: "final_tissues.nii.gz", not_proven: "They cannot prove the file was made for this subject." },
  };
  ownNetworks.set(subject, [...(ownNetworks.get(subject) ?? []).filter((r) => r.name !== stem), record]);
  json(ctx.res, 201, record);
});
route("GET", "/api/tract/presets", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  if (!tractSubjects.has(subject)) return json(ctx.res, 404, { detail: `sub-${subject} has no network yet.` });
  json(ctx.res, 200, { presets: TRACT_PRESETS });
});
route("GET", "/api/tract/connections", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  const simulation = ctx.url.searchParams.get("simulation");
  if (!(simulations[subject] ?? []).some((s) => s.name === simulation)) return json(ctx.res, 404, { detail: `sub-${subject} has no simulation '${simulation}'.` });
  const key = `${subject}/${simulation}`;
  const outputs = simulationNetworks[key];
  const network = ctx.url.searchParams.get("network");
  const ranked = (pairs) => TRACT_EDGES.filter((e) => pairs?.some((p) => p.includes(e.region_a) && p.includes(e.region_b)));
  let own = null;
  if (network !== null) {
    // Its own table, or its recorded pairs in a current whole-tractogram measurement.
    own = tractTables.get(key)?.[network] ?? (outputs?.has_edges ? outputs.assessed.find((n) => n.name === network)?.pairs : undefined);
    if (!ranked(own).length) return json(ctx.res, 404, { detail: `The network '${network}' is not measured in ${simulation}.` });
  } else if (!outputs?.has_edges) {
    const problem = tractOutdated.has(key)
      ? "the simulation or the tractography changed since the whole tractogram was measured"
      : "the whole tractogram has not been measured in this simulation";
    return json(ctx.res, 404, { detail: `The connections of ${simulation} cannot be ordered: ${problem}.` });
  }
  // Authored so each metric puts a different edge first.
  json(ctx.res, 200, {
    connections: (own ? ranked(own) : TRACT_EDGES).map((e, i) => ({
      region_a: e.region_a,
      region_b: e.region_b,
      n: e.n,
      ti_along_mean: 0.1 + 0.01 * i,
      ti_max_mean: 0.3 - 0.01 * i,
      ti_avg_mean: 0.2,
      align_index: i === 1 ? 2 : 1,
    })),
  });
});
route("GET", "/api/tract/streamlines", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  if (!tractSubjects.has(subject)) return json(ctx.res, 404, { detail: `sub-${subject} has no network yet.` });
  const pairs = ctx.url.searchParams.getAll("pair").map((p) => p.split("|"));
  if (pairs.length === 0 || pairs.length > 64 || pairs.some((p) => p.length !== 2 || !tractEdge(p[0], p[1]))) {
    return json(ctx.res, 422, { detail: "Ask for 1 to 64 known region_a|region_b edges." });
  }
  // One straight line per edge, each at its own height, across the fixture head.
  const S = pairs.length;
  const P = 2 * S;
  const buffer = Buffer.alloc(32 + 12 * P + 4 * (S + 1) + 8 * S);
  buffer.write("TVSL", 0, "latin1");
  buffer.writeUInt32LE(1, 4);
  buffer.writeUInt32LE(S, 8);
  buffer.writeUInt32LE(P, 12);
  buffer.writeUInt32LE(1, 16);
  let at = 32;
  for (let s = 0; s < S; s += 1) {
    for (const x of [-40, 40]) {
      for (const value of [x, 0, 10 + 10 * s]) {
        buffer.writeFloatLE(value, at);
        at += 4;
      }
    }
  }
  for (let s = 0; s <= S; s += 1, at += 4) buffer.writeUInt32LE(2 * s, at);
  for (let s = 0; s < S; s += 1, at += 4) buffer.writeUInt32LE(s, at);
  for (let s = 0; s < S; s += 1, at += 4) buffer.writeUInt32LE(s, at);
  ctx.res.writeHead(200, { "content-type": "application/octet-stream", "content-length": buffer.byteLength });
  ctx.res.end(buffer);
});
route("POST", "/api/tract/mask", async (ctx) => {
  const { subject, name, pairs, min_count = 1, min_n = 5, overwrite = false } = (await ctx.body()) ?? {};
  if (tractSubjectProblem(ctx.res, subject)) return;
  if (!/^[A-Za-z0-9_-]+$/.test(name ?? "")) return json(ctx.res, 422, { detail: "Selection name: use letters, digits, _ -" });
  if (takesWholeName(name)) return json(ctx.res, 422, { detail: wholeNameRefusal(name) });
  if (!Array.isArray(pairs) || pairs.length === 0) return json(ctx.res, 422, { detail: "pairs is required" });
  const edges = pairs.map(([a, b]) => tractEdge(a, b));
  if (edges.some((e) => !e)) return json(ctx.res, 422, { detail: "No streamline connects a requested pair." });
  if (edges.some((e) => e.n < min_n)) return json(ctx.res, 422, { detail: `These edges have fewer than ${min_n} streamlines.` });
  const key = `${subject}/${name}`;
  if (tractMasks.has(key) && !overwrite) return json(ctx.res, 409, { detail: `A mask named '${name}' already exists; replace it or rename.` });
  const n_streamlines = edges.reduce((sum, e) => sum + e.n, 0);
  const mask = {
    name,
    path: `/mnt/example/derivatives/SimNIBS/sub-${subject}/m2m_${subject}/masks/tract-${name}.nii.gz`,
    fingerprint: TRACT_FINGERPRINT,
    stale: false,
    pairs,
    min_count,
    n_edges: pairs.length,
    n_streamlines,
    n_voxels: 4 * n_streamlines,
    volume_mm3: 4 * n_streamlines,
  };
  tractMasks.set(key, mask);
  json(ctx.res, 201, mask);
});
route("GET", "/api/tract/masks", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  json(ctx.res, 200, { masks: [...tractMasks.entries()].filter(([key]) => key.startsWith(`${subject}/`)).map(([, mask]) => mask) });
});
route("GET", "/api/tract/rankings", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (tractSubjectProblem(ctx.res, subject)) return;
  const exRun = ctx.url.searchParams.get("ex_run");
  // A succeeded ranking job of this run is what writes this result.
  const job = [...jobRegistry.values()].find((j) => j.spec.kind === "tract" && j.spec.config?.target?.ex_run === exRun && j.status.state === "succeeded");
  if (!job || !subject) return json(ctx.res, 200, { rankings: [] });
  json(ctx.res, 200, {
    rankings: [
      {
        name: job.spec.config.target.selection.name,
        ex_run: exRun,
        n_streamlines: 900,
        current_mA: [1, 1],
        n_points: 2800,
        n_points_in_leadfield_mesh: 2790,
        montages: [
          { montage: ["C3", "TP7", "FC3", "FT7"], median_sl_mean_ti_along: 0.085, pooled_mean_ti_along: 0.084, median_sl_mean_ti_max: 0.147, pooled_mean_ti_max: 0.15, median_sl_mean_ti_avg: 0.064, pooled_mean_ti_avg: 0.066, align_index: 1.29, rank_by_ti_along: 1, rank_by_ti_max: 2 },
          { montage: ["AF3", "F3", "C1", "Cz"], median_sl_mean_ti_along: 0.07, pooled_mean_ti_along: 0.071, median_sl_mean_ti_max: 0.16, pooled_mean_ti_max: 0.161, median_sl_mean_ti_avg: 0.072, pooled_mean_ti_avg: 0.073, align_index: 0.97, rank_by_ti_along: 2, rank_by_ti_max: 1 },
        ],
      },
    ],
  });
});

// ----------------------------------------------------------------------------------- caps (v1)
// `tit/server/routes/caps.py`. The subject's nets are its fixture `eeg_nets` plus whatever a warp
// added here (`subjectDetail` lists them too, as the real catalog does); every launch's
// `/api/__mock/reset` clears them, so no other spec sees a changed net list.
// Every cap is named by its FILE name, as the real routes name it (`PathManager.list_eeg_caps`,
// `tit.caps.source_caps`): the real `/api/caps/warp` answers 404 for "GSN-HydroCel-185". The
// subject fixtures still list net stems (other pages key on them), so they gain ".csv" here.
const CAP_SOURCES = ["EEG10-10_UI_Jurak_2007.csv", "GSN-HydroCel-185.csv", "GSN-HydroCel-256.csv"];
const capsWarped = new Map(); // subject -> Set(names)
const capsProject = new Set();
const capFileName = (net) => (net.endsWith(".csv") ? net : `${net}.csv`);
function capsOnSubject(subject) {
  return new Set([...(subjectDetail(subject)?.eeg_nets ?? []).map(capFileName), ...(capsWarped.get(subject) ?? [])]);
}
route("GET", "/api/caps/available", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const on = capsOnSubject(subject);
  const source = (name) => (CAP_SOURCES.includes(name) ? (name.startsWith("GSN-") ? "ti-toolbox" : "simnibs") : capsProject.has(name) ? "project" : null);
  const names = [...new Set([...CAP_SOURCES, ...capsProject, ...on])].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase()));
  json(ctx.res, 200, {
    subject,
    caps: names.map((name) => ({
      name,
      source: source(name),
      on_subject: on.has(name),
      subject_mtime: on.has(name) ? 1_750_000_000 : null,
    })),
  });
});
route("POST", "/api/caps/warp", async (ctx) => {
  const { subject, caps = [], overwrite = false } = (await ctx.body()) ?? {};
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const unknown = caps.filter((name) => !CAP_SOURCES.includes(name) && !capsProject.has(name));
  if (unknown.length) return json(ctx.res, 404, { detail: `No MNI cap named ${unknown.join(", ")}` });
  const on = capsOnSubject(subject);
  const existing = caps.filter((name) => on.has(name));
  if (existing.length && !overwrite) {
    return json(ctx.res, 409, { detail: `${existing.length} of these caps are already on ${subject} (${existing.join(", ")}); confirm overwrite to replace them.` });
  }
  const set = capsWarped.get(subject) ?? new Set();
  for (const name of caps) set.add(name);
  capsWarped.set(subject, set);
  json(ctx.res, 200, { subject, written: caps.map((name) => ({ name })) });
});
route("POST", "/api/caps/upload", async (ctx) => {
  const name = ctx.url.searchParams.get("name") ?? "";
  const text = await new Promise((resolve) => {
    let data = "";
    ctx.req.on("data", (c) => (data += c));
    ctx.req.on("end", () => resolve(data));
  });
  if (!name.endsWith(".csv") || /[\\/]/.test(name)) return json(ctx.res, 422, { detail: "The cap file name must end in .csv" });
  if (CAP_SOURCES.includes(name) || (capsProject.has(name) && ctx.url.searchParams.get("overwrite") !== "true")) {
    return json(ctx.res, 409, { detail: `The name ${name} is taken` });
  }
  const rows = String(text).split(/\r?\n/).filter((l) => l.trim());
  if (!rows.length || !rows.every((l) => /^(Electrode|ReferenceElectrode|Fiducial),[^,]+,[^,]+,[^,]+,\S/i.test(l))) {
    return json(ctx.res, 422, { detail: "Row 1: expected Electrode|ReferenceElectrode|Fiducial,x,y,z,name." });
  }
  capsProject.add(name);
  json(ctx.res, 201, { name, electrodes: rows.filter((l) => !/^fiducial/i.test(l)).length });
});
function capsNetPoints(subject, net) {
  const points = sceneElectrodePositions(electrodesFor(net));
  // GSN-HydroCel-185 carries one planted collapsed pair (E1/E2 0.5 mm apart) so the warning renders.
  if (capFileName(net) === "GSN-HydroCel-185.csv" && points.length > 1) points[1] = { ...points[1], world: points[0].world.map((v, i) => v + (i === 0 ? 0.5 : 0)) };
  return points;
}
route("GET", "/api/caps/inspect", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const net = ctx.url.searchParams.get("net");
  const compare = ctx.url.searchParams.get("compare");
  const problem = sceneSubjectProblem(subject);
  if (problem) return json(ctx.res, 404, { detail: problem });
  const on = capsOnSubject(subject);
  for (const name of [net, compare].filter(Boolean)) {
    if (!on.has(name)) return json(ctx.res, 404, { detail: `${subject} has no EEG net file '${name}'` });
  }
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const round = (v) => Math.round(v * 1000) / 1000;
  const points = capsNetPoints(subject, net);
  const other = compare ? capsNetPoints(subject, compare) : [];
  const nearest = (p, list, skip) => list.reduce((best, q, j) => (j === skip ? best : !best || dist(p.world, q.world) < best.d ? { q, d: dist(p.world, q.world) } : best), null);
  const collapsed = [];
  const electrodes = points.map((p, i) => {
    const nn = nearest(p, points, i);
    for (let j = i + 1; j < points.length; j++) if (dist(p.world, points[j].world) < 2) collapsed.push({ a: p.name, b: points[j].name, distance_mm: round(dist(p.world, points[j].world)) });
    const row = { name: p.name, world: p.world.map(round), nn_mm: round(nn.d), nn_name: nn.q.name, scalp_mm: round((i % 7) * 0.3) };
    if (compare) {
      const m = nearest(p, other, -1);
      Object.assign(row, { compare_name: m.q.name, compare_mm: round(m.d) });
    }
    return row;
  });
  const nn = electrodes.map((e) => e.nn_mm).sort((a, b) => a - b);
  const cmp = electrodes.map((e) => e.compare_mm).filter((v) => v !== undefined).sort((a, b) => a - b);
  json(ctx.res, 200, {
    subject,
    net,
    collapse_mm: 2,
    electrodes,
    collapsed,
    duplicate_names: [],
    summary: { count: electrodes.length, nn_min_mm: nn[0], nn_median_mm: nn[Math.floor(nn.length / 2)], nn_max_mm: nn[nn.length - 1], scalp_median_mm: 0.9, scalp_max_mm: 1.8 },
    compare: compare ? { net: compare, electrodes: other.map((p) => ({ name: p.name, world: p.world.map(round) })), median_mm: cmp[Math.floor(cmp.length / 2)], max_mm: cmp[cmp.length - 1] } : null,
  });
});

// ---------------------------------------------------------------------------------- guide (v1)
// The five `GET /api/guide/*` routes (docs/dev/DECISIONS.md § 2026-09-05 (Overview, batch execution and explicit viewing) R4). The fixed guide scene is
// the same shapes as `/api/scene/*` with every project-dependent part removed: no `subject`, no
// cache state, no 202. It reuses the SAME TVSC1 fixtures the scene routes serve, for the reason
// the scene block gives — a second hand-written encoding could disagree with the format — and it
// answers identically no matter which subjects a page has selected, which is precisely what the
// guide gate counts requests for.
const guideRoot = join(here, "../../../tit/scene/guide");
const subcorticalPart = JSON.parse(readFileSync(join(guideRoot, "manifest.json"), "utf8")).parts.find(p => p.id === "subcortical");
const subcorticalLegend = JSON.parse(readFileSync(join(guideRoot, "legends/labeling.nii.gz.json"), "utf8"));
const GUIDE_ATLASES = ["DK40", "HCP_MMP1", "labeling.nii.gz"];
/**
 * The MNI152 guide (`?guide=mni`, 2026-09-17): the same shapes, different anatomy and a different
 * atlas list. The bytes are the Ernie fixtures on purpose — what a spec checks here is that the
 * pane asks for the MNI guide and lists only MNI atlases, not what MNI152 looks like.
 */
const MNI_GUIDE_ATLASES = ["CIT168_labeling_lateralized_MNI152NLin2009cAsym.nii.gz", "massp2021-parcellation_decade-18to40.nii.gz"];
const guideIdOf = (ctx) => (ctx.url.searchParams.get("guide") === "mni" ? "mni" : "default");
/**
 * The MNI guide's manifest, surfaces, labels and legends are the REAL packaged ones
 * (`tit/scene/guide-mni`, 2026-09-23): the pane draws an MNI atlas on its own `atlas-*` part,
 * which the Ernie stand-in never had, and a spec that only ever saw the stand-in passed while the
 * real app hid Explode. Only the nets stay the mock's, so the electrode route is unchanged.
 */
const mniRoot = join(here, "../../../tit/scene/guide-mni");
const mniManifest = JSON.parse(readFileSync(join(mniRoot, "manifest.json"), "utf8"));
const mniAtlas = (id) => mniManifest.atlases.find((entry) => entry.id === id);
const withoutFiles = (entry) => {
  const rest = { ...entry };
  for (const key of ["files", "legend_file", "legend_meta"]) delete rest[key];
  return rest;
};
const atlasesFor = (guideId) => (guideId === "mni" ? MNI_GUIDE_ATLASES : GUIDE_ATLASES);
const INSTALLED_GUIDES = [
  { id: "default", label: "Subject anatomy" },
  { id: "mni", label: "MNI152 template" },
];
const GUIDE_NETS = Object.keys(NET_SIZES);

route("GET", "/api/guide/manifest", (ctx) => {
  const guideId = guideIdOf(ctx);
  if (guideId === "mni") {
    return json(ctx.res, 200, {
      ...mniManifest,
      guide_id: "mni",
      guides: INSTALLED_GUIDES,
      content_hash: "mock-guide-mni",
      parts: mniManifest.parts.map(withoutFiles),
      atlases: mniManifest.atlases.map(withoutFiles),
      nets: GUIDE_NETS.map((name) => ({ name, electrodes: NET_SIZES[name] ?? 128, url: `/api/guide/electrodes?net=${encodeURIComponent(name)}` })),
      cache: { state: "ready", built_ms: 0 },
    }, { "x-guide-version": "1" });
  }
  json(
    ctx.res,
    200,
    {
      guide: guideId === "mni" ? { id: "MNI152", label: "MNI152 template" } : { id: "ernie", label: "Ernie (SimNIBS example head)" },
      guide_id: guideId,
      guides: INSTALLED_GUIDES,
      guide_version: 2,
      content_hash: "mock-guide-default",
      // Never "subject-ras": the pane keys click-to-config off this value.
      space: "guide-ras",
      bbox: sceneBbox,
      focus_bbox: sceneFocusBbox,
      parts: Object.entries(sceneParts).map(([id, part]) => ({
        id,
        kind: "surface",
        triangles: part.head.triangles,
        vertices: part.head.vertexCount,
        bytes: part.head.bytes,
        fingerprint: `guide-1-${id}`,
        url: `/api/guide/surface?part=${id}`,
        simplified: false,
        within_budget: true,
        max_deviation_mm: 0,
        bbox: part.head.bbox,
        focus_bbox: scenePartFocus(part.head),
      })).concat([{ ...subcorticalPart }]),
      nets: GUIDE_NETS.map((name) => ({
        name,
        electrodes: NET_SIZES[name] ?? 128,
        url: `/api/guide/electrodes?net=${encodeURIComponent(name)}`,
      })),
      atlases: atlasesFor(guideId).map((id) => {
        const volumetric = guideId === "mni" || id === "labeling.nii.gz";
        return {
          id,
          kind: volumetric ? "subcortical" : "cortical",
          aligned_to: volumetric ? "subcortical" : "gm",
          hemispheres: volumetric ? [] : ["lh", "rh"],
          regions: volumetric ? subcorticalLegend.legend.length : (sceneLegendFor(id) ?? []).length,
          url: `/api/guide/regions?atlas=${encodeURIComponent(id)}${guideId === "mni" ? "&guide=mni" : ""}`,
        };
      }),
      volumes: [],
      provenance: {
        source: "SimNIBS example dataset, subject 'ernie'",
        source_url: "https://github.com/simnibs/example-dataset",
        license: "GPL-3.0-or-later",
        notes: "See tit/scene/guide/PROVENANCE.md.",
      },
      cache: { state: "ready", built_ms: 0 },
    },
    { "x-guide-version": "1" },
  );
});

function guideBytes(ctx, bytes, etag) {
  const headers = { etag, "cache-control": "private, max-age=31536000, immutable", "x-guide-version": "1" };
  if ((ctx.req.headers["if-none-match"] ?? "") === etag) {
    ctx.res.writeHead(304, headers);
    return ctx.res.end();
  }
  ctx.res.writeHead(200, { "content-type": "application/octet-stream", "content-length": bytes.byteLength, ...headers });
  ctx.res.end(bytes);
}

route("GET", "/api/guide/surface", (ctx) => {
  const part = ctx.url.searchParams.get("part");
  const format = ctx.url.searchParams.get("format") ?? "tvsc";
  if (format !== "tvsc" && format !== "gii") {
    return json(ctx.res, 400, { detail: `Unknown guide format '${format}'; expected 'tvsc' or 'gii'` });
  }
  if (guideIdOf(ctx) === "mni") {
    const entry = mniManifest.parts.find((candidate) => candidate.id === part);
    if (!entry) return json(ctx.res, 404, { detail: `the MNI guide has no part '${part}'.` });
    return guideBytes(ctx, readFileSync(join(mniRoot, entry.files[format])), `"guide-mni-${part}-${format}"`);
  }
  if (part === "subcortical") return guideBytes(ctx, readFileSync(join(guideRoot, `surfaces/subcortical.${format}`)), `"guide-subcortical-${format}"`);
  const entry = sceneParts[part];
  if (!entry) return json(ctx.res, 404, { detail: `the guide has no part '${part}'; it has: skin, gm.` });
  guideBytes(ctx, entry.bytes, `"guide-${part}-${format}"`);
});

route("GET", "/api/guide/labels", (ctx) => {
  const atlas = ctx.url.searchParams.get("atlas");
  if (guideIdOf(ctx) === "mni") {
    const entry = mniAtlas(atlas);
    if (!entry) return json(ctx.res, 404, { detail: `the MNI guide has no atlas '${atlas}'.` });
    return guideBytes(ctx, readFileSync(join(mniRoot, entry.files.tvsc)), `"guide-mni-labels-${atlas}"`);
  }
  const known = atlasesFor(guideIdOf(ctx));
  if (!known.includes(atlas)) {
    return json(ctx.res, 404, { detail: `the guide has no atlas '${atlas}'; it has: ${known.join(", ")}.` });
  }
  if (guideIdOf(ctx) === "mni" || atlas === "labeling.nii.gz") return guideBytes(ctx, readFileSync(join(guideRoot, "labels/labeling.nii.gz.tvsc")), '"guide-subcortical-labels"');
  guideBytes(ctx, sceneParts.gm.bytes, `"guide-labels-${atlas}"`);
});

route("GET", "/api/guide/regions", (ctx) => {
  const atlas = ctx.url.searchParams.get("atlas");
  const guideId = guideIdOf(ctx);
  if (guideId === "mni") {
    const entry = mniAtlas(atlas);
    if (!entry) return json(ctx.res, 404, { detail: `the MNI guide has no atlas '${atlas}'.` });
    const legend = JSON.parse(readFileSync(join(mniRoot, entry.legend_file ?? `legends/${atlas}.json`), "utf8"));
    return json(ctx.res, 200, { ...legend, atlas, url: `/api/guide/labels?atlas=${encodeURIComponent(atlas)}&guide=mni`, cache: { state: "ready", built_ms: 0 } });
  }
  const known = atlasesFor(guideId);
  if (!known.includes(atlas)) {
    return json(ctx.res, 404, { detail: `the guide has no atlas '${atlas}'; it has: ${known.join(", ")}.` });
  }
  if (guideId === "mni" || atlas === "labeling.nii.gz")
    return json(ctx.res, 200, { ...subcorticalLegend, atlas, url: `/api/guide/labels?atlas=${encodeURIComponent(atlas)}${guideId === "mni" ? "&guide=mni" : ""}`, cache: { state: "ready", built_ms: 0 } });
  json(ctx.res, 200, {
    atlas,
    space: "guide-ras",
    aligned_to: "gm",
    vertices: sceneParts.gm.head.vertexCount,
    radius_mm: 3.0,
    labelled_fraction: 1,
    legend: sceneLegendFor(atlas),
    url: `/api/guide/labels?atlas=${encodeURIComponent(atlas)}`,
    cache: { state: "ready", built_ms: 0 },
  });
});

route("GET", "/api/guide/electrodes", (ctx) => {
  const net = ctx.url.searchParams.get("net");
  if (!GUIDE_NETS.includes(net)) {
    return json(ctx.res, 404, { detail: `the guide has no net '${net}'; it has: ${GUIDE_NETS.join(", ")}.` });
  }
  json(ctx.res, 200, { net, space: "guide-ras", electrodes: sceneElectrodePositions(electrodesFor(net)) });
});


// --- schema (v1) ---
route("GET", "/api/schema", (ctx) => json(ctx.res, 200, loadSchemaJson()));
// --- validate / plan (v1) ---
route("POST", "/api/validate/:kind", async (ctx) => {
  const body = await ctx.body();
  json(ctx.res, 200, validateConfig(ctx.params.kind, body.config));
});
route("POST", "/api/plan/:kind", async (ctx) => {
  const body = await ctx.body();
  // `tit/server/routes/validate.py::cls_for`: tit.blender.__main__ dispatches on `_type` alone and
  // has no default, so the real plan route answers 422 for a blender config without one.
  if (ctx.params.kind === "blender" && !body.config?._type) {
    return json(ctx.res, 422, {
      detail: `kind='blender' config._type is required, one of ['MontageConfig', 'RegionConfig', 'SubcorticalConfig', 'TractVisualConfig', 'VectorConfig']: the runner picks the export by it and has no default`,
    });
  }
  json(ctx.res, 200, planFor(ctx.params.kind, body.config, body.subject_ids, body.overwrite, body.montage_sources));
});
// Mock-only: give ernie and 101 several T1w/T2w candidates (see `preInputs`).
route("POST", "/api/__mock/bids", async (ctx) => {
  mockAmbiguousScans = !!(await ctx.body())?.ambiguous;
  json(ctx.res, 200, { ambiguous: mockAmbiguousScans });
});

// --- jobs (v1) ---
// Test-only, mock-only: cancels and forgets every non-terminal job. NOT in contracts/openapi.yaml — deliberately, since this
// endpoint exists only to give the e2e harness a way to say "a spec file's session is starting or
// ending, forget whatever an earlier one left running" and has no counterpart on tit.server; a
// widened contract or a `declared`/`exercised` mismatch in contract.test.ts would be the sign this
// leaked into it by accident. `tests/e2e/_helpers.ts::resetMockJobs` calls it once per
// `launchElectronApp` -- see that file's own comment for why (defect 1,
// docs/dev/DECISIONS.md § 2026-09-04 (Scene service and retained pages) §5a/§7.2) the `QUEUE_WATCHDOG_MS` mechanism above cannot
// do this by itself: the job the critic measured forcing `layout.spec.ts`'s right pane to Terminal
// was 3 SECONDS old when observed -- legitimately still inside `runTimeline`'s own ~10.1s natural
// lifetime, not stuck by any definition a wait-duration heuristic could catch. Only an explicit
// per-file boundary can tell "abandoned by a file that has already moved on" apart from
// "legitimately three seconds into progressing".
// --- notebooks and kernels (NB lane) ---------------------------------------------------------
// The fake kernel is deliberately not a Python interpreter: it recognises `print(...)` and a
// bare arithmetic expression, and everything else is a NameError. That is enough to prove the
// *wiring* -- a cell's code reaches a kernel, its outputs come back attributed to that cell, and
// the reply ends the run -- which is the only thing a mock can honestly prove. Anything cleverer
// would be a Python emulator whose bugs would be mistaken for the product's.
const notebookStore = new Map();
const NOTEBOOK_DIR = "/mnt/000/code/ti-toolbox/notebooks";

function notebookName(name) {
  let rest = String(name ?? "").trim();
  let prefix = "";
  if (rest.startsWith("examples/")) {
    prefix = "examples/";
    rest = rest.slice(prefix.length);
  }
  rest = rest.replace(/\.ipynb$/, "");
  if (!/^[A-Za-z0-9][A-Za-z0-9 ._-]{0,127}$/.test(rest)) return null;
  return `${prefix}${rest}.ipynb`;
}

const EXAMPLE_NAME = "examples/example_workflow.ipynb";

/** Mirrors the packaged example notebook's markdown feature set, not its prose. */
const EXAMPLE_INTRO = [
  "# Getting started with TI-Toolbox notebooks",
  "",
  "This notebook runs on the container's **SimNIBS Python**, so `tit`, `simnibs` and",
  "`matplotlib` are importable with *nothing to install*.",
  "",
  "## What it shows",
  "",
  "1. The environment.",
  "2. A `pandas` table.",
  "",
  "$$",
  "|\\vec{E}_{\\mathrm{TI}}| = 2\\,|\\vec{E}_2|",
  "$$",
  "",
  "and $2\\,|\\vec{E}_1|$ otherwise.",
  "",
  "```python",
  "from tit import get_path_manager",
  "```",
  "",
  "| step | cost |",
  "| --- | ---: |",
  "| environment | instant |",
  "",
  "See the [TI-Toolbox wiki](https://idossha.github.io/TI-Toolbox/).",
].join("\n");

function exampleNotebook() {
  return {
    nbformat: 4,
    nbformat_minor: 5,
    metadata: {
      kernelspec: { name: "simnibs", display_name: "SimNIBS + TI-Toolbox", language: "python" },
      language_info: { name: "python" },
    },
    cells: [
      { cell_type: "markdown", id: "ex-intro", metadata: {}, source: EXAMPLE_INTRO },
      {
        cell_type: "code",
        id: "ex-env",
        metadata: {},
        execution_count: null,
        outputs: [],
        source: "print('project /mnt/000')",
      },
    ],
  };
}

/** Seeded on the first listing, exactly as the real server does. */
function seedExample() {
  if (notebookStore.has(EXAMPLE_NAME) || notebooksSeeded.deleted) return;
  const content = exampleNotebook();
  notebookStore.set(EXAMPLE_NAME, {
    content,
    size: JSON.stringify(content).length,
    modified: 0,
  });
}

const notebooksSeeded = { deleted: false };

function starterNotebook() {
  return {
    nbformat: 4,
    nbformat_minor: 5,
    metadata: {
      kernelspec: { name: "simnibs", display_name: "SimNIBS + TI-Toolbox", language: "python" },
      language_info: { name: "python" },
    },
    cells: [
      {
        cell_type: "markdown",
        id: "intro",
        metadata: {},
        source:
          "# New TI-Toolbox notebook\n\nThis kernel is the container's **SimNIBS Python**, so `tit`, `simnibs`, `numpy`, `nibabel`, `pandas` and `matplotlib` are all importable with nothing to install.\n\nRun the cell below with **\u21e7\u21b5**. For a worked example \u2014 a real field summarised, plotted and tabulated \u2014 open `examples/example_workflow.ipynb`.",
      },
      {
        cell_type: "code",
        id: "starter",
        metadata: {},
        execution_count: null,
        outputs: [],
        source:
          "# TI-Toolbox is already on this kernel's path \u2014 this cell proves it,\n# and it is the block every scripted workflow starts from.\nimport simnibs\n\nfrom tit import catalog, get_path_manager\nfrom tit.analyzer import Analyzer\nfrom tit.sim import SimulationConfig\n\npm = get_path_manager()\nsubjects = catalog.subject_ids(pm)\n\nprint('project ', pm.project_dir)\nprint('simnibs ', simnibs.__version__)\nprint('subjects', subjects)\n",
      },
    ],
  };
}

route("GET", "/api/notebooks", (ctx) => {
  seedExample();
  return json(ctx.res, 200, {
    dir: NOTEBOOK_DIR,
    notebooks: [...notebookStore.entries()]
      .map(([name, entry]) => ({
        name,
        size: entry.size,
        modified: entry.modified,
        example: name.startsWith("examples/"),
      }))
      // The example sorts last: a user's own notebooks are what they came for.
      .sort((a, b) => Number(a.example) - Number(b.example) || b.modified - a.modified),
  });
});

route("POST", "/api/notebooks", async (ctx) => {
  const body = await ctx.body();
  const name = notebookName(body?.name);
  if (name === null) return json(ctx.res, 422, { detail: "unusable notebook name" });
  if (notebookStore.has(name) && !body?.overwrite) {
    return json(ctx.res, 409, { detail: `${name} already exists in this project.` });
  }
  const content = body?.content ?? starterNotebook();
  if (!Array.isArray(content.cells)) return json(ctx.res, 422, { detail: "not a notebook" });
  notebookStore.set(name, {
    content,
    size: JSON.stringify(content).length,
    modified: Date.now() / 1000,
  });
  json(ctx.res, 200, { name, content });
});

route("GET", "/api/notebooks/*name", (ctx) => {
  const name = notebookName(ctx.params.name);
  const entry = name === null ? undefined : notebookStore.get(name);
  if (!entry) return json(ctx.res, 404, { detail: "no such notebook" });
  json(ctx.res, 200, { name, content: entry.content });
});

route("PUT", "/api/notebooks/*name", async (ctx) => {
  const name = notebookName(ctx.params.name);
  if (name === null) return json(ctx.res, 422, { detail: "unusable notebook name" });
  const body = await ctx.body();
  const content = body?.content;
  if (!content || !Array.isArray(content.cells)) {
    return json(ctx.res, 422, { detail: "That is not a valid notebook." });
  }
  const size = JSON.stringify(content).length;
  const modified = Date.now() / 1000;
  notebookStore.set(name, { content, size, modified });
  json(ctx.res, 200, { name, size, modified, example: name.startsWith("examples/") });
});

route("DELETE", "/api/notebooks/*name", (ctx) => {
  const name = notebookName(ctx.params.name);
  if (name === null || !notebookStore.has(name)) {
    return json(ctx.res, 404, { detail: "no such notebook" });
  }
  notebookStore.delete(name);
  if (name === EXAMPLE_NAME) notebooksSeeded.deleted = true;
  json(ctx.res, 200, { deleted: name });
});

const kernelStore = new Map();
const MOCK_MAX_KERNELS = 2;
let kernelSeq = 0;

function kernelDescribe(kernel) {
  return {
    id: kernel.id,
    name: "simnibs",
    displayName: "SimNIBS + TI-Toolbox",
    language: "python",
    cwd: "/mnt/000",
    state: kernel.state,
    startedAt: kernel.startedAt,
    lastUsed: kernel.lastUsed,
  };
}

route("GET", "/api/kernels", (ctx) =>
  json(ctx.res, 200, {
    kernels: [...kernelStore.values()].map(kernelDescribe),
    max: MOCK_MAX_KERNELS,
    idleTimeoutSeconds: 1800,
  })
);

route("POST", "/api/kernels", async (ctx) => {
  const body = await ctx.body();
  if (body?.kernelName === "missing") {
    return json(ctx.res, 501, {
      detail: {
        code: "no-kernelspec",
        message: "No kernel named 'missing' is installed in this container.",
      },
    });
  }
  if (kernelStore.size >= MOCK_MAX_KERNELS) {
    return json(ctx.res, 429, {
      detail: {
        code: "too-many-kernels",
        message: `${MOCK_MAX_KERNELS} kernels are already running, which is the limit for one TI-Toolbox container.`,
      },
    });
  }
  kernelSeq += 1;
  const kernel = {
    id: `k${kernelSeq}`,
    state: "idle",
    startedAt: Date.now() / 1000,
    lastUsed: Date.now() / 1000,
    executionCount: 0,
    sockets: new Set(),
    running: null,
  };
  kernelStore.set(kernel.id, kernel);
  json(ctx.res, 200, kernelDescribe(kernel));
});

route("DELETE", "/api/kernels/:id", (ctx) => {
  const kernel = kernelStore.get(ctx.params.id);
  if (!kernel) {
    return json(ctx.res, 404, { detail: { code: "no-such-kernel", message: "no such kernel" } });
  }
  kernelStore.delete(kernel.id);
  kernelBroadcast(kernel, { type: "status", state: "dead" });
  for (const ws of kernel.sockets) ws.close();
  json(ctx.res, 200, { id: kernel.id, state: "dead" });
});

route("POST", "/api/kernels/:id/interrupt", (ctx) => {
  const kernel = kernelStore.get(ctx.params.id);
  if (!kernel) {
    return json(ctx.res, 404, { detail: { code: "no-such-kernel", message: "no such kernel" } });
  }
  kernelInterrupt(kernel);
  json(ctx.res, 200, { id: kernel.id, interrupted: true });
});

route("POST", "/api/kernels/:id/restart", (ctx) => {
  const kernel = kernelStore.get(ctx.params.id);
  if (!kernel) {
    return json(ctx.res, 404, { detail: { code: "no-such-kernel", message: "no such kernel" } });
  }
  kernelInterrupt(kernel);
  kernel.executionCount = 0;
  kernel.state = "idle";
  kernelBroadcast(kernel, { type: "status", state: "starting" });
  kernelBroadcast(kernel, { type: "ready", kernel: kernelDescribe(kernel) });
  json(ctx.res, 200, kernelDescribe(kernel));
});

/**
 * The fake kernel's completer. A fixed vocabulary, matched on the token before
 * the cursor — enough to prove the ROUND TRIP (request out, matches back,
 * kernel-owned replacement range applied) without pretending to be jedi.
 */
const MOCK_NAMES = [
  "get_path_manager",
  "get_project",
  "catalog.subject_ids",
  "catalog.subject_detail",
  "catalog.list_simulations",
  "run_simulation",
  "SimulationConfig",
  "Analyzer",
  "print",
];

function kernelComplete(kernel, reqId, code, cursorPos) {
  const before = code.slice(0, cursorPos);
  const token = (/[\w.]*$/.exec(before) ?? [""])[0];
  const matches = token === "" ? [] : MOCK_NAMES.filter((name) => name.startsWith(token));
  kernelBroadcast(kernel, {
    type: "complete",
    reqId,
    matches,
    cursorStart: cursorPos - token.length,
    cursorEnd: cursorPos,
    metadata: {
      _jupyter_types_experimental: matches.map((text) => ({
        text,
        type: /^[A-Z]/.test(text.split(".").pop()) ? "class" : "function",
      })),
    },
  });
}

function kernelInspect(kernel, reqId, code, cursorPos) {
  const before = code.slice(0, cursorPos);
  const token = (/[\w.]*$/.exec(before) ?? [""])[0];
  const found = MOCK_NAMES.includes(token);
  // IPython's own `?` format: ANSI-coloured field labels, a signature that may
  // wrap, and a docstring that runs to the next label. The renderer parses
  // exactly this, so the mock emits exactly this rather than a tidier shape it
  // would never see in the container.
  const label = (name) => `\u001b[31m${name}:\u001b[39m`;
  const text = found
    ? [
        `${label("Signature")} ${token}(pm: 'PathManager') -> 'list[str]'`,
        `${label("Docstring")}`,
        "The mock kernel's answer for this name.",
        "",
        "A second paragraph the tooltip must not show.",
        `${label("File")}      /ti-toolbox/tit/mock.py`,
        `${label("Type")}      function`,
      ].join("\n")
    : "";
  kernelBroadcast(kernel, { type: "inspect", reqId, found, text });
}

function kernelBroadcast(kernel, event) {
  for (const ws of kernel.sockets) {
    if (ws.readyState === ws.OPEN) ws.send(JSON.stringify(event));
  }
}

function kernelInterrupt(kernel) {
  const run = kernel.running;
  if (!run) return;
  clearTimeout(run.timer);
  kernel.running = null;
  kernelBroadcast(kernel, {
    type: "output",
    reqId: run.reqId,
    output: {
      output_type: "error",
      ename: "KeyboardInterrupt",
      evalue: "",
      traceback: ["KeyboardInterrupt"],
    },
  });
  kernel.state = "idle";
  kernelBroadcast(kernel, { type: "status", state: "idle" });
  kernelBroadcast(kernel, {
    type: "reply",
    reqId: run.reqId,
    status: "error",
    executionCount: run.count,
  });
}

/** The whole of the fake language: print, an arithmetic expression, or a NameError. */
function kernelEvaluate(code) {
  const source = code.trim();
  const printed = /^print\((.*)\)$/s.exec(source);
  if (printed) {
    const argument = printed[1].trim();
    const literal = /^(['"])(.*)\1$/s.exec(argument);
    const text = literal ? literal[2] : evalArithmetic(argument);
    return [{ output_type: "stream", name: "stdout", text: `${text}\n` }];
  }
  if (source === "" || source.startsWith("#")) return [];
  const value = evalArithmetic(source);
  if (value === null) {
    const symbol = source.split(/\W/)[0] || source;
    return [
      {
        output_type: "error",
        ename: "NameError",
        evalue: `name '${symbol}' is not defined`,
        // Coloured the way IPython colours it, so the ported ANSI parser is
        // exercised by the mock as well as by a real kernel.
        traceback: [`\u001b[0;31mNameError \u001b[0m: name '${symbol}' is not defined`],
      },
    ];
  }
  return [
    {
      output_type: "execute_result",
      data: { "text/plain": String(value) },
      metadata: {},
      execution_count: null,
    },
  ];
}

/** Integer arithmetic only, over digits and + - * / ( ) -- a parser, never eval. */
function evalArithmetic(expression) {
  const source = expression.trim();
  if (!/^[\d+\-*/() .]+$/.test(source) || source === "") return null;
  let index = 0;
  const peek = () => source[index];
  const skip = () => {
    while (peek() === " ") index += 1;
  };
  function primary() {
    skip();
    if (peek() === "(") {
      index += 1;
      const value = sum();
      skip();
      index += 1;
      return value;
    }
    const start = index;
    while (index < source.length && /[\d.]/.test(source[index])) index += 1;
    return start === index ? NaN : Number(source.slice(start, index));
  }
  function product() {
    let value = primary();
    for (;;) {
      skip();
      const op = peek();
      if (op !== "*" && op !== "/") return value;
      index += 1;
      const right = primary();
      value = op === "*" ? value * right : value / right;
    }
  }
  function sum() {
    let value = product();
    for (;;) {
      skip();
      const op = peek();
      if (op !== "+" && op !== "-") return value;
      index += 1;
      const right = product();
      value = op === "+" ? value + right : value - right;
    }
  }
  const result = sum();
  return Number.isFinite(result) ? result : null;
}

function kernelExecute(kernel, reqId, code) {
  kernel.lastUsed = Date.now() / 1000;
  kernel.executionCount += 1;
  const count = kernel.executionCount;
  kernel.state = "busy";
  kernelBroadcast(kernel, { type: "status", state: "busy" });
  kernelBroadcast(kernel, { type: "input", reqId, executionCount: count });
  const outputs = kernelEvaluate(code);
  const errored = outputs.some((o) => o.output_type === "error");
  // A sleep is the one thing worth simulating: the e2e suite has to be able to
  // catch a cell mid-run in order to interrupt it.
  const sleeping = /\bsleep\(|\bwhile True\b/.test(code);
  const finish = () => {
    kernel.running = null;
    for (const output of outputs) kernelBroadcast(kernel, { type: "output", reqId, output });
    kernel.state = "idle";
    kernelBroadcast(kernel, { type: "status", state: "idle" });
    kernelBroadcast(kernel, {
      type: "reply",
      reqId,
      status: errored ? "error" : "ok",
      executionCount: count,
    });
  };
  kernel.running = { reqId, count, timer: setTimeout(finish, sleeping ? 30_000 : 0) };
}

route("POST", "/api/__mock/reset", (ctx) => {
  let cleared = 0;
  for (const job of jobRegistry.values()) {
    clearJobTimers(job);
    if (!TERMINAL.has(job.status.state)) cleared++;
  }
  jobRegistry.clear();
  proposalStore.clear();
  for (const client of wsJobClients) client.subs.clear();
  notebookStore.clear();
  notebooksSeeded.deleted = false;
  for (const kernel of kernelStore.values()) {
    if (kernel.running) clearTimeout(kernel.running.timer);
    for (const ws of kernel.sockets) ws.close();
  }
  kernelStore.clear();
  capsWarped.clear();
  capsProject.clear();
  project.host_path = FIXTURE_HOST_PATH;
  simulationNetworks = loadJson("simulation_networks.json");
  ownNetworks.clear();
  tractSubjects = new Set(["ernie"]);
  tractOutdated.clear();
  tractTables.clear();
  groupCatalog = loadJson("group_catalog.json");
  mockAmbiguousScans = false;
  json(ctx.res, 200, { jobs_cleared: cleared });
});
// Mock-only: switch the project the overview routes describe (3 or 30 subjects). See
// `makeLargeOverview` above for why two sizes exist.
/** The fresh-project fixture: no project_status.json, nothing recorded, nothing installed. */
route("POST", "/api/__mock/project-status", async (ctx) => {
  const body = (await ctx.body()) ?? {};
  projectStatusMissing = body.missing !== false;
  projectStatus = projectStatusMissing ? {} : { example_subjects: ["ernie"], example_subject_prompted: true };
  exampleInstalledIds = new Set(projectStatusMissing ? [] : ["ernie/headmodel"]);
  exampleDownload = null;
  exampleQueue.length = 0;
  json(ctx.res, 200, { missing: projectStatusMissing });
});
route("POST", "/api/__mock/project", async (ctx) => {
  const body = await ctx.body();
  // `{"host_path": "<dir>"}` points `GET /api/project` at a real host folder for this launch (the
  // Assistant spec needs a cwd that exists); `null` or `/api/__mock/reset` restores the fixture's.
  if (body && "host_path" in body) {
    project.host_path = body.host_path ?? FIXTURE_HOST_PATH;
    return json(ctx.res, 200, { host_path: project.host_path });
  }
  const n = Number(body?.subjects ?? 3);
  if (!overviewProjects[n]) return json(ctx.res, 422, { detail: "subjects must be 3 or 30" });
  overview = overviewProjects[n];
  json(ctx.res, 200, { subjects: overview.totals.subjects });
});
route("GET", "/api/jobs", (ctx) => {
  const q = ctx.url.searchParams;
  let list = [...jobRegistry.values()].map((j) => j.status);
  if (q.get("state")) list = list.filter((s) => s.state === q.get("state"));
  if (q.get("subject")) list = list.filter((s) => s.subject_ids.includes(q.get("subject")));
  if (q.get("kind")) list = list.filter((s) => s.kind === q.get("kind"));
  list = list.slice().sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
  const limit = Number(q.get("limit"));
  if (limit) list = list.slice(0, limit);
  json(ctx.res, 200, list);
});
// The submission-time input sweep (tit.jobs.preflight) as a dry run. The mock's project has
// every input its fixtures describe, so this answers "nothing absent" for a known kind, except the
// network only `ernie` has (`_check_tract`, for a job that does not track); an unknown kind is the
// contract's 422.
route("POST", "/api/jobs/preflight", async (ctx) => {
  const body = await ctx.body();
  if (!body || typeof body.kind !== "string" || !(body.kind in SCHEMA_DEF_FOR_KIND)) {
    return json(ctx.res, 422, { detail: `unknown kind ${JSON.stringify(body?.kind)}` });
  }
  const { config, kind } = body;
  if (kind === "tract" && !tractSubjects.has(config?.subject_id) && !config?.stages?.includes("track")) {
    const sid = config?.subject_id;
    const how_to_fix = `Run Tractography for sub-${sid} first (Pre-processing page, Diffusion).`;
    const tract = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${sid}/tractography`;
    return json(ctx.res, 200, {
      missing: [
        { what: `tractogram for sub-${sid}`, expected_path: `${tract}/tractogram.trx`, how_to_fix },
        { what: `network for sub-${sid}`, expected_path: `${tract}/network.npz`, how_to_fix },
      ],
    });
  }
  json(ctx.res, 200, { missing: [] });
});
route("POST", "/api/jobs", async (ctx) => {
  const body = await ctx.body();
  const missing = schemaRequiredErrors(body.kind, body.config);
  if (missing.length) {
    return json(ctx.res, 422, { detail: `config is not a valid ${SCHEMA_DEF_FOR_KIND[body.kind]} for kind ${JSON.stringify(body.kind)}: ${missing.join(", ")}` });
  }
  // `check_overwrite_permission`: the kinds whose runner replaces an existing folder need an
  // explicit overwrite. Other kinds' mock plans never set `will_overwrite` without one.
  if ((REPLACES_WHEN_EXISTS_KINDS.has(body.kind) || body.kind === "leadfield") && !body.overwrite) {
    const conflicts = planFor(body.kind, body.config, body.subject_ids ?? [], false).jobs.filter((j) => j.will_overwrite);
    if (conflicts.length) {
      return json(ctx.res, 409, { detail: `Outputs of this ${body.kind} job already exist. Explicit overwrite confirmation is required: ${conflicts.map((j) => j.output_dir).join("; ")}` });
    }
  }
  const job = createJob({ kind: body.kind, config: body.config, subject_ids: body.subject_ids ?? [], after: body.after ?? [], tags: body.tags ?? [], overwrite: !!body.overwrite });
  recordBody(ctx.req, body.kind, body.config, body.subject_ids);
  json(ctx.res, 201, job.status);
});
// TIT_E2E_BODIES_LOG=<file>: every config the real server would validate for an accepted
// submission is appended as one JSON line {kind, config, subject_ids, via}, so
// `tests/test_e2e_recorded_bodies.py` can hand each to the real Python dataclass validators after
// a mock e2e run. The mock checks only `required` fields; a page that bypasses or post-edits its
// builder would otherwise stay green here and be refused (or crash a runner) on the real server.
// `via` is "app" for a request the renderer made (Chromium sends Sec-Fetch-Mode) and "api" for
// one a spec posted itself through Playwright's request context to seed the jobs list. The
// `__mock_*` jobs are this mock's own, never a page's.
const BODIES_LOG = process.env.TIT_E2E_BODIES_LOG ?? "";
function recordBody(req, kind, config, subjectIds) {
  if (!BODIES_LOG) return;
  const cfg = config && typeof config === "object" ? config : {};
  if (Object.keys(cfg).some((k) => k.startsWith("__mock_"))) return;
  const via = req.headers["sec-fetch-mode"] ? "app" : "api";
  appendFileSync(BODIES_LOG, JSON.stringify({ kind, config: cfg, subject_ids: subjectIds ?? [], via }) + "\n");
}
// Mirrors tit.jobs.plans.plan_preprocessing's G1..G6 stage DAG (own dependency comments there):
// each stage is only planned when its PreprocessConfig flag is set, every stage job's config is
// the group's config with every step flag but its own forced False. A report is never a job.
const PRE_STAGE_FLAGS = ["convert_dicom", "create_m2m", "run_fastsurfer", "run_freesurfer", "run_tissue_analysis", "run_qsiprep", "run_qsirecon", "extract_dti", "run_tractography"];
function planPreprocessingStages(config) {
  const cfg = config && typeof config === "object" ? config : {};
  const stages = [];
  const has = (tag) => stages.some((s) => s.tag === tag);
  if (cfg.convert_dicom) stages.push({ tag: "G1", flags: { convert_dicom: true }, after: [] });
  if (cfg.create_m2m) stages.push({ tag: "G2a", flags: { create_m2m: true }, after: has("G1") ? ["G1"] : [] });
  if (cfg.run_fastsurfer) {
    stages.push({ tag: "G2b", flags: { run_fastsurfer: true }, after: has("G1") ? ["G1"] : [] });
  }
  if (cfg.run_freesurfer) {
    stages.push({ tag: "G2c", flags: { run_freesurfer: true }, after: has("G1") ? ["G1"] : [] });
  }
  if (cfg.run_tissue_analysis) stages.push({ tag: "G3", flags: { run_tissue_analysis: true }, after: has("G2a") ? ["G2a"] : [] });
  if (cfg.run_qsiprep) stages.push({ tag: "G4", flags: { run_qsiprep: true }, after: has("G1") ? ["G1"] : [] });
  if (cfg.run_qsirecon) stages.push({ tag: "G5", flags: { run_qsirecon: true }, after: has("G4") ? ["G4"] : [] });
  if (cfg.extract_dti) stages.push({ tag: "G6", flags: { extract_dti: true }, after: [...(has("G5") ? ["G5"] : []), ...(has("G2a") ? ["G2a"] : [])] });
  if (cfg.run_tractography) stages.push({ tag: "G7", flags: { run_tractography: true }, after: [...(has("G4") ? ["G4"] : []), ...(has("G2a") ? ["G2a"] : [])] });
  return stages;
}
// Every kind `JobGroupRequest.kind` accepts (contracts/openapi.yaml, R3). `pre` expands into
// the per-subject stage DAG above; the rest are one job per (subject, config) entry.
const GROUP_KINDS = ["pre", "sim", "flex", "flex_adaptive", "flex_multi_threshold", "ex", "mex", "tract"];

route("POST", "/api/jobs/groups", async (ctx) => {
  const body = await ctx.body();
  if (!GROUP_KINDS.includes(body.kind)) {
    return json(ctx.res, 422, { detail: `kind must be one of ${GROUP_KINDS.join(", ")} for a job group, got ${JSON.stringify(body.kind)}` });
  }
  const subjectIds = body.subject_ids ?? [];
  const groupId = `group_${randomBytes(6).toString("hex")}`;
  const tags = Array.isArray(body.tags) ? body.tags : [];
  const created = [];

  if (body.kind !== "pre") {
    // One job per (subject, config) entry. `subject_configs` is optional; a subject with no entry
    // uses the template `config`. The real server FORCES each generated config's subject_id to its
    // own subject no matter what was sent -- so does this, because the batch e2e asserts exactly
    // that isolation off the submitted job's spec.
    const bySubject = new Map();
    for (const entry of body.subject_configs ?? []) {
      if (!subjectIds.includes(entry.subject_id)) {
        return json(ctx.res, 422, { detail: `subject_configs names subjects not in subject_ids: ${entry.subject_id}` });
      }
      if (!bySubject.has(entry.subject_id)) bySubject.set(entry.subject_id, []);
      bySubject.get(entry.subject_id).push(entry.config);
    }
    for (const subject of subjectIds) {
      for (const entry of bySubject.get(subject) ?? [body.config ?? {}]) {
        const resolved = { ...(entry && typeof entry === "object" ? entry : {}), subject_id: subject };
        // Same required-field gate as POST /api/jobs, applied to the config this group would
        // actually generate (subject_id already forced), mirroring the real server's
        // `plan_per_subject`, which round-trips every generated config through its dataclass.
        const missingEntry = schemaRequiredErrors(body.kind, resolved);
        if (missingEntry.length) {
          return json(ctx.res, 422, { detail: `config is not a valid ${SCHEMA_DEF_FOR_KIND[body.kind]} for kind ${JSON.stringify(body.kind)}: ${missingEntry.join(", ")}` });
        }
        created.push(
          createJob({
            kind: body.kind,
            config: resolved,
            subject_ids: [subject],
            tags: [`group:${groupId}`, ...tags],
            group_id: groupId,
            overwrite: !!body.overwrite,
          }),
        );
      }
    }
    // The real `plan_per_subject` round-trips each generated config through its dataclass.
    for (const job of created) recordBody(ctx.req, body.kind, job.spec.config, job.status.subject_ids);
    return json(ctx.res, 201, { group_id: groupId, jobs: created.map((j) => j.status) });
  }

  for (const subject of subjectIds) {
    const stages = planPreprocessingStages(body.config);
    const jobIdByTag = new Map();
    const subjectJobs = [];
    for (const stage of stages) {
      const stageConfig = { ...(body.config ?? {}), ...Object.fromEntries(PRE_STAGE_FLAGS.map((f) => [f, false])), ...stage.flags, subject_id: subject };
      const after = stage.after.map((t) => jobIdByTag.get(t)).filter(Boolean);
      const job = createJob({ kind: "pre", config: stageConfig, subject_ids: [subject], after, tags: [`group:${groupId}`, stage.tag], group_id: groupId });
      jobIdByTag.set(stage.tag, job.status.id);
      subjectJobs.push(job);
      created.push(job);
    }
  }
  // The real route deserialises the group's own config once (`_plan_pre_group`), before staging;
  // the per-stage configs above are this mock's construction, not the page's.
  recordBody(ctx.req, "pre", body.config, subjectIds);
  json(ctx.res, 201, { group_id: groupId, jobs: created.map((j) => j.status) });
});
route("GET", "/api/jobs/:id", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  json(ctx.res, 200, jobToDetail(job));
});
route("DELETE", "/api/jobs/:id", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  if (!TERMINAL.has(job.status.state)) cancelJob(job); // mock convenience: cancel-then-forget
  jobRegistry.delete(ctx.params.id);
  for (const client of wsJobClients) client.subs.delete(ctx.params.id);
  noContent(ctx.res);
});
route("GET", "/api/jobs/:id/events", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  // `since` is INCLUSIVE and must be >= 0, exactly like the real server
  // (`tit/jobs/tailer.py::read_events` keeps `seq >= since`; FastAPI rejects a negative with 422).
  // Filtering `seq > since` and defaulting to -1 is what let the renderer ship a `since=-1` default
  // that every real server answered with HTTP 422.
  const sinceParam = ctx.url.searchParams.get("since");
  const since = sinceParam === null ? 0 : Number(sinceParam);
  if (!Number.isInteger(since) || since < 0) {
    return json(ctx.res, 422, { detail: [{ type: "greater_than_equal", loc: ["query", "since"], msg: "Input should be greater than or equal to 0" }] });
  }
  json(ctx.res, 200, job.events.filter((e) => e.seq >= since));
});
// The real server walks the job's output folder on disk (`JobManager.get_outputs`); the mock has
// no filesystem, so the folder's contents ARE the artifacts `finishJob` registered, with sizes.
route("GET", "/api/jobs/:id/artifacts", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  const registered = job.status.artifacts;
  const first = registered.find((a) => a.path)?.path;
  const folder = first ? first.slice(0, first.lastIndexOf("/")) : null;
  const files = registered.map((a, i) => ({
    path: a.path,
    kind: a.kind,
    label: folder && a.path.startsWith(folder + "/") ? a.path.slice(folder.length + 1) : a.path,
    bytes: 1024 * (i + 1) * 37,
  }));
  json(ctx.res, 200, { folder, files });
});
route("GET", "/api/jobs/:id/log", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  const lines = job.events.filter((e) => e.type === "log").map((e) => `${e.level.toUpperCase()} ${e.logger} ${e.msg}`);
  const tail = Number(ctx.url.searchParams.get("tail")) || undefined;
  text(ctx.res, 200, tailLines(lines.join("\n"), tail) || "");
});
route("POST", "/api/jobs/:id/cancel", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  json(ctx.res, 200, cancelJob(job));
});
route("POST", "/api/jobs/:id/force", (ctx) => {
  const job = jobRegistry.get(ctx.params.id);
  if (!job) return json(ctx.res, 404, { detail: "unknown job" });
  json(ctx.res, 200, forceJob(job));
});

// --- viewers (v1) ---
// D3 (docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)): the external Freeview/Gmsh launch routes
// (POST /api/viewers/freeview, POST /api/viewers/gmsh) are removed -- there is no X11 in this
// runtime; viewing is the Tetravox embed at /tetravox/ (served above), fed by GET
// /api/files/raw/{path} and this route's `view` (a real Tetravox ViewSpec v2 document). `scene` is
// the same document with host paths -- what POST /api/view/open writes to disk for export.
/** `tit/viewspec.py::build_view` returns None -- the routes' 404 -- for an analysis view that does
 *  not name its subject, simulation AND analysis; this mock used to draw one anyway, so a page
 *  that sent no analysis name stayed green here and 404'd on the real server. */
function viewUnresolvable(kind, q) {
  return kind === "analysis" && !["subject", "simulation", "analysis"].every((key) => q.get(key));
}
const VIEW_NOT_FOUND = { detail: "Unknown subject/simulation/analysis" };
route("GET", "/api/view/:kind", (ctx) => {
  if (viewUnresolvable(ctx.params.kind, ctx.url.searchParams)) return json(ctx.res, 404, VIEW_NOT_FOUND);
  json(ctx.res, 200, buildViewSpec(ctx.params.kind, ctx.url.searchParams));
});
// POST /api/view/open. The mock writes no file (it has no project on disk) but answers the same
// shape, including the two path languages and a scene whose dataset paths are *host* paths --
// which is what the e2e's "Open calls the launch bridge with the file the server just wrote"
// assertion needs, and the one thing a URL-shaped mock answer would have hidden.
const MOCK_HOST_ROOT = "/Users/mock/datasets/000";
route("POST", "/api/view/export", async (ctx) => {
  const body = await ctx.body();
  if (!body.scene || !Array.isArray(body.scene.datasets)) return json(ctx.res, 422, {detail:"A scene is required"});
  const name = String(body.name ?? "scene").replace(/[^a-zA-Z0-9_-]/g, "-");
  const scene_path = `${PROJECT_ROOT}/code/ti-toolbox/viewer/${name}.tetravox.json`;
  const scene = structuredClone(body.scene);
  for (const dataset of scene.datasets) {
    if (typeof dataset.path === "string") dataset.path = dataset.path.replace(/^\/api\/files\/raw/, "").replace(PROJECT_ROOT, MOCK_HOST_ROOT);
  }
  json(ctx.res, 200, {scene_path, path:scene_path, host_path:scene_path.replace(PROJECT_ROOT, MOCK_HOST_ROOT), scene});
});
route("POST", "/api/view/open", async (ctx) => {
  const body = (await ctx.body()) ?? {};
  const kind = String(body.kind ?? "");
  if (!["subject", "simulation", "analysis", "group", "custom"].includes(kind)) {
    return json(ctx.res, 422, { detail: "kind must be one of analysis, custom, group, simulation, subject" });
  }
  const params = new URLSearchParams();
  for (const key of ["subject", "simulation", "space", "field", "analysis", "atlas", "roi", "path"]) {
    if (body[key] !== undefined && body[key] !== null && body[key] !== "") params.set(key, String(body[key]));
  }
  if (viewUnresolvable(kind, params)) return json(ctx.res, 404, VIEW_NOT_FOUND);
  const spec = buildViewSpec(kind, params);
  const localise = (u) =>
    typeof u === "string" && u.startsWith("/api/files/raw/") ? "/" + decodeURIComponent(u.slice("/api/files/raw/".length)) : u;
  // Two addressings of one resolution, as tit/server/routes/viewers.py::view_open answers: `view`
  // keeps the /api/files/raw URLs the embed fetches through this origin, `scene` re-roots them
  // onto the host for the file that is written. Cloned from the same `spec.scene`, never rebuilt.
  const view = JSON.parse(JSON.stringify(spec.scene ?? {}));
  const scene = JSON.parse(JSON.stringify(spec.scene ?? {}));
  for (const dataset of scene.datasets ?? []) {
    for (const key of ["path", "absPath"]) if (dataset[key]) dataset[key] = localise(dataset[key]);
    for (const sidecar of Object.values(dataset.sidecars ?? {})) {
      for (const key of ["path", "absPath"]) if (sidecar[key]) sidecar[key] = localise(sidecar[key]);
    }
  }
  // VM2: when the client sends `files`, that list *is* the scene -- these datasets, this order.
  // A deliberate mirror of tit/viewspec.py::_layers_from_files: a path the view type already
  // produced keeps that view type's layer settings, and only an added path is described from
  // scratch. `dry_run` writes nothing (the mock writes nothing either way; the flag is echoed so
  // the client and the spec can tell the two calls apart).
  if (Array.isArray(body.files)) {
    const byPath = new Map((spec.layers ?? []).map((l) => [l.path, l]));
    const chosen = [];
    const seen = new Set();
    for (const raw of body.files) {
      if (typeof raw !== "string" || seen.has(raw) || raw.startsWith("/etc/")) continue;
      seen.add(raw);
      chosen.push(byPath.get(raw) ?? defaultLayerForPath(raw));
    }
    if (chosen.length === 0) return json(ctx.res, 404, { detail: "The server built no scene for this selection" });
    const rebuilt = sceneFor(spec.space, chosen, null);
    for (const dataset of rebuilt.datasets ?? []) {
      for (const key of ["path", "absPath"]) if (dataset[key]) dataset[key] = localise(dataset[key]);
      for (const sidecar of Object.values(dataset.sidecars ?? {})) {
        for (const key of ["path", "absPath"]) if (sidecar[key]) sidecar[key] = localise(sidecar[key]);
      }
    }
    const rebuiltUrls = sceneFor(spec.space, chosen, null);
    scene.datasets = rebuilt.datasets;
    scene.layers = rebuilt.layers;
    scene.activeLayerId = rebuilt.activeLayerId;
    scene.layout = rebuilt.layout;
    view.datasets = rebuiltUrls.datasets;
    view.layers = rebuiltUrls.layers;
    view.activeLayerId = rebuiltUrls.activeLayerId;
    view.layout = rebuiltUrls.layout;
    spec.layers = chosen;
  }
  const name = `${kind}.tetravox.json`;
  json(ctx.res, 200, {
    name,
    path: `${PROJECT_ROOT}/code/ti-toolbox/viewer/${name}`,
    host_path: `${MOCK_HOST_ROOT}/code/ti-toolbox/viewer/${name}`,
    scene,
    view,
    files: (scene.datasets ?? []).map((d, index) => ({
      id: d.id,
      kind: d.kind,
      name: d.name ?? String(d.path ?? "").split("/").pop(),
      path: d.path,
      // Both path languages: the row is handed back in `files` when it is kept, moved or joined
      // by another, and the server jails container paths (VM2).
      container_path: spec.layers?.[index]?.path ?? d.path,
      // Deterministic stand-in sizes: the mock has no files on disk, and a list that showed no
      // size would make "the list says how much is about to open" untestable.
      bytes: d.kind === "mesh" ? 24_117_248 + index : 4_194_304 + index,
    })),
    dry_run: Boolean(body.dry_run),
  });
});
// VM2: the default layer for a file the *user* added -- a mirror of tit/viewspec.py's
// _layer_for_path, derived from the name alone (a mesh is a hidden jet surface, a labelled volume
// gets a LUT at 0.7, anything anatomical is opaque grayscale, everything else is a heat field).
function defaultLayerForPath(path) {
  const name = path.split("/").pop().toLowerCase();
  const base = { path, cal_min: null, cal_max: null, percentile: null };
  if (name.endsWith(".msh") || name.endsWith(".gii")) {
    return { ...base, kind: "label", colormap: "jet", opacity: 1, visible: false, lut: null };
  }
  if (/labeling|aseg|aparc|atlas|label|seg|dk40|hcp_mmp1|a2009s|schaefer|final_tissues/.test(name)) {
    return { ...base, kind: "volume", colormap: "lut", opacity: 0.7, visible: true, lut: null };
  }
  if (/t1|t2|mni152|template|brain|orig|conform/.test(name)) {
    return { ...base, kind: "volume", colormap: "grayscale", opacity: 1, visible: true, lut: null };
  }
  return { ...base, kind: "volume", colormap: "heat", opacity: 0.85, visible: true, lut: null };
}

// VM2: everything the "+ Add…" picker offers. Only files a scene can use, grouped and sized.
route("GET", "/api/viewer/candidates", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  if (!subject) return json(ctx.res, 200, { candidates: [] });
  const simulation = ctx.url.searchParams.get("simulation");
  const base = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}`;
  const m2m = `${base}/m2m_${subject}`;
  const entry = (path, group, kind = "volume", bytes = 4_194_304) => ({ name: path.split("/").pop(), path, kind, group, bytes });
  const candidates = [
    entry(`${m2m}/T1.nii.gz`, "Head model"),
    entry(`${m2m}/T1_${subject}_MNI.nii.gz`, "Head model"),
    entry(`${m2m}/final_tissues.nii.gz`, "Head model"),
    entry(`${m2m}/${subject}.msh`, "Head model", "mesh", 64_000_000),
    entry(`${m2m}/surfaces/lh.central.gii`, "Surfaces", "mesh", 8_000_000),
    entry(`${m2m}/surfaces/rh.central.gii`, "Surfaces", "mesh", 8_000_000),
    entry(`${m2m}/segmentation/labeling.nii.gz`, "Atlases"),
  ];
  if (simulation) {
    const sim = `${base}/Simulations/${simulation}`;
    candidates.push(
      entry(`${sim}/TI/niftis/${simulation}_TI_subject_TI_max.nii.gz`, "Simulation volumes"),
      entry(`${sim}/TI/mesh/grey_${simulation}_TI.msh`, "Simulation meshes", "mesh", 63_926_663),
      entry(`${sim}/TI/montage_imgs/electrode_overlay_subject.nii.gz`, "Electrodes"),
    );
  }
  json(ctx.res, 200, { candidates });
});

// ── the composition tree and saved scenes (2026-09-07) ─────────────────────────────────────────
//
// The tree is what the Menu draws instead of a row of dropdowns. Ported closely enough that a spec
// asserting on tree shape reads the same against either server: the same three branches, the same
// per-node fields, the same "exactly one anatomy input and the grey-matter field start ticked".
//
// The one thing this cannot mirror is `available: false` for a file that has gone missing -- the
// mock has no project on disk, so every node it invents exists by construction. That case is the
// real server's to prove (`tests/test_viewer_library.py`).
const treeNode = (path, { label, kind = "volume", bytes = 4_194_304, defaultOn = false, attachments, available = true, reason = null } = {}) => {
  const name = path.split("/").pop();
  // The tree is the one place a curated label is still wanted -- it is a label for *choosing*, and
  // the filename sits beside it in the row's tooltip and in the list below. Layers are named by
  // their file (see `sceneFor`); these are not layers.
  const fieldName = sceneFieldName(name);
  return {
    id: path,
    name,
    label: label ?? sceneDisplayName(name, sceneRole(path, fieldName ? "heat" : "grayscale"), fieldName),
    path,
    kind,
    bytes,
    default_on: defaultOn,
    available,
    reason,
    // A surface carries its hemisphere-matched `.annot` / morph / data-GIfTI files as sub-rows.
    // Absent (not empty) on everything else, exactly as the server answers: only a surface has
    // anywhere to hang one.
    ...(kind === "surface" ? { attachments: attachments ?? [] } : {}),
  };
};

route("GET", "/api/viewer/tree", (ctx) => {
  const subject = ctx.url.searchParams.get("subject");
  const space = ctx.url.searchParams.get("space") === "mni" ? "mni" : "subject";
  const chosen = ctx.url.searchParams.getAll("simulations");
  const empty = { subject, space, anatomy: [], simulations: [], analyses: [], available: false, reason: null };
  if (!subject) return json(ctx.res, 200, { ...empty, reason: "no subject chosen" });

  const base = `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}`;
  const m2m = `${base}/m2m_${subject}`;
  // A surface is *not* a mesh (maintainer, 2026-09-07: a mesh is a tetrahedral FEM, a surface is
  // a triangular 2-D sheet), and the sizes below are why the distinction is not cosmetic: the head
  // model is 64 MB of tetrahedra and a cortical sheet is 8. The `.annot` files hang off the
  // surface as sub-rows, from the directory SimNIBS actually writes them to.
  const surfaceAttachment = (hemi, atlas) =>
    treeNode(`${m2m}/segmentation/${hemi}.${subject}_${atlas}.annot`, { kind: "annotation", bytes: 1_200_000 });
  const surfaceState = {};
  const anatomy = [
    treeNode(`${m2m}/T1.nii.gz`, { defaultOn: space === "subject" }),
    treeNode(`${m2m}/T2_reg.nii.gz`),
    treeNode(`${m2m}/${subject}.msh`, { kind: "mesh", bytes: 64_000_000 }),
    treeNode(`${m2m}/surfaces/lh.central.gii`, {
      kind: "surface",
      bytes: 8_000_000,
      attachments: [surfaceAttachment("lh", "DK40"), surfaceAttachment("lh", "a2009s")].map((a) => ({ ...a, ...surfaceState })),
      ...surfaceState,
    }),
    treeNode(`${m2m}/surfaces/rh.central.gii`, {
      kind: "surface",
      bytes: 8_000_000,
      attachments: [surfaceAttachment("rh", "DK40")].map((a) => ({ ...a, ...surfaceState })),
      ...surfaceState,
    }),
    treeNode(`${m2m}/segmentation/labeling.nii.gz`, { label: "labeling", kind: "label-volume" }),
  ];
  if (space === "mni") anatomy.push(treeNode("/ti-toolbox/resources/atlas/MNI152_T1_1mm.nii.gz", { label: "MNI152 template", defaultOn: true }));

  // Driven by the same fixture `GET /api/catalog/simulations` answers from, not a second hard-coded
  // list: a subject whose catalog has three simulations and whose tree offers two is a mock that
  // disagrees with itself, and a deep link to the missing one has nowhere to land.
  const simNames = (simulations[subject] ?? []).map((sim) => sim.name);
  // `simBranches`, not `simulations`: that name is the module-level fixture this line above reads,
  // and shadowing it here put the read in its own temporal dead zone — every tree request became a
  // 500 and the Menu drew no tree at all.
  const simBranches = simNames.map((name) => {
    const sim = `${base}/Simulations/${name}`;
    const suffix = space === "mni" ? "MNI_MNI" : "subject";
    return {
      name,
      fields: [
        treeNode(`${sim}/TI/niftis/${name}_TI_${suffix}_TI_max.nii.gz`, { label: "TI_max (volume)" }),
        treeNode(`${sim}/TI/niftis/grey_${name}_TI_${suffix}_TI_max.nii.gz`, { label: "GM · TI_max (volume)", defaultOn: true }),
        treeNode(`${sim}/TI/niftis/white_${name}_TI_${suffix}_TI_max.nii.gz`, { label: "WM · TI_max (volume)" }),
      ],
      meshes: [treeNode(`${sim}/TI/mesh/grey_${name}_TI.msh`, { label: "GM mesh · TI_max", kind: "mesh", bytes: 63_926_663 })],
      // Required by the contract even when empty: a simulation that has not been projected to
      // fsaverage has no surfaces, and "no surfaces" is a different answer from "this server is
      // too old to tell you".
      surfaces: [],
      electrodes: [treeNode(`${sim}/TI/montage_imgs/electrode_overlay_subject.nii.gz`, { label: "Electrodes" })],
    };
  });

  const analyses = simNames
    .filter((name) => chosen.length === 0 || chosen.includes(name))
    .map((name) => ({
      name: `${name}_DK40_TI_max`,
      simulation: name,
      space: "voxel",
      outputs: [treeNode(`${base}/Simulations/${name}/Analyses/Voxel/${name}_DK40_TI_max/roi_mask.nii.gz`, { label: "ROI mask" })],
    }));

  json(ctx.res, 200, { subject, space, anatomy, simulations: simBranches, analyses, available: true, reason: null });
});

// Saved scenes. The suffix is asserted here as well as on the server, because it is the one
// property that fails *silently* at the far end: the Tetravox app routes anything else as a
// dataset and reads the JSON as a volume.
const SAVED_SCENES = new Map();
const sceneSlug = (name) => name.replace(/[^A-Za-z0-9._ -]/g, "-").trim().replace(/ /g, "_");
/** A listing row: everything but the scene document, which is megabytes and is fetched by name. */
const sceneRow = (row) => {
  const listed = { ...row };
  delete listed.scene;
  return listed;
};
route("GET", "/api/viewer/scenes", (ctx) =>
  json(ctx.res, 200, {
    scenes: [...SAVED_SCENES.values()]
      .map(sceneRow)
      .sort((a, b) => String(b.saved_at ?? "").localeCompare(String(a.saved_at ?? ""))),
  }),
);
route("GET", "/api/viewer/scenes/suggest/name", (ctx) => {
  const parts = ["subject", "simulation", "field"].map((k) => ctx.url.searchParams.get(k)).filter(Boolean);
  const date = new Date().toISOString().slice(0, 10).replace(/-/g, "");
  json(ctx.res, 200, { name: [...parts, date].join("_").replace(/[^A-Za-z0-9._-]+/g, "-") || "scene" });
});
route("POST", "/api/viewer/scenes/:name/native-destination", (ctx) => {
  const name = decodeURIComponent(ctx.params.name);
  if (!name.trim() || name.length > 80 || /[/\\]/.test(name) || name.startsWith(".") || name.includes("..")) return json(ctx.res, 422, { detail: `Unusable name: ${name}` });
  const slug = sceneSlug(name);
  if ([...SAVED_SCENES.values()].some((row) => row.slug === slug)) return json(ctx.res, 409, { detail: "A scene with this name already exists" });
  json(ctx.res, 200, { scene_path: `${PROJECT_ROOT}/code/ti-toolbox/viewer/scenes/${slug}.tetravox.json` });
});
route("GET", "/api/viewer/scenes/:name", (ctx) => {
  const name = decodeURIComponent(ctx.params.name);
  const row = SAVED_SCENES.get(name);
  if (!row) return json(ctx.res, 404, { detail: `No saved scene named ${name}` });
  json(ctx.res, 200, { name, path: row.path, scene: row.scene });
});
route("PUT", "/api/viewer/scenes/:name", async (ctx) => {
  const name = decodeURIComponent(ctx.params.name);
  if (!name.trim() || name.includes("/") || name.startsWith(".")) return json(ctx.res, 422, { detail: `Unusable name: ${name}` });
  const body = (await ctx.body()) ?? {};
  const scene = body.scene;
  if (!scene || typeof scene !== "object" || !Array.isArray(scene.layers) || scene.layers.length === 0) {
    return json(ctx.res, 422, { detail: "A scene must be the embed's serialized ViewSpec, with at least one layer" });
  }
  const slug = sceneSlug(name);
  // A thumbnail is kept only when it is a real PNG data URL, matching the server's own check --
  // "it decoded" is not the same as "it is an image", and this route writes into a project.
  const thumbnail = typeof body.thumbnail === "string" && body.thumbnail.startsWith("data:image/png;base64,");
  const row = {
    name,
    slug,
    path: `${PROJECT_ROOT}/code/ti-toolbox/viewer/scenes/${slug}.tetravox.json`,
    host_path: `${PROJECT_ROOT}/code/ti-toolbox/viewer/scenes/${slug}.tetravox.json`,
    bytes: JSON.stringify(scene).length,
    saved_at: new Date().toISOString(),
    subject: body.subject ?? null,
    simulation: body.simulation ?? null,
    field: body.field ?? null,
    space: body.space ?? null,
    has_thumbnail: thumbnail,
    scene,
  };
  SAVED_SCENES.set(name, row);
  json(ctx.res, 200, sceneRow(row));
});
route("DELETE", "/api/viewer/scenes/:name", (ctx) => {
  const name = decodeURIComponent(ctx.params.name);
  if (!SAVED_SCENES.delete(name)) return json(ctx.res, 404, { detail: `No saved scene named ${name}` });
  json(ctx.res, 200, { name, deleted: true });
});

// --- files (v1) ---
// `{report_id:path}` on the real route: the id `<sid>/<stem>` arrives with its slash encoded
// (the renderer's `reportUrl`) or plain. The bytes on disk, under the real route's headers.
route("GET", "/api/files/report/*id", (ctx) => {
  const file = REPORT_HTML[ctx.params.id];
  if (!file || !existsSync(file)) return json(ctx.res, 404, { detail: "Unknown report id" });
  text(ctx.res, 200, readFileSync(file), "text/html; charset=utf-8", {
    "content-security-policy": REPORT_CSP,
    "x-content-type-options": "nosniff",
  });
});
route("GET", "/api/files/artifact", (ctx) => {
  const resolved = resolveJailed(ctx.url.searchParams.get("path"));
  if (resolved.jailed) return json(ctx.res, 403, { detail: "path escapes the project jail" });
  if (resolved.notFound || !existsSync(resolved.file)) return json(ctx.res, 404, { detail: "not found" });
  res_stream(ctx.res, resolved.file, resolved.contentType);
});
// Binary validation belongs to the real route's numerical tests; this models the upload contract.
route("POST", "/api/files/mask", async (ctx) => {
  const name = ctx.url.searchParams.get("name") ?? "";
  const subject = ctx.url.searchParams.get("subject") ?? "";
  if (!subjects.subjects.some((row) => row.id === subject)) return json(ctx.res, 404, { detail: "unknown subject" });
  if (basename(name) !== name || !/\.nii(\.gz)?$/i.test(name)) return json(ctx.res, 422, { detail: "invalid mask filename" });
  let size = 0;
  for await (const chunk of ctx.req) size += chunk.length;
  if (size > 64 * 1024 * 1024) return json(ctx.res, 413, { detail: "mask exceeds size limit" });
  if (!size) return json(ctx.res, 422, { detail: "empty mask" });
  return json(ctx.res, 201, { path: `${PROJECT_ROOT}/derivatives/SimNIBS/sub-${subject}/m2m_${subject}/masks/${name}` });
});
route("GET", "/api/files/text", (ctx) => {
  const resolved = resolveJailed(ctx.url.searchParams.get("path"));
  if (resolved.jailed) return json(ctx.res, 403, { detail: "path escapes the project jail" });
  if (resolved.notFound || !existsSync(resolved.file)) return json(ctx.res, 404, { detail: "not found" });
  const tail = Number(ctx.url.searchParams.get("tail")) || undefined;
  text(ctx.res, 200, tailLines(readFileSync(resolved.file, "utf8"), tail));
});
function res_stream(res, file, contentType) {
  const stat = statSync(file);
  res.writeHead(200, { "content-type": contentType ?? (MIME[extname(file)] ?? "application/octet-stream"), "content-length": stat.size });
  createReadStream(file).pipe(res);
}

// --- raw bytes for the in-app viewer (v1), parity with tit/server/routes/files.py::raw ---
// The URL path IS the file's absolute path minus its leading slash, so the last segment stays the
// real filename (the engine's worker keys gzip inflation and volume-vs-mesh routing off it). Every
// response is opaque bytes: application/octet-stream + nosniff + attachment, never a content
// encoding (a .nii.gz must reach the worker still gzipped -- it inflates the stream itself).
const RAW_DENY_EXTS = [".html", ".htm", ".xhtml", ".svg", ".xml", ".xsl", ".mhtml"];
function rawResolve(urlPath) {
  // urlPath is already percent-decoded by params(); rebuild the absolute path and re-resolve it,
  // then require it to sit inside DATA_ROOT (a `..` or a symlink pointing out lands outside and
  // is refused). Parity with the real jail, which uses tit.viewspec.jail_roots.
  const resolved = resolvePath(`/${urlPath}`);
  if (!DATA_ROOT) return { notFound: true };
  if (resolved !== DATA_ROOT && !resolved.startsWith(DATA_ROOT + sep)) return { jailed: true };
  if (!existsSync(resolved) || !statSync(resolved).isFile()) return { notFound: true };
  return { file: resolved };
}
function rawHandler(headOnly) {
  return (ctx) => {
    const requested = ctx.params.path ?? "";
    if (RAW_DENY_EXTS.some((e) => requested.toLowerCase().endsWith(e))) {
      return json(ctx.res, 403, { detail: "File type not servable as raw data; use /api/files/artifact" });
    }
    const resolved = rawResolve(requested);
    if (resolved.jailed) return json(ctx.res, 403, { detail: "path escapes the project jail" });
    if (resolved.notFound) return json(ctx.res, 404, { detail: "not found" });
    const file = resolved.file;
    const stat = statSync(file);
    const etag = `"${Math.floor(stat.mtimeMs)}-${stat.size}"`;
    const base = {
      "content-type": "application/octet-stream",
      "accept-ranges": "bytes",
      etag,
      "last-modified": new Date(stat.mtimeMs).toUTCString(),
      "x-content-type-options": "nosniff",
      "content-disposition": `attachment; filename="${basename(file)}"`,
      "cache-control": "private, max-age=0, must-revalidate",
    };
    if ((ctx.req.headers["if-none-match"] ?? "") === etag) {
      ctx.res.writeHead(304, base);
      return ctx.res.end();
    }
    const range = /^bytes=(\d*)-(\d*)$/.exec(ctx.req.headers.range ?? "");
    if (range) {
      const suffix = range[1] === "";
      let start = suffix ? stat.size - Number(range[2]) : Number(range[1]);
      let end = suffix || range[2] === "" ? stat.size - 1 : Number(range[2]);
      if (!Number.isFinite(start) || start < 0 || start >= stat.size) {
        ctx.res.writeHead(416, { ...base, "content-range": `bytes */${stat.size}` });
        return ctx.res.end();
      }
      end = Math.min(end, stat.size - 1);
      ctx.res.writeHead(206, { ...base, "content-range": `bytes ${start}-${end}/${stat.size}`, "content-length": end - start + 1 });
      return headOnly ? ctx.res.end() : createReadStream(file, { start, end }).pipe(ctx.res);
    }
    ctx.res.writeHead(200, { ...base, "content-length": stat.size });
    return headOnly ? ctx.res.end() : createReadStream(file).pipe(ctx.res);
  };
}
route("GET", "/api/files/raw/*path", rawHandler(false));
route("HEAD", "/api/files/raw/*path", rawHandler(true));

let surferSettings = { charm_options: null, qsiprep_config: { output_resolution: 2, image_tag: "26.2.0", skip_bids_validation: true, denoise_method: "dwidenoise", unringing_method: "mrdegibbs" }, qsi_recon_config: { recon_specs: ["dsi_studio_gqi"], atlases: null, use_gpu: false, image_tag: "26.0.1", skip_odf_reports: true }, charm_threads: null, qsiprep_threads: null, qsirecon_threads: null, qsiprep_memory_gb: null, qsirecon_memory_gb: null, qsiprep_omp_threads: null, qsirecon_omp_threads: null, fastsurfer_threads: null, freesurfer_threads: null, freesurfer_recon_all: true, freesurfer_subregions: ["thalamus", "hippo-amygdala"] };
// The user's own FreeSurfer license (never bundled): the mock only remembers that one was pasted.
let freesurferLicense = null;
const surferSettingsResponse = () => ({
  ...surferSettings, available_threads: 12, default_threads: 9,
  freesurfer_license: freesurferLicense
    ? { configured: true, source: "app", email: freesurferLicense.split("\n")[0] }
    : { configured: true, source: "bundled", email: null },
  effective_charm_threads: Math.min(12, surferSettings.charm_threads ?? 9), effective_qsiprep_threads: Math.min(12, surferSettings.qsiprep_threads ?? 9), effective_qsirecon_threads: Math.min(12, surferSettings.qsirecon_threads ?? 9),
  effective_fastsurfer_threads: Math.min(12, surferSettings.fastsurfer_threads ?? 9),
  effective_freesurfer_threads: Math.min(12, surferSettings.freesurfer_threads ?? 9),
});
route("GET", "/api/surfer-settings", (ctx) => json(ctx.res, 200, surferSettingsResponse()));
route("PUT", "/api/surfer-settings", async (ctx) => {
  const body = await ctx.body();
  for (const key of ["fastsurfer_threads", "freesurfer_threads"]) {
    if (body[key] !== null && (!Number.isInteger(body[key]) || body[key] < 1 || body[key] > 4096)) {
      return json(ctx.res, 422, { detail: "Threads must be null or an integer from 1 to 4096." });
    }
  }
  surferSettings = { ...surferSettings, ...body };
  json(ctx.res, 200, surferSettingsResponse());
});
route("PUT", "/api/surfer-settings/freesurfer-license", async (ctx) => {
  const body = await ctx.body();
  const lines = String(body.text ?? "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  if (lines.length < 2 || !lines[0].includes("@")) {
    return json(ctx.res, 422, { detail: "Paste the whole license.txt FreeSurfer emailed you (email line plus key lines)" });
  }
  freesurferLicense = lines.join("\n");
  json(ctx.res, 200, surferSettingsResponse());
});
route("DELETE", "/api/surfer-settings/freesurfer-license", (ctx) => {
  freesurferLicense = null;
  json(ctx.res, 200, surferSettingsResponse());
});

// --- global CPU limit (user-wide; tit.cpu) ---
let cpuLimitPercent = 70;
const cpuLimitResponse = () => ({
  percent: cpuLimitPercent,
  cores: Math.max(1, Math.floor((cpuLimitPercent * 12) / 100)),
  available_cores: 12,
  default_percent: 70,
});
route("GET", "/api/cpu-limit", (ctx) => json(ctx.res, 200, cpuLimitResponse()));
route("PUT", "/api/cpu-limit", async (ctx) => {
  const body = await ctx.body();
  if (!Number.isInteger(body.percent) || body.percent < 10 || body.percent > 100) {
    return json(ctx.res, 422, { detail: "percent must be an integer from 10 to 100" });
  }
  cpuLimitPercent = body.percent;
  json(ctx.res, 200, cpuLimitResponse());
});

// --- settings (v1) ---
// Agent proposals (tit.server.proposals). The mock plans nothing (no errors, no outputs) and, on
// approval, queues every step that waits on nothing as an `agent` job; a dependent step is queued
// when every step it waits on has succeeded and skipped when one did not (advanceProposals,
// mirroring `_advance`, which tests/test_proposals_routes.py pins). A sim_from_flex step runs as a
// `sim` job on its config unresolved: the mock has no flex result to read.
const proposalStore = new Map();
const PROPOSAL_ID_RE = /^[0-9a-f]{16}$/;
function proposalStepJob(p, step) {
  const kind = step.kind === "sim_from_flex" ? "sim" : step.kind;
  return createJob({ kind, config: step.config, subject_ids: step.subject_ids, tags: [`proposal:${p.id}`], overwrite: step.overwrite, created_by: p.created_by });
}
/** `advance_all`: advance every approved plan; publish those that changed or own *finishedJob*. */
function advanceProposals(finishedJob) {
  for (const p of proposalStore.values()) {
    if (p.decision.state !== "approved") continue;
    const state = Object.fromEntries(proposalView(p).steps.map((s) => [s.id, s.state]));
    let changed = false;
    for (const step of p.steps) {
      // Steps only wait on earlier steps, so one pass in order settles them (as `_advance`).
      if (state[step.id] !== "waiting" || step.after.length === 0) continue;
      const before = step.after.map((a) => state[a]);
      if (before.some((s) => ["failed", "error", "skipped"].includes(s))) {
        step.skipped = `step ${step.after.filter((_, i) => before[i] !== "succeeded").join(", ")} did not succeed`;
        state[step.id] = "skipped";
        changed = true;
      } else if (before.every((s) => s === "succeeded")) {
        step.job_ids = [proposalStepJob(p, step).status.id];
        state[step.id] = "queued";
        changed = true;
      }
    }
    if (changed) p.updated_at = nowIso();
    if (changed || p.steps.some((s) => s.job_ids.includes(finishedJob))) broadcastProposal(p);
  }
}
function proposalView(p) {
  const steps = p.steps.map((s) => {
    let state = "proposed";
    if (p.decision.state === "approved") {
      const states = s.job_ids.map((id) => jobRegistry.get(id)?.status.state ?? "lost");
      if (s.error) state = "error";
      else if (s.skipped) state = "skipped";
      else if (!states.length) state = "waiting";
      else if (states.every((x) => x === "succeeded")) state = "succeeded";
      else if (states.some((x) => ["failed", "cancelled", "lost", "skipped"].includes(x))) state = "failed";
      else state = states.includes("running") ? "running" : "queued";
    }
    return { ...s, state };
  });
  let status = p.decision.state;
  if (status === "approved") {
    const states = steps.map((s) => s.state);
    status = states.some((x) => ["waiting", "queued", "running"].includes(x)) ? "running" : states.every((x) => x === "succeeded") ? "succeeded" : "failed";
  }
  return { ...p, steps, status, edited: JSON.stringify(p.steps.map((s) => s.config)) !== JSON.stringify(p.proposed_steps.map((s) => s.config)) };
}
function broadcastProposal(p) {
  const payload = JSON.stringify({ type: "proposal", proposal: proposalView(p) });
  for (const client of wsJobClients) if (client.ws.readyState === client.ws.OPEN) client.ws.send(payload);
}
function pendingProposal(ctx) {
  const p = PROPOSAL_ID_RE.test(ctx.params.id) ? proposalStore.get(ctx.params.id) : undefined;
  if (!p) return json(ctx.res, 404, { detail: "unknown proposal" }), null;
  if (p.decision.state !== "pending") return json(ctx.res, 409, { detail: `proposal is already ${p.decision.state}` }), null;
  return p;
}
const emptyPlan = () => ({ errors: [], missing_inputs: [], outputs: [], will_overwrite: [], eta_minutes: null, warnings: [], deferred: null, target: null });
route("GET", "/api/proposals", (ctx) => {
  const status = ctx.url.searchParams.get("status");
  const withDismissed = ctx.url.searchParams.get("include_dismissed") === "true";
  const all = [...proposalStore.values()]
    .map(proposalView)
    .filter((p) => withDismissed || !p.dismissed_at)
    .sort((a, b) => (a.created_at < b.created_at ? 1 : -1));
  json(ctx.res, 200, status ? all.filter((p) => p.status === status) : all);
});
route("POST", "/api/proposals", async (ctx) => {
  const body = await ctx.body();
  if (!body || typeof body.title !== "string" || !body.title.trim() || !Array.isArray(body.steps) || !body.steps.length) {
    return json(ctx.res, 422, { detail: "a proposal needs a title and steps" });
  }
  const steps = body.steps.map((s) => ({
    id: s.id,
    kind: s.kind,
    config: s.config ?? {},
    subject_ids: s.subject_ids ?? [],
    after: s.after ?? (s.config?.flex_step ? [s.config.flex_step] : []),
    note: s.note ?? "",
    overwrite: s.overwrite === true,
    job_ids: [],
    error: null,
    skipped: null,
    resolved: null,
    // Mock convenience: a spec may hand in the plan the real server would compute (an overwrite).
    plan: { ...emptyPlan(), ...(s.plan ?? {}) },
  }));
  const p = {
    id: randomBytes(8).toString("hex"),
    title: body.title,
    rationale: body.rationale ?? "",
    created_by: body.created_by ?? "agent",
    client: body.client ?? null,
    created_at: nowIso(),
    updated_at: nowIso(),
    decision: { state: "pending", at: null, note: null },
    steps,
    proposed_steps: steps.map(({ id, kind, config, subject_ids, after, overwrite }) => ({ id, kind, config, subject_ids, after, overwrite })),
  };
  if (body.dry_run === true) return json(ctx.res, 201, { ...proposalView(p), status: "draft" });
  proposalStore.set(p.id, p);
  broadcastProposal(p);
  json(ctx.res, 201, proposalView(p));
});
route("GET", "/api/proposals/:id", (ctx) => {
  const p = proposalStore.get(ctx.params.id);
  if (!p) return json(ctx.res, 404, { detail: "unknown proposal" });
  json(ctx.res, 200, proposalView(p));
});
route("PATCH", "/api/proposals/:id/steps/:step_id", async (ctx) => {
  const p = pendingProposal(ctx);
  if (!p) return;
  const body = await ctx.body();
  const step = p.steps.find((s) => s.id === ctx.params.step_id);
  if (!step) return json(ctx.res, 422, { detail: `no step ${ctx.params.step_id}` });
  for (const key of ["config", "subject_ids", "overwrite"]) if (body && key in body) step[key] = body[key];
  p.updated_at = nowIso();
  broadcastProposal(p);
  json(ctx.res, 200, proposalView(p));
});
route("POST", "/api/proposals/:id/approve", async (ctx) => {
  const p = pendingProposal(ctx);
  if (!p) return;
  const body = (await ctx.body()) ?? {};
  p.decision = { state: "approved", at: nowIso(), note: body.note ?? null };
  for (const step of p.steps.filter((s) => s.after.length === 0)) step.job_ids = [proposalStepJob(p, step).status.id];
  p.updated_at = nowIso();
  broadcastProposal(p);
  json(ctx.res, 200, proposalView(p));
});
route("POST", "/api/proposals/:id/reject", async (ctx) => {
  const p = pendingProposal(ctx);
  if (!p) return;
  const body = (await ctx.body()) ?? {};
  p.decision = { state: "rejected", at: nowIso(), note: body.note ?? null };
  p.updated_at = nowIso();
  broadcastProposal(p);
  json(ctx.res, 200, proposalView(p));
});
route("POST", "/api/proposals/:id/dismiss", (ctx) => {
  const p = PROPOSAL_ID_RE.test(ctx.params.id) ? proposalStore.get(ctx.params.id) : undefined;
  if (!p) return json(ctx.res, 404, { detail: "unknown proposal" });
  const status = proposalView(p).status;
  if (!["succeeded", "rejected", "failed"].includes(status)) return json(ctx.res, 409, { detail: `proposal is ${status}` });
  p.dismissed_at = nowIso();
  p.updated_at = nowIso();
  broadcastProposal(p);
  json(ctx.res, 200, proposalView(p));
});
route("POST", "/api/proposals/:id/steps/:step_id/run", (ctx) => {
  const p = proposalStore.get(ctx.params.id);
  if (!p) return json(ctx.res, 404, { detail: "unknown proposal" });
  const view = proposalView(p);
  const step = view.steps.find((s) => s.id === ctx.params.step_id);
  if (!step) return json(ctx.res, 404, { detail: "unknown step" });
  if (p.decision.state !== "approved" || ["queued", "running", "succeeded"].includes(step.state)) {
    return json(ctx.res, 409, { detail: `step ${step.id} is ${step.state}` });
  }
  const record = p.steps.find((s) => s.id === step.id);
  Object.assign(record, { job_ids: [proposalStepJob(p, record).status.id], error: null, skipped: null });
  // Steps skipped because of it wait for it again (`run_step`).
  for (const later of p.steps) if (later.skipped && later.after.includes(record.id)) Object.assign(later, { job_ids: [], skipped: null });
  broadcastProposal(p);
  json(ctx.res, 200, proposalView(p));
});
route("GET", "/api/sim-from-flex", (ctx) => {
  const wanted = ctx.url.searchParams.get("flex_run");
  const run = (flexRuns[ctx.url.searchParams.get("subject")] ?? []).find((r) => !wanted || r.name === wanted);
  if (!run) return json(ctx.res, 404, { detail: "no finished flex run" });
  const mapping = (run.mappings ?? [])[0];
  json(ctx.res, 200, {
    flex_run: run.name,
    eeg_net: mapping?.eeg_net ?? null,
    placement: mapping ? `mapped to ${mapping.eeg_net}` : "optimised XYZ (flex_free)",
    intensities: [1, 1],
    intensities_from: "app default",
    montage: { _type: "Montage", name: run.name, mode: mapping ? "flex_mapped" : "flex_free", electrode_pairs: mapping?.pairs ?? run.optimized ?? [], eeg_net: mapping?.eeg_net ?? null },
  });
});

route("GET", "/api/settings", (ctx) => json(ctx.res, 200, settingsStore));
route("PUT", "/api/settings", async (ctx) => {
  const body = await ctx.body();
  settingsStore = { ...settingsStore, ...body };
  json(ctx.res, 200, settingsStore);
});

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const p = url.pathname;

  if (p === "/api/health") return json(res, 200, { status: "ok", uptime_s: (Date.now() - startedAt) / 1000 });
  if (req.method === "GET" && p === "/auth/session") {
    if (url.searchParams.get("token") !== TOKEN) return json(res, 401, { detail: "bad token" });
    return startSession(res);
  }
  // Browser mode: the launcher prints http://host:port/?token=... (TODO 2.7).
  if (req.method === "GET" && p === "/" && url.searchParams.has("token")) {
    if (url.searchParams.get("token") !== TOKEN) return json(res, 401, { detail: "bad token" });
    return startSession(res);
  }
  if (p === "/auth/logout") {
    if (req.method !== "POST") return json(res, 405, { detail: "method not allowed" });
    if (!authed(req)) return json(res, 401, { detail: "not authenticated" });
    if (!bearerAuthed(req) && cookieAuthed(req) && !cookieCsrfOk(req)) {
      return json(res, 403, { detail: "Cross-site request blocked: missing or foreign Origin" });
    }
    sessions.delete(cookies(req).tit_session);
    res.writeHead(204, { "set-cookie": "tit_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0" });
    return res.end();
  }

  if (!p.startsWith("/api/")) {
    if (req.method !== "GET") return json(res, 405, { detail: "method not allowed" });
    return serveStatic(res, p);
  }

  if (!authed(req, url)) return json(res, 401, { detail: "not authenticated" });
  if (!bearerAuthed(req) && url.searchParams.get("token") !== TOKEN && cookieAuthed(req)) {
    if (!SAFE_METHODS.has(req.method) && !cookieCsrfOk(req)) {
      return json(res, 403, { detail: "Cross-site request blocked: missing or foreign Origin" });
    }
  }

  for (const r of routeTable) {
    if (r.method !== req.method) continue;
    const matched = params(r, p);
    if (!matched) continue;
    const ctx = { req, res, url, params: matched, body: () => readBody(req) };
    try {
      await r.handler(ctx);
    } catch (err) {
      console.error("Mock request failed:", err);
      json(res, 500, { detail: "Internal mock server error; see server stderr" });
    }
    return;
  }
  json(res, 404, { detail: "not found" });
});

// ----------------------------------------------------------------------------------- WebSocket
const wssSystem = new WebSocketServer({ noServer: true });
const wssJobs = new WebSocketServer({ noServer: true });
const wssKernels = new WebSocketServer({ noServer: true });
const KERNEL_WS = /^\/ws\/kernels\/([^/]+)$/;

server.on("upgrade", (req, socket, head) => {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const kernelMatch = KERNEL_WS.exec(url.pathname);
  if (
    url.pathname !== "/ws/system" &&
    url.pathname !== "/ws/jobs" &&
    kernelMatch === null
  ) {
    socket.write("HTTP/1.1 404 Not Found\r\n\r\n");
    socket.destroy();
    return;
  }
  if (!originAllowed(req)) {
    socket.write("HTTP/1.1 403 Forbidden\r\n\r\n");
    socket.destroy();
    return;
  }
  if (!authed(req, url)) {
    socket.write("HTTP/1.1 401 Unauthorized\r\n\r\n");
    socket.destroy();
    return;
  }
  if (url.pathname === "/ws/system") {
    wssSystem.handleUpgrade(req, socket, head, (ws) => {
      const send = () => ws.readyState === ws.OPEN && ws.send(JSON.stringify(snapshot()));
      send();
      const timer = setInterval(send, WS_INTERVAL_MS);
      ws.on("close", () => clearInterval(timer));
    });
    return;
  }
  if (kernelMatch !== null) {
    const kernel = kernelStore.get(kernelMatch[1]);
    if (!kernel) {
      // The real server accepts nothing and closes with 4404; before a
      // handshake there is no close code to send, so the upgrade is refused.
      socket.write("HTTP/1.1 404 Not Found\r\n\r\n");
      socket.destroy();
      return;
    }
    wssKernels.handleUpgrade(req, socket, head, (ws) => {
      kernel.sockets.add(ws);
      ws.send(JSON.stringify({ type: "ready", kernel: kernelDescribe(kernel) }));
      ws.on("message", (raw) => {
        let msg;
        try {
          msg = JSON.parse(raw.toString());
        } catch {
          return;
        }
        if (msg.op === "execute") {
          kernelExecute(kernel, String(msg.id ?? ""), String(msg.code ?? ""));
        } else if (msg.op === "interrupt") {
          kernelInterrupt(kernel);
        } else if (msg.op === "complete") {
          kernelComplete(kernel, String(msg.id ?? ""), String(msg.code ?? ""), Number(msg.cursorPos ?? 0));
        } else if (msg.op === "inspect") {
          kernelInspect(kernel, String(msg.id ?? ""), String(msg.code ?? ""), Number(msg.cursorPos ?? 0));
        }
      });
      ws.on("close", () => kernel.sockets.delete(ws));
    });
    return;
  }
  wssJobs.handleUpgrade(req, socket, head, (ws) => {
    const client = { ws, subs: new Map() };
    wsJobClients.add(client);
    ws.on("message", (raw) => {
      let msg;
      try {
        msg = JSON.parse(raw.toString());
      } catch {
        return;
      }
      if (msg.subscribe && typeof msg.subscribe === "object") {
        for (const [jobId, sinceSeq] of Object.entries(msg.subscribe)) {
          client.subs.set(jobId, sinceSeq);
          const job = jobRegistry.get(jobId);
          if (job) {
            for (const ev of job.events) {
              // Inclusive, like the real server's `manager.subscribe_events(since=...)`: a client
              // resuming from the next seq it wants must receive that seq, not the one after it.
              if (ev.seq >= sinceSeq) ws.send(JSON.stringify({ type: "event", job_id: jobId, event: ev }));
            }
          }
        }
      }
      if (Array.isArray(msg.unsubscribe)) {
        for (const jobId of msg.unsubscribe) client.subs.delete(jobId);
      }
    });
    ws.on("close", () => wsJobClients.delete(client));
  });
});

server.listen(PORT, HOST, () => {
  console.log(`mock tit.server (v1) on http://${HOST}:${PORT}  token=${TOKEN}  renderer=${existsSync(rendererDir) ? rendererDir : "(not built)"}`);
  console.log(`browser mode: http://${HOST}:${PORT}/?token=${TOKEN}`);
});
