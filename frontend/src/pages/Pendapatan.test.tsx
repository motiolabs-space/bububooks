import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Reminder } from "../api/types";
import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { mockApi } from "../test/fixtures";
import Pendapatan from "./Pendapatan";

const GAJI: Reminder = {
  id: 1,
  name: "Gaji bulanan",
  kind: "main",
  cadence: "monthly",
  expected_amount: 8_000_000,
  next_due: "2026-11-10",
  state: "overdue",
  days_overdue: 8,
};

const PROYEK: Reminder = {
  id: 2,
  name: "Proyek lepas",
  kind: "second_income",
  cadence: "weekly",
  expected_amount: 750_000,
  next_due: "2026-11-25",
  state: "upcoming",
  days_overdue: 0,
};

/** A small backend: the list changes with what the page sends. */
function setup(extra: Record<string, unknown> = {}) {
  let list: Reminder[] = [GAJI, PROYEK];
  const api = mockApi({
    "GET /api/income-reminders": () => list,
    "PATCH /api/income-reminders/1": (body: unknown) => {
      const next = { ...GAJI, ...(body as Partial<Reminder>) };
      list = list.map((item) => (item.id === 1 ? next : item));
      return next;
    },
    "DELETE /api/income-reminders/2": () => {
      list = list.filter((item) => item.id !== 2);
      return undefined;
    },
    "POST /api/income-reminders/1/received": () => {
      const next: Reminder = {
        ...GAJI,
        next_due: "2026-12-10",
        state: "upcoming",
        days_overdue: 0,
      };
      list = list.map((item) => (item.id === 1 ? next : item));
      return next;
    },
    ...extra,
  });
  render(
    <ToastProvider>
      <Pendapatan />
    </ToastProvider>,
  );
  return api;
}

describe("Pendapatan", () => {
  it("edits a reminder: the form opens with its values and sends the change", async () => {
    const user = userEvent.setup();
    const api = setup();
    await user.click(
      await screen.findByRole("button", { name: id.pendapatan.editOf("Gaji bulanan") }),
    );

    expect(screen.getByRole("heading", { name: id.pendapatan.editTitle })).toBeInTheDocument();
    const name = screen.getByLabelText(id.pendapatan.name);
    expect(name).toHaveValue("Gaji bulanan");
    expect(screen.getByLabelText(id.pendapatan.expected)).toHaveValue("8.000.000");
    expect(screen.getByLabelText(id.pendapatan.cadenceLabel)).toHaveValue("monthly");

    await user.clear(name);
    await user.type(name, "Gaji kantor");
    await user.clear(screen.getByLabelText(id.pendapatan.expected));
    await user.type(screen.getByLabelText(id.pendapatan.expected), "8,5jt");
    await user.click(screen.getByRole("button", { name: id.common.save }));

    expect(await screen.findByText(id.pendapatan.updated)).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "PATCH")?.body).toEqual({
      name: "Gaji kantor",
      kind: "main",
      cadence: "monthly",
      expected_amount: 8_500_000,
      next_due: "2026-11-10",
    });
    // Back to the empty "add" form, and the list shows the new name.
    expect(screen.getByRole("heading", { name: id.pendapatan.formTitle })).toBeInTheDocument();
    expect(screen.getByLabelText(id.pendapatan.name)).toHaveValue("");
    expect(
      await within(screen.getByTestId("reminder-1")).findByText("Gaji kantor"),
    ).toBeInTheDocument();
  });

  it("leaves the edit form without sending anything on cancel", async () => {
    const user = userEvent.setup();
    const api = setup();
    await user.click(
      await screen.findByRole("button", { name: id.pendapatan.editOf("Proyek lepas") }),
    );
    expect(screen.getByLabelText(id.pendapatan.name)).toHaveValue("Proyek lepas");
    await user.click(screen.getByRole("button", { name: id.common.cancel }));
    expect(screen.getByRole("heading", { name: id.pendapatan.formTitle })).toBeInTheDocument();
    expect(screen.getByLabelText(id.pendapatan.name)).toHaveValue("");
    expect(api.calls.every((call) => call.method === "GET")).toBe(true);
  });

  it("keeps the edit form open with the backend's message when the change is refused", async () => {
    const user = userEvent.setup();
    setup({
      "PATCH /api/income-reminders/1": () =>
        new Response(JSON.stringify({ detail: "Nama pengingat ini sudah dipakai." }), {
          status: 409,
        }),
    });
    await user.click(
      await screen.findByRole("button", { name: id.pendapatan.editOf("Gaji bulanan") }),
    );
    await user.click(screen.getByRole("button", { name: id.common.save }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nama pengingat ini sudah dipakai.");
    expect(screen.getByRole("heading", { name: id.pendapatan.editTitle })).toBeInTheDocument();
    expect(screen.getByLabelText(id.pendapatan.name)).toHaveValue("Gaji bulanan");
  });

  it("deletes a reminder and takes it off the list", async () => {
    const user = userEvent.setup();
    const api = setup();
    await user.click(
      await screen.findByRole("button", { name: id.pendapatan.deleteOf("Proyek lepas") }),
    );
    expect(await screen.findByText(id.pendapatan.deleted)).toBeInTheDocument();
    expect(api.calls.some((call) => call.method === "DELETE")).toBe(true);
    await waitFor(() => expect(screen.queryByTestId("reminder-2")).not.toBeInTheDocument());
    expect(screen.getByTestId("reminder-1")).toBeInTheDocument();
  });

  it("marks an overdue income as received and shows the next due date", async () => {
    const user = userEvent.setup();
    const api = setup();
    const row = await screen.findByTestId("reminder-1");
    expect(row).toHaveAttribute("data-state", "overdue");
    await user.click(within(row).getByRole("button", { name: id.beranda.reminderReceived }));

    expect(await screen.findByText(id.beranda.reminderDone)).toBeInTheDocument();
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.path).toBe("/api/income-reminders/1/received");
    await waitFor(() =>
      expect(screen.getByTestId("reminder-1")).toHaveAttribute("data-state", "upcoming"),
    );
    expect(
      within(screen.getByTestId("reminder-1")).getByText(id.pendapatan.upcoming("10 Des 2026")),
    ).toBeInTheDocument();
  });
});
