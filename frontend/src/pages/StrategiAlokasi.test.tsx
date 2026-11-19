import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { currentMonth, formatMonth, shiftMonth } from "../lib/dates";
import { makeFundMonth, makeStrategy, mockApi, TEMPLATES } from "../test/fixtures";
import StrategiAlokasi from "./StrategiAlokasi";

function setup(strategy = makeStrategy(), extra: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/strategies/active": strategy,
    "GET /api/strategy-templates": TEMPLATES,
    "GET /api/funds/summary": {
      month: "2026-11",
      strategy: null,
      funds: [makeFundMonth()],
      total_allocated: 6_000_000,
      total_used: 3_000_000,
    },
    ...extra,
  });
  render(
    <MemoryRouter>
      <ToastProvider>
        <StrategiAlokasi />
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

describe("Strategi Alokasi", () => {
  it("shows the original method without the reset button", async () => {
    setup();
    expect(await screen.findByText(id.strategi.original)).toBeInTheDocument();
    expect(screen.queryByText(id.strategi.modified)).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: id.strategi.reset("3 Warna Uang") }),
    ).not.toBeInTheDocument();
    expect(screen.getByText(id.app.methodCredit)).toBeInTheDocument();
  });

  it('labels a changed strategy "Dimodifikasi" and restores 3 Warna Uang in one tap', async () => {
    const user = userEvent.setup();
    const modified = makeStrategy({ id: 2, is_modified: true });
    const api = setup(modified, { "POST /api/strategies": makeStrategy({ id: 3 }) });

    expect(await screen.findByText("Dimodifikasi")).toBeInTheDocument();
    const reset = screen.getByRole("button", { name: "Kembalikan ke 3 Warna Uang" });
    await user.click(reset);

    expect(await screen.findByText(id.strategi.original)).toBeInTheDocument();
    expect(screen.queryByText("Dimodifikasi")).not.toBeInTheDocument();
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.path).toBe("/api/strategies");
    expect(post?.body).toEqual({ template_key: "tiga_warna_uang" });
  });

  it("shows the server's message when a save is refused", async () => {
    const user = userEvent.setup();
    setup(makeStrategy(), {
      "POST /api/strategies": () =>
        new Response(JSON.stringify({ detail: "Total persentase harus tepat 100%." }), {
          status: 422,
        }),
    });
    await user.click(await screen.findByRole("button", { name: id.strategi.save }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Total persentase harus tepat 100%.",
    );
  });

  it("shows a scheduled change with its month and lets the user cancel it", async () => {
    const user = userEvent.setup();
    const scheduled = {
      name: "3 Warna Uang",
      template_key: "tiga_warna_uang",
      effective_from: "2026-12-01",
      is_modified: true,
      funds: makeStrategy().funds.map((fund) => ({
        ...fund,
        percent: fund.key === "merah" ? 5000 : fund.key === "biru" ? 3000 : fund.percent,
      })),
    };
    let waiting: typeof scheduled | null = scheduled;
    const api = setup(makeStrategy(), {
      "GET /api/strategies/active": () => makeStrategy({ scheduled: waiting }),
      "DELETE /api/strategies/scheduled": () => {
        waiting = null;
        return undefined;
      },
    });

    expect(await screen.findByText(id.strategi.scheduledTitle)).toBeInTheDocument();
    expect(screen.getByText("Berlaku mulai Desember 2026")).toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledNote)).toBeInTheDocument();
    const funds = within(screen.getByTestId("scheduled-funds"));
    expect(funds.getByText("50%")).toBeInTheDocument();
    expect(funds.getByText("30%")).toBeInTheDocument();
    // The strategy in force is still the original one.
    expect(screen.getByText(id.strategi.original)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: id.strategi.scheduledCancel }));
    await waitFor(() =>
      expect(screen.queryByText(id.strategi.scheduledTitle)).not.toBeInTheDocument(),
    );
    expect(api.calls.some((call) => call.method === "DELETE")).toBe(true);
    expect(screen.getByText(id.strategi.scheduledCancelled)).toBeInTheDocument();
  });

  it("schedules a change when a coming month is picked", async () => {
    const user = userEvent.setup();
    const next = shiftMonth(currentMonth(), 1);
    const api = setup(makeStrategy(), {
      "POST /api/strategies": (body: unknown) =>
        makeStrategy({
          scheduled: {
            name: "3 Warna Uang",
            template_key: "tiga_warna_uang",
            effective_from: (body as { effective_from: string }).effective_from,
            is_modified: false,
            funds: makeStrategy().funds,
          },
        }),
    });

    const save = await screen.findByRole("button", { name: id.strategi.save });
    fireEvent.change(screen.getByLabelText(id.strategi.effective), { target: { value: next } });
    expect(
      screen.getByText(id.strategi.effectiveFutureHint(formatMonth(next))),
    ).toBeInTheDocument();
    expect(save).toHaveTextContent(id.strategi.schedule);
    await user.click(save);

    expect(
      await screen.findByText(id.strategi.scheduledDone(formatMonth(next))),
    ).toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledFrom(formatMonth(next)))).toBeInTheDocument();
    const post = api.calls.find((call) => call.method === "POST");
    expect((post?.body as { effective_from: string }).effective_from).toBe(`${next}-01`);
  });
});
