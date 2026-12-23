/**
 * The one-time question about anonymous usage data. Shown until it is answered, once per user
 * (`telemetry.json` is user-level); Settings ▸ Project ▸ Telemetry changes the answer later.
 * Closing the dialog is not an answer: nothing is sent, and it asks again on the next start.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { isProjectHome } from "../env";
import { getSettings, putSettings } from "../pages/settings/api";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Overlay";

const SETTINGS_KEY = ["settings"];

export function TelemetryPrompt() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: SETTINGS_KEY, queryFn: getSettings, enabled: !isProjectHome }).data;
  const [dismissed, setDismissed] = useState(false);
  const answer = useMutation({
    // Read again first: the document is replaced whole, and another page may have saved since.
    mutationFn: async (enabled: boolean) => putSettings({ ...(await getSettings()), telemetry: { consented: true, enabled } }),
    onSuccess: (saved) => queryClient.setQueryData(SETTINGS_KEY, saved),
  });
  if (!settings || settings.telemetry.consented) return null;
  return (
    <Dialog
      open={!dismissed}
      onOpenChange={(open) => setDismissed(!open)}
      title="Share anonymous usage data?"
      description="It shows us which features are used and where runs fail, so we know what to fix first."
      footer={
        <>
          <Button variant="secondary" data-testid="telemetry-decline" disabled={answer.isPending} onClick={() => answer.mutate(false)}>
            No thanks
          </Button>
          <Button variant="primary" data-testid="telemetry-accept" disabled={answer.isPending} onClick={() => answer.mutate(true)}>
            Share usage data
          </Button>
        </>
      }
    >
      <p className="text-body" style={{ margin: 0, color: "var(--ink-2)" }}>
        Sent: the operations that run, how long they take, how they end, a short error message with paths and subject
        identifiers removed, and the TI-Toolbox and system versions. Never sent: your data, file names or results. You can
        change this in Settings ▸ Project ▸ Telemetry.
      </p>
      {answer.isError && (
        <p className="field-help" role="alert" style={{ marginTop: "var(--space-2)" }}>
          Your answer could not be saved. Please try again.
        </p>
      )}
    </Dialog>
  );
}
