import { render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "./App";
import { id } from "./i18n/id";
import {
  BUBU_PICTURES,
  makeDashboard,
  makeFundMonth,
  makeMood,
  makePack,
  makeStrategy,
  makeTransaction,
  mockApi,
} from "./test/fixtures";

const MASCOTS = {
  active: "bubu",
  packs: [makePack("bubu", { name: "Bubu", active: true, pictures: BUBU_PICTURES })],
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
    const api = mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/transactions": {
        items: [
          makeTransaction({ id: 31, description: "Kopi susu", amount: -48_000 }),
          makeTransaction({
            id: 30,
            description: "Gaji November",
            type: "pemasukan",
            amount: 10_000_000,
            date: "2026-11-15",
          }),
        ],
        total: 2,
        limit: 3,
        offset: 0,
      },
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
    // D9: the feed button lives in the hero only, not in the page heading as well.
    const feed = screen.getAllByRole("link", { name: id.mood.feed });
    expect(feed).toHaveLength(1);
    expect(feed[0]).toHaveAttribute("href", "/catat");
    expect(screen.getByText("Rp10.000.000")).toBeInTheDocument();
    expect(screen.getByText("Rp3.250.000")).toBeInTheDocument();
    expect(screen.getByText("Rp6.250.000")).toBeInTheDocument();
    // C5: under Pengeluaran stands the number of expenses (9), not of all rows (14).
    expect(screen.getByText(id.beranda.transactionCount(9))).toBeInTheDocument();
    expect(screen.queryByText(id.beranda.transactionCount(14))).not.toBeInTheDocument();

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

    // Design 06: the newest transactions sit beside the reminders.
    const recent = await screen.findByTestId("recent-transactions");
    expect(within(recent).getAllByRole("row")).toHaveLength(2);
    expect(within(recent).getByText("Kopi susu")).toBeInTheDocument();
    expect(within(recent).getByText("-Rp48.000")).toHaveClass("negative");
    expect(within(recent).getByText("+Rp10.000.000")).toHaveClass("positive");
    expect(api.calls.find((call) => call.path === "/api/transactions")?.search).toBe("?limit=3");
    expect(screen.getByRole("link", { name: id.beranda.recentLink })).toHaveAttribute(
      "href",
      "/transaksi",
    );

    // The brand mark is the avatar of the mascot (design), and the footer card is pinned
    // by `.side-footer { margin-top: auto }` with no utility overriding it.
    const marks = document.querySelectorAll(".brand img.mark");
    expect(marks.length).toBeGreaterThan(0);
    for (const mark of marks) expect(mark).toHaveAttribute("src", MASCOTS.packs[0]?.assets.avatar);
    expect(document.querySelector(".side-footer")?.className).toBe("side-footer");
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
    // The dashboard does not depend on the recent transactions: a failed load is quiet.
    expect(screen.getByText(id.beranda.recentEmpty)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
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

  it("opens Kategori & Aturan from the sidebar group that holds Pengaturan", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/categories": [],
      "GET /api/rules": [],
      "GET /api/strategies/active": makeStrategy(),
    });
    renderAt("/kategori");
    expect(await screen.findByRole("heading", { name: id.kategori.title })).toBeInTheDocument();
    expect(await screen.findByText(id.kategori.rules.empty)).toBeInTheDocument();

    const sidebar = document.querySelector<HTMLElement>("aside.sidebar");
    expect(sidebar).not.toBeNull();
    const links = within(sidebar as HTMLElement).getAllByRole("link");
    const labels = links.map((link) => link.textContent?.trim());
    const own = links.find((link) => link.getAttribute("href") === "/kategori");
    expect(own).toHaveClass("active");
    expect(own).toHaveTextContent(id.nav.kategori);
    // Same group as Pengaturan: Tips Keuangan, Kategori & Aturan, Pengaturan follow each other.
    const settings = links.find((link) => link.getAttribute("href") === "/pengaturan");
    expect(own?.parentElement).toBe(settings?.parentElement);
    expect(own?.parentElement?.querySelector(".nav-head")).toHaveTextContent(id.nav.groups.more);
    expect(labels.filter((label) => label?.includes(id.nav.kategori))).toHaveLength(1);
    // The top bar names the page.
    expect(document.querySelector(".crumb strong")).toHaveTextContent(id.nav.kategori);
  });

  it("opens Add-on from the sidebar, in the group of Pengaturan", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({
      "GET /api/mascots": MASCOTS,
      "GET /api/addons": [
        {
          key: "karakter",
          group: "karakter",
          status: "available",
          route: "/karakter",
          url: "",
          partner: "",
          note: "",
        },
      ],
    });
    renderAt("/addon");
    expect(await screen.findByRole("heading", { name: id.addon.title })).toBeInTheDocument();
    expect(await screen.findByTestId("addon-karakter")).toBeInTheDocument();

    const sidebar = document.querySelector<HTMLElement>("aside.sidebar") as HTMLElement;
    const links = within(sidebar).getAllByRole("link");
    const own = links.find((link) => link.getAttribute("href") === "/addon");
    const settings = links.find((link) => link.getAttribute("href") === "/pengaturan");
    expect(own).toHaveClass("active");
    expect(own).toHaveTextContent(id.nav.addon);
    expect(own?.parentElement).toBe(settings?.parentElement);
    expect(own?.nextElementSibling).toHaveAttribute("href", "/karakter");
    expect(document.querySelector(".crumb strong")).toHaveTextContent(id.nav.addon);
  });

  it("opens Paket Karakter from the sidebar, next to Pengaturan", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({ "GET /api/mascots": MASCOTS });
    renderAt("/karakter");
    expect(await screen.findByRole("heading", { name: id.karakter.title })).toBeInTheDocument();
    expect(await screen.findByTestId("slot-summary")).toHaveTextContent(
      id.karakter.summary(8, 16, 0, 15),
    );

    const sidebar = document.querySelector<HTMLElement>("aside.sidebar") as HTMLElement;
    const links = within(sidebar).getAllByRole("link");
    const hrefs = links.map((link) => link.getAttribute("href"));
    const own = links.find((link) => link.getAttribute("href") === "/karakter");
    expect(own).toHaveClass("active");
    expect(own).toHaveTextContent(id.nav.karakter);
    expect(hrefs.indexOf("/pengaturan") - hrefs.indexOf("/karakter")).toBe(1);
    expect(document.querySelector(".crumb strong")).toHaveTextContent(id.nav.karakter);
    // The sidebar footer is the `tidur` slot: `santai` in the pack that ships.
    expect(sidebar.querySelector(".side-footer img")).toHaveAttribute(
      "src",
      "/api/mascots/bubu/assets/santai.webp",
    );
  });

  it("uses the `galat` slot on a page that does not exist, and `kosong` in an empty list", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    const pack = makePack("bubu", {
      name: "Bubu",
      active: true,
      pictures: [...BUBU_PICTURES, "galat", "kosong"],
    });
    mockApi({
      "GET /api/mascots": { active: "bubu", packs: [pack] },
      "GET /api/reminders": [],
      "GET /api/income-reminders": [],
    });
    renderAt("/halaman-yang-tidak-ada");
    const message = await screen.findByText(new RegExp(id.nav.notFoundTitle));
    const state = message.closest(".empty-state") as HTMLElement;
    await waitFor(() =>
      expect(state.querySelector("img")).toHaveAttribute(
        "src",
        "/api/mascots/bubu/assets/galat.webp",
      ),
    );
  });

  it("shows a friendly error when the server cannot be reached", async () => {
    window.localStorage.setItem("bububook.onboarded", "1");
    mockApi({});
    renderAt("/");
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: id.common.retry })).toBeInTheDocument();
  });
});
