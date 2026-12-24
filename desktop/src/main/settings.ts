import { mkdirSync, readFileSync, writeFileSync, renameSync } from "node:fs";
import { dirname, join } from "node:path";
import { app } from "electron";
import type { TitSettings } from "../shared/tit-bridge";
import { normalizeNotificationPrefs } from "../shared/jobNotifications";

const ALLOWED_KEYS = ["lastServerUrl", "lastProjectDir"] as const;

function settingsPath(): string {
  return join(app.getPath("userData"), "settings.json");
}

export function readSettings(): TitSettings {
  try {
    const raw = JSON.parse(readFileSync(settingsPath(), "utf8")) as Record<string, unknown>;
    const out: TitSettings = {};
    if (typeof raw.lastServerUrl === "string") out.lastServerUrl = raw.lastServerUrl;
    if (typeof raw.lastProjectDir === "string") out.lastProjectDir = raw.lastProjectDir;
    if (typeof raw.appleGpuEnabled === "boolean") out.appleGpuEnabled = raw.appleGpuEnabled;
    if (raw.notifications !== undefined) out.notifications = normalizeNotificationPrefs(raw.notifications);
    const reminder = raw.updateReminder as { version?: unknown; until?: unknown } | null | undefined;
    if (typeof reminder?.version === "string" && typeof reminder.until === "number") out.updateReminder = { version: reminder.version, until: reminder.until };
    return out;
  } catch {
    return {};
  }
}

/** Merge a partial; only whitelisted keys are kept and the token is never a key. */
export function updateSettings(partial: unknown): TitSettings {
  const current = readSettings();
  if (partial && typeof partial === "object") {
    const p = partial as Record<string, unknown>;
    for (const key of ALLOWED_KEYS) {
      if (typeof p[key] === "string") current[key] = p[key] as string;
    }
    if (p.notifications !== undefined) current.notifications = normalizeNotificationPrefs({ ...current.notifications, ...(p.notifications as object) });
  }
  return writeSettings(current);
}

/** Only the native consent handler can change this preference. */
export function setAppleGpuEnabled(enabled: boolean): TitSettings {
  return writeSettings({ ...readSettings(), appleGpuEnabled: enabled });
}

/** Only main's update checker writes this (`updates.ts`). */
export function setUpdateReminder(updateReminder: NonNullable<TitSettings["updateReminder"]>): void {
  writeSettings({ ...readSettings(), updateReminder });
}

function writeSettings(current: TitSettings): TitSettings {
  const file = settingsPath();
  mkdirSync(dirname(file), { recursive: true });
  const temporary = `${file}.${process.pid}.tmp`;
  writeFileSync(temporary, JSON.stringify(current, null, 2) + "\n", { mode: 0o600 });
  renameSync(temporary, file);
  return current;
}
