import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

// jsdom does no layout, so the page width itself is checked by hand in a browser
// (E2E finding B2: Strategi Alokasi was 465 px wide at 375 px). These checks keep the
// two rules that fixed it from being dropped by accident.
const css = readFileSync(resolve(__dirname, "index.css"), "utf8");

describe("layout rules that keep a phone page from scrolling sideways", () => {
  it("lets every grid item shrink below the width of its content", () => {
    expect(css).toMatch(/\.grid-2 > \*,\s*\.grid-3 > \*,\s*\.grid-4 > \* \{\s*min-width: 0;/);
  });

  it("never sizes a grid column by its content", () => {
    // A bare `1fr` column is `minmax(auto, 1fr)`: it grows with a wide table inside it.
    const grids = [...css.matchAll(/\.grid-[234][^{}]*\{[^}]*\}/g)].map((match) => match[0]);
    expect(grids.length).toBeGreaterThan(3);
    for (const rule of grids) {
      const columns = /grid-template-columns:([^;]+);/.exec(rule)?.[1];
      if (columns) expect(columns.replace(/minmax\(0, 1fr\)/g, "")).not.toMatch(/\b1fr\b/);
    }
  });

  it("scrolls a wide table inside its own container", () => {
    expect(css).toMatch(/\.table-wrap \{\s*overflow-x: auto;/);
  });
});
