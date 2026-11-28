// Recharts views of one life plan: the progress ring and planned against actual.
import {
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { PlanMonth } from "../api/types";
import { id } from "../i18n/id";
import { formatMonthShort } from "../lib/dates";
import { formatCompactRupiah, formatPercent, formatRupiah } from "../lib/money";

const RING_SIZE = 112;

// The tooltip follows the theme tokens, so it is a dark card in the dark theme.
const TOOLTIP_BOX = {
  border: "1px solid var(--color-line)",
  borderRadius: 12,
  background: "var(--color-surface)",
  boxShadow: "var(--shadow-card)",
  padding: "8px 11px",
  fontSize: 11,
} as const;
const TOOLTIP_LABEL = { color: "var(--color-ink)", fontWeight: 800 } as const;
const TOOLTIP_ITEM = { padding: 0, fontWeight: 700 } as const;

/** Progress ring (the design's `.donut`): saved as a share of the target. */
export function ProgressRing({ basisPoints }: { basisPoints: number }) {
  const percent = Math.max(0, Math.min(100, basisPoints / 100));
  // The same text as on Beranda and on the plan cards: the backend's figure, printed
  // by the one helper and never rounded a second time (E2E round 2, C8).
  const label = formatPercent(basisPoints);
  return (
    <div className="donut" role="img" aria-label={id.detail.ringLabel(label)}>
      <PieChart width={RING_SIZE} height={RING_SIZE}>
        <Pie
          data={[{ value: percent }, { value: 100 - percent }]}
          dataKey="value"
          innerRadius={41}
          outerRadius={56}
          startAngle={90}
          endAngle={-270}
          stroke="none"
          isAnimationActive={false}
        >
          <Cell fill="#4e9b6c" />
          <Cell fill="#e9eee6" />
        </Pie>
      </PieChart>
      <div
        className={label.length > 4 ? "donut-label long" : "donut-label"}
        data-testid="ring-label"
      >
        {label}
      </div>
    </div>
  );
}

/** Planned (dashed gold) against actual (green) cumulative savings per month. */
export function PlannedActualChart({ months }: { months: PlanMonth[] }) {
  const data = months.map((month) => ({
    label: formatMonthShort(month.month),
    planned: month.planned_cumulative,
    actual: month.actual_cumulative,
  }));
  const tick = { fontSize: 10, fill: "#85958a" };
  return (
    <div className="chart-box" role="img" aria-label={id.detail.chartLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="#e6ebe7" vertical={false} />
          <XAxis dataKey="label" tick={tick} tickLine={false} minTickGap={18} />
          <YAxis
            tick={tick}
            tickLine={false}
            axisLine={false}
            width={56}
            tickFormatter={(value: number) => formatCompactRupiah(value)}
          />
          <Tooltip
            formatter={(value) => formatRupiah(Number(value))}
            contentStyle={TOOLTIP_BOX}
            labelStyle={TOOLTIP_LABEL}
            itemStyle={TOOLTIP_ITEM}
            cursor={{ stroke: "var(--color-line)" }}
          />
          <Legend wrapperStyle={{ fontSize: 10 }} />
          <Line
            type="monotone"
            dataKey="planned"
            name={id.detail.planned}
            stroke="#d8ae55"
            strokeWidth={3}
            strokeDasharray="7 5"
            dot={false}
            isAnimationActive={false}
          />
          <Line
            type="monotone"
            dataKey="actual"
            name={id.detail.actual}
            stroke="#4d9870"
            strokeWidth={4}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
