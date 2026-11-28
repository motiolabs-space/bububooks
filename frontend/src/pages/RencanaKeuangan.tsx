import { useState } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { Fund, LifePlan, LifePlanCreate } from "../api/types";
import { useLoad } from "../api/useLoad";
import { PlanForm } from "../components/PlanForm";
import { useToast } from "../components/Toast";
import {
  Button,
  ButtonLink,
  Callout,
  EmptyState,
  Hero,
  LoadState,
  PageHeading,
  Pill,
  Progress,
} from "../components/ui";
import { id } from "../i18n/id";
import { formatDate, formatMonth } from "../lib/dates";
import { formatPercent, formatRupiah } from "../lib/money";
import { MascotImage, useSay } from "../mascot/MascotContext";

function badgeLabel(badge: string): string {
  return id.plans.badge[badge as keyof typeof id.plans.badge] ?? badge;
}

function PlanCard({ plan, fundName }: { plan: LifePlan; fundName: string }) {
  return (
    <section className="card plan" data-testid={`plan-${plan.id}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="emoji" aria-hidden="true">
          {plan.badge === "tercapai" ? "🏁" : "🎯"}
        </span>
        {plan.status === "archived" ? (
          <Pill tone="gray">{id.rencana.status.archived}</Pill>
        ) : (
          <Pill tone={plan.badge === "tertinggal" ? "gold" : "green"}>
            {badgeLabel(plan.badge)}
          </Pill>
        )}
      </div>
      <h3 className="mt-[14px]">{plan.name}</h3>
      <div className="metric-sm">
        {formatPercent(plan.progress_bp)}{" "}
        <span className="muted small font-normal">{id.rencana.collected}</span>
      </div>
      <Progress value={plan.progress_bp / 100} label={plan.name} />
      <div className="muted small mt-[11px] flex items-center justify-between gap-2">
        <span>{formatRupiah(plan.saved_amount)}</span>
        <span>{formatRupiah(plan.target_amount)}</span>
      </div>
      <p className="muted small">
        {id.rencana.targetDate(formatDate(plan.target_date))}
        <br />
        {plan.badge === "tercapai" ? null : (
          <>
            {id.rencana.monthly(formatRupiah(plan.required_monthly))}
            <br />
          </>
        )}
        {id.rencana.source(fundName)}
        {plan.is_overdue && plan.badge !== "tercapai" ? (
          <>
            <br />
            {id.rencana.overdue}
          </>
        ) : null}
      </p>
      <ButtonLink to={`/rencana/${plan.id}`} variant="outline" full>
        {id.rencana.detail}
      </ButtonLink>
    </section>
  );
}

export default function RencanaKeuangan() {
  const say = useSay();
  const { toast } = useToast();
  const plans = useLoad(() => api.plans());
  const strategy = useLoad(() => api.activeStrategy());
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const funds: Fund[] = strategy.data?.funds ?? [];
  const fundName = (key: string) => funds.find((fund) => fund.key === key)?.name ?? key;

  async function create(data: LifePlanCreate) {
    setSaving(true);
    setError(null);
    try {
      await api.createPlan(data);
      toast(say(id.rencana.form.created));
      setFormOpen(false);
      plans.reload();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow={id.rencana.eyebrow}
        title={say(id.rencana.title)}
        subtitle={id.rencana.subtitle}
        action={
          <Button onClick={() => setFormOpen((open) => !open)} aria-expanded={formOpen}>
            {id.rencana.add}
          </Button>
        }
      />

      {formOpen ? (
        <PlanForm
          splitTitle={id.rencana.form.title}
          funds={funds}
          saving={saving}
          error={error}
          onSubmit={create}
          onCancel={() => setFormOpen(false)}
        />
      ) : null}

      <Hero compact image={<MascotImage slot="rencana" className="bubu-mood" />}>
        <div className="eyebrow">{id.rencana.heroEyebrow}</div>
        <h2>{id.rencana.heroTitle}</h2>
        <p className="bubble">{say(id.rencana.heroBubble)}</p>
      </Hero>

      <LoadState state={plans}>
        {(data) => {
          const active = data.items.filter((plan) => plan.status === "active");
          const others = data.items.filter((plan) => plan.status !== "active");
          return (
            <>
              {data.fund_warnings.length > 0 ? (
                <Callout tone="gold" className="small mt-[17px]" role="note">
                  <strong>{id.beranda.warningTitle}</strong>
                  {data.fund_warnings.map((warning) => (
                    <p key={warning.fund_key} className="m-0" data-testid="fund-warning">
                      {id.beranda.warningBody(
                        fundName(warning.fund_key),
                        formatRupiah(warning.required_total),
                        formatRupiah(warning.monthly_allocation),
                        formatPercent(warning.fund_percent),
                        formatMonth(warning.basis_month),
                        formatRupiah(warning.basis_income),
                      )}
                    </p>
                  ))}
                </Callout>
              ) : null}

              <div className="mt-[18px]">
                {data.items.length === 0 ? (
                  <EmptyState
                    message={id.rencana.empty}
                    action={<Button onClick={() => setFormOpen(true)}>{id.rencana.add}</Button>}
                  />
                ) : (
                  <div className="grid-4">
                    {active.map((plan) => (
                      <PlanCard key={plan.id} plan={plan} fundName={fundName(plan.fund_key)} />
                    ))}
                  </div>
                )}
              </div>

              {others.length > 0 ? (
                <>
                  <h2 className="section-title mt-6">{id.rencana.othersTitle}</h2>
                  <div className="grid-4">
                    {others.map((plan) => (
                      <PlanCard key={plan.id} plan={plan} fundName={fundName(plan.fund_key)} />
                    ))}
                  </div>
                </>
              ) : null}
            </>
          );
        }}
      </LoadState>
    </>
  );
}
