// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createContext, runInContext } from "node:vm";
import { beforeEach, expect, it } from "vitest";

beforeEach(() => {
  document.body.replaceChildren();
  Object.defineProperty(document, "readyState", { value: "complete", configurable: true });
});

function load(path: string, location = { origin: "https://docs.example", href: "https://docs.example/", hash: "" }) {
  const context = createContext({ document, window: { location }, location, URL, URLSearchParams, HTMLDialogElement, console });
  runInContext(readFileSync(resolve(__dirname, "../../../docs/assets/js", path), "utf8"), context);
  return location;
}

// The header's search box is a plain form to this site's results page and has no script.
it("the results page keeps a hostile query as text, in its own address", async () => {
  document.body.innerHTML = '<input id="search-query"><button id="search-submit-button"></button><div id="search-stats"></div><div id="search-results-list"></div><div id="no-results"></div>';
  document.documentElement.setAttribute("data-baseurl", "javascript:alert(1)//");
  const location = new URL("https://docs.example/search/");
  const history = { replaceState: (_state: unknown, _title: string, url: string) => (location.href = new URL(url, location).href) };
  const query = '<img onerror="alert(1)">&next=evil';
  const fetch = async () => ({ ok: true, json: async () => [{ title: query, content: query, url: "/wiki/a/" }] });
  const context = createContext({ document, window: { location, history }, fetch, URL, URLSearchParams, console });
  runInContext(readFileSync(resolve(__dirname, "../../../docs/assets/js/search/results.js"), "utf8"), context);
  await new Promise((done) => setTimeout(done));
  const input = document.querySelector("input")!;
  input.value = query;
  input.dispatchEvent(new Event("input"));
  expect(location.origin).toBe("https://docs.example");
  expect([...location.searchParams.keys()]).toEqual(["q"]);
  expect(location.searchParams.get("q")).toBe(query);
  expect(document.querySelector(".search-result-link")!.textContent).toBe(query);
  expect(document.querySelector("img")).toBeNull();
  expect(document.querySelector("a")!.hasAttribute("href")).toBe(false);
});

it("the picture viewer displays hostile captions literally", () => {
  document.body.innerHTML = '<div class="wiki-content-inner"><figure><img src="/safe.png"><figcaption></figcaption></figure></div>';
  const image = document.querySelector("img")!;
  const caption = '<img src=x onerror="alert(1)">';
  image.alt = caption;
  document.querySelector("figcaption")!.textContent = caption;
  HTMLDialogElement.prototype.showModal = () => undefined; // jsdom draws no modal dialog
  load("lightbox.js");
  image.click();
  const shown = document.querySelector("dialog.wiki-lightbox")!;
  expect(shown.querySelector("p")!.textContent).toBe(caption);
  expect(shown.querySelector("p")!.children.length).toBe(0);
  expect(shown.querySelector("img")!.alt).toBe(caption);
});

it("atlas filters highlight literal names without interpreting markup", () => {
  // The markup and data shape of docs/wiki/atlases.md and docs/_data/atlases.json, trimmed to one atlas.
  document.body.innerHTML = `<script type="application/json" id="atlas-data"></script>
    <div class="atlas-viewer"><div class="atlas-left">
      <div class="atlas-controls"><select id="atlas-select" class="atlas-select"><option value="mni:cit168">CIT168</option></select></div>
      <div class="atlas-canvas-wrap"><canvas id="atlas-canvas"></canvas></div><p class="atlas-hint"></p>
    </div><div class="atlas-right"><div class="atlas-right-inner"><div id="atlas-desc"></div>
      <div class="atlas-table-tools"><input type="text" id="atlas-filter" class="atlas-filter"><span class="atlas-count" id="atlas-count"></span></div>
      <div class="atlas-table-scroll"><table id="atlas-table"><thead></thead><tbody></tbody></table></div>
    </div></div></div>
    <div class="atlas-no-webgl" style="display:none;"><p></p></div>`;
  const name = '<img src=x onerror="alert(1)"> Thalamus';
  const row = { id: 1, index: 1, name, r: 242, g: 84, b: 84, voxels: 9136, volume_mm3: 9136, centroid_mni: [-26, 0.7, 0.4] };
  document.getElementById("atlas-data")!.textContent = JSON.stringify({
    mni: { template: { filename: "mni152_t1_1mm.nii.gz" }, atlases: { cit168: { display_name: "CIT168", filename: "cit168.nii.gz", rows: [row] } } },
  });
  load("atlas-browser.js");
  const cell = document.querySelector("#atlas-table .atlas-name")!;
  expect(cell.textContent).toBe(name);
  expect(cell.children.length).toBe(0);
  const input = document.getElementById("atlas-filter") as HTMLInputElement;
  // A query outside the tag: "img" would split it ("<<mark>img</mark> src=…"), which even innerHTML leaves as text.
  input.value = "thal";
  input.dispatchEvent(new Event("input"));
  expect(cell.textContent).toBe(name);
  expect(cell.querySelector("mark")?.textContent).toBe("Thal");
  expect(cell.querySelector("img")).toBeNull();
  input.value = "";
  input.dispatchEvent(new Event("input"));
  expect(cell.textContent).toBe(name);
  expect(cell.children.length).toBe(0);
});
