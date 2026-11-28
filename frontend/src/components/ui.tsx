// The design system of docs/design-reference (assets/style.css) as React components.
// The classes themselves live in src/index.css and use the Tailwind theme tokens.
import {
  useId,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type CSSProperties,
  type InputHTMLAttributes,
  type ReactNode,
  type Ref,
} from "react";
import { Link, type LinkProps } from "react-router";

import type { Loaded } from "../api/useLoad";
import { id } from "../i18n/id";
import { formatDate, formatMonth, shiftMonth } from "../lib/dates";
import { formatAmountInput, parseRupiah } from "../lib/money";
import { MascotImage, useSay } from "../mascot/MascotContext";

function cx(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}

// --- Surfaces -----------------------------------------------------------------------

interface CardProps {
  children: ReactNode;
  className?: string;
  title?: ReactNode;
  action?: ReactNode;
  style?: CSSProperties;
}

export function Card({ children, className, title, action, style }: CardProps) {
  return (
    <section className={cx("card", className)} style={style}>
      {title || action ? (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          {title ? <h3 style={{ margin: 0 }}>{title}</h3> : <span />}
          {action}
        </div>
      ) : null}
      {children}
    </section>
  );
}

interface PageHeadingProps {
  eyebrow: string;
  title: string;
  subtitle?: string;
  action?: ReactNode;
}

export function PageHeading({ eyebrow, title, subtitle, action }: PageHeadingProps) {
  return (
    <div className="page-heading">
      <div>
        <div className="eyebrow">{eyebrow}</div>
        <h1>{title}</h1>
        {subtitle ? <p className="sub">{subtitle}</p> : null}
      </div>
      {action ? <div className="flex flex-wrap gap-2">{action}</div> : null}
    </div>
  );
}

interface KpiProps {
  label: string;
  value: string;
  icon: string;
  description?: string;
  valueClassName?: string;
}

export function Kpi({ label, value, icon, description, valueClassName }: KpiProps) {
  return (
    <section className="card kpi">
      <div className="flex items-center justify-between gap-2">
        <span className="muted small">{label}</span>
        <div className="kpi-icon" aria-hidden="true">
          {icon}
        </div>
      </div>
      <div className={cx("metric", valueClassName)}>{value}</div>
      {description ? <div className="muted small">{description}</div> : null}
    </section>
  );
}

type Tone = "green" | "gold" | "rose" | "blue" | "gray";

export function Pill({ tone = "green", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={cx("pill", tone !== "green" && tone)}>{children}</span>;
}

export function Callout({
  tone = "green",
  children,
  className,
  role,
}: {
  tone?: "green" | "gold" | "rose" | "blue";
  children: ReactNode;
  className?: string;
  role?: "alert" | "status" | "note" | "alertdialog";
}) {
  return (
    <div className={cx("callout", tone !== "green" && tone, className)} role={role}>
      {children}
    </div>
  );
}

interface EmptyStateProps {
  message: string;
  action?: ReactNode;
  /** `kosong`: nothing here yet. `galat`: the page is missing or could not be loaded. */
  slot?: "kosong" | "galat";
}

export function EmptyState({ message, action, slot = "kosong" }: EmptyStateProps) {
  return (
    <div className="empty-state">
      <MascotImage slot={slot} className="mx-auto" />
      <p className="mt-2 font-bold">{message}</p>
      {action ? <div className="mt-3">{action}</div> : null}
    </div>
  );
}

/** Loading and error states of a `useLoad` result; children get the data. */
export function LoadState<T>({
  state,
  children,
}: {
  state: Loaded<T>;
  children: (data: T) => ReactNode;
}) {
  const say = useSay();
  if (state.data !== null) return <>{children(state.data)}</>;
  if (state.error) {
    return (
      <Callout tone="rose" role="alert">
        <p className="font-bold">{state.error}</p>
        <Button variant="outline" size="sm" className="mt-2" onClick={state.reload}>
          {id.common.retry}
        </Button>
      </Callout>
    );
  }
  return (
    <p className="muted small" role="status">
      {say(id.common.loading)}
    </p>
  );
}

// --- Buttons ------------------------------------------------------------------------

type Variant = "primary" | "gold" | "outline" | "ghost" | "danger";

interface ButtonStyle {
  variant?: Variant;
  size?: "sm";
  full?: boolean;
}

function buttonClass({ variant = "primary", size, full }: ButtonStyle, extra?: string): string {
  return cx("btn", variant, size, full && "full", extra);
}

export function Button({
  variant,
  size,
  full,
  className,
  type = "button",
  ...rest
}: ButtonStyle & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type={type} className={buttonClass({ variant, size, full }, className)} {...rest} />
  );
}

export function ButtonLink({
  variant,
  size,
  full,
  className,
  ...rest
}: ButtonStyle & LinkProps & { className?: string }) {
  return <Link className={buttonClass({ variant, size, full }, className)} {...rest} />;
}

export function Chip({
  active,
  className,
  ...rest
}: { active?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      aria-pressed={active ?? false}
      className={cx("chip", active && "active", className)}
      {...rest}
    />
  );
}

interface TabsProps<T extends string> {
  label: string;
  options: ReadonlyArray<{ value: T; label: string }>;
  value: T;
  onChange: (value: T) => void;
}

export function Tabs<T extends string>({ label, options, value, onChange }: TabsProps<T>) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          role="tab"
          aria-selected={option.value === value}
          className={cx("tab", option.value === value && "active")}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

// --- Form fields --------------------------------------------------------------------

interface FieldProps {
  label: string;
  htmlFor?: string;
  hint?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Field({ label, htmlFor, hint, children, className }: FieldProps) {
  return (
    <div className={cx("field", className)}>
      {htmlFor ? <label htmlFor={htmlFor}>{label}</label> : <span className="label">{label}</span>}
      {children}
      {hint ? <span className="muted text-[10px]">{hint}</span> : null}
    </div>
  );
}

interface AmountInputProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "type"
> {
  /** Whole rupiah, or null while the text is empty or not an amount. */
  value: number | null;
  onChange: (value: number | null) => void;
  large?: boolean;
  ref?: Ref<HTMLInputElement>;
}

function countDots(text: string): number {
  return text.split(".").length - 1;
}

/** Digits and dots that can still grow into a well grouped amount (`1.`, `1.25`, `1.250`). */
const GROUPED_SO_FAR = /^\d{1,3}(\.\d{3})*(\.\d{0,2})?$/;

/**
 * Amount input with Indonesian formatting: typing `1250000` shows `1.250.000`, and
 * `25rb` or `1,5jt` are understood. The parent always gets an integer (or null).
 *
 * Two rules keep a wrong amount from slipping in:
 * - Focusing the field selects what is in it, so typing replaces a pre-filled value
 *   instead of adding digits to its end.
 * - Only the dots this field wrote itself are regrouped while typing. Dots that were
 *   typed or pasted stay as they are and must group the digits in threes; if not
 *   (`750.0003.000.000`), the amount is not read at all and the field says so.
 */
export function AmountInput({
  value,
  onChange,
  large,
  className,
  ref,
  onFocus,
  onBlur,
  onMouseUp,
  ...rest
}: AmountInputProps) {
  const [text, setText] = useState(() => formatAmountInput(value));
  const [seen, setSeen] = useState(value);
  const [left, setLeft] = useState(false);
  const justFocused = useRef(false);
  const errorId = useId();
  if (value !== seen) {
    // The parent changed the value (reset, prefill): show it.
    setSeen(value);
    if (value !== parseRupiah(text)) setText(formatAmountInput(value));
  }

  function handle(raw: string) {
    let pretty = raw;
    if (/^[\d.]+$/.test(raw)) {
      const current = parseRupiah(text);
      const ownDots = text === "" || (current !== null && text === formatAmountInput(current));
      if (!raw.includes(".") || (ownDots && countDots(raw) <= countDots(text))) {
        const digits = raw.replace(/\./g, "").slice(0, 14);
        pretty = formatAmountInput(Number(digits));
      }
    }
    setText(pretty);
    const parsed = parseRupiah(pretty);
    setSeen(parsed);
    onChange(parsed);
  }

  const unreadable = text.trim() !== "" && parseRupiah(text) === null;
  // While typing, wait with the message until the text cannot become an amount any more.
  const misgrouped = /^[\d.]+$/.test(text) && !GROUPED_SO_FAR.test(text);
  const showError = unreadable && (left || misgrouped);

  return (
    <div className="min-w-0">
      <input
        {...rest}
        ref={ref}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        placeholder={rest.placeholder ?? id.common.amountPlaceholder}
        className={cx("input", large && "input-lg", className)}
        value={text}
        aria-invalid={showError || undefined}
        aria-describedby={showError ? errorId : rest["aria-describedby"]}
        onChange={(event) => handle(event.target.value)}
        onFocus={(event) => {
          setLeft(false);
          const input = event.currentTarget;
          input.select();
          // A click puts the caret where it landed right after this event: select again
          // once the click is through. (A second click places the caret as usual.)
          justFocused.current = true;
          window.setTimeout(() => {
            if (justFocused.current && document.activeElement === input) input.select();
            justFocused.current = false;
          }, 0);
          onFocus?.(event);
        }}
        onMouseUp={(event) => {
          // The click that gave focus must not drop the selection again.
          if (justFocused.current) event.preventDefault();
          onMouseUp?.(event);
        }}
        onBlur={(event) => {
          setLeft(true);
          justFocused.current = false;
          onBlur?.(event);
        }}
      />
      {showError ? (
        <span id={errorId} role="alert" className="negative mt-1 block text-[10px] font-bold">
          {id.common.amountUnreadable}
        </span>
      ) : null}
    </div>
  );
}

/**
 * The question before a record dated after today is saved. Such a date is allowed (a
 * salary typed in a day early), but a wrong year should not slip through unseen.
 */
export function FutureDateConfirm({
  date,
  busy,
  onYes,
  onNo,
}: {
  /** `YYYY-MM-DD`. */
  date: string;
  busy?: boolean;
  onYes: () => void;
  onNo: () => void;
}) {
  const shown = formatDate(date);
  return (
    <Callout tone="gold" className="small mb-[14px]" role="alertdialog">
      <strong>{id.common.futureDateTitle(shown)}</strong>
      <p className="m-0 mt-1">{id.common.futureDateHint}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="gold" size="sm" disabled={busy} onClick={onYes}>
          {id.common.futureDateYes(shown)}
        </Button>
        <Button variant="outline" size="sm" onClick={onNo}>
          {id.common.futureDateNo}
        </Button>
      </div>
    </Callout>
  );
}

export function MonthPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (month: string) => void;
}) {
  const inputId = useId();
  return (
    <div className="flex items-center gap-2">
      <Button
        variant="outline"
        size="sm"
        aria-label={id.common.previousMonth}
        onClick={() => onChange(shiftMonth(value, -1))}
      >
        ‹
      </Button>
      <label htmlFor={inputId} className="sr-only">
        {id.common.month}
      </label>
      <input
        id={inputId}
        type="month"
        className="input compact"
        style={{ width: "auto" }}
        value={value}
        title={formatMonth(value)}
        onChange={(event) => {
          if (/^\d{4}-\d{2}$/.test(event.target.value)) onChange(event.target.value);
        }}
      />
      <Button
        variant="outline"
        size="sm"
        aria-label={id.common.nextMonth}
        onClick={() => onChange(shiftMonth(value, 1))}
      >
        ›
      </Button>
    </div>
  );
}

// --- Data ---------------------------------------------------------------------------

interface ProgressProps {
  /** 0 to 100; clamped. */
  value: number;
  tone?: "green" | "gold" | "coral" | "blue";
  /** A custom fill, for Pos Dana colors. */
  color?: string | null;
  label?: string;
}

export function Progress({ value, tone = "green", color, label }: ProgressProps) {
  const width = Math.max(0, Math.min(100, Number.isFinite(value) ? value : 0));
  return (
    <div
      className={cx("progress", tone !== "green" && tone)}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(width)}
      aria-label={label}
    >
      <span style={{ width: `${width}%`, ...(color ? { background: color } : {}) }} />
    </div>
  );
}

export function Stepper({ total, current }: { total: number; current: number }) {
  return (
    <div className="steps" aria-hidden="true">
      {Array.from({ length: total }, (_, index) => (
        <span key={index} className={cx("step", index <= current && "done")} />
      ))}
    </div>
  );
}

export function SettingsRow({ children }: { children: ReactNode }) {
  return <div className="settings-row">{children}</div>;
}

export function Swatch({ color }: { color: string | null | undefined }) {
  return <span className="swatch" style={{ background: color ?? "#9ba79e" }} aria-hidden="true" />;
}

interface HeroProps {
  tone?: "green" | "coral" | "blue" | "gold";
  compact?: boolean;
  children: ReactNode;
  image: ReactNode;
}

export function Hero({ tone = "green", compact, children, image }: HeroProps) {
  return (
    <div className={cx("hero", tone !== "green" && tone, compact && "compact")}>
      <div>{children}</div>
      {image}
    </div>
  );
}
