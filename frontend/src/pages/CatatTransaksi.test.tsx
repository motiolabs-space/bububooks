import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { formatDate, todayIso } from "../lib/dates";
import {
  CATEGORIES,
  makeFundMonth,
  makeMood,
  makeStrategy,
  makeTransaction,
  mockApi,
} from "../test/fixtures";
import CatatTransaksi from "./CatatTransaksi";

function setup(path = "/catat", extra: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/categories": CATEGORIES,
    "GET /api/strategies/active": makeStrategy(),
    "GET /api/accounts": [],
    "GET /api/life-plans": { items: [], fund_warnings: [] },
    "GET /api/mood": makeMood(),
    "GET /api/funds/summary": {
      month: "2026-11",
      strategy: null,
      funds: [makeFundMonth()],
      total_allocated: 0,
      total_used: 0,
    },
    "POST /api/transactions": makeTransaction({ id: 77, amount: -25_000 }),
    ...extra,
  });
  render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <CatatTransaksi />
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

describe("Catat Transaksi", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("records an expense with only an amount: today, pengeluaran, the last scope", async () => {
    window.localStorage.setItem("bububook.lastScope", "keluarga");
    const user = userEvent.setup();
    const api = setup();

    const amount = screen.getByLabelText(id.catat.amount);
    expect(amount).toHaveFocus();
    expect(screen.getByRole("tab", { name: id.catat.tab.pengeluaran })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByRole("button", { name: id.scope.keluarga })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByLabelText(id.catat.date)).toHaveValue(todayIso());

    await user.type(amount, "25000{Enter}");

    const panel = await screen.findByTestId("saved-panel");
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.path).toBe("/api/transactions");
    expect(post?.body).toEqual({
      date: todayIso(),
      type: "pengeluaran",
      amount: 25000,
      description: "",
      scope: "keluarga",
      is_emergency: false,
    });
    // Bubu eats, and the Pos Dana the expense drew from is shown.
    expect(within(panel).getByTestId("mood-card")).toBeInTheDocument();
    expect(within(panel).getByTestId("fund-merah")).toBeInTheDocument();
    // Ready for the next record.
    expect(amount).toHaveValue("");
  });

  it("formats the amount while typing and flags a Darurat expense", async () => {
    const user = userEvent.setup();
    const api = setup();
    const amount = screen.getByLabelText(id.catat.amount);
    await user.type(amount, "1250000");
    expect(amount).toHaveValue("1.250.000");
    await user.click(screen.getByLabelText(id.catat.emergency));
    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    await screen.findByTestId("saved-panel");
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.body).toMatchObject({ amount: 1250000, is_emergency: true });
  });

  it("asks before saving a record dated after today", async () => {
    const user = userEvent.setup();
    const api = setup();
    const future = `${Number(todayIso().slice(0, 4)) + 5}-01-15`;
    await user.type(screen.getByLabelText(id.catat.amount), "25000");
    fireEvent.change(screen.getByLabelText(id.catat.date), { target: { value: future } });
    await user.click(screen.getByRole("button", { name: id.catat.submit }));

    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent(id.common.futureDateTitle(formatDate(future)));
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    // "Ubah tanggal": nothing is saved and the question goes away.
    await user.click(screen.getByRole("button", { name: id.common.futureDateNo }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    await user.click(
      screen.getByRole("button", { name: id.common.futureDateYes(formatDate(future)) }),
    );
    await screen.findByTestId("saved-panel");
    expect(api.calls.find((call) => call.method === "POST")?.body).toMatchObject({
      date: future,
      amount: 25000,
    });
  });

  it("asks for tomorrow already, and for today not yet", async () => {
    const user = userEvent.setup();
    const api = setup();
    const now = new Date();
    const tomorrow = todayIso(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1));
    await user.type(screen.getByLabelText(id.catat.amount), "25000");

    fireEvent.change(screen.getByLabelText(id.catat.date), { target: { value: tomorrow } });
    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    const question = await screen.findByRole("alertdialog");
    expect(question).toHaveTextContent(id.common.futureDateTitle(formatDate(tomorrow)));
    expect(question).toHaveTextContent(id.common.futureDateHint);
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    // Back to today: the question is gone and the record is saved at once.
    await user.click(screen.getByRole("button", { name: id.common.futureDateNo }));
    fireEvent.change(screen.getByLabelText(id.catat.date), { target: { value: todayIso() } });
    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    await screen.findByTestId("saved-panel");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    const posts = api.calls.filter((call) => call.method === "POST");
    expect(posts).toHaveLength(1);
    expect(posts[0]?.body).toMatchObject({ date: todayIso(), amount: 25000 });
  });

  it("does not ask for today or an earlier date", async () => {
    const user = userEvent.setup();
    const api = setup();
    await user.type(screen.getByLabelText(id.catat.amount), "25000");
    fireEvent.change(screen.getByLabelText(id.catat.date), { target: { value: "2020-01-15" } });
    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    await screen.findByTestId("saved-panel");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toMatchObject({
      date: "2020-01-15",
    });
  });

  it("keeps the save button off until there is an amount", async () => {
    const user = userEvent.setup();
    setup();
    const submit = screen.getByRole("button", { name: id.catat.submit });
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText(id.catat.amount), "abc");
    expect(submit).toBeDisabled();
  });

  it("previews the income split with Emas first, then shows the saved split", async () => {
    const user = userEvent.setup();
    const api = setup("/catat?jenis=pemasukan", {
      "POST /api/transactions": makeTransaction({
        id: 80,
        type: "pemasukan",
        amount: 10_000_000,
        fund_id: null,
      }),
      "GET /api/transactions/80/allocation": {
        transaction_id: 80,
        date: "2026-11-18",
        description: "",
        amount: 10_000_000,
        is_override: false,
        allocations: [
          { fund_key: "merah", fund_name: "Uang Merah", amount: 6_000_000 },
          { fund_key: "emas", fund_name: "Uang Emas", amount: 1_000_000 },
          { fund_key: "biru", fund_name: "Uang Biru", amount: 2_000_000 },
          { fund_key: "hijau", fund_name: "Uang Hijau", amount: 1_000_000 },
        ],
      },
    });
    expect(screen.getByRole("tab", { name: id.catat.tab.pemasukan })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await user.type(screen.getByLabelText(id.catat.amount), "10.000.000");

    const preview = await screen.findByRole("list", { name: id.split.label });
    const rows = within(preview).getAllByRole("listitem");
    expect(rows.map((row) => row.getAttribute("data-testid"))).toEqual([
      "split-emas",
      "split-merah",
      "split-biru",
      "split-hijau",
    ]);
    expect(within(rows[0] as HTMLElement).getByText("Rp1.000.000")).toBeInTheDocument();
    expect(within(rows[1] as HTMLElement).getByText("Rp6.000.000")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: id.catat.submit }));
    const panel = await screen.findByTestId("saved-panel");
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.body).toMatchObject({ type: "pemasukan", amount: 10_000_000 });
    expect(post?.body).not.toHaveProperty("allocations");
    const saved = within(panel).getByRole("list", { name: id.split.label });
    expect(within(saved).getAllByRole("listitem")[0]).toHaveAttribute("data-testid", "split-emas");
  });

  it("lets one income have a custom split that must total the amount", async () => {
    const user = userEvent.setup();
    const api = setup("/catat?jenis=pemasukan", {
      "POST /api/transactions": makeTransaction({ id: 81, type: "pemasukan", amount: 1_000_000 }),
      "GET /api/transactions/81/allocation": {
        transaction_id: 81,
        date: "2026-11-18",
        description: "",
        amount: 1_000_000,
        is_override: true,
        allocations: [{ fund_key: "biru", fund_name: "Uang Biru", amount: 1_000_000 }],
      },
    });
    await user.type(screen.getByLabelText(id.catat.amount), "1000000");
    await user.click(await screen.findByLabelText(id.catat.splitCustomToggle));

    const submit = screen.getByRole("button", { name: id.catat.submit });
    const emas = screen.getByLabelText(id.catat.splitShare("Uang Emas"));
    const merah = screen.getByLabelText(id.catat.splitShare("Uang Merah"));
    const biru = screen.getByLabelText(id.catat.splitShare("Uang Biru"));
    const hijau = screen.getByLabelText(id.catat.splitShare("Uang Hijau"));
    expect(merah).toHaveValue("600.000");
    expect(submit).toBeEnabled();

    // A bonus sent 100% to one Pos Dana.
    await user.clear(emas);
    await user.clear(merah);
    await user.clear(hijau);
    expect(submit).toBeDisabled();
    expect(screen.getByText(/Selisih Rp800.000/)).toBeInTheDocument();
    await user.clear(biru);
    await user.type(biru, "1000000");
    expect(submit).toBeEnabled();

    await user.click(submit);
    await screen.findByTestId("saved-panel");
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.body).toMatchObject({
      type: "pemasukan",
      amount: 1_000_000,
      allocations: [
        { fund_key: "emas", amount: 0 },
        { fund_key: "merah", amount: 0 },
        { fund_key: "biru", amount: 1_000_000 },
        { fund_key: "hijau", amount: 0 },
      ],
    });
    expect(screen.getByText(id.catat.savedOverride)).toBeInTheDocument();
  });

  it("says the preview follows today's strategy when the date is in another month", async () => {
    const user = userEvent.setup();
    setup("/catat?jenis=pemasukan");
    await user.type(screen.getByLabelText(id.catat.amount), "1.000.000");
    await screen.findByRole("list", { name: id.split.label });
    // Today: preview and saved split use the same strategy, nothing to say.
    expect(screen.queryByTestId("split-other-month")).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(id.catat.date), { target: { value: "2020-01-15" } });
    expect(screen.getByTestId("split-other-month")).toHaveTextContent(id.catat.splitOtherMonth);
  });

  it("puts the Darurat check in the form without an empty label above it", async () => {
    setup();
    const check = screen.getByRole("checkbox", { name: id.catat.emergency });
    const field = check.closest(".field") as HTMLElement;
    expect(field).not.toBeNull();
    expect(field.querySelector(".label")).toBeNull();
    expect(field.querySelectorAll("label")).toHaveLength(1);
  });
});
