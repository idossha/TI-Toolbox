/**
 * TI-Toolbox's own update notice: the nav rail's version label, the popup, and the
 * Settings ▸ Updates card. One query (`["app-update"]`) feeds all three; main decides when GitHub is
 * really asked (`src/main/updates.ts`), so mounting or polling these costs no extra requests.
 * Browser sessions have no bridge: the label shows the server's `tit_version` and nothing checks.
 */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Download, RefreshCw } from "lucide-react";
import type { TitAppUpdate } from "../../shared/tit-bridge";
import { getVersion } from "../api/client";
import { isProjectHome } from "../env";
import { Button } from "../ui/Button";
import { DefinitionList } from "../ui/Feedback";
import { Card, CardBody, CardHeader } from "../ui/Layout";
import { Dialog, Tooltip } from "../ui/Overlay";
import { Chip, StatusDot } from "../ui/Status";

const UPDATE_KEY = ["app-update"];
/** How often main is asked whether its answer is due for a refresh. */
const POLL_MS = 60_000;
const canCheck = () => typeof window.tit?.checkAppUpdate === "function";

function useAppUpdate() {
  return useQuery({
    queryKey: UPDATE_KEY,
    queryFn: () => window.tit!.checkAppUpdate!(false),
    enabled: canCheck(),
    staleTime: Infinity,
    refetchInterval: POLL_MS,
    retry: false,
  });
}

const PLATFORM_NAME: Partial<Record<NodeJS.Platform, string>> = { darwin: "Mac", win32: "Windows", linux: "Linux" };

function openReleasePage(update: TitAppUpdate): void {
  if (update.url) void window.tit?.openExternal(update.url);
}

/** The installer for this computer when main knows it, else the release page. */
function download(update: TitAppUpdate): void {
  const url = update.installer?.url ?? update.url;
  if (url) void window.tit?.openExternal(url);
}

function installHelp(update: TitAppUpdate): string {
  const lead = update.installer ? "Open the downloaded file" : "Choose your installer on the release page";
  return `${lead} and install it over this version. Your projects and settings are kept.`;
}

/**
 * "TI-Toolbox X is available", in the middle of the window. It opens only when it cannot land
 * mid-task: on a page load's first answer, or when the user comes back to the window. An update
 * found in between shows as the nav rail's dot until then.
 */
export function AppUpdatePrompt() {
  const queryClient = useQueryClient();
  const { data: update, refetch } = useAppUpdate();
  const [answered, setAnswered] = useState(false);
  const [open, setOpen] = useState(false);
  if (update && !answered) {
    setAnswered(true);
    setOpen(update.prompt);
  }
  useEffect(() => {
    if (!canCheck()) return;
    const onFocus = () => {
      void refetch().then(({ data }) => {
        // Never on top of a dialog the user is working in; the next return shows it.
        if (data?.prompt && !document.querySelector('[role="dialog"], [role="alertdialog"]')) setOpen(true);
      });
    };
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [refetch]);
  if (!update?.available) return null;

  const close = () => {
    setOpen(false);
    queryClient.setQueryData(UPDATE_KEY, { ...update, prompt: false });
    void window.tit?.snoozeAppUpdate?.();
  };
  const released = update.publishedAt && new Date(update.publishedAt).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
  const platform = PLATFORM_NAME[window.tit!.platform()];
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => !next && close()}
      title={`TI-Toolbox ${update.latest} is available`}
      description={`You have ${update.current}${released ? ` · Released ${released}` : ""}`}
      footer={
        <>
          {update.installer && update.url && (
            <Button variant="ghost" className="app-update-notes" data-testid="app-update-notes" onClick={() => openReleasePage(update)}>
              Release notes
            </Button>
          )}
          {/* Takes the opening focus, so a stray key never starts a download. */}
          <Button variant="secondary" autoFocus data-testid="app-update-later" onClick={close}>
            Remind me later
          </Button>
          <Button
            variant="primary"
            icon={<Download size={14} aria-hidden />}
            data-testid="app-update-download"
            onClick={() => {
              download(update);
              close();
            }}
          >
            {update.installer && platform ? `Download for ${platform} (${Math.round(update.installer.bytes / 1e6)} MB)` : "Download"}
          </Button>
        </>
      }
    >
      {update.highlights.length > 0 && (
        <section className="app-update-highlights" aria-label="What's new">
          <h3>What's new</h3>
          <ul>
            {update.highlights.map(({ title, text }) => (
              <li key={title}>
                <strong>{title}</strong>
                {text && <span>{text}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className="field-help" style={{ margin: 0 }}>{installHelp(update)}</p>
    </Dialog>
  );
}

/** The nav rail footer: always the version; a dot and a link to Settings ▸ Updates when one is out. */
export function AppVersionLabel() {
  const navigate = useNavigate();
  const update = useAppUpdate().data;
  const desktop = window.tit !== undefined;
  const serverVersion = useQuery({ queryKey: ["version"], queryFn: () => getVersion(), enabled: !desktop });
  const desktopVersion = useQuery({ queryKey: ["desktop-version"], queryFn: () => window.tit!.appVersion(), enabled: desktop && !canCheck() });
  const version = update?.current ?? desktopVersion.data ?? serverVersion.data?.tit_version;
  if (!version) return null;
  if (!update?.available) {
    return (
      <div className="nav-version" data-testid="nav-app-version">
        <span className="nav-version-v">v</span>
        {version}
      </div>
    );
  }
  const label = `TI-Toolbox ${update.latest} is available`;
  return (
    <Tooltip label={label}>
      <button
        type="button"
        className="nav-version nav-version-update"
        data-testid="nav-app-version"
        data-update="available"
        aria-label={`${label} (you have ${version})`}
        // Settings is unreachable before a project is open, so the project home downloads directly.
        onClick={() => (isProjectHome ? download(update) : navigate({ pathname: "/settings", hash: "#updates" }))}
      >
        <StatusDot kind="accent" />
        <span className="nav-version-v">v</span>
        {version}
        <span className="nav-version-next">→ {update.latest}</span>
      </button>
    </Tooltip>
  );
}

/** Settings ▸ Updates and Help ▸ About: installed, latest, status, Check again. Desktop only. */
export function AppUpdateCard() {
  const queryClient = useQueryClient();
  const query = useAppUpdate();
  const recheck = useMutation({
    mutationFn: () => window.tit!.checkAppUpdate!(true),
    onSuccess: (result) => queryClient.setQueryData(UPDATE_KEY, result),
  });
  const update = query.data;
  // Not `query.isFetching`: the once-a-minute poll would make the button flicker.
  const checking = query.isLoading || recheck.isPending;
  const status = !update ? (
    <span className="field-help">{checking ? "Checking…" : "Not available in this version of the app."}</span>
  ) : update.error ? (
    <Chip kind="warning" dot>Couldn't check</Chip>
  ) : update.available ? (
    <Chip kind="accent" dot>Update available</Chip>
  ) : (
    <Chip kind="success" dot>Up to date</Chip>
  );
  return (
    <Card>
      <CardHeader title="TI-Toolbox updates" />
      <CardBody>
        <div data-testid="app-update-card" data-status={update ? (update.error ? "error" : update.available ? "available" : "current") : "unknown"}>
          <DefinitionList
            entries={[
              ["Installed", update?.current ?? "…"],
              ["Latest release", update?.latest ?? "—"],
              ["Status", status],
            ]}
          />
          {update?.error && <p className="field-help" style={{ marginTop: "var(--space-2)" }}>{update.error}</p>}
          {update?.available && (
            <p className="field-help" style={{ marginTop: "var(--space-2)" }}>
              {installHelp(update)}
            </p>
          )}
          <div style={{ display: "flex", gap: "var(--space-2)", marginTop: "var(--space-3)" }}>
            {update?.available && update.url && (
              <Button variant="primary" size="sm" icon={<Download size={12} aria-hidden />} onClick={() => download(update)} data-testid="app-update-card-download">
                Download {update.latest}
              </Button>
            )}
            {canCheck() && (
              <Button size="sm" icon={<RefreshCw size={12} aria-hidden />} loading={checking} onClick={() => recheck.mutate()} data-testid="app-update-check">
                Check again
              </Button>
            )}
          </div>
        </div>
      </CardBody>
    </Card>
  );
}
