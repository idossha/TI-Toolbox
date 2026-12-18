// @vitest-environment jsdom
/**
 * How one artifact row reads (2026-12-17): the job page's Artifacts tab showed every file's
 * relative path twice (label and name columns, because a job's files carry no label of their own)
 * and a 430-byte text file as "0 KB". The expected strings are written out by hand from the
 * sizes and paths given here.
 *
 * Elsewhere: which files are listed (hidden files skipped) is `tests/test_job_output_dir.py`;
 * the row's actions are `job-artifacts.test.ts`.
 */
import React, { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { FileList } from "../../src/renderer/pages/results/preview/views";
import { bytes } from "../../src/renderer/ui/utils";

const ROOT = "/mnt/project/derivatives/ti-toolbox/tissue_analysis/sub-LA";

describe("an artifact row", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(() => {
    act(() => root.unmount());
    container.remove();
  });

  function texts(selector: string): string[] {
    return [...container.querySelectorAll(selector)].map((el) => el.textContent ?? "");
  }

  it("names a file without a label of its own once, by its path in the folder", () => {
    act(() => root.render(<FileList rootDir={ROOT} files={[{ path: `${ROOT}/bone_analysis/bone_analysis.txt`, kind: "txt" }]} />));
    expect(texts(".results-file-label")).toEqual(["bone_analysis/bone_analysis.txt"]);
    expect(texts(".results-file-name")).toEqual([]);
    expect(container.textContent?.split("bone_analysis/bone_analysis.txt").length).toBe(2);
  });

  it("keeps the file name beside a label that is not the name", () => {
    act(() =>
      root.render(<FileList rootDir={ROOT} files={[{ path: `${ROOT}/tissue_thickness.png`, kind: "image", label: "Thickness figure" }]} />),
    );
    expect(texts(".results-file-label")).toEqual(["Thickness figure"]);
    expect(texts(".results-file-name")).toEqual(["tissue_thickness.png"]);
  });
});

describe("bytes", () => {
  it("shows a size under 1 KB in bytes, and larger sizes as before", () => {
    expect(bytes(0)).toBe("0 B");
    expect(bytes(381)).toBe("381 B");
    expect(bytes(1023)).toBe("1023 B");
    expect(bytes(1024)).toBe("1 KB");
    expect(bytes(407014)).toBe("397 KB");
    expect(bytes(5 * 1024 ** 2)).toBe("5 MB");
    expect(bytes(4.9 * 1024 ** 3)).toBe("4.9 GB");
  });
});
