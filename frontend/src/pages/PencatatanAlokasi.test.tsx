import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { currentMonth } from "../lib/dates";
import { makeFundMonth, mockApi } from "../test/fixtures";
import PencatatanAlokasi from "./PencatatanAlokasi";

const LEDGER = {
  month: "2026-11",
  strategy: {
    id: 1,
    name: "3 Warna Uang",
    template_key: "tiga_warna_uang",
    effective_from: "2026-01-01",
    is_modified: false,
  },
  incomes: [
    {
      transaction_id: 9,
      date: "2026-11-01",
      description: "Gaji November",
      amount: 10_000_000,
      is_override: false,
      allocations: [
        { fund_key: "merah", fund_name: "Uang Merah", amount: 9_000_000 },
        { fund_key: "emas", fund_name: "Uang Emas", amount: 1_000_000 },
      ],
    },
  ],
  funds: [
    makeFundMonth({ allocated: 9_000_000, carry_in: 250_000, remaining: 6_250_000 }),
    makeFundMonth({
      key: "emas",
      name: "Uang Emas",
      color: "#e7b54e",
      planned_percent: 1000,
      actual_percent: null,
      allocated: 1_000_000,
      used: 0,
      remaining: 1_000_000,
      percent_used: 0,
    }),
  ],
};

function setup(extra: Record<string, unknown> = {}) {
  const api = mockApi({ "GET /api/allocations": LEDGER, ...extra });
  render(
    <MemoryRouter>
      <ToastProvider>
        <PencatatanAlokasi />
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

describe("Pencatatan Alokasi", () => {
  it("lists each income with its split, each Pos Dana balance, and the CSV export", async () => {
    setup();
    const income = await screen.findByTestId("income-9");
    expect(within(income).getByText("Gaji November")).toBeInTheDocument();
    expect(within(income).getByText("Rp9.000.000")).toBeInTheDocument();

    // Emas comes first in the columns.
    const heads = screen.getAllByRole("columnheader").map((head) => head.textContent);
    expect(heads.indexOf("Uang Emas")).toBeLessThan(heads.indexOf("Uang Merah"));

    const balance = screen.getByTestId("balance-merah");
    expect(within(balance).getByText("Rp250.000")).toBeInTheDocument();
    expect(within(balance).getByText("Rp6.250.000")).toBeInTheDocument();

    expect(within(screen.getByTestId("compare-merah")).getByText("70%")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("compare-emas")).getByText(id.alokasi.noSpending),
    ).toBeInTheDocument();

    const link = screen.getByRole("link", { name: id.alokasi.export });
    expect(link).toHaveAttribute("href", `/api/allocations/export?month=${currentMonth()}`);
    expect(link).toHaveAttribute("download");
  });

  it("gives one income a custom split that must total the income", async () => {
    const user = userEvent.setup();
    const api = setup({ "PUT /api/transactions/9/allocation": LEDGER.incomes[0] });
    await user.click(
      await screen.findByRole("button", { name: id.alokasi.editSplitOf("Gaji November") }),
    );
    const save = screen.getByRole("button", { name: id.alokasi.saveSplit });
    const merah = screen.getByLabelText(id.catat.splitShare("Uang Merah"));
    const emas = screen.getByLabelText(id.catat.splitShare("Uang Emas"));
    expect(merah).toHaveValue("9.000.000");

    await user.clear(merah);
    await user.type(merah, "5000000");
    expect(save).toBeDisabled();
    await user.clear(emas);
    await user.type(emas, "5000000");
    expect(save).toBeEnabled();
    await user.click(save);

    expect(await screen.findByText(id.alokasi.splitSaved)).toBeInTheDocument();
    const put = api.calls.find((call) => call.method === "PUT");
    expect(put?.body).toEqual({
      allocations: [
        { fund_key: "emas", amount: 5_000_000 },
        { fund_key: "merah", amount: 5_000_000 },
      ],
    });
  });

  it("opens with the month's income, allocated, and used amounts as three KPI cards", async () => {
    setup();
    const kpis = await screen.findByTestId("ledger-kpis");
    expect(kpis).toHaveClass("grid-3", "keep-3");
    const cards = kpis.querySelectorAll(".kpi");
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveTextContent(id.alokasi.kpiIncome);
    expect(cards[0]?.querySelector(".metric")).toHaveTextContent("Rp10.000.000");
    expect(cards[1]).toHaveTextContent(id.alokasi.kpiAllocated);
    expect(cards[1]?.querySelector(".metric")).toHaveTextContent("Rp10.000.000");
    expect(cards[2]).toHaveTextContent(id.alokasi.kpiUsed);
    expect(cards[2]?.querySelector(".metric")).toHaveTextContent("Rp3.000.000");
  });
});
