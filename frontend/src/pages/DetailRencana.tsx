import { useState, type FormEvent } from "react";
import { useParams } from "react-router";

import { ApiError, errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { LifePlanCreate, LifePlanDetail, LifePlanStatus } from "../api/types";
import { useLoad } from "../api/useLoad";
import { PlannedActualChart, ProgressRing } from "../components/PlanCharts";
import { PlanForm } from "../components/PlanForm";
import { useToast } from "../components/Toast";
import {
  AmountInput,
  Button,
  ButtonLink,
  Callout,
  Card,
  Chip,
  EmptyState,
  Field,
  PageHeading,
  Pill,
} from "../components/ui";
import { id } from "../i18n/id";
import { useSay } from "../mascot/MascotContext";
import { currentMonth, formatDate, formatMonth } from "../lib/dates";
import { formatRupiah } from "../lib/money";

const MILESTONES = [25, 50, 75, 100] as const;

/**
 * The smallest saved amount that reaches a step, in whole rupiah. Integer math, rounded
 * up like the backend's progress: 25% of Rp1.001 is reached at Rp251, not at Rp250.
 */
function milestoneAmount(target: number, percent: number): number {
  const whole = Math.floor(target / 100);
  return whole * percent + Math.ceil(((target % 100) * percent) / 100);
}

const STATE_ICON: Record<string, string> = {
  done: "✅",
  missed: "◌",
  pending: "⏳",
  upcoming: "·",
};

const STATE_TONE = {
  done: "green",
  missed: "gold",
  pending: "blue",
  upcoming: "gray",
} as const;

function ContributeForm({
  plan,
  fundName,
  onDone,
}: {
  plan: LifePlanDetail;
  fundName: string;
  onDone: () => void;
}) {
  const say = useSay();
  const { toast } = useToast();
  // Offered as a chip, never put into the field: a pre-filled value that already has
  // the focus gets digits added to its end by whoever clicks into it and types.
  const suggested = Math.min(plan.required_monthly, plan.remaining_amount) || null;
  const [amount, setAmount] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The amount the user said yes to after a warning; a different amount asks again.
  const [confirmed, setConfirmed] = useState<number | null>(null);
  const [asking, setAsking] = useState(false);
  // What the source Pos Dana still holds this month. Without it only the target is checked.
  const summary = useLoad(() => api.fundSummary(currentMonth()));
  const fundLeft = summary.data?.funds.find((fund) => fund.key === plan.fund_key)?.remaining;

  const concerns: string[] = [];
  if (amount !== null && amount > plan.remaining_amount) {
    concerns.push(id.detail.contributeOverTarget(formatRupiah(plan.remaining_amount)));
  }
  if (amount !== null && fundLeft !== undefined && amount > fundLeft) {
    concerns.push(id.detail.contributeOverFund(fundName, formatRupiah(fundLeft)));
  }

  function change(next: number | null) {
    setAmount(next);
    setAsking(false);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!amount) return;
    if (concerns.length > 0 && confirmed !== amount) {
      // Going over is allowed (a Pos Dana may go negative), but never by accident.
      setAsking(true);
      return;
    }
    await save(amount);
  }

  async function save(amount: number) {
    setAsking(false);
    setConfirmed(amount);
    setSaving(true);
    setError(null);
    try {
      await api.contribute(plan.id, { amount });
      toast(say(id.detail.contributeDone));
      onDone();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-[18px]" noValidate>
      <Field
        label={id.detail.contributeAmount}
        htmlFor="contribute-amount"
        hint={id.detail.contributeHint(fundName)}
      >
        <AmountInput id="contribute-amount" autoFocus value={amount} onChange={change} />
      </Field>
      {suggested && amount !== suggested ? (
        <div className="chips mb-3">
          <Chip onClick={() => change(suggested)}>
            {id.detail.contributeSuggest(formatRupiah(suggested))}
          </Chip>
        </div>
      ) : null}
      {asking && amount ? (
        <Callout tone="gold" className="small mb-3" role="alertdialog">
          <strong>{id.detail.contributeCheckTitle(formatRupiah(amount))}</strong>
          {concerns.map((concern) => (
            <p key={concern} className="m-0 mt-1">
              {concern}
            </p>
          ))}
          <p className="m-0 mt-1">{id.detail.contributeCheckHint}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button variant="gold" size="sm" disabled={saving} onClick={() => save(amount)}>
              {id.detail.contributeCheckYes(formatRupiah(amount))}
            </Button>
            <Button variant="outline" size="sm" onClick={() => setAsking(false)}>
              {id.detail.contributeCheckNo}
            </Button>
          </div>
        </Callout>
      ) : null}
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <Button type="submit" full disabled={!amount || saving || asking}>
        {saving ? id.common.saving : id.detail.contributeConfirm}
      </Button>
    </form>
  );
}

export default function DetailRencana() {
  const say = useSay();
  const { planId } = useParams();
  const { toast } = useToast();
  const numericId = Number(planId);
  // A plan id is a positive whole number; anything else is "not found" without a request.
  const validId = Number.isInteger(numericId) && numericId > 0;
  const plan = useLoad(
    () => (validId ? api.plan(numericId) : Promise.reject(new ApiError(404, id.detail.notFound))),
    String(planId),
  );
  const strategy = useLoad(() => api.activeStrategy());
  // A milestone (25/50/75/100%) is celebrated once: the backend lists it until it is seen.
  const mood = useLoad(() => api.mood(), String(planId));
  const [contributing, setContributing] = useState(false);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const funds = strategy.data?.funds ?? [];

  if (!plan.data) {
    return (
      <>
        <PageHeading
          eyebrow={id.detail.eyebrow}
          title={id.nav.detailRencana}
          action={
            <ButtonLink to="/rencana" variant="outline">
              {id.detail.back}
            </ButtonLink>
          }
        />
        {plan.loading ? (
          <p className="muted small" role="status">
            {say(id.common.loading)}
          </p>
        ) : (
          <EmptyState slot="galat" message={plan.error ?? id.detail.notFound} />
        )}
      </>
    );
  }

  const data = plan.data;
  const celebration = mood.data?.celebrations.find((item) => item.plan_id === data.id);

  async function dismissCelebration(percent: number) {
    try {
      await api.celebrationSeen(data.id, percent);
    } catch {
      // Not marked as seen: it simply shows again next time.
    }
    mood.reload();
  }
  const fundName = funds.find((fund) => fund.key === data.fund_key)?.name ?? data.fund_key;
  const badge = id.plans.badge[data.badge as keyof typeof id.plans.badge] ?? data.badge;

  async function update(
    change: Partial<LifePlanCreate> & { status?: LifePlanStatus },
    done: string,
  ) {
    setSaving(true);
    setError(null);
    try {
      await api.updatePlan(numericId, change);
      toast(done);
      setEditing(false);
      plan.reload();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow={id.detail.eyebrow}
        title={data.name}
        subtitle={id.detail.target(formatRupiah(data.target_amount), formatDate(data.target_date))}
        action={
          <>
            <ButtonLink to="/rencana" variant="outline">
              {id.detail.back}
            </ButtonLink>
            <Button variant="outline" onClick={() => setEditing((open) => !open)}>
              {id.detail.edit}
            </Button>
          </>
        }
      />

      {celebration ? (
        <Callout tone="gold" className="mb-[17px]" role="status">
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
              onClick={() => dismissCelebration(celebration.percent)}
            >
              {id.beranda.celebrationDismiss}
            </Button>
          </div>
        </Callout>
      ) : null}

      {editing ? (
        <Card className="mb-[17px]" title={id.rencana.form.editTitle}>
          <PlanForm
            key={data.id}
            funds={funds}
            initial={data}
            saving={saving}
            error={error}
            onSubmit={(change) => update(change, id.rencana.form.updated)}
            onCancel={() => setEditing(false)}
          />
          <div className="divider" />
          {data.status === "archived" ? (
            <Button
              variant="outline"
              disabled={saving}
              onClick={() => update({ status: "active" }, id.detail.statusChanged)}
            >
              {id.detail.reactivate}
            </Button>
          ) : (
            <Button
              variant="ghost"
              disabled={saving}
              onClick={() => update({ status: "archived" }, id.detail.statusChanged)}
            >
              {id.detail.archive}
            </Button>
          )}
        </Card>
      ) : null}

      <div className="grid-2">
        <Card>
          <div className="flex items-center gap-4">
            <ProgressRing basisPoints={data.progress_bp} />
            <div>
              <span className="eyebrow">{id.detail.collected}</span>
              <div className="metric">{formatRupiah(data.saved_amount)}</div>
              <p className="muted small m-0 mb-1">
                {id.detail.target(formatRupiah(data.target_amount), formatDate(data.target_date))}
              </p>
              <Pill tone={data.badge === "tertinggal" ? "gold" : "green"}>{badge}</Pill>{" "}
              {data.status === "archived" ? (
                <Pill tone="gray">{id.rencana.status.archived}</Pill>
              ) : null}
            </div>
          </div>
          <div className="divider" />
          <dl className="m-0 grid grid-cols-[1fr_auto] gap-y-1">
            <dt className="muted">{id.detail.remaining}</dt>
            <dd className="m-0 text-right font-extrabold">{formatRupiah(data.remaining_amount)}</dd>
            <dt className="muted">{id.detail.required}</dt>
            <dd className="m-0 text-right font-extrabold" data-testid="required-monthly">
              {formatRupiah(data.required_monthly)}
              {id.common.perMonth}
            </dd>
            <dt className="muted">{id.detail.monthsLeft}</dt>
            <dd className="m-0 text-right font-extrabold">
              {id.detail.months(data.months_remaining)}
            </dd>
            <dt className="muted">{id.detail.source}</dt>
            <dd className="m-0 text-right font-extrabold">{fundName}</dd>
          </dl>
          {data.status === "active" && data.remaining_amount > 0 ? (
            contributing ? (
              <ContributeForm
                plan={data}
                fundName={fundName}
                onDone={() => {
                  setContributing(false);
                  plan.reload();
                  mood.reload();
                }}
              />
            ) : (
              <Button full className="mt-[18px]" onClick={() => setContributing(true)}>
                {id.detail.contribute}
              </Button>
            )
          ) : null}
        </Card>

        <Card title={id.detail.chartTitle}>
          <PlannedActualChart months={data.months} />
          <p className="muted small mb-0">{id.detail.chartHint}</p>
        </Card>

        <Card title={id.detail.milestonesTitle}>
          {MILESTONES.map((percent) => {
            const reached = data.progress_bp >= percent * 100;
            return (
              <div key={percent} className="milestone" data-testid={`milestone-${percent}`}>
                <span className="num">{percent}%</span>
                <div className="min-w-0 flex-1">
                  <strong>{id.detail.milestoneName[percent]}</strong>
                  <p className="muted small">
                    {formatRupiah(milestoneAmount(data.target_amount, percent))}
                  </p>
                </div>
                <Pill tone={reached ? "green" : "gray"}>
                  {reached ? id.detail.reached : id.detail.notYet}
                </Pill>
              </div>
            );
          })}
        </Card>

        <Card title={id.detail.checklistTitle}>
          {data.months.length === 0 ? (
            <p className="muted small m-0">{id.detail.checklistEmpty}</p>
          ) : (
            <ul className="m-0 max-h-[340px] list-none overflow-y-auto p-0">
              {data.months.map((month) => (
                <li
                  key={month.month}
                  className="settings-row"
                  style={{ padding: "10px 0" }}
                  data-testid={`month-${month.month}`}
                  data-state={month.state}
                >
                  <span>
                    <span aria-hidden="true">{STATE_ICON[month.state] ?? "·"} </span>
                    {formatMonth(month.month)}
                  </span>
                  <span className="flex items-center gap-2">
                    {month.contributed > 0 ? (
                      <strong>{formatRupiah(month.contributed)}</strong>
                    ) : null}
                    <Pill tone={STATE_TONE[month.state as keyof typeof STATE_TONE] ?? "gray"}>
                      {id.detail.state[month.state as keyof typeof id.detail.state] ?? month.state}
                    </Pill>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
