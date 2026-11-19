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
