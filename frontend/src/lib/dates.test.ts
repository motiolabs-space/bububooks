import { describe, expect, it } from "vitest";

import { formatDate, formatTimestamp, shiftMonth, todayIso } from "./dates";

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** What a UTC moment reads as on this machine, built without the code under test. */
function localText(utc: number): string {
  const moment = new Date(utc);
  const months = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov"];
  const month = months[moment.getMonth()] ?? "Des";
  return (
    `${moment.getDate()} ${month} ${moment.getFullYear()}, ` +
    `${pad(moment.getHours())}.${pad(moment.getMinutes())}`
  );
}

describe("formatTimestamp", () => {
  // E2E finding B4: an import at 05:08 on 20 Nov (WIB) was listed as 19 Nov.
  const utc = Date.UTC(2026, 10, 19, 22, 8, 0);

  it("shows a stored UTC moment in the time of this device", () => {
    expect(formatTimestamp("2026-11-19T22:08:00Z")).toBe(localText(utc));
    expect(formatTimestamp("2026-11-19T22:08:00+00:00")).toBe(localText(utc));
    expect(formatTimestamp("2026-11-19T22:08:00.123456+00:00")).toBe(localText(utc));
    // The same moment written with the Jakarta offset.
    expect(formatTimestamp("2026-11-20T05:08:00+07:00")).toBe(localText(utc));
  });

  it("reads a timestamp without a zone mark as UTC, never as local time", () => {
    expect(formatTimestamp("2026-11-19T22:08:00")).toBe(localText(utc));
  });

  it("is 20 Nov 2026, 05.08 in Jakarta", () => {
    // Only meaningful on a machine set to WIB (UTC+7); elsewhere the tests above cover it.
    if (new Date(utc).getTimezoneOffset() !== -420) return;
    expect(formatTimestamp("2026-11-19T22:08:00Z")).toBe("20 Nov 2026, 05.08");
  });

  it("leaves a plain date alone", () => {
    expect(formatTimestamp("2026-11-19")).toBe("19 Nov 2026");
    expect(formatTimestamp("bukan tanggal")).toBe("bukan tanggal");
  });
});

describe("plain dates", () => {
  it("never shift with the time zone", () => {
    // A transaction date has no time: it is printed from its own digits.
    expect(formatDate("2026-11-19")).toBe("19 Nov 2026");
    expect(formatDate("2026-01-01")).toBe("1 Jan 2026");
    expect(formatDate("2026-12-31")).toBe("31 Des 2026");
  });

  it("todayIso is the local calendar day", () => {
    const late = new Date(2026, 10, 20, 0, 30);
    expect(todayIso(late)).toBe("2026-11-20");
    const early = new Date(2026, 10, 19, 23, 59);
    expect(todayIso(early)).toBe("2026-11-19");
  });

  it("shifts months across a year end", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
  });
});
