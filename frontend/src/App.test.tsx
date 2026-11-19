import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "./App";
import { id } from "./i18n/id";
import { makeDashboard, makeFundMonth, makeMood, mockApi } from "./test/fixtures";

const MASCOTS = {
  active: "bubu",
  packs: [
    {
      id: "bubu",
      name: "Bubu",
      author: "BubuBook",
      description: "",
      version: "1.0.0",
      active: true,
      assets: {
        senang: "/api/mascots/bubu/assets/bubu-senang.webp",
        santai: "/api/mascots/bubu/assets/bubu-santai.webp",
        avatar: "/api/mascots/bubu/assets/bubu-avatar.webp",
      },
      declared: ["senang", "santai", "avatar"],
    },
  ],
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("App", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("opens on Beranda with Bubu, the meters, the summary, and the Pos Dana bars", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/dashboard": makeDashboard({
        funds: {
          ...makeDashboard().funds,
          funds: [
            makeFundMonth({
              used: 7_000_000,
              remaining: -1_000_000,
              percent_used: 11667,
              is_negative: true,
            }),
          ],
        },
        reminders: {
          due: [
            {
              id: 5,
              name: "Gaji bulanan",
              kind: "main",
              cadence: "monthly",
              expected_amount: 2_500_000,
              next_due: "2026-11-15",
              state: "overdue",
              days_overdue: 3,
            },
          ],
        },
      }),
    });
    renderAt("/");

    expect(await screen.findByTestId("mood-card")).toHaveAttribute("data-mood", "senang");
    expect(screen.getAllByRole("link", { name: id.mood.feed })[0]).toHaveAttribute(
      "href",
      "/catat",
    );
    expect(screen.getByText("Rp10.000.000")).toBeInTheDocument();
    expect(screen.getByText("Rp3.250.000")).toBeInTheDocument();
    expect(screen.getByText("Rp6.250.000")).toBeInTheDocument();

    // A negative Pos Dana is flagged and gets a comment and a pointer to Tips Keuangan.
    const fund = screen.getByTestId("fund-merah");
    expect(fund).toHaveAttribute("data-negative", "true");
    expect(within(fund).getByText(/kelewat Rp1.000.000/)).toHaveClass("negative");
    expect(screen.getByRole("link", { name: id.beranda.tipsHint })).toHaveAttribute(
      "href",
      "/tips",
    );

    expect(screen.getByText("Menikah")).toBeInTheDocument();
    expect(screen.getByText("Gaji bulanan")).toBeInTheDocument();
    expect(screen.getByText(id.beranda.reminderOverdue(3))).toBeInTheDocument();
    // The sidebar credits the method in one neutral line.
    expect(screen.getAllByText(new RegExp(id.app.methodCredit)).length).toBeGreaterThan(0);
  });

  it("shows the marah state and offers the check-in when nothing was recorded", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/dashboard": makeDashboard({
        mood: makeMood({
          mood: "marah",
          expression: "marah",
          kenyang: 0,
          recorded_today: false,
          checkin: null,
          days_without_record: 8,
        }),
      }),
    });
    renderAt("/");
    expect(await screen.findByTestId("mood-card")).toHaveAttribute("data-mood", "marah");
    expect(screen.getByRole("button", { name: id.mood.checkIn })).toBeEnabled();
  });

  it("sends a first-time user with an empty book to Onboarding", async () => {
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/accounts": [],
      "GET /api/transactions": { items: [], total: 0, limit: 1, offset: 0 },
    });
    renderAt("/");
    expect(await screen.findByTestId("onboarding")).toBeInTheDocument();
  });

  it("goes straight to the app when the book already has data", async () => {
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/accounts": [],
      "GET /api/transactions": { items: [], total: 3, limit: 1, offset: 0 },
      "GET /api/dashboard": makeDashboard(),
    });
    renderAt("/");
    expect(await screen.findByTestId("mood-card")).toBeInTheDocument();
    expect(window.localStorage.getItem("bububook.onboarded")).toBe("1");
  });

  it("shows a friendly error when the server cannot be reached", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({});
    renderAt("/");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: id.common.retry })).toBeInTheDocument();
  });
});
