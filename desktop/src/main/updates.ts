// TI-Toolbox's own "is there a newer release?" check (ARCHITECTURE §5, decision 2026-10-09).
// Main decides when GitHub is asked and when a release is announced; the renderer never sees a throw.
import type { TitAppUpdate, TitSettings } from "../shared/tit-bridge";

export const RELEASE_FEED = "https://api.github.com/repos/idossha/TI-Toolbox/releases/latest";

/** SemVer §11.4: numeric identifiers numerically and below alphanumeric ones, which compare in ASCII. */
function compareIdentifiers(a: string, b: string): number {
  const numeric = /^\d+$/;
  if (numeric.test(a) && numeric.test(b)) return Number(a) - Number(b);
  if (numeric.test(a) !== numeric.test(b)) return numeric.test(a) ? -1 : 1;
  return a < b ? -1 : a > b ? 1 : 0;
}

/**
 * SemVer 2.0.0 precedence of `x.y.z[-pre.release][+build]` (§11): positive when `a` is newer.
 * Missing core parts count as 0; a release outranks its own pre-releases ("3.1.2" > "3.1.2-rc.1"
 * > "3.1.2-dev.1" > "3.1.1"); build metadata is ignored (§10).
 */
export function compareVersions(a: string, b: string): number {
  const [leftCore = "", leftPre] = a.split("+", 1)[0]!.split(/-(.*)/s);
  const [rightCore = "", rightPre] = b.split("+", 1)[0]!.split(/-(.*)/s);
  const left = leftCore.split(".").map(Number);
  const right = rightCore.split(".").map(Number);
  for (let index = 0; index < 3; index += 1) {
    const difference = (left[index] ?? 0) - (right[index] ?? 0);
    if (difference) return difference;
  }
  if (leftPre === undefined || rightPre === undefined) return (leftPre === undefined ? 1 : 0) - (rightPre === undefined ? 1 : 0);
  const leftIds = leftPre.split(".");
  const rightIds = rightPre.split(".");
  for (let index = 0; index < Math.min(leftIds.length, rightIds.length); index += 1) {
    const difference = compareIdentifiers(leftIds[index]!, rightIds[index]!);
    if (difference) return difference;
  }
  return leftIds.length - rightIds.length;
}

const DEVELOPMENT_BUILD = "Update checks are off in development builds.";

/**
 * Why the release check is off, or `null` when it runs. Packaged apps check; dev runs and
 * automated tests do not. `TIT_UPDATE_CHECK=1` forces it on (an e2e spec pointing
 * `TIT_UPDATE_FEED_URL` at a fixture), `=0` off.
 */
export function updateCheckOffReason(env: NodeJS.ProcessEnv, packaged: boolean): string | null {
  if (env.TIT_UPDATE_CHECK === "1") return null;
  if (env.TIT_UPDATE_CHECK === "0") return "Update checks are turned off (TIT_UPDATE_CHECK=0).";
  if (!packaged) return DEVELOPMENT_BUILD;
  if (env.TIT_E2E_TOKEN || env.TIT_E2E_OFFSCREEN) return "Update checks are off during automated tests.";
  return null;
}

/** Whether the release check runs: {@link updateCheckOffReason} found no reason to skip it. */
export function updateChecksEnabled(env: NodeJS.ProcessEnv, packaged: boolean): boolean {
  return updateCheckOffReason(env, packaged) === null;
}

const MINUTE = 60_000;
/** A good answer is asked for again after this long, so an app left open still hears of a release. */
export const RECHECK_MS = 12 * 60 * MINUTE;
/** After the 1st, 2nd, and every later failure in a row (offline at launch, GitHub's rate limit). */
export const RETRY_MS = [MINUTE, 5 * MINUTE, 30 * MINUTE] as const;
/** How long an answered popup stays away for that version. */
export const SNOOZE_MS = 7 * 24 * 60 * MINUTE;

const MAX_HIGHLIGHTS = 4;
/** A longer sentence would wrap past two lines in the popup, so only its title is shown. */
const MAX_HIGHLIGHT_TEXT = 130;

const plain = (markdown: string) =>
  markdown.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\*\*|`/g, "").replace(/\s+/g, " ").trim();

/**
 * The popup's summary: the `- **Title.** One sentence.` bullets of the first section of the release
 * notes that has any (docs/dev/RELEASING.md, "Highlights"). Plain text; nested bullets are skipped.
 */
export function releaseHighlights(notes: string): { title: string; text: string | null }[] {
  for (const section of notes.replace(/\r/g, "").split(/^#+ .*$/m)) {
    const bullets = [...section.matchAll(/^- \*\*([\s\S]+?)\*\*(.*(?:\n {2,}(?![-*] ).*)*)/gm)];
    if (!bullets.length) continue;
    return bullets.slice(0, MAX_HIGHLIGHTS).map(([, title = "", rest = ""]) => {
      const text = /^.+?[.!?](?=\s|$)/.exec(plain(rest).replace(/^[—–:-]\s*/, ""))?.[0] ?? "";
      return { title: plain(title).replace(/[.:]$/, ""), text: text && text.length <= MAX_HIGHLIGHT_TEXT ? text : null };
    });
  }
  return [];
}

export interface Host {
  platform: NodeJS.Platform;
  /** The computer's architecture, not the build's: an Intel build under Rosetta is offered arm64. */
  arch: string;
  /** Running from an AppImage; otherwise a Linux install's package type is unknown. */
  appImage: boolean;
}

/** Which release asset installs on this computer; null leaves the choice to the release page. */
export function isInstallerFor(host: Host, name: string): boolean {
  if (host.platform === "darwin") return name.endsWith(".dmg") && name.endsWith("-arm64.dmg") === (host.arch === "arm64");
  if (host.platform === "win32") return name.endsWith(".exe");
  return host.platform === "linux" && host.appImage && name.endsWith(".AppImage");
}

type Lookup = Omit<TitAppUpdate, "prompt">;
type Asset = { name?: unknown; size?: unknown; browser_download_url?: unknown };

const webUrl = (value: unknown) => (typeof value === "string" && /^https?:\/\//.test(value) ? value : null);

function installerOf(assets: unknown, host: Host | undefined): TitAppUpdate["installer"] {
  if (!host || !Array.isArray(assets)) return null;
  const asset = (assets as Asset[]).find((item) => typeof item?.name === "string" && isInstallerFor(host, item.name));
  const url = webUrl(asset?.browser_download_url);
  return url && typeof asset?.size === "number" ? { url, bytes: asset.size } : null;
}

async function lookupLatest(current: string, feedUrl: string, fetchImpl: typeof fetch, host: Host | undefined): Promise<Lookup> {
  const none = noAnswer(current);
  let response: Response;
  try {
    response = await fetchImpl(feedUrl, {
      headers: { Accept: "application/vnd.github+json", "User-Agent": "TI-Toolbox" },
      signal: AbortSignal.timeout(10_000),
    });
  } catch {
    return { ...none, error: "Couldn't reach GitHub to check for updates (offline?)." };
  }
  if (!response.ok) return { ...none, error: `Couldn't check for updates (GitHub answered HTTP ${response.status}).` };
  let body: Record<"tag_name" | "html_url" | "draft" | "prerelease" | "body" | "published_at" | "assets", unknown>;
  try {
    body = (await response.json()) as typeof body;
  } catch {
    return { ...none, error: "Couldn't read the release feed." };
  }
  const latest = typeof body.tag_name === "string" ? /^v?(\d+\.\d+\.\d+)$/.exec(body.tag_name)?.[1] : undefined;
  // `/releases/latest` already skips drafts and prereleases; a fixture or proxy might not.
  if (!latest || body.draft === true || body.prerelease === true) return { ...none, error: "The release feed did not name a published version." };
  return {
    current,
    latest,
    available: compareVersions(latest, current) > 0,
    url: webUrl(body.html_url),
    error: null,
    publishedAt: typeof body.published_at === "string" && !Number.isNaN(Date.parse(body.published_at)) ? body.published_at : null,
    installer: installerOf(body.assets, host),
    highlights: typeof body.body === "string" ? releaseHighlights(body.body) : [],
  };
}

const noAnswer = (current: string) => ({ current, latest: null, available: false, url: null, publishedAt: null, installer: null, highlights: [] });

type Reminder = TitSettings["updateReminder"];

export interface UpdateCheckerOptions {
  current: string;
  enabled: boolean;
  offReason?: string | null;
  feedUrl?: string;
  fetchImpl?: typeof fetch;
  host?: Host;
  /** Where the popup's "not before" date is kept between launches. */
  reminder?: { read(): Reminder; write(value: NonNullable<Reminder>): void };
}

/**
 * The bridge's `checkAppUpdate` (`check`) and `snoozeAppUpdate` (`snooze`). The renderer may call
 * `check` as often as it likes: GitHub is asked only when the kept answer is older than
 * {@link RECHECK_MS}, or {@link RETRY_MS} after a failure; `force` (Settings ▸ Check again) always
 * asks. A failed recheck keeps the last good answer. `prompt` stays true until the user answers the
 * popup, so one the user never saw (the window reloads when a project opens) is not lost.
 */
export function createUpdateChecker(options: UpdateCheckerOptions) {
  const { current, enabled, offReason, feedUrl = RELEASE_FEED, fetchImpl = fetch, host, reminder } = options;
  let kept: Lookup | undefined;
  let running: Promise<Lookup> | undefined;
  let nextAt = 0;
  let failures = 0;
  let snoozed: Reminder = reminder?.read();

  const ask = async (): Promise<Lookup> => {
    const result = await lookupLatest(current, feedUrl, fetchImpl, host);
    failures = result.error ? failures + 1 : 0;
    nextAt = Date.now() + (failures ? RETRY_MS[Math.min(failures, RETRY_MS.length) - 1]! : RECHECK_MS);
    if (!result.error || !kept) kept = result;
    return result;
  };
  const check = async (force = false): Promise<TitAppUpdate> => {
    if (!enabled) return { ...noAnswer(current), error: offReason || DEVELOPMENT_BUILD, prompt: false };
    if (!running && (force || !kept || Date.now() >= nextAt)) running = ask().finally(() => { running = undefined; });
    const asked = await running;
    // A forced check reports its own failure; otherwise the last good answer stands.
    const result = force && asked ? asked : kept!;
    const waiting = snoozed?.version === result.latest && Date.now() < (snoozed?.until ?? 0);
    return { ...result, prompt: result.available && !waiting };
  };
  /** The popup was answered: keep it away for this version for {@link SNOOZE_MS}. */
  const snooze = (): void => {
    if (!kept?.available || !kept.latest) return;
    snoozed = { version: kept.latest, until: Date.now() + SNOOZE_MS };
    reminder?.write(snoozed);
  };
  return { check, snooze };
}

/**
 * The app's own checker (main/index.ts): whether it runs, and the reason when it does not, come
 * from {@link updateCheckOffReason}; `TIT_UPDATE_FEED_URL` points it at a fixture feed.
 */
export function createAppUpdateChecker(env: NodeJS.ProcessEnv, packaged: boolean, current: string, rest: Pick<UpdateCheckerOptions, "fetchImpl" | "host" | "reminder"> = {}) {
  const offReason = updateCheckOffReason(env, packaged);
  return createUpdateChecker({ current, enabled: offReason === null, offReason, feedUrl: env.TIT_UPDATE_FEED_URL || RELEASE_FEED, ...rest });
}
