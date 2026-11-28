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

  it("shows no date for the version that has been there from the start (C10)", async () => {
    setup(makeStrategy({ effective_from: "2000-01-01", since_start: true }));
    expect(await screen.findByText(id.strategi.effectiveFromStart)).toBeInTheDocument();
    expect(screen.queryByText(/2000/)).not.toBeInTheDocument();
  });

  it("shows the month of a version the user saved", async () => {
    setup();
    expect(
      await screen.findByText(id.strategi.effectiveFrom(formatMonth("2026-01"))),
    ).toBeInTheDocument();
    expect(screen.queryByText(id.strategi.effectiveFromStart)).not.toBeInTheDocument();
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

  it("schedules for next month, shows the waiting card, and cancels it with one DELETE", async () => {
    const user = userEvent.setup();
    const next = shiftMonth(currentMonth(), 1);
    type Waiting = NonNullable<ReturnType<typeof makeStrategy>["scheduled"]>;
    let waiting: Waiting | null = null;
    const api = setup(makeStrategy(), {
      // The server is the one that knows what waits: every read reports it.
      "GET /api/strategies/active": () => makeStrategy({ scheduled: waiting }),
      "POST /api/strategies": (body: unknown) => {
        waiting = {
          name: "3 Warna Uang",
          template_key: "tiga_warna_uang",
          effective_from: (body as { effective_from: string }).effective_from,
          is_modified: false,
          funds: makeStrategy().funds,
        };
        return makeStrategy({ scheduled: waiting });
      },
      "DELETE /api/strategies/scheduled": () => {
        waiting = null;
        return undefined;
      },
    });

    await screen.findByRole("button", { name: id.strategi.save });
    expect(screen.queryByText(id.strategi.scheduledTitle)).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(id.strategi.effective), { target: { value: next } });
    await user.click(screen.getByRole("button", { name: id.strategi.schedule }));

    // The "pending change" card names the month it starts in.
    expect(await screen.findByText(id.strategi.scheduledTitle)).toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledFrom(formatMonth(next)))).toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledFrom(formatMonth(next)))).toHaveTextContent(
      `Berlaku mulai ${formatMonth(next)}`,
    );
    expect(screen.getByTestId("scheduled-funds")).toBeInTheDocument();
    expect(api.calls.filter((call) => call.method === "DELETE")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: id.strategi.scheduledCancel }));
    await waitFor(() =>
      expect(screen.queryByText(id.strategi.scheduledTitle)).not.toBeInTheDocument(),
    );
    const deletes = api.calls.filter((call) => call.method === "DELETE");
    expect(deletes.map((call) => call.path)).toEqual(["/api/strategies/scheduled"]);
    expect(screen.queryByTestId("scheduled-funds")).not.toBeInTheDocument();
    expect(
      screen.queryByText(id.strategi.scheduledFrom(formatMonth(next))),
    ).not.toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledCancelled)).toBeInTheDocument();
  });

  it("keeps the waiting card and says why when the cancel is refused", async () => {
    const user = userEvent.setup();
    const scheduled = {
      name: "3 Warna Uang",
      template_key: "tiga_warna_uang",
      effective_from: "2026-12-01",
      is_modified: false,
      funds: makeStrategy().funds,
    };
    setup(makeStrategy({ scheduled }), {
      "DELETE /api/strategies/scheduled": () =>
        new Response(JSON.stringify({ detail: "Tidak ada perubahan yang menunggu." }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
    });
    await user.click(await screen.findByRole("button", { name: id.strategi.scheduledCancel }));
    expect(await screen.findByText("Tidak ada perubahan yang menunggu.")).toBeInTheDocument();
    expect(screen.getByText(id.strategi.scheduledTitle)).toBeInTheDocument();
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
