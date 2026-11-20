import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { MascotProvider } from "../mascot/MascotContext";
import { BUBU_PICTURES, makePack, mockApi, SLOT_CATALOG } from "../test/fixtures";
import Karakter from "./Karakter";

const text = id.karakter;

const bubu = (active: boolean) =>
  makePack("bubu", { name: "Bubu", active, pictures: BUBU_PICTURES });
// A newer pack: transparent art, a few slots of its own, some of them animated.
const mimi = (active: boolean) =>
  makePack("mimi", {
    name: "Mimi",
    active,
    transparent: true,
    pictures: ["makan", "tidur"],
    clips: ["senang", "makan", "santai"],
  });

function renderPage(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/mascots": { active: "bubu", packs: [bubu(true), mimi(false)] },
    ...routes,
  });
  render(
    <ToastProvider>
      <MascotProvider>
        <Karakter />
      </MascotProvider>
    </ToastProvider>,
  );
  return api;
}

const pill = (key: string, kind: "picture" | "animation") =>
  screen.getByTestId(`slot-${key}-${kind}`);

describe("Paket Karakter", () => {
  it("lists the installed packs and marks the active one", async () => {
    renderPage();
    const active = await screen.findByTestId("pack-bubu");
    expect(within(active).getByText("Bubu")).toBeInTheDocument();
    expect(within(active).getByText(text.by("BubuBook", "1.0.0"))).toBeInTheDocument();
    expect(within(active).getByText(text.active)).toBeInTheDocument();
    expect(within(active).getByText(text.viewing)).toBeInTheDocument();
    expect(within(active).queryByRole("button", { name: text.useAria("Bubu") })).toBeNull();

    const other = screen.getByTestId("pack-mimi");
    expect(within(other).getByRole("button", { name: text.useAria("Mimi") })).toBeEnabled();
    expect(within(other).getByRole("button", { name: text.viewAria("Mimi") })).toBeEnabled();
    // How to swap a character, with the pointer to the asset guide.
    expect(screen.getByRole("heading", { name: text.howTitle })).toBeInTheDocument();
    expect(screen.getByText(/mascots\/<id>\//)).toBeInTheDocument();
    expect(screen.getByText(/mascots\/README\.md/)).toBeInTheDocument();
  });

  it("shows all sixteen slots of the active pack with what it has for each", async () => {
    renderPage();
    const card = await screen.findByTestId("slot-card");
    expect(card).toHaveAttribute("data-pack", "bubu");
    expect(screen.getByRole("heading", { name: text.slotsTitle("Bubu") })).toBeInTheDocument();
    expect(screen.getByTestId("slot-summary")).toHaveTextContent(text.summary(8, 16, 0, 15));
    expect(within(card).getAllByRole("listitem")).toHaveLength(16);
    for (const [key] of SLOT_CATALOG) {
      const item = screen.getByTestId(`slot-${key}`);
      const info = text.slots[key as keyof typeof text.slots];
      expect(item).toHaveTextContent(info.name);
      expect(item).toHaveTextContent(info.where);
      expect(item).toHaveTextContent(info.activity);
      expect(within(item).getByText(key)).toBeInTheDocument();
    }

    // Own pictures, and fallbacks named after the slot whose picture is shown.
    expect(pill("senang", "picture")).toHaveTextContent(text.pictureOwn);
    expect(pill("makan", "picture")).toHaveTextContent(text.pictureFallback("Senang"));
    expect(pill("impor", "picture")).toHaveTextContent(text.pictureFallback("Waspada"));
    expect(pill("tidur", "picture")).toHaveTextContent(text.pictureFallback("Santai"));
    expect(pill("senang", "animation")).toHaveTextContent(text.animationNone);
    expect(pill("avatar", "animation")).toHaveTextContent(text.animationUnused);

    // The preview is what the app shows in that place: the picture of the fallback.
    const preview = within(screen.getByTestId("slot-impor")).getByRole("img");
    expect(preview.tagName).toBe("IMG");
    expect(preview).toHaveAttribute("src", "/api/mascots/bubu/assets/waspada.webp");
    expect(preview).not.toHaveClass("mascot-clear");
    expect(document.querySelector("video")).toBeNull();
  });

  it("inspects another pack without activating it", async () => {
    const user = userEvent.setup();
    const api = renderPage();
    await user.click(await screen.findByRole("button", { name: text.viewAria("Mimi") }));

    expect(screen.getByTestId("slot-card")).toHaveAttribute("data-pack", "mimi");
    expect(screen.getByRole("heading", { name: text.slotsTitle("Mimi") })).toBeInTheDocument();
    expect(screen.getByTestId("slot-summary")).toHaveTextContent(text.summary(5, 16, 3, 15));
    expect(screen.getByText(text.transparentYes)).toBeInTheDocument();
    expect(within(screen.getByTestId("pack-mimi")).getByText(text.viewing)).toBeInTheDocument();
    // Nothing was saved, and Bubu is still the active pack.
    expect(api.calls.some((call) => call.method !== "GET")).toBe(false);
    expect(within(screen.getByTestId("pack-bubu")).getByText(text.active)).toBeInTheDocument();

    expect(pill("makan", "picture")).toHaveTextContent(text.pictureOwn);
    expect(pill("makan", "animation")).toHaveTextContent(text.animationOwn);
    // A clip only: the picture is a fallback, the animation is its own.
    expect(pill("santai", "picture")).toHaveTextContent(text.pictureFallback("Senang"));
    expect(pill("santai", "animation")).toHaveTextContent(text.animationOwn);
    // Nothing of its own: it plays what its fallback plays.
    expect(pill("kosong", "animation")).toHaveTextContent(text.animationFallback);
    // Its own picture and no clip: the clip of a fallback is not borrowed.
    expect(pill("tidur", "animation")).toHaveTextContent(text.animationNone);
    expect(pill("avatar", "animation")).toHaveTextContent(text.animationUnused);

    const playing = within(screen.getByTestId("slot-makan")).getByRole("img");
    expect(playing.tagName).toBe("VIDEO");
    expect(playing).toHaveAttribute("src", "/api/mascots/mimi/assets/makan.webm");
    expect(playing).toHaveAttribute("poster", "/api/mascots/mimi/assets/makan.webp");
    expect(playing).toHaveClass("mascot-clear");
    const still = within(screen.getByTestId("slot-tidur")).getByRole("img");
    expect(still.tagName).toBe("IMG");
  });

  it("switches to another pack and tells the rest of the app", async () => {
    const user = userEvent.setup();
    let active = "bubu";
    const api = renderPage({
      "GET /api/mascots": () => ({
        active,
        packs: [bubu(active === "bubu"), mimi(active === "mimi")],
      }),
      "PUT /api/settings": (body: unknown) => {
        active = (body as { mascot_pack: string }).mascot_pack;
        return { mascot_pack: active };
      },
    });
    await user.click(await screen.findByRole("button", { name: text.useAria("Mimi") }));

    expect(await screen.findByText(text.changed("Mimi"))).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "PUT")?.body).toEqual({ mascot_pack: "mimi" });
    const row = screen.getByTestId("pack-mimi");
    expect(await within(row).findByText(text.active)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: text.useAria("Bubu") })).toBeEnabled();
    // The slot list follows the pack that is active now.
    expect(await screen.findByRole("heading", { name: text.slotsTitle("Mimi") })).toBeVisible();
    // The page and the provider both read the packs again.
    const reads = api.calls.filter((call) => call.path === "/api/mascots");
    expect(reads.length).toBeGreaterThanOrEqual(4);
  });

  it("shows the backend's own message when a pack cannot be used", async () => {
    const user = userEvent.setup();
    const refusal = "Paket maskot itu tidak ditemukan.";
    renderPage({
      "PUT /api/settings": () => new Response(JSON.stringify({ detail: refusal }), { status: 422 }),
    });
    await user.click(await screen.findByRole("button", { name: text.useAria("Mimi") }));
    expect(await screen.findByText(refusal)).toBeInTheDocument();
    expect(within(screen.getByTestId("pack-bubu")).getByText(text.active)).toBeInTheDocument();
  });

  it("says so when no pack can be read", async () => {
    renderPage({ "GET /api/mascots": { active: null, packs: [] } });
    expect(await screen.findByText(text.packsEmpty)).toBeInTheDocument();
    expect(screen.queryByTestId("slot-card")).toBeNull();
  });
});
