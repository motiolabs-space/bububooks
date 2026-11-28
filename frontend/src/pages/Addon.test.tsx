import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import type { Addon as AddonEntry } from "../api/types";
import { id } from "../i18n/id";
import { MascotProvider } from "../mascot/MascotContext";
import { makePack, mockApi } from "../test/fixtures";
import Addon from "./Addon";

const text = id.addon;

const GROUP: Record<string, string> = {
  karakter: "karakter",
  toko_karakter: "karakter",
  cloud: "data",
  tabungan: "produk",
  deposito: "produk",
  asuransi: "produk",
  konsultasi: "konsultasi",
};

function entry(key: string, extra: Partial<AddonEntry> = {}): AddonEntry {
  const internal = key === "karakter";
  return {
    key,
    group: GROUP[key] ?? "lain",
    status: internal ? "available" : extra.url ? "link" : "soon",
    route: internal ? "/karakter" : null,
    url: "",
    partner: "",
    note: "",
    ...extra,
  };
}

/** What the shipped `content/addons.json` gives: one feature, six entries not set up. */
const SHIPPED = Object.keys(GROUP).map((key) => entry(key));

function renderPage(addons: unknown) {
  const api = mockApi({
    "GET /api/mascots": { active: "bubu", packs: [makePack("bubu", { active: true })] },
    ...(addons === undefined ? {} : { "GET /api/addons": addons }),
  });
  render(
    <MemoryRouter>
      <MascotProvider>
        <Addon />
      </MascotProvider>
    </MemoryRouter>,
  );
  return api;
}

const card = (key: string) => screen.findByTestId(`addon-${key}`);

describe("Add-on", () => {
  it("groups the shipped catalog: one feature to open, six marked as coming", async () => {
    const api = renderPage(SHIPPED);

    const own = await card("karakter");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(text.title);
    expect(within(own).getByTestId("addon-karakter-status")).toHaveTextContent(
      text.status.available,
    );
    expect(within(own).getByRole("link", { name: text.items.karakter.action })).toHaveAttribute(
      "href",
      "/karakter",
    );

    const groups = screen.getAllByRole("heading", { level: 2 }).map((node) => node.textContent);
    expect(groups).toEqual([
      text.groups.karakter,
      text.groups.data,
      text.groups.produk,
      text.groups.konsultasi,
    ]);
    const inGroup = (group: string) =>
      Array.from(
        screen.getByTestId(`addon-group-${group}`).querySelectorAll("[data-testid$='-status']"),
      ).map((node) => node.getAttribute("data-testid"));
    expect(inGroup("karakter")).toEqual(["addon-karakter-status", "addon-toko_karakter-status"]);
    expect(inGroup("data")).toEqual(["addon-cloud-status"]);
    expect(inGroup("produk")).toEqual([
      "addon-tabungan-status",
      "addon-deposito-status",
      "addon-asuransi-status",
    ]);
    expect(inGroup("konsultasi")).toEqual(["addon-konsultasi-status"]);

    for (const key of Object.keys(GROUP).filter((name) => name !== "karakter")) {
      const soon = screen.getByTestId(`addon-${key}`);
      expect(within(soon).getByTestId(`addon-${key}-status`)).toHaveTextContent(text.status.soon);
      // Nothing to press on an entry that does not exist yet.
      expect(within(soon).queryByRole("link")).not.toBeInTheDocument();
      expect(within(soon).queryByRole("button")).not.toBeInTheDocument();
    }
    // The only link of the whole page is the internal one.
    expect(screen.getAllByRole("link")).toHaveLength(1);

    // The page reads the catalog from the local backend and sends nothing.
    expect(api.calls.filter((call) => call.path !== "/api/mascots")).toEqual([
      { method: "GET", path: "/api/addons", search: "", body: undefined },
    ]);
  });

  it("says plainly what does not exist yet and what works today", async () => {
    renderPage(SHIPPED);
    const cloud = await card("cloud");
    expect(cloud).toHaveTextContent(text.items.cloud.soon);
    expect(cloud).toHaveTextContent("di komputer ini");
    expect(cloud).toHaveTextContent("unduh cadangan di Pengaturan");
    const shop = screen.getByTestId("addon-toko_karakter");
    expect(shop).toHaveTextContent(text.items.toko_karakter.soon);
    expect(shop).toHaveTextContent("Paket Karakter");
    expect(screen.getByTestId("addon-konsultasi")).toHaveTextContent(text.items.konsultasi.soon);
  });

  it("shows one notice on the financial products: other parties, no data, not advice", async () => {
    renderPage(SHIPPED);
    await card("tabungan");
    // `getByRole` fails on a second notice: there is exactly one.
    const notice = screen.getByRole("note");
    expect(notice).toHaveTextContent(text.productNotice);
    expect(screen.getByTestId("addon-group-produk")).toContainElement(notice);
    expect(text.productNotice).toContain("pihak lain");
    expect(text.productNotice).toContain("tidak mengirim datamu");
    expect(text.productNotice).toContain("keluar dari aplikasi");
    expect(text.productNotice).toContain("bukan saran keuangan");
  });

  it("opens the owner's link in a new tab and names the partner", async () => {
    renderPage([
      entry("karakter"),
      entry("tabungan", {
        url: "https://bank.example.test/buka",
        partner: "Bank Contoh",
        note: "Berlaku untuk nasabah baru",
      }),
      entry("deposito"),
    ]);
    const linked = await card("tabungan");
    expect(within(linked).getByTestId("addon-tabungan-status")).toHaveTextContent(text.status.link);
    const link = within(linked).getByRole("link");
    expect(link).toHaveAttribute("href", "https://bank.example.test/buka");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(link).toHaveAccessibleName(text.openLinkAria(text.items.tabungan.title));
    expect(linked).toHaveTextContent(text.partner("Bank Contoh"));
    expect(linked).toHaveTextContent(text.ownerNote("Berlaku untuk nasabah baru"));
    expect(linked).not.toHaveTextContent(text.items.tabungan.soon);
    // The neighbour without a link stays as it was.
    expect(within(screen.getByTestId("addon-deposito")).queryByRole("link")).toBeNull();
    // The cloud card is not in the file, so its group is not drawn.
    expect(screen.queryByTestId("addon-group-data")).not.toBeInTheDocument();
  });

  it("never renders a link that is not a web address", async () => {
    renderPage([
      entry("asuransi", { status: "link", url: "javascript:alert(1)", partner: "Pihak Contoh" }),
      entry("cloud", { status: "available", route: null }),
    ]);
    const bad = await card("asuransi");
    expect(within(bad).getByTestId("addon-asuransi-status")).toHaveTextContent(text.status.soon);
    expect(bad).not.toHaveTextContent("Pihak Contoh");
    expect(screen.getByTestId("addon-cloud-status")).toHaveTextContent(text.status.soon);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("leaves out an entry this build has no words for", async () => {
    renderPage([entry("konsultasi"), entry("pinjaman"), { ...entry("cloud"), group: "lain" }]);
    await card("konsultasi");
    expect(screen.queryByTestId("addon-pinjaman")).not.toBeInTheDocument();
    expect(screen.queryByTestId("addon-cloud")).not.toBeInTheDocument();
  });

  it("still renders when the catalog is empty", async () => {
    renderPage([]);
    expect(await screen.findByText(text.noteEmpty)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(text.title);
  });

  it("still renders when the catalog cannot be loaded", async () => {
    renderPage(undefined);
    expect(await screen.findByText(text.noteError)).toBeInTheDocument();
    expect(screen.queryByText(text.noteEmpty)).not.toBeInTheDocument();
  });

  it("puts no price, rate, or promise in the app's own words", () => {
    const words = JSON.stringify(text, (_key, value: unknown) =>
      typeof value === "function" ? "" : value,
    );
    expect(words).not.toMatch(/Rp|%|\d/);
    expect(words).not.toMatch(/https?:/);
  });
});
