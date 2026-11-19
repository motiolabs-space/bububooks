import { useState } from "react";
import { Link } from "react-router";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { Dashboard, FundWarning, Reminder, Transaction } from "../api/types";
import { useLoad } from "../api/useLoad";
import { FundBars } from "../components/FundBars";
import { useToast } from "../components/Toast";
import {
  Button,
  ButtonLink,
  Callout,
  Card,
  EmptyState,
  Kpi,
  LoadState,
  PageHeading,
  Pill,
  Progress,
} from "../components/ui";
import { id } from "../i18n/id";
import { formatDate, formatMonth } from "../lib/dates";
import { formatPercent, formatRupiah, formatSignedRupiah } from "../lib/money";
import { MoodCard } from "../mascot/MoodCard";

function fundName(data: Dashboard, key: string): string {
  return data.funds.funds.find((fund) => fund.key === key)?.name ?? key;
}

function Warnings({ data }: { data: Dashboard }) {
  if (data.fund_warnings.length === 0) return null;
  return (
    <Callout tone="gold" className="small mt-[17px]" role="note">
      <strong>{id.beranda.warningTitle}</strong>
      {data.fund_warnings.map((warning: FundWarning) => (
        <p key={warning.fund_key} className="m-0">
          {id.beranda.warningBody(
            fundName(data, warning.fund_key),
            formatRupiah(warning.required_total),
            formatRupiah(warning.monthly_allocation),
            formatPercent(warning.fund_percent),
            formatMonth(warning.basis_month),
            formatRupiah(warning.basis_income),
          )}
        </p>
      ))}
    </Callout>
  );
}

const RECENT_COUNT = 3;

/** The newest transactions (design 06). The dashboard works without them. */
function RecentTransactions({ items }: { items: Transaction[] }) {
  return (
    <Card
      title={id.beranda.recentTitle}
      action={
        <ButtonLink to="/transaksi" variant="outline" size="sm">
          {id.beranda.recentLink}
        </ButtonLink>
      }
    >
      {items.length === 0 ? (
        <p className="muted small m-0">{id.beranda.recentEmpty}</p>
      ) : (
        <div className="table-wrap">
          <table style={{ minWidth: 0 }} data-testid="recent-transactions">
            <tbody>
              {items.map((transaction) => (
                <tr key={transaction.id}>
                  <td className="whitespace-nowrap">{formatDate(transaction.date)}</td>
                  <td>
                    <strong>{transaction.description || id.riwayat.noDescription}</strong>
                    <br />
                    <span className="muted">{id.txType[transaction.type]}</span>
                  </td>
                  <td className="text-right whitespace-nowrap">
                    <strong className={transaction.amount < 0 ? "negative" : "positive"}>
                      {formatSignedRupiah(transaction.amount)}
                    </strong>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function Beranda() {
  const state = useLoad(() => api.dashboard());
  const recent = useLoad(() => api.transactions({ limit: RECENT_COUNT }));
  const { toast } = useToast();
  const [busy, setBusy] = useState(false);

  async function act(work: () => Promise<unknown>, done?: string) {
    setBusy(true);
    try {
      await work();
      if (done) toast(done);
      state.reload();
      recent.reload();
    } catch (error) {
      toast(errorText(error), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <LoadState state={state}>
      {(data) => {
        const mascotName = data.mood.mascot?.name ?? id.app.brandFirst;
        const hasNegative = data.funds.funds.some((fund) => fund.is_negative);
        return (
          <>
            <PageHeading
              eyebrow={id.beranda.eyebrow(formatMonth(data.month))}
              title={id.beranda.title}
              subtitle={id.beranda.subtitle}
              action={<ButtonLink to="/catat">{id.mood.feed}</ButtonLink>}
            />

            {data.mood.celebrations.map((celebration) => (
              <Callout key={celebration.plan_id} tone="gold" className="mb-[17px]" role="status">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <strong>
                      {id.beranda.celebrationTitle(celebration.plan_name, celebration.percent)}
                    </strong>
                    <p className="small m-0">{celebration.text}</p>
                  </div>
                  <Button
                    variant="gold"
                    size="sm"
                    disabled={busy}
                    onClick={() =>
                      act(() => api.celebrationSeen(celebration.plan_id, celebration.percent))
                    }
                  >
                    {id.beranda.celebrationDismiss}
                  </Button>
                </div>
              </Callout>
            ))}

            <MoodCard
              mood={data.mood}
              actions={
                <>
                  <ButtonLink to="/catat">{id.mood.feed}</ButtonLink>
                  {data.mood.recorded_today ? null : (
                    <Button
                      variant="outline"
                      disabled={busy}
                      onClick={() => act(() => api.checkIn(), id.mood.checkInDone(mascotName))}
                    >
                      {id.mood.checkIn}
                    </Button>
                  )}
                </>
              }
            />

            <div className="grid-3 keep-3 my-[18px]">
              <Kpi
                label={id.beranda.pemasukan}
                value={formatRupiah(data.totals.pemasukan)}
                icon="↗"
                description={formatMonth(data.month)}
              />
              <Kpi
                label={id.beranda.pengeluaran}
                value={formatRupiah(data.totals.pengeluaran)}
                icon="↘"
                description={id.beranda.transactionCount(data.totals.transaction_count)}
              />
              <Kpi
                label={id.beranda.sisa}
                value={formatRupiah(data.totals.sisa)}
                icon="◫"
                description={id.beranda.sisaDesc}
                valueClassName={data.totals.sisa < 0 ? "negative" : undefined}
              />
            </div>

            <div className="grid-2">
              <Card
                title={id.beranda.fundsTitle}
                action={
                  <ButtonLink to="/strategi" variant="outline" size="sm">
                    {id.beranda.fundsLink}
                  </ButtonLink>
                }
              >
                <FundBars funds={data.funds.funds} />
                {data.funds.total_allocated === 0 && data.funds.total_used === 0 ? (
                  <p className="muted small">{id.beranda.fundsEmpty}</p>
                ) : null}
                {hasNegative ? (
                  <Link to="/tips" className="small font-bold text-[#477f9c] underline">
                    {id.beranda.tipsHint}
                  </Link>
                ) : null}
              </Card>

              <Card
                title={id.beranda.plansTitle}
                action={
                  <ButtonLink to="/rencana" variant="outline" size="sm">
                    {id.beranda.plansLink}
                  </ButtonLink>
                }
              >
                {data.plans.length === 0 ? (
                  <EmptyState
                    message={id.beranda.plansEmpty}
                    action={
                      <ButtonLink to="/rencana" variant="outline" size="sm">
                        {id.beranda.plansEmptyCta}
                      </ButtonLink>
                    }
                  />
                ) : (
                  data.plans.slice(0, 4).map((plan) => (
                    <Link key={plan.id} to={`/rencana/${plan.id}`} className="my-[17px] block">
                      <div className="small flex items-center justify-between gap-2">
                        <strong>{plan.name}</strong>
                        <span className="flex items-center gap-2">
                          <Pill tone={plan.badge === "tertinggal" ? "gold" : "green"}>
                            {id.plans.badge[plan.badge as keyof typeof id.plans.badge] ??
                              plan.badge}
                          </Pill>
                          <strong>{formatPercent(plan.progress_bp)}</strong>
                        </span>
                      </div>
                      <Progress value={plan.progress_bp / 100} label={plan.name} />
                      <span className="muted text-[10px]">
                        {id.beranda.planProgress(
                          formatRupiah(plan.saved_amount),
                          formatRupiah(plan.target_amount),
                        )}
                      </span>
                    </Link>
                  ))
                )}
              </Card>
            </div>

            <Warnings data={data} />

            <div className="grid-2 mt-[17px]">
              <RecentTransactions items={recent.data?.items ?? []} />
              <Card
                title={id.beranda.remindersTitle}
                action={
                  <ButtonLink to="/pendapatan" variant="outline" size="sm">
                    {id.beranda.remindersLink}
                  </ButtonLink>
                }
              >
                {data.reminders.due.length === 0 ? (
                  <p className="muted small m-0">{id.beranda.remindersEmpty}</p>
                ) : (
                  data.reminders.due.map((reminder: Reminder) => (
                    <div key={reminder.id} className="settings-row flex-wrap">
                      <div>
                        <strong>{reminder.name}</strong>
                        <div className="muted small">{formatRupiah(reminder.expected_amount)}</div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <Pill tone={reminder.state === "overdue" ? "rose" : "gold"}>
                          {reminder.state === "overdue"
                            ? id.beranda.reminderOverdue(reminder.days_overdue)
                            : id.beranda.reminderDue}
                        </Pill>
                        <ButtonLink to="/catat?jenis=pemasukan" variant="outline" size="sm">
                          {id.beranda.reminderRecord}
                        </ButtonLink>
                        <Button
                          size="sm"
                          disabled={busy}
                          onClick={() =>
                            act(() => api.reminderReceived(reminder.id), id.beranda.reminderDone)
                          }
                        >
                          {id.beranda.reminderReceived}
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </Card>
            </div>
          </>
        );
      }}
    </LoadState>
  );
}
