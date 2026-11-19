// Small helpers for lists shown in selects and split views.
import type { Category, CategoryKind, TransactionType } from "../api/types";

/** Uang Emas is always shown first (PRD F2 rule 1); the rest keep their order. */
export function emasFirst<T extends { key: string }>(shares: T[]): T[] {
  return [...shares.filter((s) => s.key === "emas"), ...shares.filter((s) => s.key !== "emas")];
}

export interface CategoryOption {
  id: number;
  label: string;
  kind: CategoryKind;
}

/** Categories as select options: parents first, each followed by its subcategories. */
export function categoryOptions(categories: Category[], kind?: CategoryKind): CategoryOption[] {
  const wanted = kind ? categories.filter((category) => category.kind === kind) : categories;
  const byId = new Map(categories.map((category) => [category.id, category]));
  const label = (category: Category): string => {
    const own = `${category.icon ? `${category.icon} ` : ""}${category.name}`;
    const parent = category.parent_id === null ? undefined : byId.get(category.parent_id);
    return parent ? `${parent.name} › ${own}` : own;
  };
  const parents = wanted.filter(
    (category) => category.parent_id === null || !byId.has(category.parent_id),
  );
  const options: CategoryOption[] = [];
  for (const parent of parents) {
    options.push({ id: parent.id, label: label(parent), kind: parent.kind });
    for (const child of wanted) {
      if (child.parent_id === parent.id) {
        options.push({ id: child.id, label: label(child), kind: child.kind });
      }
    }
  }
  return options;
}

/** The category kind that fits a transaction type; a deposit has no category list. */
export function kindForType(type: TransactionType): CategoryKind | null {
  if (type === "pengeluaran") return "expense";
  if (type === "pemasukan") return "income";
  if (type === "transfer") return "transfer";
  return null;
}

/** Amounts typed per fund key while a custom split is edited. */
export type ShareDraft = Record<string, number | null>;

export function sumShares(draft: ShareDraft): number {
  return Object.values(draft).reduce<number>((sum, value) => sum + (value ?? 0), 0);
}
