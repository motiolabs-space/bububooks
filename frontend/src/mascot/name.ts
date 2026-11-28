import { id } from "../i18n/id";

/**
 * The character's name inside fixed UI copy. The copy in `i18n/id.ts` is written with
 * the name of the default character; with another pack active, that word becomes the
 * pack's name. The product name "BubuBook" has no word boundary inside it, so it stays.
 */
const DEFAULT_NAME = new RegExp(`\\b${id.app.brandFirst}\\b`, "g");

export function withCharacterName(text: string, name: string): string {
  if (!name || name === id.app.brandFirst) return text;
  // A function, so that a `$` in a pack name is not read as a replacement pattern.
  return text.replace(DEFAULT_NAME, () => name);
}
