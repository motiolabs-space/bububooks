// Date helpers. Dates travel as `YYYY-MM-DD` strings and months as `YYYY-MM`.
import { id } from "../i18n/id";

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** Today on this device, as `YYYY-MM-DD`. */
export function todayIso(now: Date = new Date()): string {
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function currentMonth(now: Date = new Date()): string {
  return todayIso(now).slice(0, 7);
}

/** `2026-11-18` -> `18 Nov 2026`. */
export function formatDate(iso: string): string {
  const [year, month, day] = iso.slice(0, 10).split("-").map(Number);
  if (!year || !month || !day) return iso;
  return `${day} ${id.months.short[month - 1] ?? ""} ${year}`;
}

/**
 * A moment the server stored (UTC, with or without a zone mark) as a day and time on
 * this device: `2026-11-19T22:08:00Z` is `20 Nov 2026, 05.08` in Jakarta.
 * Only for timestamps. A plain date (`2026-11-19`) has no time zone and must go
 * through `formatDate`, which never shifts it.
 */
export function formatTimestamp(iso: string): string {
  const zoned = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`;
  const moment = new Date(zoned);
  if (!iso.includes("T") || Number.isNaN(moment.getTime())) return formatDate(iso);
  return `${formatDate(todayIso(moment))}, ${pad(moment.getHours())}.${pad(moment.getMinutes())}`;
}

/** `2026-11` -> `November 2026`. */
export function formatMonth(month: string): string {
  const [year, index] = month.split("-").map(Number);
  if (!year || !index) return month;
  return `${id.months.long[index - 1] ?? ""} ${year}`;
}

/** `2026-11` -> `Nov 26`, for chart axes. */
export function formatMonthShort(month: string): string {
  const [year, index] = month.split("-").map(Number);
  if (!year || !index) return month;
  return `${id.months.short[index - 1] ?? ""} ${String(year).slice(2)}`;
}

/** Moves a `YYYY-MM` month by a number of months. */
export function shiftMonth(month: string, by: number): string {
  const [year, index] = month.split("-").map(Number);
  if (!year || !index) return month;
  const total = year * 12 + (index - 1) + by;
  return `${Math.floor(total / 12)}-${pad((total % 12) + 1)}`;
}
