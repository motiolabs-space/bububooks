import { describe, expect, it } from "vitest";

import {
  formatAmountInput,
  formatPercent,
  formatRupiah,
  formatSignedRupiah,
  parsePercent,
  parseRupiah,
  splitAmount,
} from "./money";

describe("formatRupiah", () => {
  it("formats integer rupiah the Indonesian way", () => {
    expect(formatRupiah(1250000)).toBe("Rp1.250.000");
    expect(formatRupiah(0)).toBe("Rp0");
    expect(formatRupiah(999)).toBe("Rp999");
    expect(formatRupiah(1000)).toBe("Rp1.000");
    expect(formatRupiah(-48000)).toBe("-Rp48.000");
  });

  it("formats signed amounts", () => {
    expect(formatSignedRupiah(50000)).toBe("+Rp50.000");
    expect(formatSignedRupiah(-50000)).toBe("-Rp50.000");
  });

  it("formats an amount for an input", () => {
    expect(formatAmountInput(1250000)).toBe("1.250.000");
    expect(formatAmountInput(null)).toBe("");
  });
});

describe("parseRupiah", () => {
  it("reads Indonesian formatting and returns integers", () => {
    expect(parseRupiah("1.250.000")).toBe(1250000);
    expect(parseRupiah("Rp1.250.000")).toBe(1250000);
    expect(parseRupiah("Rp 1.250.000")).toBe(1250000);
    expect(parseRupiah("rp. 48.000")).toBe(48000);
    expect(parseRupiah("1250000")).toBe(1250000);
    expect(parseRupiah("1.250.000,00")).toBe(1250000);
    expect(parseRupiah(" 125000 ")).toBe(125000);
  });

  it("reads the short forms people type", () => {
    expect(parseRupiah("25rb")).toBe(25000);
    expect(parseRupiah("25 ribu")).toBe(25000);
    expect(parseRupiah("1,5jt")).toBe(1500000);
    expect(parseRupiah("2 juta")).toBe(2000000);
  });

  it("reads a dot before a suffix as a thousands separator, never as a decimal mark", () => {
    expect(parseRupiah("1.500rb")).toBe(1_500_000);
    expect(parseRupiah("2.500 ribu")).toBe(2_500_000);
    expect(parseRupiah("1.250,5rb")).toBe(1_250_500);
    expect(parseRupiah("2,5 juta")).toBe(2_500_000);
    // Ambiguous: 1,5 juta or a typo of 1.500? Refused instead of guessed.
    expect(parseRupiah("1.5jt")).toBeNull();
    expect(parseRupiah("1.50rb")).toBeNull();
    expect(parseRupiah("12.5000rb")).toBeNull();
  });

  it("refuses what is not an amount", () => {
    expect(parseRupiah("")).toBeNull();
    expect(parseRupiah("abc")).toBeNull();
    expect(parseRupiah("-5000")).toBeNull();
    expect(parseRupiah("1.25.000")).toBeNull();
    expect(parseRupiah("12,345")).toBeNull();
    expect(parseRupiah("99999999999999999")).toBeNull();
  });

  it("refuses decimals of a plain amount instead of rounding them", () => {
    // L1: `1,5` used to become Rp2.
    expect(parseRupiah("1,5")).toBeNull();
    expect(parseRupiah("1,50")).toBeNull();
    expect(parseRupiah("25.000,5")).toBeNull();
    expect(parseRupiah("Rp1.250.000,01")).toBeNull();
    expect(parseRupiah("12,")).toBeNull();
    // Zeros after the comma are still whole rupiah.
    expect(parseRupiah("25.000,0")).toBe(25_000);
    expect(parseRupiah("25000,00")).toBe(25_000);
    expect(parseRupiah("1.250.000,00")).toBe(1_250_000);
    // With a suffix the comma keeps its meaning.
    expect(parseRupiah("1,5rb")).toBe(1_500);
  });

  it("refuses dots that do not group the digits in threes", () => {
    // B1: `750.000` with `3.000.000` typed behind it must never become a number.
    expect(parseRupiah("750.0003.000.000")).toBeNull();
    expect(parseRupiah("Rp750.0003.000.000")).toBeNull();
    expect(parseRupiah("7.5000.000")).toBeNull();
    expect(parseRupiah("1000.000")).toBeNull();
    expect(parseRupiah("1.000.00")).toBeNull();
    expect(parseRupiah("1..000")).toBeNull();
    expect(parseRupiah(".000")).toBeNull();
    expect(parseRupiah("1.000.")).toBeNull();
    expect(parseRupiah("750.0003rb")).toBeNull();
    // What people really type keeps working.
    expect(parseRupiah("25.000")).toBe(25_000);
    expect(parseRupiah("25rb")).toBe(25_000);
    expect(parseRupiah("1,5jt")).toBe(1_500_000);
    expect(parseRupiah("1250000")).toBe(1_250_000);
    expect(parseRupiah("7.500.003.000.000")).toBe(7_500_003_000_000);
  });

  it("round-trips with the formatter", () => {
    for (const amount of [0, 1, 999, 1000, 1250000, 987654321]) {
      expect(parseRupiah(formatRupiah(amount))).toBe(amount);
    }
  });
});

describe("percent helpers", () => {
  it("formats basis points", () => {
    expect(formatPercent(6000)).toBe("60%");
    expect(formatPercent(1250)).toBe("12,5%");
    expect(formatPercent(1205)).toBe("12,05%");
    expect(formatPercent(0)).toBe("0%");
  });

  it("parses percentages into basis points", () => {
    expect(parsePercent("60")).toBe(6000);
    expect(parsePercent("12,5")).toBe(1250);
    expect(parsePercent("12.5%")).toBe(1250);
    expect(parsePercent("100")).toBe(10000);
    expect(parsePercent("101")).toBeNull();
    expect(parsePercent("")).toBeNull();
    expect(parsePercent("x")).toBeNull();
  });
});

describe("splitAmount", () => {
  it("splits like the PRD example", () => {
    expect(splitAmount(10_000_000, [1000, 6000, 2000, 1000])).toEqual([
      1_000_000, 6_000_000, 2_000_000, 1_000_000,
    ]);
  });

  it("gives the rounding remainder to the first fund", () => {
    const shares = splitAmount(1001, [1000, 6000, 2000, 1000]);
    expect(shares).toEqual([101, 600, 200, 100]);
    expect(shares.reduce((a, b) => a + b, 0)).toBe(1001);
  });

  it("stays exact when the amount times the percent passes 2^53", () => {
    // L2: 9.999.999.999.999 * 3333 is not a safe integer; BigInt gives the true shares.
    const amount = 9_999_999_999_999;
    const percents = [3334, 3333, 3333];
    const exact = percents.map((percent) => Number((BigInt(amount) * BigInt(percent)) / 10_000n));
    exact[0] = (exact[0] ?? 0) + (amount - exact.reduce((a, b) => a + b, 0));
    const shares = splitAmount(amount, percents);
    expect(shares).toEqual(exact);
    expect(shares.reduce((a, b) => a + b, 0)).toBe(amount);
  });
});
