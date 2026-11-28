import { useState } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { StrategyCreate } from "../api/types";
import { useLoad } from "../api/useLoad";
import { FundBars } from "../components/FundBars";
import { StrategyEditor } from "../components/StrategyEditor";
import { useToast } from "../components/Toast";
import {
  Button,
  Callout,
  Card,
  LoadState,
  MonthPicker,
  PageHeading,
  Pill,
  Swatch,
} from "../components/ui";
import { id } from "../i18n/id";
import { currentMonth, formatMonth } from "../lib/dates";
import { formatPercent, formatRupiah } from "../lib/money";

export default function StrategiAlokasi() {
  const { toast } = useToast();
  const [month, setMonth] = useState(() => currentMonth());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const strategy = useLoad(() => api.activeStrategy());
  const templates = useLoad(() => api.strategyTemplates());
  const summary = useLoad(() => api.fundSummary(month), month);

  const original = templates.data?.find((template) => template.is_default);

  async function save(data: StrategyCreate, done: string) {
    setSaving(true);
    setError(null);
    try {
      const saved = await api.saveStrategy(data);
      strategy.setData(saved);
      summary.reload();
      // A change for a coming month only waits: say so instead of "saved and in use".
      toast(
        saved.scheduled
          ? id.strategi.scheduledDone(formatMonth(saved.scheduled.effective_from.slice(0, 7)))
          : done,
      );
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  async function cancelScheduled() {
    setSaving(true);
    setError(null);
    try {
      await api.cancelScheduledStrategy();
      strategy.reload();
      toast(id.strategi.scheduledCancelled);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow={id.strategi.eyebrow}
        title={id.strategi.title}
        subtitle={id.strategi.subtitle}
      />
      <LoadState state={strategy}>
        {(current) => {
          const canReset =
            original !== undefined &&
            (current.is_modified || current.template_key !== original.key);
          return (
            <div className="grid-2">
              <div className="flex flex-col gap-[17px]">
                <Card>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 style={{ margin: 0 }}>{current.name}</h2>
                    {current.is_modified ? (
                      <Pill tone="gold">{id.strategi.modified}</Pill>
                    ) : current.template_key ? (
                      <Pill>{id.strategi.original}</Pill>
                    ) : (
                      <Pill tone="blue">{id.strategi.custom}</Pill>
                    )}
                  </div>
                  <p className="muted small">
                    {current.since_start
                      ? id.strategi.effectiveFromStart
                      : id.strategi.effectiveFrom(formatMonth(current.effective_from.slice(0, 7)))}
                  </p>
                  <ul className="m-0 list-none p-0">
                    {current.funds.map((fund) => (
                      <li key={fund.key} className="settings-row" style={{ padding: "9px 0" }}>
                        <span className="flex items-center gap-2 font-bold">
                          <Swatch color={fund.color} />
                          {fund.icon ? `${fund.icon} ` : ""}
                          {fund.name}
                          {fund.carry_over ? null : (
                            <Pill tone="gray">{id.funds.resetMonthly}</Pill>
                          )}
                        </span>
                        <strong>{formatPercent(fund.percent)}</strong>
                      </li>
                    ))}
                  </ul>
                  {canReset && original ? (
                    <Button
                      variant="outline"
                      className="mt-3"
                      disabled={saving}
                      onClick={() =>
                        save({ template_key: original.key }, id.strategi.resetDone(original.name))
                      }
                    >
                      {id.strategi.reset(original.name)}
                    </Button>
                  ) : null}
                  <p className="footnote mb-0">{id.app.methodCredit}</p>
                </Card>

                {current.scheduled ? (
                  <Callout tone="gold" role="status">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <strong>{id.strategi.scheduledTitle}</strong>
                      <Pill tone="gold">
                        {id.strategi.scheduledFrom(
                          formatMonth(current.scheduled.effective_from.slice(0, 7)),
                        )}
                      </Pill>
                    </div>
                    <p className="small mt-1 mb-2 font-bold">{current.scheduled.name}</p>
                    <ul className="m-0 list-none p-0" data-testid="scheduled-funds">
                      {current.scheduled.funds.map((fund) => (
                        <li key={fund.key} className="flex items-center justify-between gap-2">
                          <span className="flex min-w-0 items-center gap-2">
                            <Swatch color={fund.color} />
                            <span className="min-w-0 break-words">{fund.name}</span>
                          </span>
                          <strong>{formatPercent(fund.percent)}</strong>
                        </li>
                      ))}
                    </ul>
                    <p className="small mt-2 mb-2">{id.strategi.scheduledNote}</p>
                    <Button variant="outline" size="sm" disabled={saving} onClick={cancelScheduled}>
                      {id.strategi.scheduledCancel}
                    </Button>
                  </Callout>
                ) : null}

                <Card
                  title={id.strategi.monthTitle}
                  action={<MonthPicker value={month} onChange={setMonth} />}
                >
                  <LoadState state={summary}>
                    {(data) => (
                      <>
                        <FundBars funds={data.funds} />
                        {data.total_allocated === 0 && data.total_used === 0 ? (
                          <p className="muted small">{id.strategi.monthEmpty}</p>
                        ) : null}
                        <div className="table-wrap">
                          <table style={{ minWidth: 420 }}>
                            <thead>
                              <tr>
                                <th scope="col">{id.alokasi.col.fund}</th>
                                <th scope="col">{id.funds.allocated}</th>
                                <th scope="col">{id.funds.used}</th>
                                <th scope="col">{id.funds.remainingLabel}</th>
                                <th scope="col">{id.alokasi.col.percentUsed}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {data.funds.map((fund) => (
                                <tr key={fund.key}>
                                  <td>
                                    <strong>{fund.name}</strong>
                                  </td>
                                  <td>{formatRupiah(fund.allocated)}</td>
                                  <td>{formatRupiah(fund.used)}</td>
                                  <td className={fund.is_negative ? "negative" : undefined}>
                                    {formatRupiah(fund.remaining)}
                                  </td>
                                  <td>
                                    {fund.percent_used === null
                                      ? id.funds.noMoney
                                      : formatPercent(fund.percent_used)}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </>
                    )}
                  </LoadState>
                </Card>
              </div>

              <Card title={id.strategi.editorTitle}>
                <LoadState state={templates}>
                  {(list) => (
                    <StrategyEditor
                      key={`${current.id}:${current.scheduled?.effective_from ?? ""}`}
                      strategy={current}
                      templates={list}
                      saving={saving}
                      error={error}
                      onSave={(data) => save(data, id.strategi.saved)}
                    />
                  )}
                </LoadState>
              </Card>
            </div>
          );
        }}
      </LoadState>
    </>
  );
}
