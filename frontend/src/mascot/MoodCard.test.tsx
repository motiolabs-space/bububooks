import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { id } from "../i18n/id";
import { makeMood } from "../test/fixtures";
import { MoodCard } from "./MoodCard";

describe("MoodCard", () => {
  it("shows the senang state with both meters and the streak", () => {
    render(<MoodCard mood={makeMood()} />);
    const card = screen.getByTestId("mood-card");
    expect(card).toHaveAttribute("data-mood", "senang");
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(
      id.mood.headline.senang("Bubu"),
    );
    expect(screen.getByText(/Nyam! Catatanmu rapi/)).toBeInTheDocument();
    expect(screen.getByText(id.mood.streak(12))).toBeInTheDocument();

    const kenyang = screen.getByRole("progressbar", { name: id.mood.kenyang });
    expect(kenyang).toHaveAttribute("aria-valuenow", "100");
    const disiplin = screen.getByRole("progressbar", { name: id.mood.disiplin });
    expect(disiplin).toHaveAttribute("aria-valuenow", "92");

    const picture = screen.getByRole("img", { name: "Bubu sedang senang" });
    expect(picture).toHaveAttribute("src", "/api/mascots/bubu/assets/bubu-senang.webp");
    expect(card.querySelector(".hero")).not.toHaveClass("coral", "blue");
  });

  it("shows the sedih state in the blue hero", () => {
    render(
      <MoodCard
        mood={makeMood({
          mood: "sedih",
          expression: "sedih",
          kenyang: 58,
          disiplin: 80,
          streak: 0,
          days_without_record: 3,
          recorded_today: false,
          checkin: null,
          message: "Bubu kangen kabar keuanganmu. Cerita sedikit, yuk?",
          mascot: {
            pack: "bubu",
            name: "Bubu",
            asset_url: "/api/mascots/bubu/assets/bubu-lapar.webp",
            mood_asset_url: "/api/mascots/bubu/assets/bubu-lapar.webp",
            avatar_url: "/api/mascots/bubu/assets/bubu-avatar.webp",
          },
        })}
      />,
    );
    const card = screen.getByTestId("mood-card");
    expect(card).toHaveAttribute("data-mood", "sedih");
    expect(card.querySelector(".hero")).toHaveClass("blue");
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(
      id.mood.headline.sedih("Bubu"),
    );
    expect(screen.getByRole("img", { name: "Bubu sedang sedih" })).toHaveAttribute(
      "src",
      "/api/mascots/bubu/assets/bubu-lapar.webp",
    );
    expect(screen.getByRole("progressbar", { name: id.mood.kenyang })).toHaveAttribute(
      "aria-valuenow",
      "58",
    );
  });

  it("shows the marah state in the coral hero, with its reasons", () => {
    render(
      <MoodCard
        mood={makeMood({
          mood: "marah",
          expression: "marah",
          kenyang: 0,
          disiplin: 35,
          streak: 0,
          days_without_record: 7,
          recorded_today: false,
          checkin: null,
          message: "Hmph! Bubu pura-pura cuek dulu.",
          reasons: [
            { code: "no_record_long", tone: "warning", text: "Sudah 7 hari tanpa catatan." },
            { code: "fund_over", tone: "warning", text: "Uang Merah kelewat jatah." },
          ],
          mascot: null,
        })}
      />,
    );
    const card = screen.getByTestId("mood-card");
    expect(card).toHaveAttribute("data-mood", "marah");
    expect(card.querySelector(".hero")).toHaveClass("coral");
    expect(screen.getByText(id.mood.moodPill(id.moodName.marah))).toBeInTheDocument();
    const reasons = screen.getByRole("list", { name: id.mood.reasonsTitle });
    expect(within(reasons).getAllByRole("listitem")).toHaveLength(2);
    expect(within(reasons).getByText(/Sudah 7 hari tanpa catatan/)).toBeInTheDocument();
    // No pack picture: the fallback still names the mood for screen readers.
    expect(screen.getByRole("img", { name: "Bubu sedang marah" })).toBeInTheDocument();
  });

  it("shows the supportive Darurat line, the check-in note, and the actions", () => {
    render(
      <MoodCard
        mood={makeMood({
          support: "Yang penting kamu sehat dan aman dulu.",
          checkin: "no_transaction_today",
        })}
        actions={<button type="button">{id.mood.feed}</button>}
      />,
    );
    expect(screen.getByText("Yang penting kamu sehat dan aman dulu.")).toBeInTheDocument();
    expect(screen.getByText(id.mood.checkedIn)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: id.mood.feed })).toBeInTheDocument();
  });
});
