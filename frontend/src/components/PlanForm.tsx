import { useState, type FormEvent } from "react";

import type { Fund, LifePlan, LifePlanCreate } from "../api/types";
import { id } from "../i18n/id";
import { todayIso } from "../lib/dates";
import { formatRupiah } from "../lib/money";
import { MascotImage, useSay } from "../mascot/MascotContext";
import { AmountInput, Button, Callout, Card, Field, Hero } from "./ui";

/** Months from today to the target date, rounded up; 0 when the date has passed. */
function monthsUntil(target: string, today: string): number {
  const [y1 = 0, m1 = 0, d1 = 0] = today.split("-").map(Number);
  const [y2 = 0, m2 = 0, d2 = 0] = target.split("-").map(Number);
  if (!y2 || target <= today) return 0;
  const whole = (y2 - y1) * 12 + (m2 - m1);
  return Math.max(whole + (d2 > d1 ? 1 : 0), 1);
}

interface PlanFormProps {
  funds: Fund[];
  initial?: LifePlan;
  saving?: boolean;
  error?: string | null;
  onSubmit: (data: LifePlanCreate) => void;
  onCancel?: () => void;
  /**
   * Title of the form card. With a title the form is the two-card layout of the design
   * (form card, then the mascot with the estimate); without one it is a plain form.
   */
  splitTitle?: string;
}

/** Create or edit a life plan: target, date, priority, and the Pos Dana that funds it. */
export function PlanForm({
  funds,
  initial,
  saving,
  error,
  onSubmit,
  onCancel,
  splitTitle,
}: PlanFormProps) {
  const say = useSay();
  const [name, setName] = useState(initial?.name ?? "");
  const [target, setTarget] = useState<number | null>(initial?.target_amount ?? null);
  const [saved, setSaved] = useState<number | null>(initial?.saved_amount ?? 0);
  const [date, setDate] = useState(initial?.target_date ?? "");
  const [priority, setPriority] = useState(String(initial?.priority ?? 0));
  const [fundKey, setFundKey] = useState(initial?.fund_key ?? "");

  const chosenFund = fundKey || funds[0]?.key || "";
  const months = date ? monthsUntil(date, todayIso()) : 0;
  const missing = Math.max((target ?? 0) - (saved ?? 0), 0);
  const estimate = months > 0 ? Math.ceil(missing / months) : missing;
  const priorityNumber = Number(priority);
  const valid =
    name.trim().length > 0 &&
    target !== null &&
    target > 0 &&
    saved !== null &&
    date !== "" &&
    chosenFund !== "" &&
    Number.isInteger(priorityNumber) &&
    priorityNumber >= 0 &&
    priorityNumber <= 1000;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid || target === null) return;
    onSubmit({
      name: name.trim(),
      target_amount: target,
      target_date: date,
      saved_amount: saved ?? 0,
      priority: priorityNumber,
      fund_key: chosenFund,
    });
  }

  const hasEstimate = Boolean(target && date);

  const fields = (
    <>
      <Field label={id.rencana.form.name} htmlFor="plan-name">
        <input
          id="plan-name"
          className="input"
          maxLength={120}
          placeholder={id.rencana.form.namePlaceholder}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <div className="grid grid-cols-1 gap-x-3 xs:grid-cols-2">
        <Field label={id.rencana.form.target} htmlFor="plan-target">
          <AmountInput id="plan-target" value={target} onChange={setTarget} />
        </Field>
        <Field label={id.rencana.form.saved} htmlFor="plan-saved">
          <AmountInput id="plan-saved" value={saved} onChange={setSaved} />
        </Field>
        <Field label={id.rencana.form.date} htmlFor="plan-date">
          <input
            id="plan-date"
            type="date"
            min="1970-01-01"
            className="input"
            max="2999-12-31"
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
        </Field>
        <Field label={id.rencana.form.fund} htmlFor="plan-fund">
          <select
            id="plan-fund"
            className="input"
            value={chosenFund}
            onChange={(event) => setFundKey(event.target.value)}
          >
            {funds.map((fund) => (
              <option key={fund.key} value={fund.key}>
                {fund.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label={id.rencana.form.priority} htmlFor="plan-priority">
          <input
            id="plan-priority"
            type="number"
            className="input"
            min={0}
            max={1000}
            step={1}
            value={priority}
            onChange={(event) => setPriority(event.target.value)}
          />
        </Field>
      </div>
    </>
  );

  const footer = (
    <>
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!valid || saving}>
          {saving ? id.common.saving : id.rencana.form.submit}
        </Button>
        {onCancel ? (
          <Button variant="ghost" onClick={onCancel}>
            {id.common.cancel}
          </Button>
        ) : null}
      </div>
    </>
  );

  if (splitTitle) {
    return (
      <form onSubmit={submit} noValidate className="grid-2 mb-[17px]" data-testid="plan-form-split">
        <Card title={splitTitle}>
          {fields}
          {footer}
        </Card>
        <Card>
          <Hero compact image={<MascotImage slot="rencana" className="bubu-mood" />}>
            <p className="bubble">{say(id.rencana.form.asideBubble)}</p>
          </Hero>
          <div className="muted mt-4">{id.rencana.form.estimate}</div>
          {hasEstimate ? (
            <div className="metric" data-testid="plan-estimate">
              {formatRupiah(estimate)}
              {id.common.perMonth}
            </div>
          ) : (
            <div className="metric muted">{id.rencana.form.estimateEmpty}</div>
          )}
          <p className="muted small mb-0">
            {hasEstimate ? id.rencana.form.estimateHint : id.rencana.form.estimateWaiting}
          </p>
        </Card>
      </form>
    );
  }

  return (
    <form onSubmit={submit} noValidate>
      {fields}

      {hasEstimate ? (
        <Callout className="small mb-3">
          <div className="muted">{id.rencana.form.estimate}</div>
          <div className="metric-sm" data-testid="plan-estimate">
            {formatRupiah(estimate)}
            {id.common.perMonth}
          </div>
          <div className="muted">{id.rencana.form.estimateHint}</div>
        </Callout>
      ) : null}

      {footer}
    </form>
  );
}
