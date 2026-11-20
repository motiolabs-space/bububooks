import { useEffect, useState, type FormEvent } from "react";

import { errorText } from "../api/client";
import { BACKUP_URL, allocationExportUrl, api } from "../api/endpoints";
import type { Account, AccountCreate, MoodThresholds, Settings, Transaction } from "../api/types";
import { useLoad } from "../api/useLoad";
import { AccountForm } from "../components/AccountForm";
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
  Tabs,
} from "../components/ui";
import { id } from "../i18n/id";
import { downloadText, toCsv } from "../lib/csv";
import { getTheme, onThemeChange, setTheme, type Theme } from "../lib/prefs";
import { MascotImage, useMascot } from "../mascot/MascotContext";

const EXPORT_PAGE = 500;

const THEMES: ReadonlyArray<{ value: Theme; label: string }> = [
  { value: "light", label: id.pengaturan.themeLight },
  { value: "dark", label: id.pengaturan.themeDark },
];

function DisplayCard() {
  const [theme, setThemeState] = useState<Theme>(() => getTheme());
  useEffect(() => onThemeChange(setThemeState), []);
  return (
    <Card title={id.pengaturan.displayTitle}>
      <div className="settings-row" style={{ borderBottom: 0 }}>
        <strong>{id.pengaturan.theme}</strong>
        <Tabs label={id.pengaturan.theme} options={THEMES} value={theme} onChange={setTheme} />
      </div>
    </Card>
  );
}

function StrategyCard() {
  const strategy = useLoad(() => api.activeStrategy());
  return (
    <Card title={id.pengaturan.strategyTitle}>
      <div className="settings-row" style={{ borderBottom: 0 }}>
        <div>
          <span className="muted small">{id.pengaturan.strategyActive}</span>
          <div className="flex flex-wrap items-center gap-2">
            <strong>{strategy.data?.name ?? "…"}</strong>
            {strategy.data?.is_modified ? <Pill tone="gold">{id.strategi.modified}</Pill> : null}
          </div>
        </div>
        <ButtonLink to="/strategi" variant="outline">
          {id.pengaturan.strategyOpen}
        </ButtonLink>
      </div>
    </Card>
  );
}

function CategoriesCard() {
  return (
    <Card title={id.pengaturan.categoriesTitle}>
      <div className="settings-row flex-wrap" style={{ borderBottom: 0 }}>
        <span className="muted small">{id.pengaturan.categoriesHint}</span>
        <ButtonLink to="/kategori" variant="outline">
          {id.pengaturan.categoriesOpen}
        </ButtonLink>
      </div>
    </Card>
  );
}

const MOOD_FIELDS: ReadonlyArray<{ key: keyof MoodThresholds; label: string; max: number }> = [
  { key: "sedih_days", label: id.pengaturan.sedihDays, max: 365 },
  { key: "marah_days", label: id.pengaturan.marahDays, max: 365 },
  { key: "disiplin_sedih", label: id.pengaturan.disiplinSedih, max: 100 },
  { key: "disiplin_marah", label: id.pengaturan.disiplinMarah, max: 100 },
];

type MoodText = Record<keyof MoodThresholds, string>;

/** Whole numbers in range, marah after sedih: the same rules the backend checks. */
function parseThresholds(text: MoodText): MoodThresholds | null {
  const values = {} as MoodThresholds;
  for (const field of MOOD_FIELDS) {
    const raw = text[field.key].trim();
    if (!/^\d{1,3}$/.test(raw)) return null;
    values[field.key] = Number(raw);
  }
  const daysOk =
    values.sedih_days >= 1 && values.marah_days <= 365 && values.sedih_days < values.marah_days;
  const meterOk = values.disiplin_sedih <= 100 && values.disiplin_marah < values.disiplin_sedih;
  return daysOk && meterOk ? values : null;
}

function MoodForm({
  settings,
  onSaved,
}: {
  settings: Settings;
  onSaved: (next: Settings) => void;
}) {
  const { toast } = useToast();
  const [text, setText] = useState<MoodText>(() => ({
    sedih_days: String(settings.mood.sedih_days),
    marah_days: String(settings.mood.marah_days),
    disiplin_sedih: String(settings.mood.disiplin_sedih),
    disiplin_marah: String(settings.mood.disiplin_marah),
  }));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const parsed = parseThresholds(text);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!parsed) return;
    setSaving(true);
    setError(null);
    try {
      onSaved(await api.updateSettings({ mood: parsed }));
      toast(id.pengaturan.moodSaved);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <p className="muted small mt-0">{id.pengaturan.moodHint}</p>
      <div className="grid grid-cols-1 gap-x-3 xs:grid-cols-2">
        {MOOD_FIELDS.map((field) => (
          <Field key={field.key} label={field.label} htmlFor={`mood-${field.key}`}>
            <input
              id={`mood-${field.key}`}
              className="input"
              inputMode="numeric"
              maxLength={3}
              value={text[field.key]}
              onChange={(event) => setText({ ...text, [field.key]: event.target.value })}
            />
          </Field>
        ))}
      </div>
      {!parsed ? (
        <Callout tone="gold" className="small mb-3" role="alert">
          {id.pengaturan.moodInvalid}
        </Callout>
      ) : null}
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <Button type="submit" disabled={!parsed || saving}>
        {saving ? id.common.saving : id.common.save}
      </Button>
    </form>
  );
}

function AiCard({ settings }: { settings: Settings }) {
  const { provider, model, enabled } = settings.ai;
  const label =
    id.pengaturan.aiProvider[provider as keyof typeof id.pengaturan.aiProvider] ?? provider;
  return (
    <Card title={id.pengaturan.aiTitle}>
      <div className="settings-row" data-testid="ai-provider">
        <strong>{label}</strong>
        <Pill tone={enabled ? "green" : "gray"}>
          {enabled ? id.pengaturan.aiOn : id.pengaturan.aiOff}
        </Pill>
      </div>
      <div className="settings-row">
        <span className="muted">{id.pengaturan.aiModel}</span>
        <code>{model || id.pengaturan.aiModelNone}</code>
      </div>
      <p className="muted small mb-0">{id.pengaturan.aiHint}</p>
    </Card>
  );
}

function MascotCard({ onChanged }: { onChanged: (next: Settings) => void }) {
  const { toast } = useToast();
  const mascot = useMascot();
  const packs = useLoad(() => api.mascots());
  const [busy, setBusy] = useState(false);

  async function use(packId: string, name: string) {
    setBusy(true);
    try {
      onChanged(await api.updateSettings({ mascot_pack: packId }));
      packs.reload();
      mascot.reload();
      toast(id.pengaturan.mascotChanged(name));
    } catch (reason) {
      toast(errorText(reason), "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={id.pengaturan.mascotTitle}>
      <LoadState state={packs}>
        {(list) => (
          <>
            {list.packs.map((pack) => (
              <div key={pack.id} className="settings-row" data-testid={`pack-${pack.id}`}>
                <div className="flex items-center gap-3">
                  <MascotImage
                    src={pack.assets.avatar ?? pack.assets.senang}
                    className="h-[52px] w-[52px] shrink-0 rounded-full object-cover"
                  />
                  <div>
                    <strong>{pack.name}</strong>
                    <div className="muted small">
                      {id.pengaturan.mascotBy(pack.author, pack.version)}
                    </div>
                    {pack.description ? <div className="small">{pack.description}</div> : null}
                  </div>
                </div>
                {pack.active ? (
                  <Pill>{id.pengaturan.mascotActive}</Pill>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={busy}
                    onClick={() => use(pack.id, pack.name)}
                  >
                    {id.pengaturan.mascotUse}
                  </Button>
                )}
              </div>
            ))}
            <p className="muted small mb-0">{id.pengaturan.mascotHint}</p>
          </>
        )}
      </LoadState>
    </Card>
  );
}

/** Reads every transaction page by page and builds the CSV in the browser. */
async function buildTransactionCsv(): Promise<{ csv: string; count: number }> {
  const [accounts, categories] = await Promise.all([api.accounts(), api.categories()]);
  const accountName = new Map(accounts.map((account) => [account.id, account.name]));
  const categoryName = new Map(categories.map((category) => [category.id, category.name]));
  const rows: Transaction[] = [];
  for (;;) {
    const page = await api.transactions({ limit: EXPORT_PAGE, offset: rows.length });
    rows.push(...page.items);
    if (page.items.length === 0 || rows.length >= page.total) break;
  }
  const csv = toCsv(
    id.pengaturan.csvHeader,
    rows.map((row) => [
      row.date,
      id.txType[row.type],
      row.amount,
      row.description,
      row.category_id === null ? "" : (categoryName.get(row.category_id) ?? ""),
      id.scope[row.scope],
      row.is_emergency ? id.common.yes : id.common.no,
      row.account_id === null ? "" : (accountName.get(row.account_id) ?? ""),
    ]),
  );
  return { csv, count: rows.length };
}

function DataCard({ settings }: { settings: Settings }) {
  const { toast } = useToast();
  const [exporting, setExporting] = useState(false);

  async function exportTransactions() {
    setExporting(true);
    try {
      const { csv, count } = await buildTransactionCsv();
      if (count === 0) {
        toast(id.pengaturan.exportEmpty);
      } else {
        downloadText(id.pengaturan.exportFile, csv);
        toast(id.pengaturan.exportDone(count));
      }
    } catch (reason) {
      toast(errorText(reason), "error");
    } finally {
      setExporting(false);
    }
  }

  return (
    <>
      <Card title={id.pengaturan.dataTitle}>
        <div className="settings-row" style={{ borderBottom: 0 }}>
          <code className="break-all" data-testid="data-dir">
            {settings.data_dir}
          </code>
          <Pill tone="blue">{id.pengaturan.port(settings.port)}</Pill>
        </div>
        <p className="muted small mb-0">{id.pengaturan.dataHint}</p>
      </Card>
      <Card title={id.pengaturan.exportTitle}>
        <div className="flex flex-wrap gap-2">
          <Button disabled={exporting} onClick={exportTransactions}>
            {exporting ? id.pengaturan.exporting : id.pengaturan.exportTransactions}
          </Button>
          <a className="btn outline" href={allocationExportUrl()} download>
            {id.pengaturan.exportAllocations}
          </a>
          <a className="btn outline" href={BACKUP_URL} download>
            {id.pengaturan.backupDownload}
          </a>
        </div>
        <Callout tone="gold" className="small mt-3" role="note">
          {id.pengaturan.backupHint}
        </Callout>
      </Card>
    </>
  );
}

/** One account: its name and type, with rename and delete (asked once more) in the row. */
function AccountRow({ account, onChanged }: { account: Account; onChanged: () => void }) {
  const { toast } = useToast();
  const [mode, setMode] = useState<"view" | "rename" | "delete">("view");
  const [name, setName] = useState(account.name);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(work: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    try {
      await work();
      toast(done);
      setMode("view");
      onChanged();
    } catch (reason) {
      // As the backend wrote it, for example that an account with transactions stays.
      setError(errorText(reason));
    } finally {
      setBusy(false);
    }
  }

  function rename(event: FormEvent) {
    event.preventDefault();
    const next = name.trim();
    if (!next) return;
    void run(() => api.updateAccount(account.id, { name: next }), id.pengaturan.accountRenamed);
  }

  function back() {
    setMode("view");
    setName(account.name);
    setError(null);
  }

  return (
    <div
      className="settings-row flex-wrap"
      style={{ padding: "10px 0" }}
      data-testid={`account-${account.id}`}
    >
      {mode === "rename" ? (
        <form className="flex min-w-0 flex-1 flex-wrap items-center gap-2" onSubmit={rename}>
          <input
            className="input compact min-w-0 flex-1"
            aria-label={id.pengaturan.accountRenameLabel(account.name)}
            maxLength={120}
            autoFocus
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Button type="submit" size="sm" disabled={busy || !name.trim()}>
            {id.common.save}
          </Button>
          <Button variant="ghost" size="sm" onClick={back}>
            {id.common.cancel}
          </Button>
        </form>
      ) : (
        <>
          <div className="min-w-0">
            <strong className="break-words">{account.name}</strong>
            {account.institution ? <div className="muted small">{account.institution}</div> : null}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone="gray">{id.accountType[account.type]}</Pill>
            {mode === "view" ? (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={id.pengaturan.accountRenameAria(account.name)}
                  onClick={() => {
                    setName(account.name);
                    setError(null);
                    setMode("rename");
                  }}
                >
                  {id.pengaturan.accountRename}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  aria-label={id.pengaturan.accountDeleteAria(account.name)}
                  onClick={() => {
                    setError(null);
                    setMode("delete");
                  }}
                >
                  {id.common.delete}
                </Button>
              </>
            ) : null}
          </div>
        </>
      )}
      {mode === "delete" ? (
        <div className="flex w-full flex-wrap items-center gap-2" role="group">
          <span className="small">{id.pengaturan.accountDeleteAsk(account.name)}</span>
          <Button
            variant="danger"
            size="sm"
            disabled={busy}
            onClick={() =>
              void run(
                () => api.deleteAccount(account.id),
                id.pengaturan.accountDeleted(account.name),
              )
            }
          >
            {id.pengaturan.accountDeleteYes}
          </Button>
          <Button variant="ghost" size="sm" onClick={back}>
            {id.common.cancel}
          </Button>
        </div>
      ) : null}
      {error ? (
        <Callout tone="rose" className="small w-full" role="alert">
          {error}
        </Callout>
      ) : null}
    </div>
  );
}

function AccountsCard() {
  const { toast } = useToast();
  const accounts = useLoad(() => api.accounts());
  const [formKey, setFormKey] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function add(data: AccountCreate) {
    setSaving(true);
    setError(null);
    try {
      await api.createAccount(data);
      toast(id.pengaturan.accountAdded);
      setFormKey((key) => key + 1);
      accounts.reload();
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card title={id.pengaturan.accountsTitle}>
      <LoadState state={accounts}>
        {(list) =>
          list.length === 0 ? (
            <p className="muted small mt-0">{id.pengaturan.accountsEmpty}</p>
          ) : (
            <div className="mb-3">
              {list.map((account) => (
                <AccountRow key={account.id} account={account} onChanged={accounts.reload} />
              ))}
            </div>
          )
        }
      </LoadState>
      <AccountForm key={formKey} onSubmit={add} saving={saving} error={error} />
    </Card>
  );
}

/** PRD F8. What `.env` decides (AI provider, data folder, port) is shown, not edited. */
export default function Pengaturan() {
  const settings = useLoad(() => api.settings());
  const health = useLoad(() => api.health());

  return (
    <>
      <PageHeading
        eyebrow={id.pengaturan.eyebrow}
        title={id.pengaturan.title}
        subtitle={id.pengaturan.subtitle}
      />
      <div className="grid-2">
        <DisplayCard />
        <StrategyCard />
        <CategoriesCard />
        <LoadState state={settings}>
          {(data) => (
            <>
              <Card title={id.pengaturan.moodTitle}>
                <MoodForm settings={data} onSaved={settings.setData} />
              </Card>
              <MascotCard onChanged={settings.setData} />
              <AiCard settings={data} />
              <DataCard settings={data} />
            </>
          )}
        </LoadState>
        <AccountsCard />
      </div>
      {health.data ? (
        <p className="footnote">{id.pengaturan.version(health.data.version)}</p>
      ) : null}
    </>
  );
}
