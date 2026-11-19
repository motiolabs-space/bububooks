import { describe, expect, it } from "vitest";

import { csvCell, toCsv } from "./csv";

describe("csv", () => {
  it("quotes separators and quotes, and keeps numbers plain", () => {
    expect(csvCell("Kopi, susu")).toBe('"Kopi, susu"');
    expect(csvCell('Toko "Maju"')).toBe('"Toko ""Maju"""');
    expect(csvCell(-25000)).toBe("-25000");
    expect(csvCell(null)).toBe("");
    expect(csvCell("baris\nbaru")).toBe("baris baru");
  });

  it("never lets a description run as a spreadsheet formula", () => {
    expect(csvCell("=SUM(A1:A2)")).toBe("'=SUM(A1:A2)");
    expect(csvCell("+62 812")).toBe("'+62 812");
    expect(csvCell("@home")).toBe("'@home");
  });

  it("builds a file with a header row", () => {
    const csv = toCsv(["Tanggal", "Nominal"], [["2026-11-01", 1000]]);
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    expect(csv.slice(1)).toBe("Tanggal,Nominal\r\n2026-11-01,1000\r\n");
  });
});
