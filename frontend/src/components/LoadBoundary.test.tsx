import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { lazy, Suspense } from "react";
import { describe, expect, it, vi } from "vitest";

import { id } from "../i18n/id";
import { MascotProvider } from "../mascot/MascotContext";
import { mockApi } from "../test/fixtures";
import { LoadBoundary } from "./LoadBoundary";

describe("LoadBoundary", () => {
  it("shows its children while nothing fails", () => {
    render(
      <LoadBoundary>
        <p>isi halaman</p>
      </LoadBoundary>,
    );
    expect(screen.getByText("isi halaman")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("offers a reload when a lazy screen cannot be fetched (a stale tab after an update)", async () => {
    mockApi({});
    // React reports the caught error on the console; keep the test output clean.
    vi.spyOn(console, "error").mockImplementation(() => {});
    const Missing = lazy(() => Promise.reject(new TypeError("Failed to fetch module")));
    const onReload = vi.fn();
    render(
      <MascotProvider>
        <LoadBoundary onReload={onReload}>
          <Suspense fallback={<p>memuat</p>}>
            <Missing />
          </Suspense>
        </LoadBoundary>
      </MascotProvider>,
    );

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(id.nav.loadFailedTitle);
    expect(alert).toHaveTextContent(id.nav.loadFailedBody);
    await userEvent.click(screen.getByRole("button", { name: id.nav.loadFailedCta }));
    expect(onReload).toHaveBeenCalledTimes(1);
  });
});
