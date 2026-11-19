import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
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
});
