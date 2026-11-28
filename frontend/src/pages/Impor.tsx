import { useRef, useState, type DragEvent, type FormEvent } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type {
  Account,
  ColumnMapping,
  ImportFile,
  ImportUploadResult,
  MappingPreview,
} from "../api/types";
import { useLoad } from "../api/useLoad";
import { useToast } from "../components/Toast";
import {
  Button,
  ButtonLink,
  Callout,
  Card,
  EmptyState,
  Field,
  Kpi,
  LoadState,
  PageHeading,
  Pill,
} from "../components/ui";
import { id } from "../i18n/id";
import { formatTimestamp } from "../lib/dates";
import { MascotImage, useSay } from "../mascot/MascotContext";

const ACCEPT = ".csv,.xlsx,.xls,.pdf";
/** How many rows from the top the header-row select always offers. */
const HEADER_ROW_CHOICES = 10;

const STATUS_TONE = { processed: "green", pending: "gold", failed: "rose" } as const;

type Mode = "single" | "pair";

/**
 * Why rows of a file were left out, one line per reason. The parser tells an unreadable
 * date from a missing amount; a count it gave no reason for (a PDF, an import made
 * before the reasons were kept) gets the general line.
 */
function skippedLines(file: ImportFile): string[] {
  const dates = file.skipped_date_count ?? 0;
  const amounts = file.skipped_amount_count ?? 0;
  const rest = Math.max(file.skipped_count - dates - amounts, 0);
  const future = file.future_count ?? 0;
  const lines: string[] = [];
  if (dates > 0) lines.push(id.impor.skippedDate(dates));
  if (amounts > 0) lines.push(id.impor.skippedAmount(amounts));
  if (rest > 0) lines.push(id.impor.resultSkipped(rest));
  if (future > 0) lines.push(id.impor.resultFuture(future));
  return lines;
}

/** The word shown for the internal parser name; an unknown one shows nothing. */
function sourceLabel(sourceType: string): string | null {
  const labels: Record<string, string> = id.impor.sourceType;
  return labels[sourceType] ?? null;
}

function numberOrNull(value: string): number | null {
  return value === "" ? null : Number(value);
}

/** Column mapping confirmation for a file whose columns could not be guessed safely. */
function MappingForm({
  file,
  preview,
  accounts,
  onDone,
  onCancel,
}: {
  file: ImportFile;
  preview: MappingPreview;
  accounts: Account[];
  onDone: (result: ImportFile) => void;
  onCancel: () => void;
}) {
  const say = useSay();
  const guess = preview.mapping;
  const [headerRow, setHeaderRow] = useState(
    guess?.header_row === null || guess?.header_row === undefined ? "" : String(guess.header_row),
  );
  const [dateColumn, setDateColumn] = useState(String(guess?.date_column ?? 0));
  const [descriptionColumn, setDescriptionColumn] = useState(
    String(guess?.description_column ?? Math.min(1, preview.columns.length - 1)),
  );
  const [mode, setMode] = useState<Mode>(guess && guess.amount_column === null ? "pair" : "single");
  const [amountColumn, setAmountColumn] = useState(
    String(guess?.amount_column ?? Math.min(2, preview.columns.length - 1)),
  );
  const [debitColumn, setDebitColumn] = useState(
    guess?.debit_column === null || guess?.debit_column === undefined
      ? ""
      : String(guess.debit_column),
  );
  const [creditColumn, setCreditColumn] = useState(
    guess?.credit_column === null || guess?.credit_column === undefined
      ? ""
      : String(guess.credit_column),
  );
  const [directionColumn, setDirectionColumn] = useState(
    guess?.direction_column === null || guess?.direction_column === undefined
      ? ""
      : String(guess.direction_column),
  );
  const [dayFirst, setDayFirst] = useState(guess?.day_first ?? true);
  const [negate, setNegate] = useState(guess?.negate_amount ?? false);
  const [remember, setRemember] = useState(true);
  const [accountId, setAccountId] = useState(file.account_id ? String(file.account_id) : "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Rows 1 to 10, plus the guessed row when it lies further down: without its own
  // option the select would show "no header" while the guess is still sent.
  const headerRows = Array.from({ length: HEADER_ROW_CHOICES }, (_, index) => index);
  const guessedRow = guess?.header_row;
  if (typeof guessedRow === "number" && guessedRow >= HEADER_ROW_CHOICES) {
    headerRows.push(guessedRow);
  }

  const columns = preview.columns.map((name, index) => ({
    value: String(index),
    label: id.impor.mapping.column(index + 1, name),
  }));

  function columnSelect(
    fieldId: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    optional = false,
  ) {
    return (
      <Field label={label} htmlFor={fieldId}>
        <select
          id={fieldId}
          className="input"
          value={value}
          onChange={(event) => onChange(event.target.value)}
        >
          {optional ? <option value="">{id.impor.mapping.noColumn}</option> : null}
          {columns.map((column) => (
            <option key={column.value} value={column.value}>
              {column.label}
            </option>
          ))}
        </select>
      </Field>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    // The backend refuses a mapping without any amount column; say so here first.
    if (
      mode === "pair" &&
      numberOrNull(debitColumn) === null &&
      numberOrNull(creditColumn) === null
    ) {
      setError(id.impor.mapping.pairRequired);
      return;
    }
    const mapping: ColumnMapping = {
      header_row: numberOrNull(headerRow),
      date_column: Number(dateColumn),
      description_column: Number(descriptionColumn),
      amount_column: mode === "single" ? Number(amountColumn) : null,
      debit_column: mode === "pair" ? numberOrNull(debitColumn) : null,
      credit_column: mode === "pair" ? numberOrNull(creditColumn) : null,
      direction_column: numberOrNull(directionColumn),
      day_first: dayFirst,
      negate_amount: negate,
    };
    setSaving(true);
    setError(null);
    try {
      const result = await api.confirmMapping(file.id, {
        mapping,
        account_id: accountId ? Number(accountId) : null,
        remember,
      });
      onDone(result);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Card className="mt-[17px]" title={id.impor.mapping.title(file.filename)}>
      <p className="muted small mt-0">
        {id.impor.mapping.subtitle}{" "}
        {say(id.impor.mapping.confidence(Math.round(preview.confidence * 100)))}
      </p>
      {preview.mixed_date_order ? (
        <div data-testid="mixed-dates">
          <Callout tone="gold" className="small mb-3" role="note">
            {id.impor.mapping.mixedDates}
          </Callout>
        </div>
      ) : null}
      <form onSubmit={submit}>
        <div className="grid-3">
          <Field label={id.impor.mapping.headerRow} htmlFor="map-header">
            <select
              id="map-header"
              className="input"
              value={headerRow}
              onChange={(event) => setHeaderRow(event.target.value)}
            >
              <option value="">{id.impor.mapping.noHeader}</option>
              {headerRows.map((index) => (
                <option key={index} value={index}>
                  {id.impor.mapping.row(index + 1)}
                </option>
              ))}
            </select>
          </Field>
          {columnSelect("map-date", id.impor.mapping.date, dateColumn, setDateColumn)}
          {columnSelect(
            "map-description",
            id.impor.mapping.description,
            descriptionColumn,
            setDescriptionColumn,
          )}
          <Field label={id.impor.mapping.amountMode} htmlFor="map-mode">
            <select
              id="map-mode"
              className="input"
              value={mode}
              onChange={(event) => setMode(event.target.value === "pair" ? "pair" : "single")}
            >
              <option value="single">{id.impor.mapping.modeSingle}</option>
              <option value="pair">{id.impor.mapping.modePair}</option>
            </select>
          </Field>
          {mode === "single" ? (
            columnSelect("map-amount", id.impor.mapping.amount, amountColumn, setAmountColumn)
          ) : (
            <>
              {columnSelect("map-debit", id.impor.mapping.debit, debitColumn, setDebitColumn, true)}
              {columnSelect(
                "map-credit",
                id.impor.mapping.credit,
                creditColumn,
                setCreditColumn,
                true,
              )}
            </>
          )}
          {columnSelect(
            "map-direction",
            id.impor.mapping.direction,
            directionColumn,
            setDirectionColumn,
            true,
          )}
          <Field label={id.impor.account} htmlFor="map-account">
            <select
              id="map-account"
              className="input"
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
            >
              <option value="">{id.impor.accountNone}</option>
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </Field>
        </div>
        <div className="mb-3 flex flex-col gap-2">
          <label className="check small">
            <input
              type="checkbox"
              checked={dayFirst}
              onChange={(event) => setDayFirst(event.target.checked)}
            />
            {id.impor.mapping.dayFirst}
          </label>
          <label className="check small">
            <input
              type="checkbox"
              checked={negate}
              onChange={(event) => setNegate(event.target.checked)}
            />
            {id.impor.mapping.negate}
          </label>
          <label className="check small">
            <input
              type="checkbox"
              checked={remember}
              onChange={(event) => setRemember(event.target.checked)}
            />
            {id.impor.mapping.remember}
          </label>
        </div>

        <h4>{id.impor.mapping.preview}</h4>
        <div className="table-wrap mb-3">
          <table>
            <thead>
              <tr>
                {preview.columns.map((name, index) => (
                  <th key={index} scope="col">
                    {id.impor.mapping.column(index + 1, name)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {preview.rows.map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {preview.columns.map((_, index) => (
                    <td key={index}>{row[index] ?? ""}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {error ? (
          <Callout tone="rose" className="small mb-3" role="alert">
            {error}
          </Callout>
        ) : null}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={saving}>
            {saving ? id.common.saving : id.impor.mapping.confirm}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            {id.common.cancel}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function ResultNote({ result, mixedDates }: { result: ImportUploadResult; mixedDates: boolean }) {
  const say = useSay();
  if (result.duplicate) {
    return <Callout tone="blue">{id.impor.resultDuplicateFile}</Callout>;
  }
  if (result.status === "failed") {
    return (
      <Callout tone="rose" role="alert">
        <strong>{id.impor.resultFailed}</strong>
        {result.error ? <p className="small m-0">{result.error}</p> : null}
      </Callout>
    );
  }
  if (result.status === "pending") {
    return (
      <Callout tone="gold">
        {mixedDates ? id.impor.resultPendingMixedDates : say(id.impor.resultPending)}
      </Callout>
    );
  }
  return (
    <Callout role="status">
      <div className="grid-3 keep-3 mb-3" data-testid="import-kpis">
        <Kpi label={id.impor.kpiRead} value={String(result.row_count)} icon="📄" />
        <Kpi label={id.impor.kpiDuplicate} value={String(result.duplicate_count)} icon="⧉" />
        <Kpi label={id.impor.kpiReview} value={String(result.skipped_count)} icon="🔎" />
      </div>
      <strong>{id.impor.resultProcessed(result.row_count, result.duplicate_count)}</strong>
      {skippedLines(result).map((line) => (
        <p key={line} className="small m-0">
          {line}
        </p>
      ))}
      {result.needs_review ? <p className="small m-0">{id.impor.needsReview}</p> : null}
      <div className="mt-2">
        <ButtonLink to="/transaksi" variant="outline" size="sm">
          {id.impor.toHistory}
        </ButtonLink>
      </div>
    </Callout>
  );
}

export default function Impor() {
  const say = useSay();
  const { toast } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const history = useLoad(() => api.imports());
  const accounts = useLoad(() => api.accounts());
  const [accountId, setAccountId] = useState("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<ImportUploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mapping, setMapping] = useState<{ file: ImportFile; preview: MappingPreview } | null>(
    null,
  );

  async function openMapping(file: ImportFile) {
    try {
      const preview = await api.importPreview(file.id);
      setMapping({ file, preview });
    } catch (reason) {
      toast(errorText(reason), "error");
    }
  }

  async function upload(file: File | undefined) {
    if (!file || uploading) return;
    setUploading(true);
    setError(null);
    setResult(null);
    setMapping(null);
    try {
      const uploaded = await api.uploadImport(file, accountId ? Number(accountId) : null);
      setResult(uploaded);
      history.reload();
      if (uploaded.needs_mapping && !uploaded.duplicate) await openMapping(uploaded);
    } catch (reason) {
      setError(errorText(reason));
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  }

  return (
    <>
      <PageHeading
        eyebrow={id.impor.eyebrow}
        title={say(id.impor.title)}
        subtitle={id.impor.subtitle}
      />
      <Card>
        <div
          className={`drop ${dragging ? "drag" : ""}`}
          data-testid="drop-zone"
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
        >
          <div>
            <MascotImage slot="impor" />
            <h2 className="mt-2">{uploading ? say(id.impor.uploading) : id.impor.dropTitle}</h2>
            <p className="muted small">{id.impor.dropHint}</p>
            <Button
              disabled={uploading}
              onClick={(event) => {
                event.stopPropagation();
                inputRef.current?.click();
              }}
            >
              {id.impor.choose}
            </Button>
            <input
              ref={inputRef}
              type="file"
              accept={ACCEPT}
              hidden
              aria-label={id.impor.fileInput}
              onClick={(event) => event.stopPropagation()}
              onChange={(event) => void upload(event.target.files?.[0])}
            />
          </div>
        </div>

        {/* File formats only (design 11 lists sources here): no source has a parser of
            its own yet, so no bank or wallet is named. */}
        <ul
          className="m-0 mt-4 flex list-none flex-wrap gap-2 p-0"
          aria-label={id.impor.formatsLabel}
          data-testid="import-formats"
        >
          {id.impor.formats.map((format) => (
            <li key={format}>
              <Pill tone="gray">{format}</Pill>
            </li>
          ))}
        </ul>

        <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
          <Field label={id.impor.account} htmlFor="import-account" className="mb-0 min-w-[220px]">
            <select
              id="import-account"
              className="input"
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
            >
              <option value="">{id.impor.accountNone}</option>
              {(accounts.data ?? []).map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </Field>
          <p className="muted small m-0 max-w-[460px]">
            {id.impor.privacy} {say(id.impor.inboxHint)}
          </p>
        </div>

        {error ? (
          <Callout tone="rose" className="mt-4" role="alert">
            {error}
          </Callout>
        ) : null}
        {result ? (
          <div className="mt-4" data-testid="import-result">
            <ResultNote result={result} mixedDates={mapping?.preview.mixed_date_order === true} />
          </div>
        ) : null}
      </Card>

      {mapping ? (
        <MappingForm
          key={mapping.file.id}
          file={mapping.file}
          preview={mapping.preview}
          accounts={accounts.data ?? []}
          onCancel={() => setMapping(null)}
          onDone={(done) => {
            setMapping(null);
            // The same result card as a direct upload: what was left out must be said
            // on this path too.
            setResult({ ...done, duplicate: false });
            toast(id.impor.mapping.done(done.row_count));
            history.reload();
          }}
        />
      ) : null}

      <Card className="mt-[17px]" title={id.impor.historyTitle}>
        <LoadState state={history}>
          {(files) =>
            files.length === 0 ? (
              <EmptyState message={say(id.impor.historyEmpty)} />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th scope="col">{id.impor.col.file}</th>
                      <th scope="col">{id.impor.col.status}</th>
                      <th scope="col">{id.impor.col.added}</th>
                      <th scope="col">{id.impor.col.duplicates}</th>
                      <th scope="col">{id.impor.col.skipped}</th>
                      <th scope="col">{id.impor.col.time}</th>
                      <th scope="col">{id.impor.col.actions}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {files.map((file) => (
                      <tr key={file.id} data-testid={`import-${file.id}`}>
                        <td>
                          <strong>{file.filename}</strong>
                          <br />
                          <span className="muted">{sourceLabel(file.source_type)}</span>
                          {file.error ? (
                            <div className="negative font-normal">{file.error}</div>
                          ) : null}
                          {skippedLines(file).map((line) => (
                            <div key={line} className="muted small font-normal">
                              {line}
                            </div>
                          ))}
                        </td>
                        <td>
                          <Pill tone={STATUS_TONE[file.status]}>
                            {id.impor.status[file.status]}
                          </Pill>{" "}
                          {file.needs_review ? (
                            <Pill tone="blue">{id.impor.reviewPill}</Pill>
                          ) : null}
                        </td>
                        <td>{file.row_count}</td>
                        <td>{file.duplicate_count}</td>
                        <td>{file.skipped_count + (file.future_count ?? 0)}</td>
                        <td className="whitespace-nowrap">{formatTimestamp(file.created_at)}</td>
                        <td>
                          {file.needs_mapping ? (
                            <Button variant="outline" size="sm" onClick={() => openMapping(file)}>
                              {id.impor.mapColumns}
                            </Button>
                          ) : null}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        </LoadState>
      </Card>
    </>
  );
}
