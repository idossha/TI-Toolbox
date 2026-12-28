"""Response models for the wire contract (``contracts/openapi.yaml``).

Names match the contract's ``components/schemas`` so ``--dump-openapi`` can
be diffed against it by ``dev/contracts_check.py``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from tit.paths import is_valid_name, validate_name, validate_subject_id

# ── request-side name grammars ─────────────────────────────────────────────────
#
# The boundary half of the path-validation contract (docs/dev/DECISIONS.md
# § 2026-09-18): a request value that names a subject or an on-disk entity is
# checked by pydantic before the route body runs, so an invalid one is a 422
# with the rule it broke and never reaches `PathManager`. Neither annotation
# changes the JSON schema, so `contracts/openapi.yaml` is untouched.

#: ``sub-<id>``: letters, digits, ``_``, ``-``; starts alphanumeric; at most 64.
SubjectId = Annotated[str, AfterValidator(validate_subject_id)]

#: One path component -- simulation, run, montage, ROI, atlas, EEG net, analysis
#: name: ``tit.paths.NAME_RE``; a dot is allowed inside, never first.
EntityName = Annotated[str, AfterValidator(validate_name)]


def _validate_atlas_id(value: str) -> str:
    # FreeSurfer's volumes carry "+" (aparc.DKTatlas+aseg.deep.mgz) and a custom mask is
    # listed as "masks/<file>". Safe because an atlas id is only ever looked up among the
    # subject's listed atlases, never joined into a path.
    if not is_valid_name(value.removeprefix("masks/").replace("+", "_")):
        validate_name(value)  # raises, naming the rule
    return value


#: An atlas id exactly as ``GET /api/catalog/atlases`` lists it.
AtlasId = Annotated[str, AfterValidator(_validate_atlas_id)]


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    uptime_s: float


class Version(BaseModel):
    tit_version: str
    server_api: Literal["v0"]
    schema_hash: str = Field(
        description="sha256 of contracts/generated/config.schema.json (empty until Phase 1)"
    )
    python: str
    simnibs: str | None


class Capabilities(BaseModel):
    docker_socket: bool
    bpy: bool
    jupyter: bool = Field(
        description="jupyter importable in this interpreter (contracts/CHANGES.md, ra_13 3e)"
    )
    fastsurfer: bool = Field(
        description="FASTSURFER_HOME (or /opt/fastsurfer) has run_fastsurfer.sh"
    )


# ── viewers (v1): the ViewSpec ───────────────────────────────────────────────
#
# Both routes that hand out a ViewSpec are typed with this model, so the
# generated OpenAPI (and the renderer's generated TypeScript) names it
# instead of describing an anonymous dict.


class ViewPercentile(BaseModel):
    lo: float
    hi: float


class ViewLayer(BaseModel):
    # A client-submitted spec may carry keys the server does not model; keep them.
    model_config = ConfigDict(extra="allow")

    path: str
    kind: Literal["volume", "label"]
    colormap: str
    opacity: float
    visible: bool
    cal_min: float | None = None
    cal_max: float | None = None
    lut: str | None = None
    percentile: ViewPercentile | None = None


class ViewSpec(BaseModel):
    model_config = ConfigDict(extra="allow")

    space: Literal["subject", "mni"]
    layers: list[ViewLayer]
    scene: dict[str, Any] | None = Field(
        default=None,
        description=(
            "the Tetravox ViewSpec v2 document (tit.viewspec.to_tetravox_viewspec), which "
            "POST /api/view/open re-roots onto host paths and writes as a .tetravox.json "
            "scene file for the native TetraVox; the subset this server "
            "emits is hand-schema'd in contracts/tetravox-viewspec-v2.schema.json "
            "(host-facing: also documents the Tetravox-owned engine type, not just this "
            "server's output). Untyped here (Any) because the full engine scene model is "
            "Tetravox-owned and far larger than a Pydantic model is worth mirroring."
        ),
    )


class ViewerSceneFile(BaseModel):
    """One dataset a scene references, as the Viewer page's preview strip shows it."""

    id: str | None = None
    kind: str | None = Field(default=None, description='"volume" or "mesh"')
    name: str
    path: str = Field(description="the path written into the scene (host-facing)")
    container_path: str | None = Field(
        default=None,
        description=(
            "the same file as this server sees it -- what the client sends back in "
            "`files` when the row is kept, moved or joined by another (VM2)"
        ),
    )
    bytes: int | None = Field(
        default=None,
        description="size on disk, or null when the file could not be stat'ed",
    )


class ViewerOpen(BaseModel):
    """``POST /api/view/open`` -- where the scene file was written, in both path languages.

    V2 (``docs/dev/DECISIONS.md § 2026-09-06 (Native panes, job rows and notebooks)``).  ``path`` is
    inside this container; ``host_path`` is the same file as the *host* sees
    it, and is what the Electron shell hands to the Tetravox desktop app.
    ``host_path`` is ``None`` when this server cannot know its project's host
    root (:mod:`tit.host_path`) -- the app then offers the scene as a
    download instead of a launch.
    """

    name: str = Field(description="the file's basename, ending in .tetravox.json")
    path: str = Field(
        description="absolute container path, under <project>/code/ti-toolbox/viewer/"
    )
    scene_path: str = Field(
        description="Container scene path accepted by the native host bridge"
    )
    host_path: str | None = None
    files: list[ViewerSceneFile] = Field(
        default_factory=list,
        description=(
            "one row per dataset the scene references -- the Viewer page's preview "
            "strip, so a person can see what a selection resolves to (and how big it "
            "is) before another application's window opens on top of their work"
        ),
    )
    dry_run: bool = Field(
        default=False,
        description=(
            "true when the request asked for the resolution only: the response is "
            "identical except that nothing was written to disk"
        ),
    )
    scene: dict[str, Any] = Field(
        description=(
            "the ViewSpec v2 document that was written, with every dataset/sidecar path "
            "rewritten from an /api/files/raw URL to the host's own absolute path -- a "
            "desktop Tetravox, or an export, reads files rather than URLs"
        )
    )
    view: dict[str, Any] = Field(
        description="Source ViewSpec before native path localisation"
    )


class Project(BaseModel):
    container_path: str
    host_path: str | None = Field(
        default=None,
        description=(
            "the host directory container_path is mounted from, when it can be known: "
            "LOCAL_PROJECT_DIR when set, else this server's own container definition "
            "(bind mount, then the tit.host_project_dir label) -- see tit/host_path.py"
        ),
    )
    name: str


class ExampleDataFile(BaseModel):
    """One content-addressed asset of an example part (``tit/examples/catalog.json``)."""

    name: str
    bytes: int
    sha256: str
    url: str


class ExampleDataPart(BaseModel):
    """One independently downloadable piece of a dataset -- its NIfTIs, or its head model.

    Each part is fetched and detected on its own, which is the whole point of the split: deleting
    ``sub-ernie/anat`` must not make ``ernie/headmodel`` look absent.
    """

    id: str = Field(description="the DATASET/PART id, e.g. ernie/headmodel")
    dataset: str = Field(description="the dataset this part belongs to")
    part: str = Field(description="the part id within the dataset, e.g. headmodel")
    title: str
    meaning: str = Field(
        description="one line: what this part lets you do the moment it lands"
    )
    subject: str = Field(description="the BIDS subject label the files land under")
    bytes: int = Field(description="sum of the file sizes")
    files: list[ExampleDataFile]


class ExampleDataset(BaseModel):
    """One head, with its provenance and its parts."""

    id: str
    title: str
    description: str
    source: str
    source_url: str
    licence: str
    subject: str = Field(description="the BIDS subject label the files land under")
    bytes: int = Field(description="sum of every part's size")
    parts: list[ExampleDataPart]


class ExampleDataStatus(BaseModel):
    """What this project holds of one part, read off disk, plus any download of it in flight.

    ``installed``/``bytes`` need no network; ``downloading``/``queued``/``received``/``total`` are
    the live state of :mod:`tit.server.routes.example_data`'s single background worker, which is
    why the renderer can poll one endpoint instead of subscribing to a job stream.
    """

    id: str = Field(description="the DATASET/PART id, e.g. ernie/headmodel")
    dataset: str
    part: str
    installed: bool = Field(description="every verify path of the part is on disk")
    bytes: int = Field(description="sum of the file sizes")
    downloading: bool = Field(
        default=False, description="this part is being fetched right now"
    )
    queued: bool = Field(
        default=False, description="this part is waiting behind the running one"
    )
    received: int = Field(
        default=0, description="bytes fetched so far; 0 unless downloading"
    )
    total: int = Field(
        default=0, description="bytes the running fetch expects; 0 unless downloading"
    )
    error: str | None = Field(
        default=None,
        description="the message the last failed fetch of this part ended with",
    )


class ExampleDataCatalog(BaseModel):
    datasets: list[ExampleDataset]
    status: list[ExampleDataStatus]


class ProjectStatus(BaseModel):
    """``project_status.json`` as the API shows it. Only the keys the desktop reads or writes
    are typed; everything else the file holds passes through untouched."""

    model_config = ConfigDict(extra="allow")

    example_subject_prompted: bool | None = Field(
        default=None,
        description="the desktop's 'Add example data?' chooser was answered (either way)",
    )
    example_subjects: list[str] | None = None
    example_samples: list[str] | None = Field(
        default=None,
        description="tit.examples DATASET/PART ids installed into this project",
    )


class Subject(BaseModel):
    id: str = Field(description="without the sub- prefix")
    has_raw: bool
    has_fastsurfer: bool
    has_freesurfer: bool = Field(
        description="legacy derivatives/freesurfer, still detected read-only"
    )
    has_m2m: bool
    n_simulations: int
    has_sourcedata: bool = Field(
        default=False,
        description=(
            "sourcedata/sub-<id>/ has a raw T1w or T2w series staged (DICOM or "
            "equivalent), whether or not it has been converted yet -- 'not "
            "converted' is has_sourcedata True with has_raw False"
        ),
    )


class SubjectList(BaseModel):
    subjects: list[Subject]


class Simulation(BaseModel):
    # v1 enriches list items with SimulationDetail keys; keep them (pydantic drops extras by default).
    model_config = ConfigDict(extra="allow")

    name: str
    path: str = Field(description="container path")
    has_ti: bool
    has_mti: bool


class SimulationList(BaseModel):
    simulations: list[Simulation]


class NetworkRender(BaseModel):
    path: str
    name: str
    kind: Literal["image", "video", "scene"]
    modified_at: str
    network: str
    label: str
    colour: str
    view: str


class AssessedNetwork(BaseModel):
    name: str
    pairs: list[list[str]]
    n_streamlines: int
    current: bool


class SimulationNetworks(BaseModel):
    networks: list[str]
    assessed: list[AssessedNetwork]
    own_assessed: list[str]
    has_edges: bool
    renders: list[NetworkRender]


class Artifact(BaseModel):
    path: str = Field(description="container path")
    kind: str
    label: str


class TissueThickness(BaseModel):
    n: int = Field(description="medial voxels pooled")
    mean: float
    sd: float
    median: float
    q1: float
    q3: float
    min: float
    max: float
    p5: float
    p95: float


class TissueLabel(BaseModel):
    label: int
    name: str
    voxels: int


class TissueHistogram(BaseModel):
    edges_mm: list[float]
    counts: list[int]
    beyond: int = Field(description="medial voxels above the last edge")


class TissueResult(BaseModel):
    # tissue_analysis.json is a file format: keys a later analyzer adds pass through.
    model_config = ConfigDict(extra="allow")

    tissue: str = Field(description="bone, csf or skin")
    name: str
    labels: list[TissueLabel]
    padding_voxels: int
    inferior_limit_z_mm: float | None
    voxels_total: int
    voxels_kept: int
    volume_cm3: float
    thickness_mm: TissueThickness | None
    histogram: TissueHistogram | None


class TissueRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    format_version: int
    toolbox_version: str
    created: str
    input: str = Field(description="the label volume analysed")
    voxel_size_mm: list[float]
    units: dict[str, str]
    method: dict[str, Any]
    tissues: list[TissueResult]
    files: dict[str, str | None]


class TissueAnalysis(BaseModel):
    path: str = Field(description="the subject's tissue-analysis folder")
    record: TissueRecord | None = Field(
        description="tissue_analysis.json; null when absent or not in this shape"
    )
    figure: str | None
    thickness_map: str | None
    table: str | None
    legacy_figures: list[Artifact]


class MemoryInfo(BaseModel):
    total: int
    available: int
    used: int
    percent: float
    # Optional breakdown (added 2026-09-07): what the System page's stacked bar needs to say
    # "13 GB of this is reclaimable cache" instead of drawing one undifferentiated block.
    free: int = 0
    cached: int = 0
    buffers: int = 0


class DiskInfo(BaseModel):
    total: int
    free: int
    percent: float
    path: str = Field(
        default="",
        description="The mount point measured. Optional: added 2026-09-07 so the System page can "
        "label which filesystem a figure belongs to (the project volume, the Docker root).",
    )


class SwapInfo(BaseModel):
    """Swap, which the System page reads as a pressure signal rather than a capacity one."""

    total: int
    used: int
    free: int
    percent: float


class ContainerInfo(BaseModel):
    """One Docker container the daemon knows about (our siblings: QSIPrep/QSIRecon)."""

    id: str
    name: str
    image: str
    state: str
    status: str


class SelfProcessInfo(BaseModel):
    """The server's own process — the one the jobs are children of."""

    pid: int
    cpu_percent: float
    rss: int


class ProcessInfo(BaseModel):
    pid: int
    name: str
    cmdline: str = ""
    cpu_percent: float
    rss: int
    started: float
    # Optional, added 2026-09-07 for the htop-style process table.
    ppid: int = 0
    status: str = Field(
        default="", description="psutil status: running, sleeping, zombie, ..."
    )
    mem_percent: float = 0.0
    threads: int = 0
    relevant: bool = Field(
        default=True,
        description="matches the toolbox keyword filter (what the pre-2026-09-07 list held)",
    )
    owner_kind: Literal["job", "kernel", "server"] | None = Field(
        default=None,
        description="what this process belongs to; only an owned process may be stopped from the UI",
    )
    owner_id: str | None = Field(default=None, description="job id or kernel id")
    owner_label: str = Field(
        default="", description="human label for the owner, e.g. 'sim - ernie'"
    )


class NetIO(BaseModel):
    """Cumulative interface counters since boot; the page shows the delta between snapshots."""

    bytes_sent: int
    bytes_recv: int


class DockerDf(BaseModel):
    """``docker system df`` -- the high-level "is the daemon filling the disk" answer."""

    images_size: int = 0
    images_count: int = 0
    images_reclaimable: int = 0
    containers_size: int = 0
    containers_count: int = 0
    volumes_size: int = 0
    volumes_count: int = 0
    volumes_reclaimable: int = 0
    build_cache_size: int = 0


class DockerImage(BaseModel):
    repo_tag: str
    size: int


class DockerMount(BaseModel):
    source: str
    destination: str
    mode: str = ""


class OwnContainer(BaseModel):
    """This server's own container, as ``docker inspect`` describes it."""

    id: str
    name: str
    image: str
    image_id: str = ""
    state: str = ""
    status: str = ""
    health: str = ""
    started_at: str = ""
    restarts: int = 0
    #: Cores, not the Engine's NanoCpus. ``None`` means "no limit set".
    cpu_limit: float | None = None
    #: Bytes. ``None``/0 means "no limit set" -- the container may use the whole host.
    mem_limit: int | None = None
    mounts: list[DockerMount] = Field(default_factory=list)


class DockerHealth(BaseModel):
    """Everything the System page's Docker panel shows, in one bounded read.

    Polled on its own (slower) TTL than the rest of the snapshot: ``/system/df`` walks the image
    graph and an inspect is a round trip, and neither changes at the 1-2 s cadence the CPU
    figures do.  ``reachable: false`` with an ``error`` is a first-class answer -- the panel then
    says the daemon is unreachable rather than showing zeros that look like a healthy, empty
    daemon.
    """

    reachable: bool = False
    latency_ms: float | None = None
    version: str = ""
    api_version: str = ""
    error: str = ""
    df: DockerDf | None = None
    own: OwnContainer | None = None
    containers: list["ContainerInfo"] = Field(default_factory=list)
    images: list[DockerImage] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class StorageKind(BaseModel):
    """One class of project output, and what it costs on disk."""

    kind: str
    label: str
    bytes: int
    files: int


class StorageItem(BaseModel):
    """One named thing inside a kind -- "sub-101 - Flex search"."""

    name: str
    kind: str
    bytes: int


class ProjectStorage(BaseModel):
    """``GET /api/system/storage`` -- what the project is using, by kind.

    Separate from :class:`SystemSnapshot` because it is a different *kind* of
    read: the snapshot is a cheap sample taken every second, this is a full walk
    of the project that can take minutes on a large volume and is therefore
    cached on disk and refreshed in the background.  ``scanning`` says a refresh
    is running right now and these are the previous numbers.
    """

    project_dir: str
    total_bytes: int
    total_files: int
    scanned_at: float = Field(description="unix seconds; 0 when never scanned")
    duration_s: float
    scanning: bool = Field(
        default=False,
        description="a background refresh is running; these are the last numbers",
    )
    partial: bool = Field(
        default=False, description="the scan was abandoned before it finished"
    )
    kinds: list[StorageKind] = Field(default_factory=list)
    largest: list[StorageItem] = Field(
        default_factory=list, description="the biggest subject x kind combinations"
    )


class SystemSnapshot(BaseModel):
    ts: float = Field(description="unix seconds")
    cpu_percent: float
    cpu_count: int
    mem: MemoryInfo
    disk: DiskInfo
    processes: list[ProcessInfo] = Field(
        description="the busiest processes, capped at PROCESS_LIMIT; `relevant` flags the ones "
        "matching the toolbox keyword filter that used to be the whole list"
    )

    # ---- added 2026-09-07 for the System page (the full-height system monitor) ----
    #
    # Every field below is OPTIONAL with a default, so a client written against
    # the pre-2026-09-07 snapshot keeps parsing this payload unchanged, and a
    # host that cannot answer one of them (no ``getloadavg`` on the platform, no
    # Docker socket mounted, ``/var/lib/docker`` not visible from inside the
    # container) simply omits it rather than failing the whole snapshot.
    cpu_per_core: list[float] = Field(
        default_factory=list, description="per-core utilisation, same order as psutil"
    )
    load_avg: list[float] = Field(
        default_factory=list,
        description="1/5/15-minute load average; empty where unsupported",
    )
    uptime_s: float = Field(
        default=0.0, description="seconds since boot of the machine we see"
    )
    swap: SwapInfo | None = None
    disk_docker: DiskInfo | None = Field(
        default=None,
        description="the Docker root filesystem, when it is visible from here",
    )
    own: SelfProcessInfo | None = Field(
        default=None,
        description="the server process itself (excluded from `processes`)",
    )
    kernels: int = Field(
        default=0, description="notebook kernels this server currently owns"
    )
    containers: list[ContainerInfo] = Field(
        default_factory=list,
        description="Docker sibling containers (QSIPrep/QSIRecon), if any",
    )
    net: NetIO | None = Field(default=None, description="cumulative interface counters")
    docker: DockerHealth | None = Field(
        default=None,
        description="Docker daemon health, disk usage and our own container",
    )
    process_total: int = Field(
        default=0,
        description="how many processes exist; `processes` is the top N by CPU",
    )


# ── overview (v1): the project Overview page's single aggregate read ─────────
#
# R1 of docs/dev/DECISIONS.md § 2026-09-05 (Overview, batch execution and explicit viewing): the Overview page must answer "what is
# on disk for every subject, and what can run next" in ONE request whose count
# does not grow with the number of subjects, simulations or outputs. The
# per-subject fan-out it replaces silently omitted counts past the renderer's
# 25-subject eager limit.

#: Presence of one artefact for one subject. ``partial`` is a real,
#: distinguishable state (raw data staged under ``sourcedata/`` but never
#: converted; some but not all EEG nets have a leadfield); ``pending`` means a
#: job that would produce it is queued or running right now; ``failed`` means
#: the most recent job that would have produced it failed and it is still
#: absent.
PresenceState = Literal["present", "absent", "partial", "pending", "failed"]


class OverviewCounts(BaseModel):
    """High-level output totals for one subject. Never a detailed tree (Results owns that)."""

    simulations: int
    optimizations: int = Field(description="flex + ex + mEx search runs")
    analyses: int


class OverviewReadiness(BaseModel):
    """Can this subject run one workflow stage, and if not, the requirement that failed."""

    stage: Literal["preprocess", "simulator", "optimizer", "analyzer"]
    ready: bool
    reason: str | None = Field(
        default=None, description="the missing requirement, never a sentence"
    )


class OverviewSubject(BaseModel):
    id: str = Field(description="without the sub- prefix")
    raw: PresenceState
    fastsurfer: PresenceState
    freesurfer: PresenceState
    m2m: PresenceState
    dwi: PresenceState
    ct: PresenceState
    leadfield: PresenceState
    eeg_net: PresenceState
    leadfields: list[str] = Field(
        default_factory=list, description="EEG nets with a precomputed leadfield"
    )
    eeg_nets: list[str] = Field(default_factory=list)
    counts: OverviewCounts
    readiness: list[OverviewReadiness]


class OverviewCoverage(BaseModel):
    """One project-wide coverage tile: how many subjects have this artefact."""

    id: str
    have: int
    total: int


class OverviewTotals(BaseModel):
    subjects: int
    simulations: int
    optimizations: int
    analyses: int
    coverage: list[OverviewCoverage]


class Overview(BaseModel):
    """``GET /api/catalog/overview`` -- everything the Overview page renders."""

    subjects: list[OverviewSubject]
    totals: OverviewTotals


# --------------------------------------------------------------------------- notebooks & kernels


class NotebookEntry(BaseModel):
    """One notebook as the list shows it."""

    name: str
    size: int
    modified: float
    #: Under ``examples/`` -- the seeded worked example.
    example: bool = False


class NotebookList(BaseModel):
    """``GET /api/notebooks``."""

    dir: str
    notebooks: list[NotebookEntry]


class Notebook(BaseModel):
    """One notebook and its nbformat v4 document, verbatim.

    ``content`` is deliberately an untyped object: the ``.ipynb`` IS the
    document (ARCHITECTURE §7.6), and narrowing it here would be this server
    deciding which keys of a format it does not own are allowed to survive.
    """

    name: str
    content: dict[str, Any]


class NotebookDeleted(BaseModel):
    deleted: str


class Kernel(BaseModel):
    """One running notebook kernel."""

    id: str
    name: str
    displayName: str
    language: str
    cwd: str
    state: Literal["starting", "idle", "busy", "dead"]
    startedAt: float
    lastUsed: float


class KernelList(BaseModel):
    """``GET /api/kernels`` -- what is running, and the limits it runs under."""

    kernels: list[Kernel]
    max: int
    idleTimeoutSeconds: float


class KernelStopped(BaseModel):
    id: str
    state: str


class KernelInterrupted(BaseModel):
    id: str
    interrupted: bool


class ProjectIdentity(BaseModel):
    name: str
    path: str
    created_at: str | None


class StoragePart(BaseModel):
    name: str
    bytes: int


class DerivativeStorage(StoragePart):
    children: list[StoragePart] = Field(default_factory=list)


class SummaryStorage(BaseModel):
    state: Literal["scanning", "ready", "error"]
    total_bytes: int | None
    derivatives: list[DerivativeStorage]
    other_bytes: int | None
    scanned_at: str | None


class ActivityDay(BaseModel):
    date: str
    count: int


class RecentProjectJob(BaseModel):
    id: str
    kind: str
    state: str
    subject_ids: list[str]
    created_at: str


class ProjectActivity(BaseModel):
    days: list[ActivityDay]
    recent: list[RecentProjectJob]
    last_activity_at: str | None
    history_since: str | None


class ProjectSummary(BaseModel):
    identity: ProjectIdentity
    storage: SummaryStorage
    activity: ProjectActivity


class MissingInput(BaseModel):
    """One input a job needs that is not on disk (``tit.jobs.preflight.MissingInput``)."""

    what: str
    expected_path: str | None
    how_to_fix: str


class MissingInputs(BaseModel):
    """The 422 body a job submission gets when its required inputs are not all on disk."""

    detail: Literal["Missing inputs"]
    missing: list[MissingInput]


class PreflightResult(BaseModel):
    """``POST /api/jobs/preflight``: the sweep's findings, without submitting."""

    missing: list[MissingInput]
