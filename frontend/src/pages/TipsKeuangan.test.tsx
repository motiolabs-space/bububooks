import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { id } from "../i18n/id";
import { mockApi } from "../test/fixtures";
import TipsKeuangan from "./TipsKeuangan";

const link = (platform: string, url: string) => ({
  platform,
  label: "Coach Ferra Trisiana",
  description: id.tips.platform[platform as keyof typeof id.tips.platform] ?? platform,
  url,
});

describe("Tips Keuangan", () => {
  it("shows a card per configured channel and hides the ones with an empty URL", async () => {
    const api = mockApi({
      "GET /api/tips/links": [
        link("instagram", "https://example.test/ig"),
        link("tiktok", ""),
        link("youtube", "   "),
      ],
    });
    render(<TipsKeuangan />);

    const card = await screen.findByTestId("tip-instagram");
    expect(card).toHaveAttribute("href", "https://example.test/ig");
    expect(card).toHaveAttribute("target", "_blank");
    expect(card).toHaveAttribute("rel", "noopener noreferrer");
    expect(card).toHaveTextContent("Coach Ferra Trisiana");
    expect(card).toHaveTextContent("Instagram");
    expect(screen.queryByTestId("tip-tiktok")).not.toBeInTheDocument();
    expect(screen.queryByTestId("tip-youtube")).not.toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByTestId("tips-note")).toHaveTextContent(id.tips.noteOnline);

    // The page only reads the link list from the local backend: nothing is sent out.
    expect(api.calls).toEqual([
      { method: "GET", path: "/api/tips/links", search: "", body: undefined },
    ]);
  });

  it("never renders a link that is not a web address", async () => {
    mockApi({ "GET /api/tips/links": [link("instagram", "javascript:alert(1)")] });
    render(<TipsKeuangan />);
    expect(await screen.findByText(id.tips.noteEmpty)).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("still renders with a friendly note when no channel is configured", async () => {
    mockApi({
      "GET /api/tips/links": [link("instagram", ""), link("tiktok", ""), link("youtube", "")],
    });
    render(<TipsKeuangan />);
    expect(await screen.findByText(id.tips.noteEmpty)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(id.tips.title);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("still renders when the list cannot be loaded", async () => {
    mockApi({});
    render(<TipsKeuangan />);
    expect(await screen.findByText(id.tips.noteError)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(id.tips.title);
  });

  it("blends Bubu's picture into the note card instead of showing a cream box", async () => {
    mockApi({ "GET /api/tips/links": [] });
    render(<TipsKeuangan />);
    const note = await screen.findByTestId("tips-note");
    // The `.bubu-note` rule itself (multiply, or a rounded picture in the dark theme)
    // is checked in theme.test.ts; here only that the picture carries the class.
    expect(note.querySelector(".bubu-note")).not.toBeNull();
  });
});
