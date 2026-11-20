import { useState, type FormEvent } from "react";

import type { FundInput, Strategy, StrategyCreate, StrategyTemplate } from "../api/types";
import { id } from "../i18n/id";
import { currentMonth, formatMonth } from "../lib/dates";
import { formatPercent, formatPercentInput, parsePercent } from "../lib/money";
import { Button, Callout, Chip, Field } from "./ui";

const MIN_FUNDS = 2;
const MAX_FUNDS = 8;
const FULL = 10_000;
const NEW_COLORS = ["#79afc4", "#4b9f70", "#e7b54e", "#da7b70", "#9c8ac4", "#6d977c"];

interface Row {
  uid: number;
  /** Key of an existing or template fund; null for a fund added here. */
  key: string | null;
  name: string;
  percentText: string;
  color: string;
  icon: string | null;
  carryOver: boolean;
}

let nextUid = 1;

function rowsFrom(
  funds: Array<{
    key: string;
    name: string;
    percent: number;
    color: string | null;
    icon: string | null;
    carry_over?: boolean;
  }>,
): Row[] {
  return funds.map((fund) => ({
    uid: nextUid++,
    key: fund.key,
    name: fund.name,
    percentText: formatPercentInput(fund.percent),
    color: fund.color ?? "#9ba79e",
    icon: fund.icon,
    carryOver: fund.carry_over ?? true,
  }));
}

export interface StrategyEditorProps {
  strategy: Strategy;
  templates: StrategyTemplate[];
  saving?: boolean;
  /** Message from the server when the last save was refused. */
  error?: string | null;
  submitLabel?: string;
  /** Hide the "applies from" month (onboarding: it starts now). */
  hideEffective?: boolean;
  onSave: (data: StrategyCreate) => void;
}

/**
 * Edit Pos Dana and percentages. Saving is blocked unless there are 2 to 8 Pos Dana,
 * each with a name, and the percentages total exactly 100%.
 */
export function StrategyEditor({
  strategy,
  templates,
  saving = false,
  error = null,
  submitLabel = id.strategi.save,
  hideEffective = false,
  onSave,
}: StrategyEditorProps) {
  const [rows, setRows] = useState<Row[]>(() => rowsFrom(strategy.funds));
  const [templateKey, setTemplateKey] = useState<string | null>(strategy.template_key);
  const [effective, setEffective] = useState(() => {
    const now = currentMonth();
    const current = strategy.effective_from.slice(0, 7);
    return current > now ? current : now;
  });
  const [moves, setMoves] = useState<Record<string, string>>({});

  const percents = rows.map((row) => parsePercent(row.percentText));
  const total = percents.reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const percentsValid = percents.every((value) => value !== null);
  const namesValid = rows.every((row) => row.name.trim().length > 0);
  const countValid = rows.length >= MIN_FUNDS && rows.length <= MAX_FUNDS;
  const valid = percentsValid && namesValid && countValid && total === FULL;

  // Funds of the current strategy that are gone: their categories, plans, and balance
  // need a new home among the funds that have a key.
  const keptKeys = new Set(rows.map((row) => row.key).filter((key) => key !== null));
  const removed = strategy.funds.filter((fund) => !keptKeys.has(fund.key));
  const targets = rows.filter((row) => row.key !== null);

  function update(uid: number, change: Partial<Row>) {
    setRows((current) => current.map((row) => (row.uid === uid ? { ...row, ...change } : row)));
  }

  function pickTemplate(template: StrategyTemplate | null) {
    setTemplateKey(template?.key ?? null);
    if (template) setRows(rowsFrom(template.funds));
  }

  function addRow() {
    setRows((current) => [
      ...current,
      {
        uid: nextUid++,
        key: null,
        name: "",
        percentText: "0",
        color: NEW_COLORS[current.length % NEW_COLORS.length] ?? "#79afc4",
        icon: null,
        carryOver: true,
      },
    ]);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    const funds: FundInput[] = rows.map((row, index) => ({
      ...(row.key ? { key: row.key } : {}),
      name: row.name.trim(),
      percent: percents[index] ?? 0,
      color: row.color,
      ...(row.icon ? { icon: row.icon } : {}),
      carry_over: row.carryOver,
    }));
    const data: StrategyCreate = { template_key: templateKey, funds };
    if (!hideEffective) data.effective_from = `${effective}-01`;
    if (removed.length > 0 && targets.length > 0) {
      data.category_fund_map = Object.fromEntries(
        removed.map((fund) => [fund.key, moves[fund.key] ?? targets[0]?.key ?? ""]),
      );
    }
    onSave(data);
  }

  // A coming month: the change is stored now and takes effect when that month starts.
  const scheduling = !hideEffective && effective > currentMonth();

  let totalMessage: string;
  if (!percentsValid) totalMessage = id.strategi.percentInvalid;
  else if (total === FULL) totalMessage = id.strategi.totalOk;
  else if (total < FULL) totalMessage = id.strategi.totalUnder(formatPercent(FULL - total));
  else totalMessage = id.strategi.totalOver(formatPercent(total - FULL));

  return (
    <form onSubmit={submit} noValidate data-testid="strategy-editor">
      <Field label={id.strategi.templateLabel}>
        <div className="chips" role="group" aria-label={id.strategi.templateLabel}>
          {templates.map((template) => (
            <Chip
              key={template.key}
              active={templateKey === template.key}
              title={id.strategi.templateSplit(
                template.funds
                  .map((fund) => `${fund.name} ${formatPercent(fund.percent)}`)
                  .join(", "),
              )}
              onClick={() => pickTemplate(template)}
            >
              {template.name}{" "}
              <span className="font-normal">
                {template.funds.map((fund) => formatPercentInput(fund.percent)).join(" / ")}
              </span>
            </Chip>
          ))}
          <Chip active={templateKey === null} onClick={() => pickTemplate(null)}>
            {id.strategi.templateCustom}
          </Chip>
        </div>
      </Field>

      {/* The one-line row depends on the width of this list, not of the window: the
          editor sits in half-width cards, where a viewport breakpoint starved the name. */}
      <div className="@container flex flex-col gap-2" data-testid="fund-rows">
        {rows.map((row, index) => {
          const label = row.name.trim() || id.strategi.fundNameOf(index + 1);
          return (
            <div
              key={row.uid}
              data-testid="fund-row"
              className="border-line grid grid-cols-[34px_minmax(0,1fr)_78px] items-center gap-2 rounded-[12px] border p-2 @min-[520px]:grid-cols-[34px_minmax(140px,1fr)_78px_auto_auto]"
            >
              <input
                type="color"
                className="h-[30px] w-[34px] cursor-pointer rounded-[8px] border-0 bg-transparent p-0"
                aria-label={id.strategi.colorOf(label)}
                value={row.color}
                onChange={(event) => update(row.uid, { color: event.target.value })}
              />
              <input
                className="input compact"
                aria-label={id.strategi.fundNameOf(index + 1)}
                placeholder={id.strategi.newFundName}
                maxLength={80}
                value={row.name}
                onChange={(event) => update(row.uid, { name: event.target.value })}
              />
              <div className="flex items-center gap-1">
                <input
                  className="input compact text-right font-extrabold"
                  inputMode="decimal"
                  aria-label={id.strategi.percentOf(label)}
                  aria-invalid={percents[index] === null}
                  value={row.percentText}
                  onChange={(event) => update(row.uid, { percentText: event.target.value })}
                />
                <span aria-hidden="true">%</span>
              </div>
              <label className="check small col-span-2 @min-[520px]:col-span-1">
                <input
                  type="checkbox"
                  aria-label={id.strategi.carryOverOf(label)}
                  checked={row.carryOver}
                  onChange={(event) => update(row.uid, { carryOver: event.target.checked })}
                />
                {id.strategi.carryOver}
              </label>
              <Button
                variant="ghost"
                size="sm"
                aria-label={id.strategi.removeOf(label)}
                disabled={rows.length <= MIN_FUNDS}
                onClick={() => setRows((current) => current.filter((r) => r.uid !== row.uid))}
              >
                {id.strategi.remove}
              </Button>
            </div>
          );
        })}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <Button variant="outline" size="sm" disabled={rows.length >= MAX_FUNDS} onClick={addRow}>
          {id.strategi.addFund}
        </Button>
        <span className="muted small">
          {rows.length >= MAX_FUNDS ? id.strategi.maxFunds : null}
          {rows.length <= MIN_FUNDS ? id.strategi.minFunds : null}
        </span>
      </div>

      <Callout
        tone={valid ? "green" : total === FULL && percentsValid ? "gold" : "rose"}
        className="small my-3"
        role="status"
      >
        <strong data-testid="strategy-total">{id.strategi.total(formatPercent(total))}</strong>{" "}
        {totalMessage}
        {!namesValid ? ` ${id.strategi.nameRequired}` : ""}
      </Callout>

      {removed.length > 0 && targets.length > 0
        ? removed.map((fund) => (
            <Field
              key={fund.key}
              label={id.strategi.moveTo(fund.name)}
              htmlFor={`move-${fund.key}`}
            >
              <select
                id={`move-${fund.key}`}
                className="input"
                value={moves[fund.key] ?? targets[0]?.key ?? ""}
                onChange={(event) => setMoves({ ...moves, [fund.key]: event.target.value })}
              >
                {targets.map((target) => (
                  <option key={target.uid} value={target.key ?? ""}>
                    {target.name}
                  </option>
                ))}
              </select>
            </Field>
          ))
        : null}

      {hideEffective ? null : (
        <Field
          label={id.strategi.effective}
          htmlFor="strategy-effective"
          hint={
            scheduling
              ? id.strategi.effectiveFutureHint(formatMonth(effective))
              : id.strategi.effectiveHint
          }
        >
          <input
            id="strategy-effective"
            type="month"
            className="input"
            style={{ maxWidth: 200 }}
            value={effective}
            onChange={(event) => {
              if (/^\d{4}-\d{2}$/.test(event.target.value)) setEffective(event.target.value);
            }}
          />
        </Field>
      )}

      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}

      <Button type="submit" disabled={!valid || saving}>
        {saving ? id.common.saving : scheduling ? id.strategi.schedule : submitLabel}
      </Button>
    </form>
  );
}
