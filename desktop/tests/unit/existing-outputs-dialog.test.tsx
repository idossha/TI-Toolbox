// @vitest-environment jsdom
/**
 * Replace and rerun is the one control for replacing outputs; every opening still requires an
 * explicit click. With `removes` (pre-processing) the dialog is the irreversible-deletion
 * confirmation listing exactly that list; without it, it is unchanged. Expected wording is the
 * build contract's (2026-12-15), authored.
 */
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ExistingOutputsDialog, type OutputRemoval } from "../../src/renderer/pages/_shared/run/ExistingOutputsDialog";

let container: HTMLDivElement;
let root: Root;
let client: QueryClient;
const decide = vi.fn();

beforeEach(() => {
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
  client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  decide.mockReset();
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  client.clear();
});

function render(open = true, options: Partial<React.ComponentProps<typeof ExistingOutputsDialog>> = {}) {
  act(() => root.render(<QueryClientProvider client={client}><ExistingOutputsDialog open={open} onOpenChange={() => {}} existing={1} total={2} onDecide={decide} {...options} /></QueryClientProvider>));
}
function button(decision: string): HTMLButtonElement {
  return document.querySelector(`[data-testid="existing-outputs-${decision}"]`) as HTMLButtonElement;
}

describe("existing output decision", () => {
  it("requires confirmation on every opening", () => {
    render();
    expect(button("replace").disabled).toBe(false);
    expect(decide).not.toHaveBeenCalled();
    act(() => button("replace").click());
    expect(decide).toHaveBeenCalledExactlyOnceWith("replace");
    render(false);
    render();
    expect(decide).toHaveBeenCalledTimes(1);
    act(() => button("replace").click());
    expect(decide).toHaveBeenCalledTimes(2);
  });

  it("also offers Skip and Cancel", () => {
    render();
    act(() => button("skip").click());
    expect(decide).toHaveBeenCalledWith("skip");
    expect(button("cancel").disabled).toBe(false);
  });
});

const M2M: OutputRemoval = { subject: "ernie", step: "SimNIBS charm", path: "derivatives/SimNIBS/sub-ernie/m2m_ernie", contains: ["ROIs/ (3 files)", "DTI_coregT1_tensor.nii.gz"] };
const FS: OutputRemoval = { subject: "ernie", step: "FastSurfer segmentation", path: "derivatives/fastsurfer/sub-ernie", contains: [] };
const RAW: OutputRemoval = { subject: "101", step: "Convert DICOM to NIfTI", path: "sub-101/anat/sub-101_T1w.nii.gz", contains: [], note: "replaced once the new file is written" };
const dialog = () => document.querySelector('[role="dialog"]') as HTMLElement;
const text = () => dialog().textContent ?? "";

describe("existing output decision with a deletion list", () => {
  it("without removes it is the plain question", () => {
    render();
    expect(text()).toContain("Some outputs already exist");
    expect(button("replace").textContent).toBe("Replace and rerun");
    expect(button("replace").className).not.toContain("btn-destructive");
  });

  it("names the deletion as permanent and lists every path with its user content", () => {
    render(true, { removes: [M2M, FS], keeps: ["sub-ernie/anat/sub-ernie_T2w.nii.gz"] });
    expect(text()).toContain("Permanently delete existing outputs?");
    expect(text()).toContain("These files will be deleted before the rerun and can't be recovered, even if the rerun fails.");
    expect(button("replace").textContent).toBe("Delete and rerun");
    expect(button("replace").className).toContain("btn-destructive");
    expect(button("skip").className).toContain("btn-primary");
    const folder = [...dialog().querySelectorAll("li")].find((li) => li.querySelector("code")?.textContent === M2M.path)!;
    expect([...folder.querySelectorAll(".existing-outputs-contains li")].map((li) => li.textContent)).toEqual(M2M.contains);
    expect(dialog().querySelector('[data-testid="existing-outputs-keeps"]')?.textContent).toContain("sub-ernie_T2w.nii.gz");
    // One subject: its name is in every path, so no subject heading.
    expect(dialog().querySelector('section[data-subject="ernie"] h3')).toBeNull();
  });

  it("groups several subjects by subject, then step, in the plan's order", () => {
    render(true, { removes: [M2M, RAW, FS] });
    const sections = [...dialog().querySelectorAll("section[data-subject]")];
    expect(sections.map((s) => s.querySelector("h3")?.textContent)).toEqual(["ernie", "101"]);
    expect([...sections[0]!.querySelectorAll(".existing-outputs-step-label")].map((s) => s.textContent)).toEqual(["SimNIBS charm", "FastSurfer segmentation"]);
    expect(sections[1]!.querySelector(".existing-outputs-step-label")?.textContent).toBe("Convert DICOM to NIfTI · replaced once the new file is written");
  });

  it("does not offer deletion while the list is being re-resolved", () => {
    render(true, { removes: [M2M], stale: true });
    expect(button("replace").disabled).toBe(true);
    expect(button("skip").disabled).toBe(false);
    act(() => button("skip").click());
    expect(decide).toHaveBeenCalledExactlyOnceWith("skip");
  });

  it("an empty list says nothing is deleted and keeps the plain wording", () => {
    render(true, { removes: [], keeps: ["sub-101/anat/sub-101_T1w.nii.gz"] });
    expect(text()).toContain("Some outputs already exist");
    expect(text()).toContain("Nothing is deleted.");
    expect(button("replace").textContent).toBe("Replace and rerun");
  });
});
