import { useState, type FormEvent, type ReactNode } from "react";

import type { AccountCreate, AccountType } from "../api/types";
import { id } from "../i18n/id";
import { Button, Callout, Field } from "./ui";

const TYPES: AccountType[] = ["bank", "ewallet", "cash", "credit_card", "marketplace"];

interface AccountFormProps {
  onSubmit: (data: AccountCreate) => void;
  saving?: boolean;
  error?: string | null;
  submitLabel?: string;
  /** Extra buttons next to the submit button. */
  extra?: ReactNode;
}

/** Name, type, and optional institution of an account. Used by Pengaturan and Onboarding. */
export function AccountForm({ onSubmit, saving, error, submitLabel, extra }: AccountFormProps) {
  const [name, setName] = useState("");
  const [type, setType] = useState<AccountType>("bank");
  const [institution, setInstitution] = useState("");
  const valid = name.trim().length > 0;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!valid) return;
    onSubmit({ name: name.trim(), type, institution: institution.trim() || null });
  }

  return (
    <form onSubmit={submit} noValidate>
      <Field label={id.pengaturan.accountName} htmlFor="account-name">
        <input
          id="account-name"
          className="input"
          maxLength={120}
          placeholder={id.pengaturan.accountNamePlaceholder}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </Field>
      <div className="grid grid-cols-1 gap-x-3 xs:grid-cols-2">
        <Field label={id.pengaturan.accountType} htmlFor="account-type">
          <select
            id="account-type"
            className="input"
            value={type}
            onChange={(event) => setType(event.target.value as AccountType)}
          >
            {TYPES.map((value) => (
              <option key={value} value={value}>
                {id.accountType[value]}
              </option>
            ))}
          </select>
        </Field>
        <Field label={id.pengaturan.accountInstitution} htmlFor="account-institution">
          <input
            id="account-institution"
            className="input"
            maxLength={120}
            value={institution}
            onChange={(event) => setInstitution(event.target.value)}
          />
        </Field>
      </div>
      {error ? (
        <Callout tone="rose" className="small mb-3" role="alert">
          {error}
        </Callout>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2">
        {extra}
        <Button type="submit" disabled={!valid || saving}>
          {saving ? id.common.saving : (submitLabel ?? id.pengaturan.accountAdd)}
        </Button>
      </div>
    </form>
  );
}
