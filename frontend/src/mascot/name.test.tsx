import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../App";
import { id } from "../i18n/id";
import { BUBU_PICTURES, makeDashboard, makePack, mockApi } from "../test/fixtures";
import { withCharacterName } from "./name";

const DEFAULT_NAME = /\bBubu\b/;

/** Everything a user can read or hear: the text of the page and the alt texts. */
function readableText(): string {
  const alts = Array.from(document.querySelectorAll("[alt], [aria-label], [title]")).flatMap(
    (node) => [
      node.getAttribute("alt"),
      node.getAttribute("aria-label"),
      node.getAttribute("title"),
    ],
  );
  return [document.body.textContent, ...alts].join(" ");
}

function renderAt(path: string, packName: string) {
  if (path !== "/onboarding") window.localStorage.setItem("bububook.onboarded", "1");
  // The mood texts come from the backend, which writes the pack's name itself.
  const dashboard: unknown = JSON.parse(
    JSON.stringify(makeDashboard()).replace(/Bubu(?!Book)/g, packName),
  );
  mockApi({
    "GET /api/mascots": {
      active: "uji",
      packs: [makePack("uji", { name: packName, active: true, pictures: BUBU_PICTURES })],
    },
    "GET /api/dashboard": dashboard,
    "GET /api/transactions": { items: [], total: 0, limit: 3, offset: 0 },
    "GET /api/accounts": [],
    "GET /api/categories": [],
    "GET /api/rules": [],
    "GET /api/imports": [],
    "GET /api/life-plans": { items: [], fund_warnings: [] },
  });
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("the character's name in fixed copy (E2E round 2, C6)", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("puts the pack's name where the copy names the character, and keeps BubuBook", () => {
    expect(withCharacterName("Bubu sedang membaca, BubuBook tetap.", "Uji")).toBe(
      "Uji sedang membaca, BubuBook tetap.",
    );
    expect(withCharacterName(id.nav.groups.home, "Si $& Oren")).toBe("Beranda & Si $& Oren");
    expect(withCharacterName(id.catat.title, "Bubu")).toBe(id.catat.title);
    expect(withCharacterName(id.catat.title, "")).toBe(id.catat.title);
  });

  it("says the other character's name on the not-found page", async () => {
    renderAt("/alamat-yang-tidak-ada", "Uji");
    expect(
      await screen.findByText(
        `${id.nav.notFoundTitle}. ${id.nav.notFoundBody.replace("Bubu", "Uji")}`,
      ),
    ).toBeInTheDocument();
  });

  it.each(["/", "/catat", "/impor", "/rencana", "/pengaturan", "/kategori", "/onboarding"])(
    "leaves no default name on %s when another pack is active",
    async (path) => {
      renderAt(path, "Uji");
      // The pack has loaded once its name shows up somewhere in the copy.
      await waitFor(() => expect(readableText()).toMatch(/\bUji\b/));
      expect(readableText()).not.toMatch(DEFAULT_NAME);
    },
  );
});
