import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import App from "./App";
import { id } from "./i18n/id";

function mockFetch(response: Partial<Response> | Error) {
  const fetchMock = vi.fn(() =>
    response instanceof Error ? Promise.reject(response) : Promise.resolve(response as Response),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("App shell", () => {
  it("shows the brand, the greeting, and the method credit", () => {
    mockFetch(new Error("offline"));
    render(<App />);
    expect(screen.getByText(id.app.name)).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(id.shell.title);
    expect(screen.getByText(id.shell.methodCredit)).toBeInTheDocument();
  });

  it("reports a healthy server", async () => {
    const fetchMock = mockFetch({
      ok: true,
      status: 200,
      json: () =>
        Promise.resolve({
          status: "ok",
          app: "bububook",
          version: "0.1.0",
          ai_provider: "none",
          frontend_built: true,
        }),
    });
    render(<App />);
    expect(await screen.findByText(/Server aktif/)).toHaveTextContent("0.1.0");
    expect(fetchMock).toHaveBeenCalledWith("/api/health", expect.anything());
  });

  it("reports an unreachable server without crashing", async () => {
    mockFetch({ ok: false, status: 500 });
    render(<App />);
    expect(await screen.findByText(id.health.error)).toBeInTheDocument();
  });
});
