import { useEffect, useState, type FormEvent } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { RuleSuggestion, Scope, Transaction, TransactionUpdate } from "../api/types";
import { useLoad } from "../api/useLoad";
import { useToast } from "../components/Toast";
import { todayIso } from "../lib/dates";
import { TransactionTable } from "../components/TransactionTable";
import {
  AmountInput,
  FutureDateConfirm,
  Button,
  ButtonLink,
  Callout,
  Card,
  EmptyState,
  Field,
  LoadState,
  PageHeading,
  Pill,
} from "../components/ui";
import { id } from "../i18n/id";
import { categoryOptions } from "../lib/options";

const PAGE_SIZE = 50;

function EditForm({
  transaction,
  onSave,
  onCancel,
}: {
  transaction: Transaction;
  onSave: (data: TransactionUpdate) => Promise<void>;
  onCancel: () => void;
}) {
  const [description, setDescription] = useState(transaction.description);
  const [amount, setAmount] = useState<number | null>(Math.abs(transaction.amount));
  const [date, setDate] = useState(transaction.date);
  const [saving, setSaving] = useState(false);
  const [askDate, setAskDate] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(false);
  }

  async function save(futureDateMeant: boolean) {
    if (!amount) return;
    // Asked only when the date was moved to a day after today in this edit.
    if (date !== transaction.date && date > todayIso() && !futureDateMeant) {
      setAskDate(true);
      return;
    }
    setAskDate(false);
    setSaving(true);
    await onSave({ description: description.trim(), amount, date });
    setSaving(false);
  }

  return (
    <div className="grid-2 mb-[17px]" data-testid="edit-transaction">
      <Card title={id.riwayat.editTitle}>
        <form onSubmit={submit}>
          <Field label={id.riwayat.editDescription} htmlFor="edit-description">
            <input
              id="edit-description"
              className="input"
              maxLength={500}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          <Field label={id.riwayat.editAmount} htmlFor="edit-amount">
            <AmountInput id="edit-amount" value={amount} onChange={setAmount} />
          </Field>
          <Field label={id.riwayat.editDate} htmlFor="edit-date">
            <input
              id="edit-date"
              type="date"
              min="1970-01-01"
              max="2999-12-31"
              className="input"
              value={date}
              onChange={(event) => {
                setDate(event.target.value || transaction.date);
                setAskDate(false);
              }}
            />
          </Field>
          {askDate ? (
            <FutureDateConfirm
              date={date}
              busy={saving}
              onYes={() => void save(true)}
              onNo={() => setAskDate(false)}
            />
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" disabled={!amount || saving || askDate}>
              {saving ? id.common.saving : id.common.save}
            </Button>
            <Button variant="ghost" onClick={onCancel}>
              {id.common.cancel}
            </Button>
          </div>
        </form>
      </Card>
      <Card title={id.riwayat.statusTitle}>
        <div className="settings-row">
          <span>{id.riwayat.statusSource}</span>
          <strong>
            {transaction.import_file_id !== null
              ? id.riwayat.sourceImport
              : id.riwayat.sourceManual}
          </strong>
        </div>
        <div className="settings-row">
          <span>{id.riwayat.statusCategorizedBy}</span>
          <strong>{id.riwayat.categorizedBy[transaction.categorized_by ?? "none"]}</strong>
        </div>
        <div className="settings-row">
          <span>{id.riwayat.col.emergency}</span>
          <Pill tone={transaction.is_emergency ? "gold" : "gray"}>
            {transaction.is_emergency ? id.riwayat.emergencyYes : id.riwayat.emergencyNo}
          </Pill>
        </div>
      </Card>
    </div>
  );
}

export default function RiwayatTransaksi() {
  const { toast } = useToast();
  const [searchText, setSearchText] = useState("");
  const [search, setSearch] = useState("");
  const [month, setMonth] = useState("");
  const [scope, setScope] = useState<Scope | "">("");
  const [category, setCategory] = useState("");
  const [account, setAccount] = useState("");
  const [offset, setOffset] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [editing, setEditing] = useState<Transaction | null>(null);
  const [suggestion, setSuggestion] = useState<RuleSuggestion | null>(null);

  // Wait for a pause in typing before asking the server.
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setSearch(searchText.trim());
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchText]);

  const categories = useLoad(() => api.categories());
  const accounts = useLoad(() => api.accounts());
  const filters = {
    month,
    scope,
    search,
    category: category ? Number(category) : null,
    account: account ? Number(account) : null,
    limit: PAGE_SIZE,
    offset,
  };
  const page = useLoad(() => api.transactions(filters), JSON.stringify(filters));

  function setFilter<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setOffset(0);
    };
  }

  async function patch(transaction: Transaction, data: TransactionUpdate) {
    setBusyId(transaction.id);
    try {
      const updated = await api.updateTransaction(transaction.id, data);
      if (page.data) {
        page.setData({
          ...page.data,
          items: page.data.items.map((item) => (item.id === updated.id ? updated : item)),
        });
      }
      setSuggestion(updated.rule_suggestion);
      toast(id.riwayat.updated);
    } catch (error) {
      toast(errorText(error), "error");
    } finally {
      setBusyId(null);
    }
  }

  async function remove(transaction: Transaction) {
    setBusyId(transaction.id);
    try {
      await api.deleteTransaction(transaction.id);
      toast(id.riwayat.deleted);
      if (editing?.id === transaction.id) setEditing(null);
      page.reload();
    } catch (error) {
      toast(errorText(error), "error");
    } finally {
      setBusyId(null);
    }
  }

  async function acceptRule(rule: RuleSuggestion) {
    try {
      const created = await api.createRule(rule);
      toast(id.riwayat.ruleCreated(created.applied_count));
      setSuggestion(null);
      page.reload();
    } catch (error) {
      toast(errorText(error), "error");
    }
  }

  const allCategories = categories.data ?? [];
  const categoryName = (categoryId: number) =>
    allCategories.find((item) => item.id === categoryId)?.name ?? "";

  return (
    <>
      <PageHeading
        eyebrow={id.riwayat.eyebrow}
        title={id.riwayat.title}
        subtitle={id.riwayat.subtitle}
        action={<ButtonLink to="/catat">{id.riwayat.add}</ButtonLink>}
      />

      {editing ? (
        <EditForm
          key={editing.id}
          transaction={editing}
          onCancel={() => setEditing(null)}
          onSave={async (data) => {
            await patch(editing, data);
            setEditing(null);
          }}
        />
      ) : null}

      {suggestion ? (
        <Callout tone="gold" className="mb-[17px]" role="status">
          <strong>{id.riwayat.ruleTitle}</strong>
          <p className="small m-0">
            {id.riwayat.ruleBody(suggestion.pattern, categoryName(suggestion.category_id))}
          </p>
          <div className="mt-2 flex gap-2">
            <Button variant="gold" size="sm" onClick={() => acceptRule(suggestion)}>
              {id.riwayat.ruleAccept}
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setSuggestion(null)}>
              {id.riwayat.ruleDismiss}
            </Button>
          </div>
        </Callout>
      ) : null}

      <Card>
        <div className="mb-[15px] flex flex-wrap gap-2">
          <input
            type="search"
            className="input"
            style={{ maxWidth: 280 }}
            aria-label={id.riwayat.searchLabel}
            placeholder={id.riwayat.searchPlaceholder}
            maxLength={100}
            value={searchText}
            onChange={(event) => setSearchText(event.target.value)}
          />
          <input
            type="month"
            className="input"
            style={{ maxWidth: 150 }}
            aria-label={id.riwayat.monthLabel}
            title={month ? undefined : id.riwayat.allMonths}
            value={month}
            onChange={(event) => setFilter(setMonth)(event.target.value)}
          />
          <select
            className="input"
            style={{ maxWidth: 150 }}
            aria-label={id.riwayat.scopeLabel}
            value={scope}
            onChange={(event) => setFilter(setScope)(event.target.value as Scope | "")}
          >
            <option value="">{id.riwayat.allScopes}</option>
            <option value="pribadi">{id.scope.pribadi}</option>
            <option value="keluarga">{id.scope.keluarga}</option>
            <option value="bisnis">{id.scope.bisnis}</option>
          </select>
          <select
            className="input"
            style={{ maxWidth: 190 }}
            aria-label={id.riwayat.categoryLabel}
            value={category}
            onChange={(event) => setFilter(setCategory)(event.target.value)}
          >
            <option value="">{id.riwayat.allCategories}</option>
            {categoryOptions(allCategories).map((option) => (
              <option key={option.id} value={option.id}>
                {option.label}
              </option>
            ))}
          </select>
          {(accounts.data ?? []).length > 0 ? (
            <select
              className="input"
              style={{ maxWidth: 160 }}
              aria-label={id.riwayat.accountLabel}
              value={account}
              onChange={(event) => setFilter(setAccount)(event.target.value)}
            >
              <option value="">{id.riwayat.allAccounts}</option>
              {(accounts.data ?? []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          ) : null}
        </div>

        <LoadState state={page}>
          {(data) => {
            const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
            const current = Math.floor(data.offset / PAGE_SIZE) + 1;
            return (
              <>
                {data.items.length === 0 ? (
                  <EmptyState
                    message={id.riwayat.empty}
                    action={<ButtonLink to="/catat">{id.riwayat.emptyCta}</ButtonLink>}
                  />
                ) : (
                  <TransactionTable
                    transactions={data.items}
                    categories={allCategories}
                    accounts={accounts.data ?? []}
                    busyId={busyId}
                    onChangeCategory={(transaction, categoryId) =>
                      patch(transaction, { category_id: categoryId })
                    }
                    onChangeScope={(transaction, next) => patch(transaction, { scope: next })}
                    onToggleEmergency={(transaction, flag) =>
                      patch(transaction, { is_emergency: flag })
                    }
                    onEdit={setEditing}
                    onDelete={remove}
                  />
                )}
                <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                  <Pill>{id.riwayat.total(data.total)}</Pill>
                  {pages > 1 ? (
                    <div className="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={current <= 1}
                        onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                      >
                        {id.riwayat.previous}
                      </Button>
                      <span className="muted small">{id.riwayat.page(current, pages)}</span>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={current >= pages}
                        onClick={() => setOffset(offset + PAGE_SIZE)}
                      >
                        {id.riwayat.nextPage}
                      </Button>
                    </div>
                  ) : null}
                  <ButtonLink to="/impor" variant="outline">
                    {id.riwayat.importCta}
                  </ButtonLink>
                </div>
              </>
            );
          }}
        </LoadState>
      </Card>
    </>
  );
}
