import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { CATEGORIES, makeTransaction, mockApi } from "../test/fixtures";
import RiwayatTransaksi from "./RiwayatTransaksi";

function setup(extra: Record<string, unknown> = {}) {
  const row = makeTransaction({ id: 7, description: "Kopi susu" });
  const api = mockApi({
    "GET /api/categories": CATEGORIES,
    "GET /api/accounts": [],
    "GET /api/transactions": { items: [row], total: 1, limit: 50, offset: 0 },
    ...extra,
  });
  render(
    <MemoryRouter>
      <ToastProvider>
        <RiwayatTransaksi />
      </ToastProvider>
    </MemoryRouter>,
  );
  return { api, row };
}

describe("Riwayat Transaksi", () => {
  it("saves an inline category change and offers to make it a rule", async () => {
    const user = userEvent.setup();
    const { api, row } = setup({
      "PATCH /api/transactions/7": {
        ...makeTransaction({ id: 7, description: "Kopi susu", category_id: 11 }),
        rule_suggestion: { pattern: "kopi susu", category_id: 11, scope: null },
      },
      "POST /api/rules": { id: 1, pattern: "kopi susu", category_id: 11, applied_count: 4 },
    });
    const select = await screen.findByLabelText(id.riwayat.categoryOf(row.description));
    await user.selectOptions(select, "11");

    expect(await screen.findByText(id.riwayat.ruleTitle)).toBeInTheDocument();
    expect(select).toHaveValue("11");
    const patch = api.calls.find((call) => call.method === "PATCH");
    expect(patch?.body).toEqual({ category_id: 11 });

    await user.click(screen.getByRole("button", { name: id.riwayat.ruleAccept }));
    expect(await screen.findByText(id.riwayat.ruleCreated(4))).toBeInTheDocument();
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.body).toEqual({ pattern: "kopi susu", category_id: 11, scope: null });
  });

  it("sends the Darurat toggle and the filters to the API", async () => {
    const user = userEvent.setup();
    const { api, row } = setup({
      "PATCH /api/transactions/7": {
        ...makeTransaction({ id: 7, description: "Kopi susu", is_emergency: true }),
        rule_suggestion: null,
      },
    });
    await user.click(await screen.findByLabelText(id.riwayat.emergencyOf(row.description)));
    expect(await screen.findByLabelText(id.riwayat.emergencyOf(row.description))).toBeChecked();
    expect(api.calls.find((call) => call.method === "PATCH")?.body).toEqual({
      is_emergency: true,
    });

    await user.selectOptions(screen.getByLabelText(id.riwayat.scopeLabel), "bisnis");
    await screen.findByText(id.riwayat.total(1));
    const last = api.calls.filter((call) => call.path === "/api/transactions").at(-1);
    expect(last?.search).toContain("scope=bisnis");
    expect(last?.search).toContain("limit=50");
  });

  it("edits a transaction beside its source and status card", async () => {
    const user = userEvent.setup();
    const { api, row } = setup({
      "GET /api/transactions": {
        items: [makeTransaction({ id: 7, description: "Kopi susu", import_file_id: 3 })],
        total: 1,
        limit: 50,
        offset: 0,
      },
      "PATCH /api/transactions/7": {
        ...makeTransaction({ id: 7, description: "Kopi susu", amount: -50_000 }),
        rule_suggestion: null,
      },
    });
    await user.click(
      await screen.findByRole("button", { name: id.riwayat.editOf(row.description) }),
    );

    // Design 14: the form card and a "Sumber & status" card, side by side.
    const edit = screen.getByTestId("edit-transaction");
    expect(edit).toHaveClass("grid-2");
    expect(within(edit).getByText(id.riwayat.statusTitle)).toBeInTheDocument();
    expect(within(edit).getByText(id.riwayat.sourceImport)).toBeInTheDocument();
    expect(within(edit).getByText(id.riwayat.categorizedBy.rule)).toBeInTheDocument();
    expect(within(edit).getByText(id.riwayat.emergencyNo)).toBeInTheDocument();
    expect(within(edit).getByLabelText(id.riwayat.editDate)).toHaveAttribute("min", "1970-01-01");

    const amount = within(edit).getByLabelText(id.riwayat.editAmount);
    await user.clear(amount);
    await user.type(amount, "50rb");
    await user.click(within(edit).getByRole("button", { name: id.common.save }));
    await screen.findByText(id.riwayat.updated);
    expect(api.calls.find((call) => call.method === "PATCH")?.body).toEqual({
      description: "Kopi susu",
      amount: 50_000,
      date: row.date,
    });
  });

  it("asks before an edit moves a transaction to a date after today", async () => {
    const user = userEvent.setup();
    const { api, row } = setup({
      "GET /api/transactions": {
        items: [makeTransaction({ id: 7, description: "Kopi susu" })],
        total: 1,
        limit: 50,
        offset: 0,
      },
      "PATCH /api/transactions/7": {
        ...makeTransaction({ id: 7, description: "Kopi susu" }),
        rule_suggestion: null,
      },
    });
    await user.click(
      await screen.findByRole("button", { name: id.riwayat.editOf(row.description) }),
    );
    const edit = screen.getByTestId("edit-transaction");
    fireEvent.change(within(edit).getByLabelText(id.riwayat.editDate), {
      target: { value: "2099-01-15" },
    });
    await user.click(within(edit).getByRole("button", { name: id.common.save }));
    expect(await screen.findByRole("alertdialog")).toHaveTextContent(
      id.common.futureDateTitle("15 Jan 2099"),
    );
    expect(api.calls.some((call) => call.method === "PATCH")).toBe(false);
    await user.click(screen.getByRole("button", { name: id.common.futureDateYes("15 Jan 2099") }));
    await screen.findByText(id.riwayat.updated);
    expect(api.calls.find((call) => call.method === "PATCH")?.body).toMatchObject({
      date: "2099-01-15",
    });
  });

  it("shows a friendly empty state", async () => {
    setup({ "GET /api/transactions": { items: [], total: 0, limit: 50, offset: 0 } });
    expect(await screen.findByText(id.riwayat.empty)).toBeInTheDocument();
  });
});
