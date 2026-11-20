// The Vitest run does not load CSS, so these checks read the stylesheet as text. They
// guard the findings that every component test passed: dark-theme contrast on active
// items, the KPI row on a 360px phone, and muted text on surfaces that stay light.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(resolve(process.cwd(), "src/index.css"), "utf8").replace(
  /\/\*[\s\S]*?\*\//g,
  "",
);

interface Rule {
  selectors: string[];
  body: string;
  media: string | null;
}

/** Flat list of style rules with the media query around them (layers are transparent). */
function parse(text: string, media: string | null = null): Rule[] {
  const rules: Rule[] = [];
  let index = 0;
  while (index < text.length) {
    const open = text.indexOf("{", index);
    if (open === -1) break;
    const before = text.slice(index, open);
    const prelude = before.slice(before.lastIndexOf(";") + 1).trim();
    let depth = 1;
    let close = open + 1;
    while (close < text.length && depth > 0) {
      if (text[close] === "{") depth += 1;
      else if (text[close] === "}") depth -= 1;
      close += 1;
    }
    const body = text.slice(open + 1, close - 1);
    if (prelude.startsWith("@media")) rules.push(...parse(body, prelude));
    else if (prelude.startsWith("@layer")) rules.push(...parse(body, media));
    else if (!prelude.startsWith("@")) {
      rules.push({ selectors: prelude.split(",").map((part) => part.trim()), body, media });
    }
    index = close;
  }
  return rules;
}

const rules = parse(css);

/** Value of a property in the last rule outside any media query with this selector. */
function declared(selector: string, property: string): string | undefined {
  let value: string | undefined;
  for (const rule of rules) {
    if (rule.media !== null || !rule.selectors.includes(selector)) continue;
    const match = new RegExp(`(?:^|;)\\s*${property}\\s*:\\s*([^;]+)`).exec(rule.body);
    if (match?.[1]) value = match[1].trim();
  }
  return value;
}

function luminance(hex: string): number {
  const value = hex.replace("#", "");
  const [red = 0, green = 0, blue = 0] = [0, 2, 4].map((start) => {
    const channel = parseInt(value.slice(start, start + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

function contrast(a: string, b: string): number {
  const [light = 0, dark = 0] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

describe("dark theme", () => {
  it.each([
    ["the selected chip", "html.dark .chip.active"],
    ["a hovered chip", "html.dark .chip:hover:not(:disabled)"],
    ["the active sidebar item", "html.dark .nav-link.active"],
  ])("keeps %s readable (WCAG AA)", (_name, selector) => {
    const color = declared(selector, "color");
    const background = declared(selector, "background");
    expect(color).toMatch(/^#[0-9a-f]{6}$/);
    expect(background).toMatch(/^#[0-9a-f]{6}$/);
    expect(contrast(color ?? "", background ?? "")).toBeGreaterThanOrEqual(4.5);
  });

  it("does not leave the generic dark text color on a hovered sidebar item", () => {
    expect(declared("html.dark .nav-link:hover", "color")).toBe("var(--color-dark)");
    expect(declared("html.dark .nav-import", "color")).toBe("white");
  });

  it("pins muted text on the callout and the drop zone, which stay light", () => {
    for (const selector of [".hero .muted", ".callout .muted", ".drop .muted"]) {
      const color = declared(selector, "color");
      expect(color).toBe("#758179");
      expect(contrast(color ?? "", declared(".callout", "background") ?? "")).toBeGreaterThan(3);
    }
  });
});

describe("KPI row on a phone", () => {
  const keep3 = rules.filter((rule) =>
    rule.selectors.some((selector) => selector.startsWith(".grid-3.keep-3")),
  );

  it("keeps three columns only from 441px, so a 360px phone stacks the cards", () => {
    expect(keep3.length).toBeGreaterThan(0);
    for (const rule of keep3) {
      const min = /min-width:\s*(\d+)px/.exec(rule.media ?? "");
      expect(Number(min?.[1])).toBeGreaterThanOrEqual(441);
    }
    const stack = rules.find(
      (rule) => rule.media?.includes("max-width: 520px") && rule.selectors.includes(".grid-3"),
    );
    expect(stack?.body).toMatch(/grid-template-columns:\s*1fr/);
  });

  it("wraps a rupiah amount instead of clipping it", () => {
    expect(declared(".kpi .metric", "overflow-wrap")).toBe("anywhere");
  });
});

describe("transaction table on a phone", () => {
  it("keeps the inline selects wide enough for their word", () => {
    expect(declared(".table-wrap td select.input", "min-width")).toBe("104px");
  });
});

describe("design details of the stylesheet", () => {
  it("gives an input one focus mark: the green ring, not the gold outline too (D1)", () => {
    expect(declared(".input:focus-visible", "outline")).toBe("none");
    expect(declared(".input:focus", "box-shadow")).toBe("0 0 0 3px #e9f5ed");
    // Everything else keeps the gold ring of the design.
    expect(declared(":focus-visible", "outline")).toBe("3px solid var(--color-gold)");
  });

  it("blends opaque mascot art into its card, and leaves transparent art alone", () => {
    // The pack that ships is opaque crops on cream: these rules are its look.
    for (const selector of [".hero .bubu", ".hero .bubu-mood", ".empty-state img", ".bubu-note"]) {
      expect(declared(selector, "mix-blend-mode")).toBe("multiply");
    }
    // A clip takes the place of the picture, so it gets the same box.
    expect(declared(".empty-state video", "mix-blend-mode")).toBe("multiply");
    expect(declared(".side-footer video", "border-radius")).toBe("50%");
    expect(declared(".drop video", "border-radius")).toBe("50%");
    // `"transparent": true` in a manifest: no blend, no circle, no rounded picture.
    expect(declared(".mascot-clear.mascot-clear.mascot-clear", "mix-blend-mode")).toBe("normal");
    expect(declared(".side-footer .mascot-clear", "border-radius")).toBe("0");
    expect(declared(".drop .mascot-clear", "object-fit")).toBe("contain");
    expect(declared("html.dark .empty-state .mascot-clear", "border-radius")).toBe("0");
    expect(declared("html.dark .bubu-note.mascot-clear", "border-radius")).toBe("0");
  });

  it("keeps the sidebar avatar round in the dark theme (D2)", () => {
    expect(declared(".side-footer img", "border-radius")).toBe("50%");
    expect(declared("html.dark .side-footer img", "border-radius")).toBeUndefined();
    expect(declared("html.dark .side-footer img", "mix-blend-mode")).toBe("normal");
    expect(declared("html.dark .empty-state img", "border-radius")).toBe("16px");
  });

  it("sizes the milestone number like the design (D3)", () => {
    expect(declared(".milestone .num", "width")).toBe("34px");
    expect(declared(".milestone .num", "height")).toBe("34px");
    expect(declared(".milestone .num", "font-size")).toBeUndefined();
  });

  it("draws the chart box 210px high on the design's gradient (D4)", () => {
    expect(declared(".chart-box", "height")).toBe("210px");
    expect(declared(".chart-box", "background")).toBe("linear-gradient(#ffffff, #fafdfa)");
    expect(declared("html.dark .chart-box", "background")).toBe("var(--color-paper)");
  });

  it("tints the rose callout with a background only (D6)", () => {
    expect(declared(".callout.rose", "background")).toBe("#fff0ec");
    expect(declared(".callout.rose", "border")).toBeUndefined();
    expect(declared(".callout.rose", "color")).toBeUndefined();
    // Its text is the callout's own dark green, readable on the tint.
    expect(contrast(declared(".callout", "color") ?? "", "#fff0ec")).toBeGreaterThanOrEqual(4.5);
  });

  it("centres tabs that sit in a settings row (D7)", () => {
    expect(declared(".tabs", "margin-bottom")).toBe("16px");
    expect(declared(".settings-row .tabs", "margin-bottom")).toBe("0");
  });

  it("blends the note picture on a light card and rounds it on a dark one (D8)", () => {
    expect(declared(".bubu-note", "mix-blend-mode")).toBe("multiply");
    expect(declared("html.dark .bubu-note", "mix-blend-mode")).toBe("normal");
    expect(declared("html.dark .bubu-note", "border-radius")).toBe("16px");
  });

  it("styles literal values as small monospace on a soft background (D16)", () => {
    expect(declared("code", "font-family")).toMatch(/monospace$/);
    expect(declared("code", "font-size")).toBe("11px");
    const light = declared("code", "background") ?? "";
    expect(contrast(declared("code", "color") ?? "", light)).toBeGreaterThanOrEqual(4.5);
    expect(declared("html.dark code", "background")).toMatch(/^#[0-9a-f]{6}$/);
  });
});
