import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Settings } from "../api/types";
import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { MascotProvider } from "../mascot/MascotContext";
import { makeStrategy, makeTransaction, mockApi } from "../test/fixtures";
import Pengaturan from "./Pengaturan";

const SETTINGS: Settings = {
  mood: { sedih_days: 3, marah_days: 7, disiplin_sedih: 60, disiplin_marah: 30 },
  mascot_pack: "bubu",
  ai: { provider: "none", model: "", enabled: false },
  data_dir: "/tmp/bububook-test-data",
  port: 8787,
};

const pack = (packId: string, name: string, active: boolean) => ({
  id: packId,
  name,
  author: "BubuBook",
  description: "",
  version: "1.0.0",
  active,
  assets: { senang: `/api/mascots/${packId}/assets/senang.webp` },
  declared: ["senang"],
});

function renderPage(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/settings": SETTINGS,
    "GET /api/health": {
      status: "ok",
      app: "BubuBook",
      version: "0.1.0",
      ai_provider: "none",
      frontend_built: true,
    },
    "GET /api/strategies/active": makeStrategy(),
    "GET /api/mascots": {
      active: "bubu",
      packs: [pack("bubu", "Bubu", true), pack("mimi", "Mimi", false)],
    },
    "GET /api/accounts": [],
    ...routes,
  });
  render(
    <MemoryRouter>
      <ToastProvider>
        <MascotProvider>
          <Pengaturan />
        </MascotProvider>
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

describe("Pengaturan", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.classList.remove("dark");
  });

  it("shows the AI provider, data folder, and strategy as the backend reports them", async () => {
    renderPage({
      "GET /api/settings": {
        ...SETTINGS,
        ai: { provider: "ollama", model: "contoh-model", enabled: true },
      },
    });
    const provider = await screen.findByTestId("ai-provider");
    expect(provider).toHaveTextContent(id.pengaturan.aiProvider.ollama);
    expect(provider).toHaveTextContent(id.pengaturan.aiOn);
    expect(screen.getByText("contoh-model")).toBeInTheDocument();
    expect(screen.getByTestId("data-dir")).toHaveTextContent("/tmp/bububook-test-data");
    expect(screen.getByText(id.pengaturan.port(8787))).toBeInTheDocument();
    expect(await screen.findByText("3 Warna Uang")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: id.pengaturan.strategyOpen })).toHaveAttribute(
      "href",
      "/strategi",
    );
    expect(screen.getByText(id.pengaturan.backupHint)).toBeInTheDocument();
    // Rules and categories have their own page, linked from here.
    expect(screen.getByRole("link", { name: id.pengaturan.categoriesOpen })).toHaveAttribute(
      "href",
      "/kategori",
    );
    expect(screen.getByRole("link", { name: id.pengaturan.exportAllocations })).toHaveAttribute(
      "href",
      "/api/allocations/export",
    );
    expect(screen.getByRole("link", { name: id.pengaturan.backupDownload })).toHaveAttribute(
      "href",
      "/api/backup",
    );
    expect(await screen.findByText(id.pengaturan.version("0.1.0"))).toBeInTheDocument();
  });

  it("switches between the light and the dark theme and remembers it", async () => {
    const user = userEvent.setup();
    renderPage();
    await user.click(screen.getByRole("tab", { name: id.pengaturan.themeDark }));
    expect(document.documentElement).toHaveClass("dark");
    expect(window.localStorage.getItem("bububook.theme")).toBe("dark");
    expect(screen.getByRole("tab", { name: id.pengaturan.themeDark })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await user.click(screen.getByRole("tab", { name: id.pengaturan.themeLight }));
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("saves mood thresholds and refuses a marah limit that comes before sedih", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "PUT /api/settings": (body: unknown) => ({
        ...SETTINGS,
        mood: (body as { mood: Settings["mood"] }).mood,
      }),
    });
    const marah = await screen.findByLabelText(id.pengaturan.marahDays);
    const form = marah.closest("form") as HTMLFormElement;
    const save = within(form).getByRole("button", { name: id.common.save });

    await user.clear(marah);
    await user.type(marah, "2");
    expect(within(form).getByRole("alert")).toHaveTextContent(id.pengaturan.moodInvalid);
    expect(save).toBeDisabled();

    await user.clear(marah);
    await user.type(marah, "10");
    expect(save).toBeEnabled();
    await user.click(save);
    expect(await screen.findByText(id.pengaturan.moodSaved)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "PUT")?.body).toEqual({
      mood: { sedih_days: 3, marah_days: 10, disiplin_sedih: 60, disiplin_marah: 30 },
    });
  });

  it("lets the user pick another mascot pack", async () => {
    const user = userEvent.setup();
    const api = renderPage({ "PUT /api/settings": { ...SETTINGS, mascot_pack: "mimi" } });
    const bubu = await screen.findByTestId("pack-bubu");
    expect(within(bubu).getByText(id.pengaturan.mascotActive)).toBeInTheDocument();
    await user.click(
      within(screen.getByTestId("pack-mimi")).getByRole("button", {
        name: id.pengaturan.mascotUse,
      }),
    );
    expect(await screen.findByText(id.pengaturan.mascotChanged("Mimi"))).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "PUT")?.body).toEqual({ mascot_pack: "mimi" });
  });

  it("exports every transaction to a CSV file built in the browser", async () => {
    const user = userEvent.setup();
    const blobs: Blob[] = [];
    vi.stubGlobal(
      "URL",
      Object.assign(URL, {
        createObjectURL: (blob: Blob) => {
          blobs.push(blob);
          return "blob:test";
        },
        revokeObjectURL: () => undefined,
      }),
    );
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);
    renderPage({
      "GET /api/categories": [],
      "GET /api/transactions": {
        items: [makeTransaction({ description: "=HYPERLINK(1)", amount: -25_000 })],
        total: 1,
        limit: 500,
        offset: 0,
      },
    });
    await user.click(await screen.findByRole("button", { name: id.pengaturan.exportTransactions }));
    expect(await screen.findByText(id.pengaturan.exportDone(1))).toBeInTheDocument();
    expect(click).toHaveBeenCalledTimes(1);
    const text = await blobs[0]?.text();
    expect(text).toContain(id.pengaturan.csvHeader.join(","));
    expect(text).toContain("'=HYPERLINK(1)");
    expect(text).toContain("-25000");
  });

  it("adds an account", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/accounts": {
        id: 1,
        name: "Dompet",
        type: "cash",
        institution: null,
        masked_number: null,
        currency: "IDR",
      },
    });
    expect(await screen.findByText(id.pengaturan.accountsEmpty)).toBeInTheDocument();
    await user.type(screen.getByLabelText(id.pengaturan.accountName), "Dompet");
    await user.selectOptions(screen.getByLabelText(id.pengaturan.accountType), "cash");
    await user.click(screen.getByRole("button", { name: id.pengaturan.accountAdd }));
    await waitFor(() =>
      expect(api.calls.find((call) => call.method === "POST")?.body).toEqual({
        name: "Dompet",
        type: "cash",
        institution: null,
      }),
    );
    expect(await screen.findByText(id.pengaturan.accountAdded)).toBeInTheDocument();
  });
});
