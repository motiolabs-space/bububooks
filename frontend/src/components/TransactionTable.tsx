import { useMemo, useState } from "react";

import type { Account, Category, Scope, Transaction } from "../api/types";
import { id } from "../i18n/id";
import { formatDate } from "../lib/dates";
import { formatSignedRupiah } from "../lib/money";
import { categoryOptions, kindForType } from "../lib/options";
import { Button, Pill } from "./ui";

const SCOPES: Scope[] = ["pribadi", "keluarga", "bisnis"];

export interface TransactionTableProps {
  transactions: Transaction[];
  categories: Category[];
  accounts?: Account[];
  /** Row being saved: its controls are off meanwhile. */
  busyId?: number | null;
  onChangeCategory: (transaction: Transaction, categoryId: number | null) => void;
  onChangeScope: (transaction: Transaction, scope: Scope) => void;
  onToggleEmergency: (transaction: Transaction, isEmergency: boolean) => void;
  onEdit?: (transaction: Transaction) => void;
  onDelete?: (transaction: Transaction) => void;
}

/**
 * The transaction table of Riwayat Transaksi: category and scope are edited in the
 * row, and the Darurat flag is a toggle (expenses and deposits only).
 */
export function TransactionTable({
  transactions,
  categories,
  accounts = [],
  busyId = null,
  onChangeCategory,
  onChangeScope,
  onToggleEmergency,
  onEdit,
  onDelete,
}: TransactionTableProps) {
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const optionsByKind = useMemo(
    () => ({
      expense: categoryOptions(categories, "expense"),
      income: categoryOptions(categories, "income"),
      transfer: categoryOptions(categories, "transfer"),
    }),
    [categories],
  );
  const accountNames = useMemo(
    () => new Map(accounts.map((account) => [account.id, account.name])),
    [accounts],
  );

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{id.riwayat.col.date}</th>
            <th scope="col">{id.riwayat.col.description}</th>
            <th scope="col">{id.riwayat.col.scope}</th>
            <th scope="col">{id.riwayat.col.category}</th>
            <th scope="col">{id.riwayat.col.emergency}</th>
            <th scope="col">{id.riwayat.col.amount}</th>
            {onEdit || onDelete ? <th scope="col">{id.riwayat.col.actions}</th> : null}
          </tr>
        </thead>
        <tbody>
          {transactions.map((transaction) => {
            const name = transaction.description || id.riwayat.noDescription;
            const kind = kindForType(transaction.type);
            const options = kind ? optionsByKind[kind] : [];
            const busy = busyId === transaction.id;
            const canFlag = transaction.type === "pengeluaran" || transaction.type === "setoran";
            const account =
              transaction.account_id === null
                ? undefined
                : accountNames.get(transaction.account_id);
            return (
              <tr key={transaction.id} data-testid={`tx-${transaction.id}`}>
                <td className="whitespace-nowrap">{formatDate(transaction.date)}</td>
                <td>
                  <strong>{name}</strong>
                  <br />
                  <span className="muted">
                    {id.txType[transaction.type]}
                    {account ? ` · ${account}` : ""}
                    {transaction.import_file_id !== null ? ` · ${id.riwayat.imported}` : ""}
                  </span>
                  {transaction.categorized_by === "ai" ? (
                    <>
                      {" "}
                      <Pill tone="blue">{id.riwayat.byAi}</Pill>
                    </>
                  ) : null}
                </td>
                <td>
                  <select
                    className="input compact"
                    aria-label={id.riwayat.scopeOf(name)}
                    value={transaction.scope}
                    disabled={busy}
                    onChange={(event) => onChangeScope(transaction, event.target.value as Scope)}
                  >
                    {SCOPES.map((scope) => (
                      <option key={scope} value={scope}>
                        {id.scope[scope]}
                      </option>
                    ))}
                  </select>
                </td>
                <td>
                  {kind ? (
                    <select
                      className="input compact"
                      aria-label={id.riwayat.categoryOf(name)}
                      value={transaction.category_id ?? ""}
                      disabled={busy}
                      onChange={(event) =>
                        onChangeCategory(
                          transaction,
                          event.target.value ? Number(event.target.value) : null,
                        )
                      }
                    >
                      <option value="">{id.riwayat.uncategorized}</option>
                      {options.map((option) => (
                        <option key={option.id} value={option.id}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <Pill tone="gray">{id.txType.setoran}</Pill>
                  )}
                </td>
                <td>
                  {canFlag ? (
                    <input
                      type="checkbox"
                      className="accent-[#24704b]"
                      aria-label={id.riwayat.emergencyOf(name)}
                      checked={transaction.is_emergency}
                      disabled={busy}
                      onChange={(event) => onToggleEmergency(transaction, event.target.checked)}
                    />
                  ) : (
                    <span className="muted" aria-hidden="true">
                      {id.riwayat.notApplicable}
                    </span>
                  )}
                </td>
                <td
                  className={`whitespace-nowrap ${transaction.amount >= 0 ? "positive" : "negative"}`}
                >
                  {formatSignedRupiah(transaction.amount)}
                </td>
                {onEdit || onDelete ? (
                  <td>
                    <div className="flex gap-1">
                      {confirmId === transaction.id ? (
                        <>
                          <Button
                            variant="danger"
                            size="sm"
                            disabled={busy}
                            onClick={() => {
                              setConfirmId(null);
                              onDelete?.(transaction);
                            }}
                          >
                            {id.riwayat.confirmDelete}
                          </Button>
                          <Button variant="ghost" size="sm" onClick={() => setConfirmId(null)}>
                            {id.common.cancel}
                          </Button>
                        </>
                      ) : (
                        <>
                          {onEdit ? (
                            <Button
                              variant="outline"
                              size="sm"
                              aria-label={id.riwayat.editOf(name)}
                              onClick={() => onEdit(transaction)}
                            >
                              {id.common.edit}
                            </Button>
                          ) : null}
                          {onDelete ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={id.riwayat.deleteOf(name)}
                              onClick={() => setConfirmId(transaction.id)}
                            >
                              {id.common.delete}
                            </Button>
                          ) : null}
                        </>
                      )}
                    </div>
                  </td>
                ) : null}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
