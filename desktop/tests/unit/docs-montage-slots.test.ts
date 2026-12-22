import { expect, it } from "vitest";
import * as app from "../../src/renderer/pages/_shared/scene/model";
// @ts-expect-error the website's copy, plain JavaScript generated from model.ts
import * as site from "../../../docs/assets/js/explorer/slots.js";

// The website's Montage explorer cannot import the app's TypeScript, so slots.js is generated from it. If model.ts
// changes and slots.js does not, a click on the page would mean something else than the same click in the app.
it("a pick on the website's Montage explorer does what it does in the app", () => {
  const names = ["", "F7", "CP5", "AF7", "P3"];
  let compared = 0;
  for (const a of names) for (const b of names) for (const c of names) for (const d of names) {
    for (let cursor = 0; cursor < 4; cursor += 1) {
      const pairs: [string, string][] = [[a, b], [c, d]];
      expect(site.withSlot(pairs, cursor, "Cz")).toEqual(app.withSlot(pairs, cursor, "Cz"));
      for (const name of [...names.slice(1), "Cz"]) {
        expect(site.applyElectrodePick(pairs, cursor, name)).toEqual(app.applyElectrodePick(pairs, cursor, name));
        compared += 1;
      }
    }
  }
  expect(compared).toBe(12500);
  expect([0, 1, 2, 3].map(site.electrodeSlotName)).toEqual([0, 1, 2, 3].map(app.electrodeSlotName));
});
