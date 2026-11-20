import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { BUBU_PICTURES, makePack, mockApi, stubReducedMotion } from "../test/fixtures";
import { MascotImage, MascotProvider, useMascot } from "./MascotContext";

/** Shows up once the provider has the pack, so a test does not look at the cat face. */
function Loaded() {
  return useMascot().slots.length > 0 ? <span data-testid="pack-loaded" /> : null;
}

async function renderWithPack(
  node: React.ReactNode,
  options: Parameters<typeof makePack>[1] = { pictures: BUBU_PICTURES },
) {
  const pack = makePack("bubu", { name: "Bubu", active: true, ...options });
  mockApi({ "GET /api/mascots": { active: "bubu", packs: [pack] } });
  render(
    <MascotProvider>
      <Loaded />
      {node}
    </MascotProvider>,
  );
  await screen.findByTestId("pack-loaded");
  return pack;
}

describe("MascotImage", () => {
  it("shows the picture of a slot that has no animation, through its fallback", async () => {
    const pack = await renderWithPack(<MascotImage slot="kosong" alt="Bubu santai" />);
    const picture = await screen.findByRole("img", { name: "Bubu santai" });
    expect(picture.tagName).toBe("IMG");
    // `kosong` falls back to `santai` in the pack that ships.
    expect(picture).toHaveAttribute("src", pack.assets.santai);
    expect(picture).not.toHaveClass("mascot-clear");
    expect(document.querySelector("video")).toBeNull();
  });

  it("still takes the older `asset` prop and a plain `src`", async () => {
    const pack = await renderWithPack(
      <>
        <MascotImage asset="hero" alt="lewat asset" />
        <MascotImage src="/api/mascots/lain/assets/x.webp" alt="lewat src" />
      </>,
    );
    expect(await screen.findByRole("img", { name: "lewat asset" })).toHaveAttribute(
      "src",
      pack.assets.hero,
    );
    expect(screen.getByRole("img", { name: "lewat src" })).toHaveAttribute(
      "src",
      "/api/mascots/lain/assets/x.webp",
    );
  });

  it("plays a silent looping clip when the slot has an animation", async () => {
    const pack = await renderWithPack(
      <MascotImage slot="makan" className="bubu-mood" width={120} height={90} />,
      { pictures: ["makan"], clips: ["makan"] },
    );
    const video = document.querySelector("video") as HTMLVideoElement;
    expect(video).toHaveAttribute("src", pack.animations.makan);
    expect(video).toHaveAttribute("poster", pack.assets.makan);
    expect(video).toHaveClass("bubu-mood");
    expect(video).toHaveAttribute("width", "120");
    expect(video).toHaveAttribute("height", "90");
    expect(video.autoplay).toBe(true);
    expect(video.loop).toBe(true);
    expect(video.muted).toBe(true);
    expect(video).toHaveAttribute("playsinline");
    expect(video.controls).toBe(false);
    // Decoration: hidden from screen readers, and no picture next to it.
    expect(video).toHaveAttribute("aria-hidden", "true");
    expect(video).not.toHaveAttribute("role");
    expect(document.querySelector("img")).toBeNull();
  });

  it("names the clip for screen readers when it has an alt", async () => {
    await renderWithPack(<MascotImage slot="senang" alt="Bubu sedang senang" />, {
      clips: ["senang"],
    });
    const video = await screen.findByRole("img", { name: "Bubu sedang senang" });
    expect(video.tagName).toBe("VIDEO");
    expect(video).not.toHaveAttribute("aria-hidden");
  });

  it("shows the picture instead of the clip when the user asks for reduced motion", async () => {
    stubReducedMotion(true);
    const pack = await renderWithPack(<MascotImage slot="senang" alt="Bubu" />, {
      clips: ["senang"],
    });
    const picture = await screen.findByRole("img", { name: "Bubu" });
    expect(picture.tagName).toBe("IMG");
    expect(picture).toHaveAttribute("src", pack.assets.senang);
    expect(document.querySelector("video")).toBeNull();
  });

  it("plays the clip when the user did not ask for reduced motion", async () => {
    stubReducedMotion(false);
    await renderWithPack(<MascotImage slot="senang" alt="Bubu" />, { clips: ["senang"] });
    expect((await screen.findByRole("img", { name: "Bubu" })).tagName).toBe("VIDEO");
  });

  it("falls back to the picture when the clip cannot be loaded", async () => {
    const pack = await renderWithPack(<MascotImage slot="senang" alt="Bubu" className="bubu" />, {
      clips: ["senang"],
    });
    const video = await screen.findByRole("img", { name: "Bubu" });
    expect(video.tagName).toBe("VIDEO");
    fireEvent.error(video);
    const picture = screen.getByRole("img", { name: "Bubu" });
    expect(picture.tagName).toBe("IMG");
    expect(picture).toHaveAttribute("src", pack.assets.senang);
    expect(picture).toHaveClass("bubu");
  });

  it("never plays a clip in the avatar slot", async () => {
    const pack = await renderWithPack(<MascotImage slot="avatar" alt="wajah" />, {
      clips: ["senang", "avatar"],
    });
    const picture = await screen.findByRole("img", { name: "wajah" });
    expect(picture.tagName).toBe("IMG");
    expect(picture).toHaveAttribute("src", pack.assets.senang);
  });

  it("takes a clip that comes with a `src`, and ignores one without", async () => {
    await renderWithPack(
      <>
        <MascotImage src="/a.webp" animationSrc="/a.webm" alt="dengan klip" />
        <MascotImage src="/b.webp" animationSrc={null} alt="tanpa klip" />
      </>,
    );
    expect(screen.getByRole("img", { name: "dengan klip" }).tagName).toBe("VIDEO");
    expect(screen.getByRole("img", { name: "tanpa klip" }).tagName).toBe("IMG");
  });

  it("marks transparent art so that it is not blended into the card", async () => {
    await renderWithPack(
      <>
        <MascotImage slot="senang" alt="gambar" className="bubu-mood" />
        <MascotImage slot="makan" alt="klip" />
        <MascotImage src="/x.webp" transparent={false} alt="paket lain" />
      </>,
      { transparent: true, clips: ["makan"] },
    );
    const picture = await screen.findByRole("img", { name: "gambar" });
    expect(picture).toHaveClass("bubu-mood", "mascot-clear");
    expect(screen.getByRole("img", { name: "klip" })).toHaveClass("mascot-clear");
    // A picture of another pack follows that pack, not the active one.
    expect(screen.getByRole("img", { name: "paket lain" })).not.toHaveClass("mascot-clear");
  });

  it("shows a small cat face while no pack is loaded", () => {
    render(<MascotImage slot="senang" alt="Bubu" />);
    expect(screen.getByRole("img", { name: "Bubu" }).tagName).toBe("SPAN");
  });
});
