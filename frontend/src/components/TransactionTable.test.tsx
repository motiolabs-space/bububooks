import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { id } from "../i18n/id";
import { CATEGORIES, makeTransaction } from "../test/fixtures";
import { TransactionTable, type TransactionTableProps } from "./TransactionTable";

const ROWS = [
  makeTransaction({ id: 1, description: "Kopi susu", amount: -48_000, category_id: 10 }),
  makeTransaction({
    id: 2,
    type: "pemasukan",
    description: "Gaji November",
    amount: 10_000_000,
    category_id: 20,
    scope: "keluarga",
    fund_id: null,
    account_id: 3,
    import_file_id: 9,
  }),
  makeTransaction({
    id: 3,
    type: "setoran",
    description: "",
    amount: -500_000,
    category_id: null,
    is_emergency: true,
  }),
  makeTransaction({
    id: 4,
    type: "transfer",
    description: "Pindah ke tabungan",
    amount: -1_000_000,
    category_id: null,
    categorized_by: "ai",
  }),
];

function setup(overrides: Partial<TransactionTableProps> = {}) {
  const props: TransactionTableProps = {
    transactions: ROWS,
    categories: CATEGORIES,
    accounts: [
      { id: 3, name: "BCA", type: "bank", institution: null, masked_number: null, currency: "IDR" },
    ],
    onChangeCategory: vi.fn(),
    onChangeScope: vi.fn(),
    onToggleEmergency: vi.fn(),
    onEdit: vi.fn(),
    onDelete: vi.fn(),
    ...overrides,
  };
  render(<TransactionTable {...props} />);
  return props;
}

describe("TransactionTable", () => {
  it("lists transactions with date, signed rupiah, and colors by direction", () => {
    setup();
    const expense = screen.getByTestId("tx-1");
    expect(within(expense).getByText("18 Nov 2026")).toBeInTheDocument();
    expect(within(expense).getByText("Kopi susu")).toBeInTheDocument();
    expect(within(expense).getByText("-Rp48.000")).toHaveClass("negative");

    const income = screen.getByTestId("tx-2");
    expect(within(income).getByText("+Rp10.000.000")).toHaveClass("positive");
    expect(within(income).getByText(/Pemasukan · BCA · Impor/)).toBeInTheDocument();

    expect(within(screen.getByTestId("tx-3")).getByText(id.riwayat.noDescription)).toBeVisible();
    expect(within(screen.getByTestId("tx-4")).getByText(id.riwayat.byAi)).toBeInTheDocument();
    expect(screen.getAllByRole("row")).toHaveLength(ROWS.length + 1);
  });

  it("edits the category in the row, offering only categories that fit the type", async () => {
    const user = userEvent.setup();
    const props = setup();
    const select = screen.getByLabelText(id.riwayat.categoryOf("Kopi susu"));
    expect(select).toHaveValue("10");
    const labels = within(select)
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(labels).toEqual([id.riwayat.uncategorized, "🍜 Makan & Minum", "🚌 Transportasi"]);

    await user.selectOptions(select, "11");
    expect(props.onChangeCategory).toHaveBeenCalledWith(ROWS[0], 11);

    await user.selectOptions(select, "");
    expect(props.onChangeCategory).toHaveBeenLastCalledWith(ROWS[0], null);

    const incomeSelect = screen.getByLabelText(id.riwayat.categoryOf("Gaji November"));
    expect(within(incomeSelect).getAllByRole("option")).toHaveLength(2);
    // A deposit has no category list.
    expect(
      screen.queryByLabelText(id.riwayat.categoryOf(id.riwayat.noDescription)),
    ).not.toBeInTheDocument();
  });

  it("edits the scope in the row", async () => {
    const user = userEvent.setup();
    const props = setup();
    const select = screen.getByLabelText(id.riwayat.scopeOf("Gaji November"));
    expect(select).toHaveValue("keluarga");
    await user.selectOptions(select, "bisnis");
    expect(props.onChangeScope).toHaveBeenCalledWith(ROWS[1], "bisnis");
  });

  it("toggles Darurat for expenses and deposits only", async () => {
    const user = userEvent.setup();
    const props = setup();
    const toggle = screen.getByLabelText(id.riwayat.emergencyOf("Kopi susu"));
    expect(toggle).not.toBeChecked();
    await user.click(toggle);
    expect(props.onToggleEmergency).toHaveBeenCalledWith(ROWS[0], true);

    const flagged = screen.getByLabelText(id.riwayat.emergencyOf(id.riwayat.noDescription));
    expect(flagged).toBeChecked();
    await user.click(flagged);
    expect(props.onToggleEmergency).toHaveBeenLastCalledWith(ROWS[2], false);

    expect(screen.queryByLabelText(id.riwayat.emergencyOf("Gaji November"))).toBeNull();
    expect(screen.queryByLabelText(id.riwayat.emergencyOf("Pindah ke tabungan"))).toBeNull();
  });

  it("asks before deleting and can be cancelled", async () => {
    const user = userEvent.setup();
    const props = setup();
    await user.click(screen.getByRole("button", { name: id.riwayat.deleteOf("Kopi susu") }));
    expect(props.onDelete).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: id.common.cancel }));
    expect(screen.queryByRole("button", { name: id.riwayat.confirmDelete })).toBeNull();

    await user.click(screen.getByRole("button", { name: id.riwayat.deleteOf("Kopi susu") }));
    await user.click(screen.getByRole("button", { name: id.riwayat.confirmDelete }));
    expect(props.onDelete).toHaveBeenCalledWith(ROWS[0]);

    await user.click(screen.getByRole("button", { name: id.riwayat.editOf("Gaji November") }));
    expect(props.onEdit).toHaveBeenCalledWith(ROWS[1]);
  });

  it("turns a row's controls off while it is being saved", () => {
    setup({ busyId: 1 });
    expect(screen.getByLabelText(id.riwayat.categoryOf("Kopi susu"))).toBeDisabled();
    expect(screen.getByLabelText(id.riwayat.scopeOf("Kopi susu"))).toBeDisabled();
    expect(screen.getByLabelText(id.riwayat.emergencyOf("Kopi susu"))).toBeDisabled();
    expect(screen.getByLabelText(id.riwayat.scopeOf("Gaji November"))).toBeEnabled();
  });
});
