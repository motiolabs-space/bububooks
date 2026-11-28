import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import type { ImportFile } from "../api/types";
import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { mockApi } from "../test/fixtures";
import Impor from "./Impor";

function makeImport(overrides: Partial<ImportFile> = {}): ImportFile {
  return {
    id: 1,
    filename: "mutasi.csv",
    source_type: "generic_csv",
    status: "processed",
    error: null,
    row_count: 12,
    duplicate_count: 3,
    account_id: null,
    needs_review: false,
    created_at: "2026-11-18T09:00:00",
    needs_mapping: false,
    confidence: 0.9,
    skipped_count: 0,
    ...overrides,
  };
}

function setup(routes: Record<string, unknown>) {
  const api = mockApi({ "GET /api/accounts": [], "GET /api/imports": [], ...routes });
  render(
    <MemoryRouter>
      <ToastProvider>
        <Impor />
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

const FILE = new File(["tanggal,keterangan,jumlah\n"], "mutasi.csv", { type: "text/csv" });

describe("Impor", () => {
  it("uploads a file and reports new rows and skipped duplicates", async () => {
    const user = userEvent.setup();
    const api = setup({ "POST /api/imports": { ...makeImport(), duplicate: false } });
    await user.upload(screen.getByLabelText(id.impor.fileInput), FILE);

    const result = await screen.findByTestId("import-result");
    expect(within(result).getByText(id.impor.resultProcessed(12, 3))).toBeInTheDocument();
    // Design 12: read, duplicate, and to-check counts as three KPI cards.
    const kpis = within(result).getByTestId("import-kpis");
    expect(kpis).toHaveClass("grid-3");
    const cards = kpis.querySelectorAll(".kpi");
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveTextContent(id.impor.kpiRead);
    expect(cards[0]?.querySelector(".metric")).toHaveTextContent("12");
    expect(cards[1]).toHaveTextContent(id.impor.kpiDuplicate);
    expect(cards[1]?.querySelector(".metric")).toHaveTextContent("3");
    expect(cards[2]).toHaveTextContent(id.impor.kpiReview);
    expect(cards[2]?.querySelector(".metric")).toHaveTextContent("0");
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.path).toBe("/api/imports");
    expect(post?.body).toBeInstanceOf(FormData);
    expect((post?.body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("says how many rows were left out after a column confirmation, and why (C3)", async () => {
    const user = userEvent.setup();
    const waiting = makeImport({
      id: 7,
      filename: "campur.csv",
      status: "pending",
      needs_mapping: true,
      row_count: 0,
      duplicate_count: 0,
    });
    const done = makeImport({
      id: 7,
      filename: "campur.csv",
      row_count: 2,
      duplicate_count: 0,
      skipped_count: 1,
      skipped_date_count: 1,
      skipped_amount_count: 0,
    });
    setup({
      "POST /api/imports": { ...waiting, duplicate: false },
      "GET /api/imports/7/preview": {
        import_id: 7,
        columns: ["Tanggal", "Keterangan", "Jumlah"],
        rows: [["13/01/2026", "Kopi", "-25000"]],
        mapping: {
          header_row: 0,
          date_column: 0,
          description_column: 1,
          amount_column: 2,
          debit_column: null,
          credit_column: null,
          direction_column: null,
          day_first: true,
          negate_amount: false,
        },
        confidence: 0.5,
        mixed_date_order: true,
      },
      "POST /api/imports/7/mapping": done,
    });
    await user.upload(screen.getByLabelText(id.impor.fileInput), FILE);
    // The form says why this file waits, and so does the note above it.
    expect(await screen.findByTestId("mixed-dates")).toHaveTextContent(id.impor.mapping.mixedDates);
    expect(screen.getByText(id.impor.resultPendingMixedDates)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: id.impor.mapping.confirm }));
    const result = await screen.findByTestId("import-result");
    expect(within(result).getByText(id.impor.resultProcessed(2, 0))).toBeInTheDocument();
    expect(within(result).getByText(id.impor.skippedDate(1))).toBeInTheDocument();
    expect(screen.getByText(id.impor.mapping.done(2))).toBeInTheDocument();
  });

  it("shows skipped rows and a user word for the source in the history (C3, C7)", async () => {
    setup({
      "GET /api/imports": [
        makeImport({ id: 5, skipped_count: 3, skipped_date_count: 1, skipped_amount_count: 1 }),
        makeImport({ id: 6, filename: "lain.dat", source_type: "unknown", future_count: 2 }),
      ],
    });
    const row = await screen.findByTestId("import-5");
    expect(within(row).getByText(id.impor.sourceType.generic_csv)).toBeInTheDocument();
    expect(within(row).queryByText("generic_csv")).not.toBeInTheDocument();
    expect(within(row).getByText(id.impor.skippedDate(1))).toBeInTheDocument();
    expect(within(row).getByText(id.impor.skippedAmount(1))).toBeInTheDocument();
    // One more row the parser gave no reason for.
    expect(within(row).getByText(id.impor.resultSkipped(1))).toBeInTheDocument();
    expect(within(row).getAllByRole("cell")[4]).toHaveTextContent("3");
    const other = screen.getByTestId("import-6");
    expect(within(other).queryByText("unknown")).not.toBeInTheDocument();
    expect(within(other).getByText(id.impor.resultFuture(2))).toBeInTheDocument();
    expect(within(other).getAllByRole("cell")[4]).toHaveTextContent("2");
  });

  it("says so when the same file was imported before", async () => {
    const user = userEvent.setup();
    setup({ "POST /api/imports": { ...makeImport({ row_count: 0 }), duplicate: true } });
    await user.upload(screen.getByLabelText(id.impor.fileInput), FILE);
    expect(await screen.findByText(id.impor.resultDuplicateFile)).toBeInTheDocument();
  });

  it("shows the history and confirms the column mapping of a waiting file", async () => {
    const user = userEvent.setup();
    const waiting = makeImport({
      id: 4,
      filename: "aneh.csv",
      status: "pending",
      needs_mapping: true,
      row_count: 0,
      duplicate_count: 0,
    });
    const api = setup({
      "GET /api/imports": [
        waiting,
        makeImport({ id: 3, filename: "gagal.pdf", status: "failed", error: "Berkas ini kosong." }),
      ],
      "GET /api/imports/4/preview": {
        import_id: 4,
        columns: ["Tgl", "Uraian", "Keluar", "Masuk"],
        rows: [["01/11/2026", "Kopi", "25.000", ""]],
        mapping: null,
        confidence: 0.3,
      },
      "POST /api/imports/4/mapping": makeImport({ id: 4, filename: "aneh.csv", row_count: 1 }),
    });

    const failed = await screen.findByTestId("import-3");
    expect(within(failed).getByText(id.impor.status.failed)).toBeInTheDocument();
    expect(within(failed).getByText("Berkas ini kosong.")).toBeInTheDocument();

    await user.click(
      within(screen.getByTestId("import-4")).getByRole("button", { name: id.impor.mapColumns }),
    );
    expect(await screen.findByText(id.impor.mapping.title("aneh.csv"))).toBeInTheDocument();
    expect(screen.getByText("01/11/2026")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(id.impor.mapping.headerRow), "0");
    await user.selectOptions(screen.getByLabelText(id.impor.mapping.amountMode), "pair");

    // Neither a debit nor a credit column: refused here, nothing is sent.
    await user.selectOptions(screen.getByLabelText(id.impor.mapping.debit), "");
    await user.selectOptions(screen.getByLabelText(id.impor.mapping.credit), "");
    await user.click(screen.getByRole("button", { name: id.impor.mapping.confirm }));
    expect(await screen.findByRole("alert")).toHaveTextContent(id.impor.mapping.pairRequired);
    expect(api.calls.some((call) => call.method === "POST")).toBe(false);

    await user.selectOptions(screen.getByLabelText(id.impor.mapping.debit), "2");
    await user.selectOptions(screen.getByLabelText(id.impor.mapping.credit), "3");
    await user.click(screen.getByRole("button", { name: id.impor.mapping.confirm }));

    expect(await screen.findByText(id.impor.mapping.done(1))).toBeInTheDocument();
    const post = api.calls.find((call) => call.method === "POST");
    expect(post?.body).toEqual({
      mapping: {
        header_row: 0,
        date_column: 0,
        description_column: 1,
        amount_column: null,
        debit_column: 2,
        credit_column: 3,
        direction_column: null,
        day_first: true,
        negate_amount: false,
      },
      account_id: null,
      remember: true,
    });
  });

  it("lists the file formats under the drop zone, without naming a bank or a wallet", () => {
    setup({});
    const pills = within(screen.getByTestId("import-formats")).getAllByRole("listitem");
    expect(pills.map((pill) => pill.textContent)).toEqual([...id.impor.formats]);
    expect(pills.map((pill) => pill.textContent).join(" ")).toMatch(/CSV.*XLSX.*PDF/);
    for (const pill of pills) expect(pill.querySelector(".pill")).toHaveClass("gray");
  });

  it("offers the guessed header row even when it lies below row 10", async () => {
    const user = userEvent.setup();
    const waiting = makeImport({
      id: 6,
      filename: "panjang.csv",
      status: "pending",
      needs_mapping: true,
    });
    const mapping = {
      header_row: 14,
      date_column: 0,
      description_column: 1,
      amount_column: 2,
      debit_column: null,
      credit_column: null,
      direction_column: null,
      day_first: true,
      negate_amount: false,
    };
    const api = setup({
      "GET /api/imports": [waiting],
      "GET /api/imports/6/preview": {
        import_id: 6,
        columns: ["Tgl", "Uraian", "Jumlah"],
        rows: [["01/11/2026", "Kopi", "25.000"]],
        mapping,
        confidence: 0.6,
      },
      "POST /api/imports/6/mapping": makeImport({ id: 6, filename: "panjang.csv", row_count: 1 }),
    });
    await user.click(await screen.findByRole("button", { name: id.impor.mapColumns }));

    const header = await screen.findByLabelText(id.impor.mapping.headerRow);
    // The select shows what will be sent: row 15, not "no header".
    expect(header).toHaveValue("14");
    expect(
      within(header).getByRole("option", { name: id.impor.mapping.row(15) }),
    ).toBeInTheDocument();
    expect(within(header).getAllByRole("option")).toHaveLength(12);

    await user.click(screen.getByRole("button", { name: id.impor.mapping.confirm }));
    expect(await screen.findByText(id.impor.mapping.done(1))).toBeInTheDocument();
    expect(api.calls.find((call) => call.method === "POST")?.body).toMatchObject({
      mapping: { header_row: 14 },
    });
  });
});
