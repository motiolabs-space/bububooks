// Money is integer rupiah, shown as `Rp1.250.000`. Percentages are basis points.

function groupThousands(digits: string): string {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
}

/** `1250000` -> `Rp1.250.000`; a negative number -> `-Rp1.250.000`. */
export function formatRupiah(amount: number): string {
  const whole = Math.round(Number.isFinite(amount) ? amount : 0);
  const text = `Rp${groupThousands(String(Math.abs(whole)))}`;
  return whole < 0 ? `-${text}` : text;
}

/** Always signed: `+Rp50.000` or `-Rp50.000`. */
export function formatSignedRupiah(amount: number): string {
  return amount < 0 ? formatRupiah(amount) : `+${formatRupiah(amount)}`;
}

/** Digits with thousands separators and no `Rp`, for amount inputs. */
export function formatAmountInput(amount: number | null): string {
  return amount === null ? "" : groupThousands(String(Math.abs(Math.round(amount))));
}

const MAX_RUPIAH = 10 ** 13;

/**
 * Reads what a person types: `1.250.000`, `Rp 1.250.000`, `1250000`, `1.250.000,00`,
 * `25rb`, `1,5jt`, `1.500rb`. Returns whole rupiah, or null when the text is not an amount.
 * A dot is a thousands separator and a comma is the decimal mark (Indonesian style),
 * with or without a suffix: `1.500rb` is 1.500 ribu, and `1.5jt` is refused, not guessed.
 * Rupiah has no cents here: without a suffix only `,0` or `,00` may follow the comma,
 * so `1,5` is refused instead of rounded to Rp2.
 */
export function parseRupiah(text: string): number | null {
  let value = text.trim().toLowerCase().replace(/\s+/g, "");
  if (value.startsWith("rp")) value = value.slice(2).replace(/^\./, "");
  if (!value) return null;

  let multiplier = 1;
  const suffix = /(rb|ribu|k|jt|juta|m|miliar)$/.exec(value);
  if (suffix) {
    const word = suffix[1] ?? "";
    multiplier =
      word === "rb" || word === "ribu" || word === "k"
        ? 1_000
        : word === "jt" || word === "juta"
          ? 1_000_000
          : 1_000_000_000;
    value = value.slice(0, -word.length);
  }

  let normalized: string;
  if (multiplier === 1) {
    // Plain amount: dots group thousands; after the comma only zeros are whole rupiah.
    if (!/^(\d+|\d{1,3}(\.\d{3})+)(,0{1,2})?$/.test(value)) return null;
    normalized = value.replace(/,0+$/, "").replace(/\./g, "");
  } else {
    // Short form: `1,5jt`, `25rb`, `1.500rb`. A dot still only groups thousands.
    if (!/^(\d+|\d{1,3}(\.\d{3})+)(,\d{1,3})?$/.test(value)) return null;
    normalized = value.replace(/\./g, "").replace(",", ".");
  }

  const amount = Math.round(Number(normalized) * multiplier);
  if (!Number.isSafeInteger(amount) || amount < 0 || amount > MAX_RUPIAH) return null;
  return amount;
}

/**
 * Basis points as a percentage: `6000` -> `60%`, `1250` -> `12,5%`. The one helper for
 * every percentage on screen. It prints what it is given and never rounds: the rounding
 * rule lives where the figure is computed (backend `services/money.py`).
 */
export function formatPercent(basisPoints: number): string {
  const whole = Math.trunc(basisPoints / 100);
  const rest = Math.abs(basisPoints % 100);
  if (rest === 0) return `${whole}%`;
  const decimals = String(rest).padStart(2, "0").replace(/0$/, "");
  return `${whole},${decimals}%`;
}

/** The number part of `formatPercent`, for percent inputs. */
export function formatPercentInput(basisPoints: number): string {
  return formatPercent(basisPoints).slice(0, -1);
}

/** `60`, `12,5`, `12.5`, `60%` -> basis points. Null when it is not 0 to 100 percent. */
export function parsePercent(text: string): number | null {
  const value = text.trim().replace(/%$/, "").trim().replace(",", ".");
  if (!/^\d{1,3}(\.\d{1,2})?$/.test(value)) return null;
  const basisPoints = Math.round(Number(value) * 100);
  return basisPoints >= 0 && basisPoints <= 10_000 ? basisPoints : null;
}

/**
 * The automatic income split: each share is floored and the first fund takes the
 * remainder (same rule as the backend, used only for the preview before saving).
 */
export function splitAmount(amount: number, percents: number[]): number[] {
  // `amount * percent` would pass 2^53 above about Rp900 miliar: split the product so
  // every step stays an exact integer (amount = 10.000 * whole + rest).
  const whole = Math.floor(amount / 10_000);
  const rest = amount % 10_000;
  const shares = percents.map((percent) => whole * percent + Math.floor((rest * percent) / 10_000));
  const used = shares.reduce((sum, share) => sum + share, 0);
  if (shares.length > 0) shares[0] = (shares[0] ?? 0) + (amount - used);
  return shares;
}

/** Short axis labels: `Rp1,5 jt`, `Rp250 rb`. */
export function formatCompactRupiah(amount: number): string {
  const abs = Math.abs(amount);
  const short = (value: number) => String(Math.round(value * 10) / 10).replace(".", ",");
  if (abs >= 1_000_000_000) return `Rp${short(amount / 1_000_000_000)} M`;
  if (abs >= 1_000_000) return `Rp${short(amount / 1_000_000)} jt`;
  if (abs >= 1_000) return `Rp${short(amount / 1_000)} rb`;
  return formatRupiah(amount);
}
