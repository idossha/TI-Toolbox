import { useEffect } from "react";
import { isProjectHome } from "../env";
import { playNotificationSound } from "./notificationSound";
import { NavRail } from "./NavRail";
import { OpenProject } from "../pages/overview/ProjectControls";
import { MemoryRouter, Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./Shell";
import { ToastHost } from "../ui/Toast";
import { landingPage, useEnabledPages } from "./registry";
import { AppUpdatePrompt } from "./appUpdate";
import { TelemetryPrompt } from "./telemetryPrompt";

// Only the very first paint's initial route: MemoryRouter's `initialEntries` is read once, at
// construction, so it must be a plain value computed before the QueryClient has any data — the
// static default (matching each panel's own localStorage-mirrored `PageDef.enabled`) is exactly
// as good a guess here as `useEnabledPages()` would be, since neither can know the server's
// answer before the first render anyway.
//
// The landing page is the first page of the Project group (plan §1) — not simply the lowest
// `order`, so a Stage-2 page that sorts ahead of Project inside another group cannot silently
// become the app's front door.
const firstPage = landingPage();

export function App() {
  // Job banners' TI-Toolbox sounds, sent by main (`main/jobsNotifier.ts`). Desktop only.
  useEffect(() => window.tit?.onNotificationSound?.(playNotificationSound), []);
  return (
    <>
      {isProjectHome ? <ProjectHome /> : <ConnectedApp />}
      <AppUpdatePrompt />
      <TelemetryPrompt />
    </>
  );
}

function ProjectHome() {
  return (
    <MemoryRouter initialEntries={["/overview"]}>
      <ToastHost />
      <div className="shell">
        <NavRail />
        <div className="shell-main">
          <header className="overview-home-header">Overview <span>No project open</span></header>
          <div className="shell-content" data-testid="shell-content" data-page="overview">
            <OpenProject />
          </div>
        </div>
      </div>
    </MemoryRouter>
  );
}

function ConnectedApp() {
  // Live, not the static `enabledPages`: a route must exist for a panel the moment NavRail shows
  // it (see `registry.ts`'s `useEnabledPages` doc comment) — otherwise a freshly toggled-on
  // panel would appear in the nav but 404 into the catch-all redirect when clicked.
  const pages = useEnabledPages();
  return (
    <MemoryRouter initialEntries={firstPage ? [`/${firstPage.id}`] : ["/"]}>
      <ToastHost />
      <Routes>
        <Route element={<Shell pages={pages} />}>
          {pages.map((page) => (
            <Route
              // `/*`: a page may own routes beneath its own id (the Viewer's `menu`/`tetravox`
              // sub-items). They are one page and one mounted component -- which is what keeps
              key={page.id}
              path={`/${page.id}/*`}
              element={null}
            />
          ))}
          {firstPage && <Route path="*" element={<Navigate to={`/${firstPage.id}`} replace />} />}
        </Route>
      </Routes>
    </MemoryRouter>
  );
}
