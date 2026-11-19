import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

// jsdom does no layout, so the page width itself is checked by hand in a browser
// (E2E finding B2: Strategi Alokasi was 465 px wide at 375 px). These checks keep the
// rules that fixed it from being dropped by accident.
const css = readFileSync(resolve(__dirname, "index.css"), "utf8");

describe("layout rules that keep a phone page from scrolling sideways", () => {
  it("lets every grid item shrink below the width of its content", () => {
    expect(css).toMatch(/\.grid-2 > \*,\s*\.grid-3 > \*,\s*\.grid-4 > \* \{\s*min-width: 0;/);
  });

  it("keeps the Pos Dana select of a category row inside a narrow screen", () => {
    expect(css).toMatch(/\.category-row \{\s*min-width: 0;/);
    expect(css).toMatch(
      /\.category-row \.category-fund \{\s*width: auto;\s*min-width: 0;\s*max-width: min\(100%, 220px\);/,
    );
  });

  it("scrolls a wide table inside its own container", () => {
    expect(css).toMatch(/\.table-wrap \{\s*overflow-x: auto;/);
  });
});
