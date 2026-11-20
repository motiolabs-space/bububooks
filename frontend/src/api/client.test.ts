import { describe, expect, it, vi } from "vitest";

import { id } from "../i18n/id";
import { ApiError, apiPost } from "./client";

function answer(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status })),
  );
}

async function failure(): Promise<ApiError> {
  try {
    await apiPost("/transactions", {});
  } catch (error) {
    if (error instanceof ApiError) return error;
  }
  throw new Error("the request did not fail");
}

describe("API errors", () => {
  it("shows the message of the backend when the detail is a sentence", async () => {
    answer(409, { detail: "Total alokasi harus sama dengan pemasukan." });
    const error = await failure();
    expect(error.status).toBe(409);
    expect(error.message).toBe("Total alokasi harus sama dengan pemasukan.");
  });

  it("names the refused field of a validation error in Bahasa Indonesia", async () => {
    answer(422, {
      detail: [
        {
          type: "greater_than",
          loc: ["body", "amount"],
          msg: "Input should be greater than 0",
          input: 0,
        },
      ],
    });
    const error = await failure();
    expect(error.status).toBe(422);
    expect(error.message).toBe(id.errors.invalidField(id.errors.fields.amount));
    expect(error.message).not.toMatch(/Input should/);
  });

  it("finds the field in a nested location and in a path parameter", async () => {
    answer(422, {
      detail: [{ type: "missing", loc: ["body", "mapping", "date_column"], msg: "Field required" }],
    });
    expect((await failure()).message).toBe(id.errors.invalidField(id.errors.fields.date_column));

    answer(422, {
      detail: [{ type: "int_parsing", loc: ["path", "plan_id"], msg: "Input should be a valid" }],
    });
    expect((await failure()).message).toBe(id.errors.invalidField(id.errors.fields.plan_id));
  });

  it("falls back to a friendly line for an unknown field or a model-level error", async () => {
    answer(422, { detail: [{ type: "value_error", loc: ["body"], msg: "Value error, x" }] });
    expect((await failure()).message).toBe(id.errors.invalid);

    answer(422, {
      detail: [{ type: "missing", loc: ["body", "toString"], msg: "Field required" }],
    });
    expect((await failure()).message).toBe(id.errors.invalid);
  });

  it("keeps the generic message for an empty detail list", async () => {
    answer(500, { detail: [] });
    expect((await failure()).message).toBe(id.common.requestFailed);
  });

  it("translates the framework's own English 404", async () => {
    answer(404, { detail: "Not Found" });
    const error = await failure();
    expect(error.status).toBe(404);
    expect(error.message).toBe(id.errors.notFound);
  });

  it("keeps a 404 message the backend wrote itself", async () => {
    answer(404, { detail: "Rencana ini tidak ditemukan." });
    expect((await failure()).message).toBe("Rencana ini tidak ditemukan.");
  });
});
