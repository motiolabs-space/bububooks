import { useMemo, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type {
  FundMonth,
  IncomeAllocation,
  MoodState,
  Scope,
  Transaction,
  TransactionCreate,
  TransactionType,
} from "../api/types";
import { useLoad } from "../api/useLoad";
import { FundBars } from "../components/FundBars";
import { SplitAnimation, type SplitShare } from "../components/SplitAnimation";
import { SplitEditor } from "../components/SplitEditor";
import { useToast } from "../components/Toast";
import {
  AmountInput,
  FutureDateConfirm,
  Button,
  ButtonLink,
  Callout,
  Card,
  Chip,
  Field,
  Hero,
  PageHeading,
  Pill,
  Tabs,
} from "../components/ui";
import { id } from "../i18n/id";
import { todayIso } from "../lib/dates";
import { formatRupiah, splitAmount } from "../lib/money";
import { categoryOptions, kindForType, sumShares, type ShareDraft } from "../lib/options";
import { getLastScope, setLastScope } from "../lib/prefs";
import { MascotImage, useSay } from "../mascot/MascotContext";
import { MoodCard } from "../mascot/MoodCard";

const TYPES: TransactionType[] = ["pengeluaran", "pemasukan", "setoran", "transfer"];
const SCOPES: Scope[] = ["pribadi", "keluarga", "bisnis"];

function initialType(value: string | null): TransactionType {
  return TYPES.includes(value as TransactionType) ? (value as TransactionType) : "pengeluaran";
}

interface Saved {
  transaction: Transaction;
  allocation: IncomeAllocation | null;
  mood: MoodState | null;
  fund: FundMonth | null;
}

export default function CatatTransaksi() {
  const say = useSay();
  const [params] = useSearchParams();
  const { toast } = useToast();
  const amountRef = useRef<HTMLInputElement>(null);

  // Sensible defaults: an expense, today, the scope used last time.
  const [type, setType] = useState<TransactionType>(() => initialType(params.get("jenis")));
  const [amount, setAmount] = useState<number | null>(null);
  const [categoryId, setCategoryId] = useState("");
  const [scope, setScope] = useState<Scope>(() => getLastScope());
  const [date, setDate] = useState(() => todayIso());
  const [note, setNote] = useState("");
  const [emergency, setEmergency] = useState(false);
  const [accountId, setAccountId] = useState("");
  const [fundKey, setFundKey] = useState("");
  const [planId, setPlanId] = useState("");
  const [direction, setDirection] = useState<"out" | "in">("out");
  const [customSplit, setCustomSplit] = useState(false);
  const [shares, setShares] = useState<ShareDraft>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  // True while the form asks whether a date after today is meant.
  const [askDate, setAskDate] = useState(false);
  const dateRef = useRef<HTMLInputElement>(null);

  const categories = useLoad(() => api.categories());
  const strategy = useLoad(() => api.activeStrategy());
  const accounts = useLoad(() => api.accounts());
  const plans = useLoad(() => api.plans());

  const funds = useMemo(() => strategy.data?.funds ?? [], [strategy.data]);
  const kind = kindForType(type);
  const options = useMemo(
    () => (kind && categories.data ? categoryOptions(categories.data, kind) : []),
    [categories.data, kind],
  );
  const activePlans = (plans.data?.items ?? []).filter((plan) => plan.status === "active");

  const preview: SplitShare[] = useMemo(() => {
    if (type !== "pemasukan" || !amount) return [];
    const parts = splitAmount(
      amount,
      funds.map((fund) => fund.percent),
    );
    return funds.map((fund, index) => ({
      key: fund.key,
      name: fund.name,
      color: fund.color,
      amount: parts[index] ?? 0,
    }));
  }, [type, amount, funds]);

  // The preview splits with the strategy in force today; the backend splits with the one
  // that covers the date. They can differ only when the date lies in another month.
  const otherMonth = date.slice(0, 7) !== todayIso().slice(0, 7);

  const splitValid = !customSplit || (amount !== null && sumShares(shares) === amount);
  const canSubmit =
    amount !== null && amount > 0 && !saving && (type !== "pemasukan" || splitValid);

  function changeType(next: TransactionType) {
    setType(next);
    setCategoryId("");
    setCustomSplit(false);
    setError(null);
  }

  function toggleCustomSplit(on: boolean) {
    setCustomSplit(on);
    if (on) setShares(Object.fromEntries(preview.map((share) => [share.key, share.amount])));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(false);
  }

  async function save(futureDateMeant: boolean) {
    if (amount === null || amount <= 0) {
      setError(id.common.amountInvalid);
      return;
    }
    if (date > todayIso() && !futureDateMeant) {
      setAskDate(true);
      return;
    }
    setAskDate(false);
    const body: TransactionCreate = { date, type, amount, description: note.trim(), scope };
    if (kind && categoryId) body.category_id = Number(categoryId);
    if (accountId) body.account_id = Number(accountId);
    if (type === "pengeluaran" || type === "setoran") body.is_emergency = emergency;
    if (type === "setoran") {
      if (planId) body.life_plan_id = Number(planId);
      else if (fundKey || funds[0]) body.fund_key = fundKey || funds[0]?.key;
    }
    if (type === "transfer") body.direction = direction;
    if (type === "pemasukan" && customSplit) {
      body.allocations = funds.map((fund) => ({
        fund_key: fund.key,
        amount: shares[fund.key] ?? 0,
      }));
    }

    setSaving(true);
    setError(null);
    try {
      const transaction = await api.createTransaction(body);
      setLastScope(scope);
      // The reaction: Bubu's new mood, the split of an income, the Pos Dana it touched.
      const [mood, allocation, summary] = await Promise.all([
        api.mood().catch(() => null),
        type === "pemasukan" ? api.allocation(transaction.id).catch(() => null) : null,
        api.fundSummary(date.slice(0, 7)).catch(() => null),
      ]);
      const touched = funds.find((fund) => fund.id === transaction.fund_id);
      setSaved({
        transaction,
        allocation,
        mood,
        fund: summary?.funds.find((fund) => fund.key === touched?.key) ?? null,
      });
      toast(id.catat.savedToast);
      setAmount(null);
      setNote("");
      setEmergency(false);
      setCustomSplit(false);
      amountRef.current?.focus();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  const fundColor = (key: string) => funds.find((fund) => fund.key === key)?.color;

  return (
    <>
      <PageHeading
        eyebrow={id.catat.eyebrow}
        title={say(id.catat.title)}
        subtitle={say(id.catat.subtitle)}
      />
      <div className="grid-2">
        <Card>
          <form onSubmit={submit} noValidate>
            <Tabs
              label={id.catat.typeLabel}
              value={type}
              onChange={changeType}
              options={TYPES.map((value) => ({ value, label: id.catat.tab[value] }))}
            />

            <Field label={id.catat.amount} htmlFor="catat-amount" hint={id.catat.amountHint}>
              <AmountInput
                id="catat-amount"
                ref={amountRef}
                large
                autoFocus
                required
                value={amount}
                onChange={setAmount}
              />
            </Field>

            {kind ? (
              <Field label={id.catat.category} htmlFor="catat-category">
                <select
                  id="catat-category"
                  className="input"
                  value={categoryId}
                  onChange={(event) => setCategoryId(event.target.value)}
                >
                  <option value="">{say(id.catat.categoryAuto)}</option>
                  {options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </Field>
            ) : null}

            {type === "setoran" ? (
              <>
                <Field label={id.catat.plan} htmlFor="catat-plan">
                  <select
                    id="catat-plan"
                    className="input"
                    value={planId}
                    onChange={(event) => setPlanId(event.target.value)}
                  >
                    <option value="">{id.catat.planNone}</option>
                    {activePlans.map((plan) => (
                      <option key={plan.id} value={plan.id}>
                        {plan.name}
                      </option>
                    ))}
                  </select>
                </Field>
                {planId ? null : (
                  <Field label={id.catat.fund} htmlFor="catat-fund">
                    <select
                      id="catat-fund"
                      className="input"
                      value={fundKey || funds[0]?.key || ""}
                      onChange={(event) => setFundKey(event.target.value)}
                    >
                      {funds.map((fund) => (
                        <option key={fund.key} value={fund.key}>
                          {fund.name}
                        </option>
                      ))}
                    </select>
                  </Field>
                )}
              </>
            ) : null}

            {type === "transfer" ? (
              <Field label={id.catat.direction} htmlFor="catat-direction">
                <select
                  id="catat-direction"
                  className="input"
                  value={direction}
                  onChange={(event) => setDirection(event.target.value === "in" ? "in" : "out")}
                >
                  <option value="out">{id.catat.directionOut}</option>
                  <option value="in">{id.catat.directionIn}</option>
                </select>
              </Field>
            ) : null}

            <Field label={id.scope.label}>
              <div className="chips" role="group" aria-label={id.scope.label}>
                {SCOPES.map((value) => (
                  <Chip key={value} active={scope === value} onClick={() => setScope(value)}>
                    {id.scope[value]}
                  </Chip>
                ))}
              </div>
            </Field>

            <div className="grid grid-cols-2 gap-3">
              <Field label={id.catat.date} htmlFor="catat-date">
                <input
                  id="catat-date"
                  type="date"
                  min="1970-01-01"
                  className="input"
                  ref={dateRef}
                  value={date}
                  max="2999-12-31"
                  onChange={(event) => {
                    setDate(event.target.value || todayIso());
                    setAskDate(false);
                  }}
                />
              </Field>
              <Field label={id.catat.account} htmlFor="catat-account">
                <select
                  id="catat-account"
                  className="input"
                  value={accountId}
                  onChange={(event) => setAccountId(event.target.value)}
                >
                  <option value="">{id.catat.accountNone}</option>
                  {(accounts.data ?? []).map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>

            <Field label={id.catat.note} htmlFor="catat-note">
              <input
                id="catat-note"
                className="input"
                maxLength={500}
                placeholder={id.catat.notePlaceholder}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            </Field>

            {type === "pengeluaran" || type === "setoran" ? (
              <div className="field -mt-1">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={emergency}
                    onChange={(event) => setEmergency(event.target.checked)}
                  />
                  {id.catat.emergency}
                </label>
                {emergency ? (
                  <span className="muted text-[10px]">{id.catat.emergencyHint}</span>
                ) : null}
              </div>
            ) : null}

            {type === "pemasukan" && amount ? (
              <Callout className="mb-[14px]">
                <h4 className="m-0 mb-1 text-[12px] font-bold">{id.catat.splitTitle}</h4>
                <label className="check small mb-2">
                  <input
                    type="checkbox"
                    checked={customSplit}
                    onChange={(event) => toggleCustomSplit(event.target.checked)}
                  />
                  {id.catat.splitCustomToggle}
                </label>
                {customSplit ? (
                  <SplitEditor
                    idPrefix="catat-split"
                    funds={funds}
                    amount={amount}
                    value={shares}
                    onChange={setShares}
                  />
                ) : (
                  <>
                    <p className="muted small m-0">
                      {id.catat.splitAuto(strategy.data?.name ?? "")}
                    </p>
                    {otherMonth ? (
                      <p className="small m-0 mt-1 font-bold" data-testid="split-other-month">
                        {id.catat.splitOtherMonth}
                      </p>
                    ) : null}
                    <SplitAnimation shares={preview} total={amount} animate={false} />
                  </>
                )}
              </Callout>
            ) : null}

            {error ? (
              <Callout tone="rose" className="small mb-[14px]" role="alert">
                {error}
              </Callout>
            ) : null}

            {askDate ? (
              <FutureDateConfirm
                date={date}
                busy={saving}
                onYes={() => void save(true)}
                onNo={() => {
                  setAskDate(false);
                  dateRef.current?.focus();
                }}
              />
            ) : null}

            <Button type="submit" full disabled={!canSubmit || askDate}>
              {saving ? id.common.saving : say(id.catat.submit)}
            </Button>
          </form>
        </Card>

        <Card>
          {saved ? (
            <div data-testid="saved-panel">
              <h3>{say(id.catat.savedTitle)}</h3>
              <p className="small">
                {id.catat.savedLine(
                  id.txType[saved.transaction.type],
                  formatRupiah(Math.abs(saved.transaction.amount)),
                )}
              </p>
              {saved.mood ? <MoodCard mood={saved.mood} eating compact /> : null}
              {saved.allocation ? (
                <div className="mt-4">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="m-0">{id.catat.savedSplitTitle}</h4>
                    {saved.allocation.is_override ? (
                      <Pill tone="gold">{id.catat.savedOverride}</Pill>
                    ) : null}
                  </div>
                  <SplitAnimation
                    key={saved.transaction.id}
                    total={saved.allocation.amount}
                    shares={saved.allocation.allocations.map((share) => ({
                      key: share.fund_key,
                      name: share.fund_name,
                      amount: share.amount,
                      color: fundColor(share.fund_key),
                    }))}
                  />
                </div>
              ) : null}
              {saved.fund ? (
                <div className="mt-4">
                  <h4 className="m-0">{id.catat.fundAfterTitle}</h4>
                  <FundBars funds={[saved.fund]} />
                </div>
              ) : null}
              <div className="divider" />
              <div className="flex flex-wrap gap-2">
                <Button variant="outline" onClick={() => amountRef.current?.focus()}>
                  {id.catat.again}
                </Button>
                <ButtonLink to="/" variant="ghost">
                  {id.catat.toBeranda}
                </ButtonLink>
                {saved.allocation ? (
                  <ButtonLink to="/alokasi" variant="ghost">
                    {id.catat.toLedger}
                  </ButtonLink>
                ) : null}
              </div>
            </div>
          ) : (
            <>
              <Hero tone="gold" compact image={<MascotImage slot="catat" className="bubu-mood" />}>
                <h2>{say(id.catat.readyTitle)}</h2>
                <p className="muted small">{say(id.catat.readyBody)}</p>
              </Hero>
              <div className="divider" />
              <h3>{id.catat.altTitle}</h3>
              <p className="muted small">{id.catat.altBody}</p>
              <ButtonLink to="/impor" variant="outline" full>
                {id.catat.altCta}
              </ButtonLink>
            </>
          )}
        </Card>
      </div>
    </>
  );
}
