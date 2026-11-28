import type { FundMonth } from "../api/types";
import { id } from "../i18n/id";
import { useSay } from "../mascot/MascotContext";
import { formatPercent, formatRupiah } from "../lib/money";
import { Progress, Swatch } from "./ui";

/**
 * Pos Dana progress bars for one month: used against what was available (carry-in
 * plus this month's allocation). A negative Pos Dana is coral and gets a Bubu comment.
 */
export function FundBars({ funds }: { funds: FundMonth[] }) {
  const say = useSay();
  return (
    <div>
      {funds.map((fund) => {
        const available = fund.carry_in + fund.allocated;
        const percent = fund.percent_used === null ? 0 : fund.percent_used / 100;
        return (
          <div key={fund.key} data-testid={`fund-${fund.key}`} data-negative={fund.is_negative}>
            <div className="bar-row" style={{ marginBottom: fund.is_negative ? 4 : undefined }}>
              <div className="name flex items-center gap-2">
                <Swatch color={fund.color} />
                <span>
                  {fund.icon ? `${fund.icon} ` : ""}
                  {fund.name}
                </span>
              </div>
              <div>
                <Progress
                  value={fund.is_negative ? 100 : percent}
                  tone={fund.is_negative ? "coral" : "green"}
                  color={fund.is_negative ? null : fund.color}
                  label={fund.name}
                />
                <div className="muted mt-[3px] text-[9px]">
                  {id.funds.usedOf(formatRupiah(fund.used), formatRupiah(available))}
                  {" · "}
                  <span className={fund.is_negative ? "negative" : undefined}>
                    {id.funds.remaining(formatRupiah(fund.remaining))}
                  </span>
                </div>
              </div>
              <div className={`value ${fund.is_negative ? "negative" : ""}`}>
                {fund.percent_used === null ? id.funds.noMoney : formatPercent(fund.percent_used)}
              </div>
            </div>
            {fund.is_negative ? (
              <p className="small negative mb-3">
                {say(id.funds.negative(fund.name, formatRupiah(Math.abs(fund.remaining))))}
                {fund.used_emergency > 0 ? (
                  <span className="muted font-normal">
                    {" "}
                    {id.funds.emergencyNote(formatRupiah(fund.used_emergency))}
                  </span>
                ) : null}
              </p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
