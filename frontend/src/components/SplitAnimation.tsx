import { id } from "../i18n/id";
import { emasFirst } from "../lib/options";
import { formatPercent, formatRupiah } from "../lib/money";
import { Pill, Progress, Swatch } from "./ui";

export interface SplitShare {
  key: string;
  name: string;
  amount: number;
  color?: string | null;
}

const STEP_SECONDS = 0.45;

/**
 * The income split: one row per Pos Dana dropping in one after the other, Emas first.
 * With `animate` off the rows are simply listed (previews, reduced motion in CSS).
 */
export function SplitAnimation({
  shares,
  total,
  animate = true,
}: {
  shares: SplitShare[];
  total: number;
  animate?: boolean;
}) {
  const ordered = emasFirst(shares);
  return (
    <ol className="m-0 list-none p-0" aria-label={id.split.label}>
      {ordered.map((share, index) => {
        const basisPoints = total > 0 ? Math.round((share.amount / total) * 10_000) : 0;
        return (
          <li
            key={share.key}
            data-testid={`split-${share.key}`}
            className={animate ? "split-row my-3" : "my-3"}
            style={animate ? { animationDelay: `${index * STEP_SECONDS}s` } : undefined}
          >
            <div className="small flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 font-bold">
                <Swatch color={share.color} />
                {share.name}
                {index === 0 && share.key === "emas" ? (
                  <Pill tone="gold">{id.split.first}</Pill>
                ) : null}
              </span>
              <span>
                <strong>{formatRupiah(share.amount)}</strong>{" "}
                <span className="muted">{formatPercent(basisPoints)}</span>
              </span>
            </div>
            <Progress value={basisPoints / 100} color={share.color} label={share.name} />
          </li>
        );
      })}
    </ol>
  );
}
