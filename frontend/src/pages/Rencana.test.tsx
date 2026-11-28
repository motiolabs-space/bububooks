import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { makeFundMonth, makeMood, makePlan, makeStrategy, mockApi } from "../test/fixtures";
import DetailRencana from "./DetailRencana";
import Pendapatan from "./Pendapatan";
import RencanaKeuangan from "./RencanaKeuangan";

function renderPage(path: string, routes: Record<string, unknown>) {
  const api = mockApi({ "GET /api/strategies/active": makeStrategy(), ...routes });
  render(
    <MemoryRouter initialEntries={[path]}>
      <ToastProvider>
        <Routes>
          <Route path="/rencana" element={<RencanaKeuangan />} />
          <Route path="/rencana/:planId" element={<DetailRencana />} />
          <Route path="/pendapatan" element={<Pendapatan />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

const DETAIL = {
  ...makePlan(),
  months: [
    {
      month: "2026-09",
      planned_cumulative: 50_000_000,
      contributed: 5_000_000,
      actual_cumulative: 55_000_000,
      state: "done",
    },
    {
      month: "2026-10",
      planned_cumulative: 56_000_000,
      contributed: 0,
      actual_cumulative: 55_000_000,
      state: "missed",
    },
    {
      month: "2026-11",
      planned_cumulative: 63_000_000,
      contributed: 8_000_000,
      actual_cumulative: 63_000_000,
      state: "done",
    },
    {
      month: "2026-12",
      planned_cumulative: 70_000_000,
      contributed: 0,
      actual_cumulative: null,
      state: "upcoming",
    },
  ],
};

describe("Rencana Keuangan", () => {
  it("lists plans with badge, required monthly saving, and the Pos Dana warning", async () => {
    renderPage("/rencana", {
      "GET /api/life-plans": {
        items: [makePlan(), makePlan({ id: 2, name: "Liburan", badge: "tertinggal" })],
        fund_warnings: [
          {
            fund_key: "biru",
            required_total: 9_000_000,
            monthly_allocation: 2_000_000,
            basis_month: "2026-10",
            fund_percent: 2000,
            basis_income: 10_000_000,
          },
        ],
      },
    });
    const first = await screen.findByTestId("plan-1");
    expect(within(first).getByText("Sesuai rencana")).toBeInTheDocument();
    expect(within(first).getByText("42%")).toBeInTheDocument();
    expect(within(first).getByText(/Perlu Rp6.692.308\/bulan/)).toBeInTheDocument();
    expect(within(first).getByText(/Sumber: Uang Biru/)).toBeInTheDocument();
    expect(within(first).getByRole("link", { name: id.rencana.detail })).toHaveAttribute(
      "href",
      "/rencana/1",
    );
    expect(within(screen.getByTestId("plan-2")).getByText("Tertinggal")).toBeInTheDocument();
    expect(screen.getByTestId("fund-warning")).toHaveTextContent(
      "Uang Biru: butuh Rp9.000.000/bulan, sedangkan jatahnya sekitar Rp2.000.000/bulan " +
        "(20% dari pemasukan Oktober 2026, Rp10.000.000).",
    );
  });

  it("creates a plan with integer rupiah and a source Pos Dana", async () => {
    const user = userEvent.setup();
    const api = renderPage("/rencana", {
      "GET /api/life-plans": { items: [], fund_warnings: [] },
      "POST /api/life-plans": makePlan(),
    });
    await user.click(await screen.findByRole("button", { name: id.rencana.add, expanded: false }));
    const save = screen.getByRole("button", { name: id.rencana.form.submit });
    expect(save).toBeDisabled();
    // Design 18: the form card beside a card with the mascot and the estimate.
    const split = screen.getByTestId("plan-form-split");
    expect(split).toHaveClass("grid-2");
    expect(split.querySelectorAll(":scope > .card")).toHaveLength(2);
    expect(within(split).getByText(id.rencana.form.estimateWaiting)).toBeInTheDocument();
    expect(screen.queryByTestId("plan-estimate")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText(id.rencana.form.name), "Kuliah S2");
    await user.type(screen.getByLabelText(id.rencana.form.target), "120.000.000");
    await user.type(screen.getByLabelText(id.rencana.form.date), "2099-12-31");
    await user.selectOptions(screen.getByLabelText(id.rencana.form.fund), "biru");
    expect(screen.getByTestId("plan-estimate")).toHaveTextContent(/^Rp[\d.]+\/bulan$/);
    expect(screen.getByTestId("plan-estimate")).toHaveClass("metric");
    await user.click(save);
    expect(await screen.findByText(id.rencana.form.created)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({
      name: "Kuliah S2",
      target_amount: 120_000_000,
      target_date: "2099-12-31",
      saved_amount: 0,
      priority: 0,
      fund_key: "biru",
    });
  });
});

describe("Detail Rencana", () => {
  it("says a plan is not found for a non-numeric id, without asking the server", async () => {
    const api = renderPage("/rencana/abc", { "GET /api/mood": makeMood() });
    expect(await screen.findByText(id.detail.notFound)).toBeInTheDocument();
    expect(api.calls.some((call) => call.path.startsWith("/api/life-plans"))).toBe(false);
  });

  it("shows the same percentage in the ring as on the plan card (C8)", async () => {
    // Rp1.500.000 of Rp12.000.000: 12,5% on both screens, not 13% in the ring.
    const plan = makePlan({
      saved_amount: 1_500_000,
      target_amount: 12_000_000,
      progress_bp: 1250,
    });
    renderPage("/rencana/1", { "GET /api/life-plans/1": { ...DETAIL, ...plan } });
    expect(await screen.findByTestId("ring-label")).toHaveTextContent("12,5%");
    expect(screen.getByRole("img", { name: id.detail.ringLabel("12,5%") })).toBeInTheDocument();
  });

  it("shows the ring, the checklist, the milestones, and records a contribution", async () => {
    const user = userEvent.setup();
    const api = renderPage("/rencana/1", {
      "GET /api/life-plans/1": DETAIL,
      "POST /api/life-plans/1/contributions": { transaction: {}, plan: makePlan() },
    });
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Menikah");
    expect(screen.getByTestId("ring-label")).toHaveTextContent("42%");
    expect(screen.getByRole("img", { name: id.detail.chartLabel })).toBeInTheDocument();
    expect(screen.getByTestId("required-monthly")).toHaveTextContent("Rp6.692.308/bulan");
    expect(screen.getByText("Sesuai rencana")).toBeInTheDocument();

    expect(screen.getByTestId("month-2026-09")).toHaveAttribute("data-state", "done");
    expect(
      within(screen.getByTestId("month-2026-10")).getByText(id.detail.state.missed),
    ).toBeInTheDocument();
    expect(
      within(screen.getByTestId("month-2026-12")).getByText(id.detail.state.upcoming),
    ).toBeInTheDocument();
    expect(
      within(screen.getByTestId("milestone-25")).getByText(id.detail.reached),
    ).toBeInTheDocument();
    expect(
      within(screen.getByTestId("milestone-50")).getByText(id.detail.notYet),
    ).toBeInTheDocument();
    // Design 19: each step has a title, with its amount in muted text below.
    const quarter = screen.getByTestId("milestone-25");
    expect(within(quarter).getByText(id.detail.milestoneName[25]).tagName).toBe("STRONG");
    expect(within(quarter).getByText("Rp37.500.000")).toHaveClass("muted");
    expect(
      within(screen.getByTestId("milestone-100")).getByText(id.detail.milestoneName[100]),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Setor ke rencana ini" }));
    const amount = screen.getByLabelText(id.detail.contributeAmount);
    // The required saving is offered as a chip; the field itself starts empty (B1).
    expect(amount).toHaveValue("");
    expect(
      screen.getByRole("button", { name: id.detail.contributeSuggest("Rp6.692.308") }),
    ).toBeInTheDocument();
    expect(screen.getByText(id.detail.contributeHint("Uang Biru"))).toBeInTheDocument();
    await user.type(amount, "7000000");
    await user.click(screen.getByRole("button", { name: id.detail.contributeConfirm }));
    expect(await screen.findByText(id.detail.contributeDone)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({ amount: 7_000_000 });
  });
});

describe("Setor ke rencana ini", () => {
  const biru = makeFundMonth({ key: "biru", name: "Uang Biru", remaining: 2_000_000 });

  function open(extra: Record<string, unknown> = {}) {
    return renderPage("/rencana/1", {
      "GET /api/life-plans/1": DETAIL,
      "GET /api/funds/summary": {
        month: "2026-11",
        strategy: null,
        funds: [biru],
        total_allocated: 2_000_000,
        total_used: 0,
      },
      "POST /api/life-plans/1/contributions": { transaction: {}, plan: makePlan() },
      ...extra,
    });
  }

  it("fills the suggested amount with one tap and saves it without a question", async () => {
    const user = userEvent.setup();
    const api = open({
      "GET /api/life-plans/1": { ...DETAIL, required_monthly: 750_000 },
    });
    await user.click(await screen.findByRole("button", { name: id.detail.contribute }));
    await user.click(
      screen.getByRole("button", { name: id.detail.contributeSuggest("Rp750.000") }),
    );
    expect(screen.getByLabelText(id.detail.contributeAmount)).toHaveValue("750.000");
    await user.click(screen.getByRole("button", { name: id.detail.contributeConfirm }));
    expect(await screen.findByText(id.detail.contributeDone)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({ amount: 750_000 });
  });

  it("clicking into the field and typing never adds to a suggestion", async () => {
    const user = userEvent.setup();
    open({ "GET /api/life-plans/1": { ...DETAIL, required_monthly: 750_000 } });
    await user.click(await screen.findByRole("button", { name: id.detail.contribute }));
    const amount = screen.getByLabelText(id.detail.contributeAmount);
    await user.click(amount);
    await user.keyboard("3.000.000");
    expect(amount).toHaveValue("3.000.000");
  });

  it("asks before saving more than the Pos Dana still holds", async () => {
    const user = userEvent.setup();
    const api = open();
    await user.click(await screen.findByRole("button", { name: id.detail.contribute }));
    await user.type(screen.getByLabelText(id.detail.contributeAmount), "3000000");
    await user.click(screen.getByRole("button", { name: id.detail.contributeConfirm }));

    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(id.detail.contributeCheckTitle("Rp3.000.000"));
    expect(dialog).toHaveTextContent(id.detail.contributeOverFund("Uang Biru", "Rp2.000.000"));
    expect(dialog).not.toHaveTextContent(id.detail.contributeOverTarget("Rp87.000.000"));
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    // "Periksa lagi" closes the question and nothing is saved.
    await user.click(screen.getByRole("button", { name: id.detail.contributeCheckNo }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    // Going over is still allowed after an explicit yes.
    await user.click(screen.getByRole("button", { name: id.detail.contributeConfirm }));
    await user.click(
      screen.getByRole("button", { name: id.detail.contributeCheckYes("Rp3.000.000") }),
    );
    expect(await screen.findByText(id.detail.contributeDone)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({ amount: 3_000_000 });
  });

  it("asks before saving more than the plan still needs, with the amount in full", async () => {
    const user = userEvent.setup();
    const api = open();
    await user.click(await screen.findByRole("button", { name: id.detail.contribute }));
    await user.type(screen.getByLabelText(id.detail.contributeAmount), "7500003000000");
    await user.click(screen.getByRole("button", { name: id.detail.contributeConfirm }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Setor Rp7.500.003.000.000?");
    expect(dialog).toHaveTextContent(id.detail.contributeOverTarget("Rp87.000.000"));
    expect(dialog).toHaveTextContent(id.detail.contributeOverFund("Uang Biru", "Rp2.000.000"));
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);
  });
});

describe("Detail Rencana milestone", () => {
  it("celebrates a reached milestone once and marks it as seen", async () => {
    const user = userEvent.setup();
    let seen = false;
    const api = renderPage("/rencana/1", {
      "GET /api/life-plans/1": DETAIL,
      "GET /api/mood": () =>
        makeMood({
          celebrations: seen
            ? []
            : [{ plan_id: 1, plan_name: "Menikah", percent: 25, text: "Seperempat jalan!" }],
        }),
      "POST /api/mood/celebrations/seen": () => {
        seen = true;
        return {};
      },
    });
    expect(await screen.findByText("Seperempat jalan!")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: id.beranda.celebrationDismiss }));
    await waitFor(() => expect(screen.queryByText("Seperempat jalan!")).not.toBeInTheDocument());
    expect(api.calls.find((call) => call.path === "/api/mood/celebrations/seen")?.body).toEqual({
      plan_id: 1,
      percent: 25,
    });
  });
});

describe("Pendapatan", () => {
  it("lists reminders with their state and adds a second income reminder", async () => {
    const user = userEvent.setup();
    const api = renderPage("/pendapatan", {
      "GET /api/income-reminders": [
        {
          id: 1,
          name: "Gaji bulanan",
          kind: "main",
          cadence: "monthly",
          expected_amount: 10_000_000,
          next_due: "2026-11-10",
          state: "overdue",
          days_overdue: 8,
        },
        {
          id: 2,
          name: "Proyek lepas",
          kind: "second_income",
          cadence: "weekly",
          expected_amount: 750_000,
          next_due: "2026-11-25",
          state: "upcoming",
          days_overdue: 0,
        },
      ],
      "POST /api/income-reminders": {},
      "POST /api/income-reminders/1/received": {},
    });
    const overdue = await screen.findByTestId("reminder-1");
    expect(within(overdue).getByText(id.beranda.reminderOverdue(8))).toBeInTheDocument();
    expect(
      within(screen.getByTestId("reminder-2")).getByText(id.pendapatan.upcoming("25 Nov 2026")),
    ).toBeInTheDocument();
    expect(
      within(screen.getByTestId("reminder-2")).getByText(/Mingguan · Pendapatan sampingan/),
    ).toBeInTheDocument();

    await user.click(within(overdue).getByRole("button", { name: id.beranda.reminderReceived }));
    expect(await screen.findByText(id.beranda.reminderDone)).toBeInTheDocument();

    await user.type(screen.getByLabelText(id.pendapatan.name), "Jualan kue");
    await user.selectOptions(screen.getByLabelText(id.pendapatan.kindLabel), "second_income");
    await user.selectOptions(screen.getByLabelText(id.pendapatan.cadenceLabel), "daily");
    await user.type(screen.getByLabelText(id.pendapatan.expected), "150rb");
    await user.click(screen.getByRole("button", { name: id.common.save }));
    expect(await screen.findByText(id.pendapatan.created)).toBeInTheDocument();
    const post = api.calls.find(
      (call) => call.path === "/api/income-reminders" && call.method === "POST",
    );
    expect(post?.body).toMatchObject({
      name: "Jualan kue",
      kind: "second_income",
      cadence: "daily",
      expected_amount: 150_000,
    });
  });
});

describe("Detail Rencana milestone amounts", () => {
  it("rounds an amount up to the rupiah that really reaches the step", async () => {
    renderPage("/rencana/1", {
      "GET /api/life-plans/1": { ...DETAIL, target_amount: 1_001, saved_amount: 0, progress_bp: 0 },
      "GET /api/mood": makeMood(),
    });
    // 25% of Rp1.001 is 250,25: Rp250 is still 24,97%, Rp251 is the first amount there.
    expect(
      within(await screen.findByTestId("milestone-25")).getByText("Rp251"),
    ).toBeInTheDocument();
    expect(within(screen.getByTestId("milestone-50")).getByText("Rp501")).toBeInTheDocument();
    expect(within(screen.getByTestId("milestone-100")).getByText("Rp1.001")).toBeInTheDocument();
  });
});
