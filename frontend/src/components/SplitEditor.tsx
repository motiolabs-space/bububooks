import { id } from "../i18n/id";
import { formatRupiah } from "../lib/money";
import { sumShares, type ShareDraft } from "../lib/options";
import { AmountInput, Swatch } from "./ui";

interface SplitEditorProps {
  funds: Array<{ key: string; name: string; color?: string | null }>;
  /** The income being split, whole rupiah. */
  amount: number;
  value: ShareDraft;
  onChange: (value: ShareDraft) => void;
  idPrefix: string;
}

/** A hand-made split for one income: an amount per Pos Dana that must total the income. */
export function SplitEditor({ funds, amount, value, onChange, idPrefix }: SplitEditorProps) {
  const total = sumShares(value);
  const diff = amount - total;
  return (
    <div>
      {funds.map((fund) => (
        <div
          key={fund.key}
          className="mb-2 grid grid-cols-[1fr_minmax(110px,150px)] items-center gap-2"
        >
          <label
            htmlFor={`${idPrefix}-${fund.key}`}
            className="small flex items-center gap-2 font-bold"
          >
            <Swatch color={fund.color} />
            {fund.name}
          </label>
          <AmountInput
            id={`${idPrefix}-${fund.key}`}
            aria-label={id.catat.splitShare(fund.name)}
            className="compact"
            value={value[fund.key] ?? null}
            onChange={(next) => onChange({ ...value, [fund.key]: next })}
          />
        </div>
      ))}
      <p className={`small m-0 font-bold ${diff === 0 ? "positive" : "negative"}`} role="status">
        {id.catat.splitTotal(formatRupiah(total), formatRupiah(amount))}
        {". "}
        {diff === 0 ? id.catat.splitOk : id.catat.splitMismatch(formatRupiah(Math.abs(diff)))}
      </p>
    </div>
  );
}
