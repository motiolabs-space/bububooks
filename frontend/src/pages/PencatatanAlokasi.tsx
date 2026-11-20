import { useState } from "react";

import { errorText } from "../api/client";
import { allocationExportUrl, api } from "../api/endpoints";
import type { AllocationLedger, IncomeAllocation } from "../api/types";
import { useLoad } from "../api/useLoad";
import { SplitEditor } from "../components/SplitEditor";
import { useToast } from "../components/Toast";
import {
  Button,
  ButtonLink,
  Card,
  EmptyState,
  Kpi,
  LoadState,
  MonthPicker,
  PageHeading,
  Pill,
  Progress,
  Swatch,
} from "../components/ui";
import { id } from "../i18n/id";
import { currentMonth, formatDate, formatMonth } from "../lib/dates";
import { formatPercent, formatRupiah } from "../lib/money";
import { emasFirst, sumShares, type ShareDraft } from "../lib/options";

function OverrideEditor({
  income,
  ledger,
  onDone,
  onCancel,
}: {
  income: IncomeAllocation;
  ledger: AllocationLedger;
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const { toast } = useToast();
  const [draft, setDraft] = useState<ShareDraft>(() =>
    Object.fromEntries(income.allocations.map((share) => [share.fund_key, share.amount])),
  );
  const [saving, setSaving] = useState(false);
  // The funds of the strategy version that covers this month, Emas first.
  const funds = emasFirst(ledger.funds);
  const name = income.description || id.alokasi.income;

  async function run(work: () => Promise<unknown>, message: string) {
    setSaving(true);
    try {
      await work();
      onDone(message);
    } catch (error) {
      toast(errorText(error), "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="mb-[17px]" title={id.alokasi.editorTitle(name, formatRupiah(income.amount))}>
      <SplitEditor
        idPrefix={`override-${income.transaction_id}`}
        funds={funds}
        amount={income.amount}
        value={draft}
        onChange={setDraft}
      />
      <div className="mt-3 flex flex-wrap gap-2">
        <Button
          disabled={saving || sumShares(draft) !== income.amount}
          onClick={() =>
            run(
              () =>
                api.overrideAllocation(
                  income.transaction_id,
                  funds.map((fund) => ({ fund_key: fund.key, amount: draft[fund.key] ?? 0 })),
                ),
              id.alokasi.splitSaved,
            )
          }
        >
          {saving ? id.common.saving : id.alokasi.saveSplit}
        </Button>
        {income.is_override ? (
          <Button
            variant="outline"
            disabled={saving}
            onClick={() =>
              run(() => api.resetAllocation(income.transaction_id), id.alokasi.splitReset)
            }
          >
            {id.alokasi.resetSplit}
          </Button>
        ) : null}
        <Button variant="ghost" onClick={onCancel}>
          {id.common.cancel}
        </Button>
      </div>
    </Card>
  );
}

export default function PencatatanAlokasi() {
  const { toast } = useToast();
  const [month, setMonth] = useState(() => currentMonth());
  const [editingId, setEditingId] = useState<number | null>(null);
  const ledger = useLoad(() => api.allocationLedger(month), month);

  return (
    <>
      <PageHeading
        eyebrow={id.alokasi.eyebrow}
        title={id.alokasi.title}
        subtitle={id.alokasi.subtitle}
        action={
          <>
            <MonthPicker
              value={month}
              onChange={(next) => {
                setMonth(next);
                setEditingId(null);
              }}
            />
            <a className="btn outline" href={allocationExportUrl(month)} download>
              {id.alokasi.export}
            </a>
          </>
        }
      />
      <LoadState state={ledger}>
        {(data) => {
          const funds = emasFirst(data.funds);
          const editing = data.incomes.find((income) => income.transaction_id === editingId);
          const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);
          return (
            <>
              <div className="grid-3 keep-3 mb-[17px]" data-testid="ledger-kpis">
                <Kpi
                  label={id.alokasi.kpiIncome}
                  value={formatRupiah(sum(data.incomes.map((income) => income.amount)))}
                  icon="↗"
                  description={formatMonth(data.month)}
                />
                <Kpi
                  label={id.alokasi.kpiAllocated}
                  value={formatRupiah(sum(funds.map((fund) => fund.allocated)))}
                  icon="◎"
                  description={id.alokasi.kpiAllocatedDesc}
                />
                <Kpi
                  label={id.alokasi.kpiUsed}
                  value={formatRupiah(sum(funds.map((fund) => fund.used)))}
                  icon="↘"
                  description={id.alokasi.kpiUsedDesc}
                />
              </div>

              {editing ? (
                <OverrideEditor
                  key={editing.transaction_id}
                  income={editing}
                  ledger={data}
                  onCancel={() => setEditingId(null)}
                  onDone={(message) => {
                    toast(message);
                    setEditingId(null);
                    ledger.reload();
                  }}
                />
              ) : null}

              <Card
                title={`${id.alokasi.incomesTitle} · ${formatMonth(data.month)}`}
                action={
                  data.strategy ? (
                    <span className="flex items-center gap-2">
                      <Pill tone="gray">{data.strategy.name}</Pill>
                      {data.strategy.is_modified ? (
                        <Pill tone="gold">{id.strategi.modified}</Pill>
                      ) : null}
                    </span>
                  ) : null
                }
              >
                {data.incomes.length === 0 ? (
                  <EmptyState
                    message={id.alokasi.incomesEmpty}
                    action={
                      <ButtonLink to="/catat?jenis=pemasukan" variant="outline" size="sm">
                        {id.alokasi.recordIncome}
                      </ButtonLink>
                    }
                  />
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th scope="col">{id.alokasi.col.date}</th>
                          <th scope="col">{id.alokasi.col.description}</th>
                          <th scope="col">{id.alokasi.col.amount}</th>
                          {funds.map((fund) => (
                            <th key={fund.key} scope="col">
                              {fund.name}
                            </th>
                          ))}
                          <th scope="col">{id.alokasi.col.actions}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.incomes.map((income) => {
                          const name = income.description || id.alokasi.income;
                          return (
                            <tr
                              key={income.transaction_id}
                              data-testid={`income-${income.transaction_id}`}
                            >
                              <td className="whitespace-nowrap">{formatDate(income.date)}</td>
                              <td>
                                <strong>{name}</strong>{" "}
                                {income.is_override ? (
                                  <Pill tone="gold">{id.alokasi.override}</Pill>
                                ) : null}
                              </td>
                              <td className="positive whitespace-nowrap">
                                {formatRupiah(income.amount)}
                              </td>
                              {funds.map((fund) => {
                                const share = income.allocations.find(
                                  (item) => item.fund_key === fund.key,
                                );
                                return (
                                  <td key={fund.key} className="whitespace-nowrap">
                                    {share ? formatRupiah(share.amount) : id.funds.noMoney}
                                  </td>
                                );
                              })}
                              <td>
                                <Button
                                  variant="outline"
                                  size="sm"
                                  aria-label={id.alokasi.editSplitOf(name)}
                                  onClick={() => setEditingId(income.transaction_id)}
                                >
                                  {id.alokasi.editSplit}
                                </Button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>

              <div className="grid-2 mt-[17px]">
                <Card title={id.alokasi.fundsTitle}>
                  <div className="table-wrap">
                    <table style={{ minWidth: 480 }}>
                      <thead>
                        <tr>
                          <th scope="col">{id.alokasi.col.fund}</th>
                          <th scope="col">{id.funds.carryIn}</th>
                          <th scope="col">{id.funds.allocated}</th>
                          <th scope="col">{id.funds.used}</th>
                          <th scope="col">{id.funds.remainingLabel}</th>
                          <th scope="col">{id.alokasi.col.percentUsed}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {funds.map((fund) => (
                          <tr key={fund.key} data-testid={`balance-${fund.key}`}>
                            <td>
                              <span className="flex items-center gap-2 font-extrabold">
                                <Swatch color={fund.color} />
                                {fund.name}
                              </span>
                              {fund.carry_over ? null : (
                                <span className="muted">{id.funds.resetMonthly}</span>
                              )}
                            </td>
                            <td>{formatRupiah(fund.carry_in)}</td>
                            <td>{formatRupiah(fund.allocated)}</td>
                            <td>{formatRupiah(fund.used)}</td>
                            <td className={fund.is_negative ? "negative" : "positive"}>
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
                </Card>

                <Card title={id.alokasi.compareTitle}>
                  <p className="muted small mt-0">{id.alokasi.compareHint}</p>
                  {funds.map((fund) => (
                    <div key={fund.key} className="my-3" data-testid={`compare-${fund.key}`}>
                      <div className="small flex items-center gap-2 font-bold">
                        <Swatch color={fund.color} />
                        {fund.name}
                      </div>
                      <div className="grid grid-cols-[70px_1fr_52px] items-center gap-2 text-[10px]">
                        <span className="muted">{id.funds.planned}</span>
                        <Progress
                          value={fund.planned_percent / 100}
                          color={fund.color}
                          label={`${id.funds.planned} ${fund.name}`}
                        />
                        <strong className="text-right">
                          {formatPercent(fund.planned_percent)}
                        </strong>
                        <span className="muted">{id.funds.actual}</span>
                        {fund.actual_percent === null ? (
                          <span className="muted col-span-2">{id.alokasi.noSpending}</span>
                        ) : (
                          <>
                            <Progress
                              value={fund.actual_percent / 100}
                              tone={fund.actual_percent > fund.planned_percent ? "coral" : "green"}
                              label={`${id.funds.actual} ${fund.name}`}
                            />
                            <strong className="text-right">
                              {formatPercent(fund.actual_percent)}
                            </strong>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </Card>
              </div>
            </>
          );
        }}
      </LoadState>
    </>
  );
}
