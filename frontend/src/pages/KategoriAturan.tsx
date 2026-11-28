import { useMemo, useState, type FormEvent } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { Category, CategoryKind, Fund, Rule, Scope } from "../api/types";
import { useLoad } from "../api/useLoad";
import { useToast } from "../components/Toast";
import {
  Button,
  ButtonLink,
  Callout,
  Card,
  Field,
  LoadState,
  PageHeading,
  Pill,
  Swatch,
  Tabs,
} from "../components/ui";
import { id } from "../i18n/id";
import { useSay } from "../mascot/MascotContext";
import { categoryOptions } from "../lib/options";

const text = id.kategori;
const SCOPES: Scope[] = ["pribadi", "keluarga", "bisnis"];
const KINDS: ReadonlyArray<{ value: CategoryKind; label: string }> = [
  { value: "expense", label: text.kind.expense },
  { value: "income", label: text.kind.income },
  { value: "transfer", label: text.kind.transfer },
];
const PATTERN_TYPES: ReadonlyArray<{ value: "text" | "regex"; label: string }> = [
  { value: "text", label: text.rules.typeText },
  { value: "regex", label: text.rules.typeRegex },
];

/** A whole number from -1000 to 1000, the range the backend accepts. */
function parsePriority(raw: string): number | null {
  const trimmed = raw.trim();
  if (!/^-?\d{1,4}$/.test(trimmed)) return null;
  const value = Number(trimmed);
  return value >= -1000 && value <= 1000 ? value : null;
}

function fundLabel(fund: Fund): string {
  return `${fund.icon ? `${fund.icon} ` : ""}${fund.name}`;
}

// --- Rules ----------------------------------------------------------------------------

function RuleForm({ categories, onAdded }: { categories: Category[]; onAdded: () => void }) {
  const say = useSay();
  const { toast } = useToast();
  const [pattern, setPattern] = useState("");
  const [type, setType] = useState<"text" | "regex">("text");
  const [categoryId, setCategoryId] = useState("");
  const [scope, setScope] = useState<Scope | "">("");
  const [priorityText, setPriorityText] = useState("0");
  const [applyExisting, setApplyExisting] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const groups = useMemo(
    () =>
      KINDS.map((kind) => ({ ...kind, options: categoryOptions(categories, kind.value) })).filter(
        (group) => group.options.length > 0,
      ),
    [categories],
  );
  const priority = parsePriority(priorityText);
  const ready = pattern.trim().length >= 2 && categoryId !== "" && priority !== null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || priority === null) return;
    setSaving(true);
    setError(null);
    try {
      const created = await api.addRule({
        pattern: pattern.trim(),
        is_regex: type === "regex",
        category_id: Number(categoryId),
        scope: scope === "" ? null : scope,
        priority,
        apply_to_existing: applyExisting,
      });
      toast(say(text.rules.added(created.applied_count)));
      setPattern("");
      setPriorityText("0");
      onAdded();
    } catch (reason) {
      // The backend explains what is wrong (a risky regex, a pattern that exists).
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={text.rules.addTitle}>
      <h4 className="mb-2 mt-4">{text.rules.addTitle}</h4>
      <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
        <Field
          label={text.rules.patternLabel}
          htmlFor="rule-pattern"
          hint={type === "regex" ? text.rules.patternHintRegex : text.rules.patternHintText}
        >
          <input
            id="rule-pattern"
            className="input"
            maxLength={255}
            autoComplete="off"
            spellCheck={false}
            placeholder={
              type === "regex"
                ? text.rules.patternPlaceholderRegex
                : text.rules.patternPlaceholderText
            }
            value={pattern}
            onChange={(event) => setPattern(event.target.value)}
          />
        </Field>
        <Field label={text.rules.typeLabel}>
          <Tabs
            label={text.rules.typeLabel}
            options={PATTERN_TYPES}
            value={type}
            onChange={setType}
          />
        </Field>
        <Field label={text.rules.categoryLabel} htmlFor="rule-category">
          <select
            id="rule-category"
            className="input"
            value={categoryId}
            onChange={(event) => setCategoryId(event.target.value)}
          >
            <option value="">{text.rules.categoryPick}</option>
            {groups.map((group) => (
              <optgroup key={group.value} label={group.label}>
                {group.options.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
        </Field>
        <Field label={text.rules.scopeLabel} htmlFor="rule-scope">
          <select
            id="rule-scope"
            className="input"
            value={scope}
            onChange={(event) => setScope(event.target.value as Scope | "")}
          >
            <option value="">{text.rules.scopeKeep}</option>
            {SCOPES.map((value) => (
              <option key={value} value={value}>
                {id.scope[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label={text.rules.priorityLabel} htmlFor="rule-priority">
          <input
            id="rule-priority"
            className="input"
            inputMode="numeric"
            maxLength={5}
            value={priorityText}
            onChange={(event) => setPriorityText(event.target.value)}
          />
        </Field>
        <Field label={text.rules.applyExisting} htmlFor="rule-apply" hint={text.rules.applyHint}>
          <label className="check small">
            <input
              id="rule-apply"
              type="checkbox"
              checked={applyExisting}
              onChange={(event) => setApplyExisting(event.target.checked)}
            />
            {id.common.yes}
          </label>
        </Field>
      </div>
      {priority === null ? (
        <Callout tone="gold" className="small mb-3" role="alert">
          {text.rules.priorityInvalid}
        </Callout>
      ) : null}
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <Button type="submit" disabled={!ready || saving}>
        {saving ? id.common.saving : text.rules.add}
      </Button>
    </form>
  );
}

function RuleTable({
  rules,
  categories,
  onDeleted,
}: {
  rules: Rule[];
  categories: Category[];
  onDeleted: () => void;
}) {
  const { toast } = useToast();
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const categoryNames = useMemo(
    () => new Map(categoryOptions(categories).map((option) => [option.id, option.label])),
    [categories],
  );

  async function remove(rule: Rule) {
    setBusyId(rule.id);
    try {
      await api.deleteRule(rule.id);
      toast(text.rules.deleted);
      onDeleted();
    } catch (reason) {
      toast(errorText(reason), "error");
    } finally {
      setBusyId(null);
      setConfirmId(null);
    }
  }

  if (rules.length === 0) {
    return <p className="muted small">{text.rules.empty}</p>;
  }
  return (
    <div className="table-wrap">
      <table aria-label={text.rules.listLabel}>
        <thead>
          <tr>
            <th scope="col">{text.rules.pattern}</th>
            <th scope="col">{text.rules.type}</th>
            <th scope="col">{text.rules.category}</th>
            <th scope="col">{text.rules.scope}</th>
            <th scope="col">{text.rules.priority}</th>
            <th scope="col">{text.rules.actions}</th>
          </tr>
        </thead>
        <tbody>
          {rules.map((rule) => (
            <tr key={rule.id} data-testid={`rule-${rule.id}`}>
              <td>
                <code className="break-all">{rule.pattern}</code>
              </td>
              <td>
                <Pill tone={rule.is_regex ? "blue" : "gray"}>
                  {rule.is_regex ? text.rules.typeRegex : text.rules.typeText}
                </Pill>
              </td>
              <td>{categoryNames.get(rule.category_id) ?? text.rules.categoryGone}</td>
              <td>{rule.scope ? id.scope[rule.scope] : text.rules.scopeKeep}</td>
              <td>{rule.priority}</td>
              <td>
                {confirmId === rule.id ? (
                  <div className="flex flex-wrap items-center gap-2" role="group">
                    <span className="small">{text.rules.deleteAsk}</span>
                    <Button
                      variant="danger"
                      size="sm"
                      disabled={busyId === rule.id}
                      onClick={() => remove(rule)}
                    >
                      {text.rules.deleteYes}
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => setConfirmId(null)}>
                      {id.common.cancel}
                    </Button>
                  </div>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    aria-label={text.rules.deleteAria(rule.pattern)}
                    onClick={() => setConfirmId(rule.id)}
                  >
                    {text.rules.delete}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// --- Categories -----------------------------------------------------------------------

interface CategoryRowProps {
  category: Category;
  funds: Fund[];
  child?: boolean;
  onChanged: () => void;
}

function CategoryRow({ category, funds, child, onChanged }: CategoryRowProps) {
  const { toast } = useToast();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const [name, setName] = useState(category.name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const knownFund = funds.some((fund) => fund.key === category.fund_key);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setError(null);
    try {
      toast(await action());
      setMode("view");
      onChanged();
    } catch (reason) {
      // Shown as the backend wrote it, for example why a category cannot be deleted.
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  function changeFund(fundKey: string) {
    const fund = funds.find((item) => item.key === fundKey);
    void run(async () => {
      await api.updateCategory(category.id, { fund_key: fundKey });
      return text.categories.fundChanged(category.name, fund?.name ?? fundKey);
    });
  }

  function rename(event: FormEvent) {
    event.preventDefault();
    const next = name.trim();
    if (!next) return;
    void run(async () => {
      await api.updateCategory(category.id, { name: next });
      return text.categories.renamed;
    });
  }

  function remove() {
    void run(async () => {
      await api.deleteCategory(category.id);
      return text.categories.deleted(category.name);
    });
  }

  return (
    <li className={`category-row ${child ? "child" : ""}`} data-testid={`category-${category.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {mode === "rename" ? (
          <form className="flex min-w-0 flex-1 flex-wrap items-center gap-2" onSubmit={rename}>
            <input
              className="input compact min-w-0 flex-1"
              aria-label={text.categories.renameLabel(category.name)}
              maxLength={80}
              autoFocus
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Button type="submit" size="sm" disabled={busy || !name.trim()}>
              {id.common.save}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setMode("view");
                setName(category.name);
                setError(null);
              }}
            >
              {id.common.cancel}
            </Button>
          </form>
        ) : (
          <strong className="min-w-0 break-words">
            {category.icon ? <span aria-hidden="true">{category.icon} </span> : null}
            {category.name}
          </strong>
        )}
        <div className="flex flex-wrap items-center gap-2">
          {category.kind === "expense" ? (
            <span className="flex items-center gap-2">
              <Swatch color={funds.find((fund) => fund.key === category.fund_key)?.color} />
              <select
                className="input compact category-fund"
                aria-label={text.categories.fundAria(category.name)}
                disabled={busy}
                value={category.fund_key ?? ""}
                onChange={(event) => changeFund(event.target.value)}
              >
                {knownFund ? null : (
                  <option value={category.fund_key ?? ""} disabled>
                    {category.fund_key ?? text.categories.fundPick}
                  </option>
                )}
                {funds.map((fund) => (
                  <option key={fund.key} value={fund.key}>
                    {fundLabel(fund)}
                  </option>
                ))}
              </select>
            </span>
          ) : null}
          {mode === "view" ? (
            <>
              <Button
                variant="outline"
                size="sm"
                aria-label={text.categories.renameAria(category.name)}
                onClick={() => {
                  setName(category.name);
                  setError(null);
                  setMode("rename");
                }}
              >
                {text.categories.rename}
              </Button>
              <Button
                variant="outline"
                size="sm"
                aria-label={text.categories.deleteAria(category.name)}
                onClick={() => {
                  setError(null);
                  setMode("delete");
                }}
              >
                {text.categories.delete}
              </Button>
            </>
          ) : null}
        </div>
      </div>
      {mode === "delete" ? (
        <div className="mt-2 flex flex-wrap items-center gap-2" role="group">
          <span className="small">{text.categories.deleteAsk(category.name)}</span>
          <Button variant="danger" size="sm" disabled={busy} onClick={remove}>
            {text.categories.deleteYes}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setMode("view");
              setError(null);
            }}
          >
            {id.common.cancel}
          </Button>
        </div>
      ) : null}
      {error ? (
        <Callout tone="rose" className="small mt-2" role="alert">
          {error}
        </Callout>
      ) : null}
    </li>
  );
}

function CategoryForm({
  kind,
  parents,
  funds,
  onAdded,
}: {
  kind: CategoryKind;
  parents: Category[];
  funds: Fund[];
  onAdded: () => void;
}) {
  const { toast } = useToast();
  const [name, setName] = useState("");
  const [parentId, setParentId] = useState("");
  const [fundKey, setFundKey] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const needsFund = kind === "expense";
  // A subcategory may follow its parent; a main expense category needs its own Pos Dana.
  const ready = name.trim().length > 0 && (!needsFund || parentId !== "" || fundKey !== "");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setSaving(true);
    setError(null);
    const created = name.trim();
    try {
      await api.createCategory({
        name: created,
        kind,
        ...(parentId ? { parent_id: Number(parentId) } : {}),
        ...(needsFund && fundKey ? { fund_key: fundKey } : {}),
      });
      toast(text.categories.added(created));
      setName("");
      onAdded();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate aria-label={text.categories.addTitle}>
      <h4 className="mb-2 mt-4">{text.categories.addTitle}</h4>
      <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
        <Field label={text.categories.nameLabel} htmlFor="category-name">
          <input
            id="category-name"
            className="input"
            maxLength={80}
            autoComplete="off"
            placeholder={text.categories.namePlaceholder}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <Field label={text.categories.parentLabel} htmlFor="category-parent">
          <select
            id="category-parent"
            className="input"
            value={parentId}
            onChange={(event) => setParentId(event.target.value)}
          >
            <option value="">{text.categories.parentNone}</option>
            {parents.map((parent) => (
              <option key={parent.id} value={parent.id}>
                {parent.name}
              </option>
            ))}
          </select>
        </Field>
        {needsFund ? (
          <Field label={text.categories.fundLabel} htmlFor="category-fund">
            <select
              id="category-fund"
              className="input"
              value={fundKey}
              onChange={(event) => setFundKey(event.target.value)}
            >
              <option value="">
                {parentId ? text.categories.fundFollow : text.categories.fundPick}
              </option>
              {funds.map((fund) => (
                <option key={fund.key} value={fund.key}>
                  {fundLabel(fund)}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
      </div>
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <Button type="submit" disabled={!ready || saving}>
        {saving ? id.common.saving : text.categories.add}
      </Button>
    </form>
  );
}

function CategoryList({
  categories,
  funds,
  onChanged,
}: {
  categories: Category[];
  funds: Fund[];
  onChanged: () => void;
}) {
  const [kind, setKind] = useState<CategoryKind>("expense");
  const ofKind = categories.filter((category) => category.kind === kind);
  const ids = new Set(ofKind.map((category) => category.id));
  const parents = ofKind.filter(
    (category) => category.parent_id === null || !ids.has(category.parent_id),
  );

  return (
    <>
      <Tabs label={text.categories.kindLabel} options={KINDS} value={kind} onChange={setKind} />
      {kind === "expense" ? (
        <p className="muted small mb-0 mt-3">{text.categories.fundHint}</p>
      ) : null}
      {parents.length === 0 ? (
        <p className="muted small">{text.categories.empty}</p>
      ) : (
        <ul className="category-list" aria-label={text.kind[kind]}>
          {parents.map((parent) => (
            <li key={parent.id} className="category-group">
              <ul>
                <CategoryRow category={parent} funds={funds} onChanged={onChanged} />
                {ofKind
                  .filter((category) => category.parent_id === parent.id)
                  .map((child) => (
                    <CategoryRow
                      key={child.id}
                      category={child}
                      funds={funds}
                      child
                      onChanged={onChanged}
                    />
                  ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      {/* A new form per kind: its parent and Pos Dana choices belong to that kind. */}
      <CategoryForm key={kind} kind={kind} parents={parents} funds={funds} onAdded={onChanged} />
    </>
  );
}

/**
 * Rules and categories in one place (review finding Phase 6 M3): which pattern leads to
 * which category, and which Pos Dana each expense category draws from (PRD F2 rule 3).
 */
export default function KategoriAturan() {
  const say = useSay();
  const categories = useLoad(() => api.categories());
  const rules = useLoad(() => api.rules());
  const strategy = useLoad(() => api.activeStrategy());

  return (
    <>
      <PageHeading
        eyebrow={text.eyebrow}
        title={text.title}
        subtitle={say(text.subtitle)}
        action={
          <ButtonLink to="/pengaturan" variant="outline" size="sm">
            {id.nav.settingsShort}
          </ButtonLink>
        }
      />
      <LoadState state={categories}>
        {(categoryList) => (
          <div className="grid grid-cols-1 gap-[17px]">
            <Card title={text.rules.title}>
              <p className="muted small mt-0">{say(text.rules.hint)}</p>
              <LoadState state={rules}>
                {(ruleList) => (
                  <RuleTable rules={ruleList} categories={categoryList} onDeleted={rules.reload} />
                )}
              </LoadState>
              <RuleForm categories={categoryList} onAdded={rules.reload} />
            </Card>
            <Card title={text.categories.title}>
              <p className="muted small mt-0">{text.categories.hint}</p>
              <LoadState state={strategy}>
                {(active) => (
                  <CategoryList
                    categories={categoryList}
                    funds={active.funds}
                    onChanged={() => {
                      categories.reload();
                      // A rule shows the name of its category.
                      rules.reload();
                    }}
                  />
                )}
              </LoadState>
            </Card>
          </div>
        )}
      </LoadState>
    </>
  );
}
