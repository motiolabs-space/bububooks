import { useState, type FormEvent } from "react";

import { errorText } from "../api/client";
import { api } from "../api/endpoints";
import type { Cadence, Reminder, ReminderCreate, ReminderKind } from "../api/types";
import { useLoad } from "../api/useLoad";
import { useToast } from "../components/Toast";
import {
  AmountInput,
  Button,
  Callout,
  Card,
  EmptyState,
  Field,
  LoadState,
  PageHeading,
  Pill,
} from "../components/ui";
import { id } from "../i18n/id";
import { formatDate, todayIso } from "../lib/dates";
import { formatRupiah } from "../lib/money";

const KINDS: ReminderKind[] = ["main", "second_income"];
const CADENCES: Cadence[] = ["daily", "weekly", "monthly", "yearly"];

function ReminderForm({
  initial,
  onSubmit,
  onCancel,
  saving,
  error,
}: {
  initial?: Reminder;
  onSubmit: (data: ReminderCreate) => void;
  onCancel?: () => void;
  saving: boolean;
  error: string | null;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [kind, setKind] = useState<ReminderKind>(initial?.kind ?? "main");
  const [cadence, setCadence] = useState<Cadence>(initial?.cadence ?? "monthly");
  const [amount, setAmount] = useState<number | null>(initial?.expected_amount ?? null);
  const [nextDue, setNextDue] = useState(initial?.next_due ?? todayIso());
  const valid = name.trim().length > 0 && amount !== null && nextDue !== "";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid || amount === null) return;
    onSubmit({ name: name.trim(), kind, cadence, expected_amount: amount, next_due: nextDue });
  }

  return (
    <form onSubmit={submit} noValidate>
      <Field label={id.pendapatan.name} htmlFor="reminder-name">
        <input
          id="reminder-name"
          className="input"
          maxLength={120}
          placeholder={id.pendapatan.namePlaceholder}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <div className="grid grid-cols-1 gap-x-3 xs:grid-cols-2">
        <Field label={id.pendapatan.kindLabel} htmlFor="reminder-kind">
          <select
            id="reminder-kind"
            className="input"
            value={kind}
            onChange={(event) => setKind(event.target.value as ReminderKind)}
          >
            {KINDS.map((value) => (
              <option key={value} value={value}>
                {id.pendapatan.kind[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label={id.pendapatan.cadenceLabel} htmlFor="reminder-cadence">
          <select
            id="reminder-cadence"
            className="input"
            value={cadence}
            onChange={(event) => setCadence(event.target.value as Cadence)}
          >
            {CADENCES.map((value) => (
              <option key={value} value={value}>
                {id.pendapatan.cadence[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label={id.pendapatan.expected} htmlFor="reminder-amount">
          <AmountInput id="reminder-amount" value={amount} onChange={setAmount} />
        </Field>
        <Field label={id.pendapatan.nextDue} htmlFor="reminder-due">
          <input
            id="reminder-due"
            type="date"
            min="1970-01-01"
            className="input"
            max="2999-12-31"
            value={nextDue}
            onChange={(event) => setNextDue(event.target.value)}
          />
        </Field>
      </div>
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!valid || saving}>
          {saving ? id.common.saving : id.common.save}
        </Button>
        {onCancel ? (
          <Button variant="ghost" onClick={onCancel}>
            {id.common.cancel}
          </Button>
        ) : null}
      </div>
    </form>
  );
}

function StatePill({ reminder }: { reminder: Reminder }) {
  if (reminder.state === "overdue") {
    return <Pill tone="rose">{id.beranda.reminderOverdue(reminder.days_overdue)}</Pill>;
  }
  if (reminder.state === "due") return <Pill tone="gold">{id.beranda.reminderDue}</Pill>;
  return <Pill tone="gray">{id.pendapatan.upcoming(formatDate(reminder.next_due))}</Pill>;
}

export default function Pendapatan() {
  const { toast } = useToast();
  const reminders = useLoad(() => api.reminders());
  const [editing, setEditing] = useState<Reminder | null>(null);
  const [formKey, setFormKey] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(work: () => Promise<unknown>, done: string, form = false) {
    setSaving(true);
    setError(null);
    try {
      await work();
      toast(done);
      setEditing(null);
      setFormKey((key) => key + 1);
      reminders.reload();
    } catch (reason) {
      if (form) setError(errorText(reason));
      else toast(errorText(reason), "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow={id.pendapatan.eyebrow}
        title={id.pendapatan.title}
        subtitle={id.pendapatan.subtitle}
      />
      <div className="grid-2">
        <Card title={id.pendapatan.listTitle}>
          <LoadState state={reminders}>
            {(items) =>
              items.length === 0 ? (
                <EmptyState message={id.pendapatan.empty} />
              ) : (
                items.map((reminder) => (
                  <div
                    key={reminder.id}
                    className="settings-row flex-wrap"
                    data-testid={`reminder-${reminder.id}`}
                    data-state={reminder.state}
                  >
                    <div>
                      <strong>{reminder.name}</strong>
                      <div className="muted small">
                        {formatRupiah(reminder.expected_amount)}
                        {" · "}
                        {id.pendapatan.cadence[reminder.cadence]}
                        {" · "}
                        {id.pendapatan.kind[reminder.kind]}
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatePill reminder={reminder} />
                      <Button
                        size="sm"
                        disabled={saving}
                        onClick={() =>
                          run(() => api.reminderReceived(reminder.id), id.beranda.reminderDone)
                        }
                      >
                        {id.beranda.reminderReceived}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        aria-label={id.pendapatan.editOf(reminder.name)}
                        onClick={() => {
                          setEditing(reminder);
                          setError(null);
                        }}
                      >
                        {id.common.edit}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={id.pendapatan.deleteOf(reminder.name)}
                        disabled={saving}
                        onClick={() =>
                          run(() => api.deleteReminder(reminder.id), id.pendapatan.deleted)
                        }
                      >
                        {id.common.delete}
                      </Button>
                    </div>
                  </div>
                ))
              )
            }
          </LoadState>
        </Card>

        <Card title={editing ? id.pendapatan.editTitle : id.pendapatan.formTitle}>
          <ReminderForm
            key={editing ? `edit-${editing.id}` : `new-${formKey}`}
            initial={editing ?? undefined}
            saving={saving}
            error={error}
            onCancel={editing ? () => setEditing(null) : undefined}
            onSubmit={(data) =>
              editing
                ? run(() => api.updateReminder(editing.id, data), id.pendapatan.updated, true)
                : run(() => api.createReminder(data), id.pendapatan.created, true)
            }
          />
        </Card>
      </div>
    </>
  );
}
