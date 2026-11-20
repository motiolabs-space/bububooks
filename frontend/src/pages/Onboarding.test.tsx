import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { makeStrategy, mockApi, TEMPLATES } from "../test/fixtures";
import Onboarding from "./Onboarding";

function renderPage(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/strategies/active": makeStrategy(),
    "GET /api/strategy-templates": TEMPLATES,
    ...routes,
  });
  render(
    <MemoryRouter initialEntries={["/onboarding"]}>
      <ToastProvider>
        <Routes>
          <Route path="/onboarding" element={<Onboarding />} />
          <Route path="/" element={<div data-testid="home" />} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

const next = () => screen.getByRole("button", { name: id.onboarding.next });

describe("Onboarding", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("walks from meeting Bubu through 3 Warna Uang and the split to the first account", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/accounts": {
        id: 1,
        name: "Rekening gaji",
        type: "bank",
        institution: null,
        masked_number: null,
        currency: "IDR",
      },
    });

    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(id.onboarding.meetTitle);
    expect(screen.getByRole("button", { name: id.onboarding.previous })).toBeDisabled();
    await user.click(next());

    // Three short cards, the credit line, and the split example with Emas first.
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(id.onboarding.methodTitle);
    for (const [index, card] of id.onboarding.methodCards.entries()) {
      expect(screen.getByTestId(`method-card-${index + 1}`)).toHaveTextContent(card.title);
      expect(screen.getByText(card.body)).toBeInTheDocument();
    }
    expect(screen.getByText(id.app.methodCredit)).toBeInTheDocument();
    const rows = await screen.findAllByTestId(/^split-/);
    expect(rows[0]).toHaveAttribute("data-testid", "split-emas");
    expect(screen.getByTestId("split-merah")).toHaveTextContent("Rp6.000.000");
    expect(screen.getByTestId("split-emas")).toHaveTextContent("Rp1.000.000");
    await user.click(next());

    // Keep the default split: nothing is saved.
    const split = await screen.findByTestId("current-split");
    expect(within(split).getByText("Uang Merah")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: id.onboarding.keep("3 Warna Uang") }));
    expect(api.calls.some((call) => call.path === "/api/strategies")).toBe(false);

    // First account, then into the app.
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(id.onboarding.accountTitle);
    // D17: one way to save and one way to skip, no second "finish" button.
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      id.onboarding.skip,
      id.onboarding.saveAndFinish,
      id.onboarding.previous,
    ]);
    await user.type(screen.getByLabelText(id.pengaturan.accountName), "Rekening gaji");
    await user.click(screen.getByRole("button", { name: id.onboarding.saveAndFinish }));
    expect(await screen.findByTestId("home")).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({
      name: "Rekening gaji",
      type: "bank",
      institution: null,
    });
    expect(window.localStorage.getItem("bububook.onboarded")).toBe("1");
  });

  it("saves an adjusted split that totals 100% and moves on", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/strategies": makeStrategy({ id: 2, is_modified: true }),
    });
    await user.click(next());
    await user.click(next());
    await user.click(await screen.findByRole("button", { name: id.onboarding.adjust }));

    const save = await screen.findByRole("button", { name: id.strategi.save });
    const merah = screen.getByLabelText(id.strategi.percentOf("Uang Merah"));
    await user.clear(merah);
    await user.type(merah, "50");
    expect(save).toBeDisabled();
    const biru = screen.getByLabelText(id.strategi.percentOf("Uang Biru"));
    await user.clear(biru);
    await user.type(biru, "30");
    expect(save).toBeEnabled();
    await user.click(save);

    expect(await screen.findByText(id.onboarding.strategySaved)).toBeInTheDocument();
    const body = api.calls.find((call) => call.path === "/api/strategies")?.body as {
      funds: Array<{ key: string; percent: number }>;
    };
    expect(body.funds.map((fund) => [fund.key, fund.percent])).toEqual([
      ["emas", 1000],
      ["merah", 5000],
      ["biru", 3000],
      ["hijau", 1000],
    ]);
    expect(screen.getByTestId("onboarding")).toHaveAttribute("data-step", "4");
  });

  it("lets the user skip the account and is not shown again afterwards", async () => {
    const user = userEvent.setup();
    const api = renderPage();
    await user.click(next());
    await user.click(next());
    await user.click(next());
    await user.click(screen.getByRole("button", { name: id.onboarding.skip }));
    expect(await screen.findByTestId("home")).toBeInTheDocument();
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);
    expect(window.localStorage.getItem("bububook.onboarded")).toBe("1");
  });

  it("goes to Beranda when onboarding was already done", () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    renderPage();
    expect(screen.getByTestId("home")).toBeInTheDocument();
  });
});
