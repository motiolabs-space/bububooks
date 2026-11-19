import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import type { Category, Rule } from "../api/types";
import { ToastProvider } from "../components/Toast";
import { id } from "../i18n/id";
import { CATEGORIES, makeStrategy, mockApi } from "../test/fixtures";
import KategoriAturan from "./KategoriAturan";

const text = id.kategori;

const CHILD: Category = {
  id: 12,
  name: "Kopi",
  kind: "expense",
  parent_id: 10,
  fund_key: "merah",
  icon: null,
  color: null,
};

const RULES: Rule[] = [
  { id: 5, pattern: "kopi", is_regex: false, category_id: 12, scope: null, priority: 10 },
  { id: 6, pattern: "^gaji\\b", is_regex: true, category_id: 20, scope: "bisnis", priority: 0 },
];

function refuse(status: number, detail: unknown): Response {
  return new Response(JSON.stringify({ detail }), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function renderPage(routes: Record<string, unknown> = {}) {
  const api = mockApi({
    "GET /api/categories": [...CATEGORIES, CHILD],
    "GET /api/rules": RULES,
    "GET /api/strategies/active": makeStrategy(),
    ...routes,
  });
  render(
    <MemoryRouter>
      <ToastProvider>
        <KategoriAturan />
      </ToastProvider>
    </MemoryRouter>,
  );
  return api;
}

function callsTo(api: ReturnType<typeof mockApi>, method: string, path: string) {
  return api.calls.filter((call) => call.method === method && call.path === path);
}

describe("Kategori & Aturan: rules", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("lists every rule with its pattern, type, category, scope, and priority", async () => {
    renderPage();
    const first = await screen.findByTestId("rule-5");
    expect(within(first).getByText("kopi")).toBeInTheDocument();
    expect(within(first).getByText(text.rules.typeText)).toBeInTheDocument();
    expect(within(first).getByText("Makan & Minum › Kopi")).toBeInTheDocument();
    expect(within(first).getByText(text.rules.scopeKeep)).toBeInTheDocument();
    expect(within(first).getByText("10")).toBeInTheDocument();

    const second = screen.getByTestId("rule-6");
    expect(within(second).getByText("^gaji\\b")).toBeInTheDocument();
    expect(within(second).getByText(text.rules.typeRegex)).toBeInTheDocument();
    expect(within(second).getByText("💼 Gaji")).toBeInTheDocument();
    expect(within(second).getByText(id.scope.bisnis)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: id.nav.settingsShort })).toHaveAttribute(
      "href",
      "/pengaturan",
    );
  });

  it("says so warmly when there is no rule yet", async () => {
    renderPage({ "GET /api/rules": [] });
    expect(await screen.findByText(text.rules.empty)).toBeInTheDocument();
  });

  it("deletes a rule only after a second click, then reads the list again", async () => {
    const user = userEvent.setup();
    let rules = RULES;
    const api = renderPage({
      "GET /api/rules": () => rules,
      "DELETE /api/rules/5": () => {
        rules = rules.filter((rule) => rule.id !== 5);
        return undefined;
      },
    });
    await user.click(await screen.findByRole("button", { name: text.rules.deleteAria("kopi") }));
    expect(callsTo(api, "DELETE", "/api/rules/5")).toHaveLength(0);
    expect(screen.getByText(text.rules.deleteAsk)).toBeInTheDocument();

    // Changing one's mind keeps the rule.
    await user.click(screen.getByRole("button", { name: id.common.cancel }));
    expect(screen.queryByText(text.rules.deleteAsk)).not.toBeInTheDocument();
    expect(callsTo(api, "DELETE", "/api/rules/5")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: text.rules.deleteAria("kopi") }));
    await user.click(screen.getByRole("button", { name: text.rules.deleteYes }));
    await waitFor(() => expect(screen.queryByTestId("rule-5")).not.toBeInTheDocument());
    expect(callsTo(api, "DELETE", "/api/rules/5")).toHaveLength(1);
    expect(screen.getByTestId("rule-6")).toBeInTheDocument();
    expect(await screen.findByText(text.rules.deleted)).toBeInTheDocument();
  });

  it("adds a text rule with category, scope, and priority", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/rules": (body: unknown) => ({ id: 7, ...(body as object), applied_count: 3 }),
    });
    const form = await screen.findByRole("form", { name: text.rules.addTitle });
    const submit = within(form).getByRole("button", { name: text.rules.add });
    expect(submit).toBeDisabled();

    await user.type(within(form).getByLabelText(text.rules.patternLabel), "  warung  ");
    expect(submit).toBeDisabled(); // no category yet
    await user.selectOptions(within(form).getByLabelText(text.rules.categoryLabel), "11");
    await user.selectOptions(within(form).getByLabelText(text.rules.scopeLabel), "keluarga");
    const priority = within(form).getByLabelText(text.rules.priorityLabel);
    await user.clear(priority);
    await user.type(priority, "25");
    await user.click(submit);

    await waitFor(() => expect(callsTo(api, "POST", "/api/rules")).toHaveLength(1));
    expect(callsTo(api, "POST", "/api/rules")[0]?.body).toEqual({
      pattern: "warung",
      is_regex: false,
      category_id: 11,
      scope: "keluarga",
      priority: 25,
      apply_to_existing: true,
    });
    expect(await screen.findByText(text.rules.added(3))).toBeInTheDocument();
    // The list is read again and the pattern field is ready for the next rule.
    expect(callsTo(api, "GET", "/api/rules").length).toBeGreaterThan(1);
    expect(within(form).getByLabelText(text.rules.patternLabel)).toHaveValue("");
  });

  it("shows the backend's own words when a risky regex is refused", async () => {
    const user = userEvent.setup();
    const refusal =
      "Pola regex ini bisa membuat pencarian macet. Sederhanakan polanya, misalnya tanpa pengulangan bersarang.";
    const api = renderPage({ "POST /api/rules": () => refuse(422, refusal) });
    const form = await screen.findByRole("form", { name: text.rules.addTitle });
    await user.click(within(form).getByRole("tab", { name: text.rules.typeRegex }));
    expect(within(form).getByText(text.rules.patternHintRegex)).toBeInTheDocument();
    await user.type(within(form).getByLabelText(text.rules.patternLabel), "(a+)+$");
    await user.selectOptions(within(form).getByLabelText(text.rules.categoryLabel), "10");
    await user.click(within(form).getByLabelText(text.rules.applyExisting));
    await user.click(within(form).getByRole("button", { name: text.rules.add }));

    expect(await within(form).findByRole("alert")).toHaveTextContent(refusal);
    expect(callsTo(api, "POST", "/api/rules")[0]?.body).toEqual({
      pattern: "(a+)+$",
      is_regex: true,
      category_id: 10,
      scope: null,
      priority: 0,
      apply_to_existing: false,
    });
    // What was typed stays, so it can be corrected.
    expect(within(form).getByLabelText(text.rules.patternLabel)).toHaveValue("(a+)+$");
  });

  it("shows the backend's message for a pattern that already exists", async () => {
    const user = userEvent.setup();
    renderPage({
      "POST /api/rules": () => refuse(409, "Aturan dengan pola ini sudah ada."),
    });
    const form = await screen.findByRole("form", { name: text.rules.addTitle });
    await user.type(within(form).getByLabelText(text.rules.patternLabel), "kopi");
    await user.selectOptions(within(form).getByLabelText(text.rules.categoryLabel), "12");
    await user.click(within(form).getByRole("button", { name: text.rules.add }));
    expect(await within(form).findByRole("alert")).toHaveTextContent(
      "Aturan dengan pola ini sudah ada.",
    );
  });

  it("does not send a priority outside the range", async () => {
    const user = userEvent.setup();
    const api = renderPage();
    const form = await screen.findByRole("form", { name: text.rules.addTitle });
    await user.type(within(form).getByLabelText(text.rules.patternLabel), "kopi");
    await user.selectOptions(within(form).getByLabelText(text.rules.categoryLabel), "12");
    const priority = within(form).getByLabelText(text.rules.priorityLabel);
    for (const bad of ["1001", "-1001", "1,5", "abc", ""]) {
      await user.clear(priority);
      if (bad) await user.type(priority, bad);
      expect(within(form).getByRole("button", { name: text.rules.add })).toBeDisabled();
      expect(within(form).getByRole("alert")).toHaveTextContent(text.rules.priorityInvalid);
    }
    await user.clear(priority);
    await user.type(priority, "-1000");
    expect(within(form).getByRole("button", { name: text.rules.add })).toBeEnabled();
    expect(callsTo(api, "POST", "/api/rules")).toHaveLength(0);
  });
});

describe("Kategori & Aturan: categories", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("groups subcategories under their parent and shows each Pos Dana", async () => {
    renderPage();
    const list = await screen.findByRole("list", { name: text.kind.expense });
    const rows = within(list).getAllByTestId(/^category-/);
    expect(rows.map((row) => row.dataset.testid)).toEqual([
      "category-10",
      "category-12",
      "category-11",
    ]);
    expect(rows[1]).toHaveClass("child");
    expect(rows[0]).not.toHaveClass("child");
    expect(screen.getByLabelText(text.categories.fundAria("Makan & Minum"))).toHaveValue("merah");
    expect(screen.getByLabelText(text.categories.fundAria("Kopi"))).toHaveValue("merah");
    // The choices are the Pos Dana of the strategy in force.
    const options = within(screen.getByLabelText(text.categories.fundAria("Kopi")))
      .getAllByRole("option")
      .map((option) => option.textContent);
    expect(options).toEqual(["🤲 Uang Emas", "🛒 Uang Merah", "🌱 Uang Biru", "🛟 Uang Hijau"]);
    // Income categories are on their own tab and have no Pos Dana.
    expect(screen.queryByTestId("category-20")).not.toBeInTheDocument();
  });

  it("changes the Pos Dana of a category with one PATCH and reads the list again", async () => {
    const user = userEvent.setup();
    let categories = [...CATEGORIES, CHILD];
    const api = renderPage({
      "GET /api/categories": () => categories,
      "PATCH /api/categories/10": (body: unknown) => {
        const fundKey = (body as { fund_key: string }).fund_key;
        // The backend moves the subcategories that followed their parent.
        categories = categories.map((category) =>
          category.id === 10 || category.parent_id === 10
            ? { ...category, fund_key: fundKey }
            : category,
        );
        return categories[0];
      },
    });
    await user.selectOptions(
      await screen.findByLabelText(text.categories.fundAria("Makan & Minum")),
      "biru",
    );
    await waitFor(() => expect(callsTo(api, "PATCH", "/api/categories/10")).toHaveLength(1));
    expect(callsTo(api, "PATCH", "/api/categories/10")[0]?.body).toEqual({ fund_key: "biru" });
    expect(
      await screen.findByText(text.categories.fundChanged("Makan & Minum", "Uang Biru")),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByLabelText(text.categories.fundAria("Kopi"))).toHaveValue("biru"),
    );
    expect(screen.getByLabelText(text.categories.fundAria("Transportasi"))).toHaveValue("merah");
  });

  it("adds a subcategory that follows its parent, and a main category with its own Pos Dana", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/categories": (body: unknown) => ({ id: 99, ...(body as object) }),
    });
    const form = await screen.findByRole("form", { name: text.categories.addTitle });
    const submit = within(form).getByRole("button", { name: text.categories.add });
    await user.type(within(form).getByLabelText(text.categories.nameLabel), "Jajan pasar");
    // A main expense category needs a Pos Dana first.
    expect(submit).toBeDisabled();
    await user.selectOptions(within(form).getByLabelText(text.categories.parentLabel), "10");
    expect(within(form).getByRole("option", { name: text.categories.fundFollow })).toBeVisible();
    await user.click(submit);
    await waitFor(() => expect(callsTo(api, "POST", "/api/categories")).toHaveLength(1));
    expect(callsTo(api, "POST", "/api/categories")[0]?.body).toEqual({
      name: "Jajan pasar",
      kind: "expense",
      parent_id: 10,
    });
    expect(await screen.findByText(text.categories.added("Jajan pasar"))).toBeInTheDocument();

    await user.selectOptions(within(form).getByLabelText(text.categories.parentLabel), "");
    await user.type(within(form).getByLabelText(text.categories.nameLabel), "Hobi");
    expect(submit).toBeDisabled();
    await user.selectOptions(within(form).getByLabelText(text.categories.fundLabel), "hijau");
    await user.click(submit);
    await waitFor(() => expect(callsTo(api, "POST", "/api/categories")).toHaveLength(2));
    expect(callsTo(api, "POST", "/api/categories")[1]?.body).toEqual({
      name: "Hobi",
      kind: "expense",
      fund_key: "hijau",
    });
  });

  it("adds an income category without a Pos Dana", async () => {
    const user = userEvent.setup();
    const api = renderPage({
      "POST /api/categories": (body: unknown) => ({ id: 98, ...(body as object) }),
    });
    await user.click(await screen.findByRole("tab", { name: text.kind.income }));
    expect(screen.getByTestId("category-20")).toHaveTextContent("Gaji");
    expect(screen.queryByLabelText(text.categories.fundAria("Gaji"))).not.toBeInTheDocument();
    const form = screen.getByRole("form", { name: text.categories.addTitle });
    expect(within(form).queryByLabelText(text.categories.fundLabel)).not.toBeInTheDocument();
    await user.type(within(form).getByLabelText(text.categories.nameLabel), "Bonus");
    await user.click(within(form).getByRole("button", { name: text.categories.add }));
    await waitFor(() => expect(callsTo(api, "POST", "/api/categories")).toHaveLength(1));
    expect(callsTo(api, "POST", "/api/categories")[0]?.body).toEqual({
      name: "Bonus",
      kind: "income",
    });
  });

  it("renames a category, and shows the backend's message when the name is taken", async () => {
    const user = userEvent.setup();
    let taken = true;
    const api = renderPage({
      "PATCH /api/categories/11": (body: unknown) => {
        if (taken) return refuse(409, "Nama kategori ini sudah dipakai.");
        return { ...CATEGORIES[1], ...(body as object) };
      },
    });
    await user.click(
      await screen.findByRole("button", { name: text.categories.renameAria("Transportasi") }),
    );
    const row = screen.getByTestId("category-11");
    const input = within(row).getByLabelText(text.categories.renameLabel("Transportasi"));
    expect(input).toHaveValue("Transportasi");
    await user.clear(input);
    await user.type(input, "Makan & Minum");
    await user.click(within(row).getByRole("button", { name: id.common.save }));
    expect(await within(row).findByRole("alert")).toHaveTextContent(
      "Nama kategori ini sudah dipakai.",
    );
    expect(callsTo(api, "PATCH", "/api/categories/11")[0]?.body).toEqual({
      name: "Makan & Minum",
    });

    taken = false;
    await user.clear(input);
    await user.type(input, " Ongkos jalan ");
    await user.click(within(row).getByRole("button", { name: id.common.save }));
    await waitFor(() => expect(callsTo(api, "PATCH", "/api/categories/11")).toHaveLength(2));
    expect(callsTo(api, "PATCH", "/api/categories/11")[1]?.body).toEqual({ name: "Ongkos jalan" });
    expect(await screen.findByText(text.categories.renamed)).toBeInTheDocument();
    await waitFor(() => expect(within(row).queryByRole("alert")).not.toBeInTheDocument());
  });

  it("deletes a category after a confirmation", async () => {
    const user = userEvent.setup();
    let categories = [...CATEGORIES, CHILD];
    const api = renderPage({
      "GET /api/categories": () => categories,
      "DELETE /api/categories/12": () => {
        categories = categories.filter((category) => category.id !== 12);
        return undefined;
      },
    });
    await user.click(
      await screen.findByRole("button", { name: text.categories.deleteAria("Kopi") }),
    );
    expect(callsTo(api, "DELETE", "/api/categories/12")).toHaveLength(0);
    expect(screen.getByText(text.categories.deleteAsk("Kopi"))).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: text.categories.deleteYes }));
    await waitFor(() => expect(screen.queryByTestId("category-12")).not.toBeInTheDocument());
    expect(callsTo(api, "DELETE", "/api/categories/12")).toHaveLength(1);
    expect(await screen.findByText(text.categories.deleted("Kopi"))).toBeInTheDocument();
  });

  it("shows why the backend refuses to delete a category, and keeps it", async () => {
    const user = userEvent.setup();
    const refusal = "Kategori ini masih punya subkategori, jadi belum bisa dihapus.";
    renderPage({ "DELETE /api/categories/10": () => refuse(409, refusal) });
    await user.click(
      await screen.findByRole("button", { name: text.categories.deleteAria("Makan & Minum") }),
    );
    await user.click(screen.getByRole("button", { name: text.categories.deleteYes }));
    const row = screen.getByTestId("category-10");
    expect(await within(row).findByRole("alert")).toHaveTextContent(refusal);
    expect(row).toHaveTextContent("Makan & Minum");
  });

  it("shows a retry when the categories cannot be read", async () => {
    renderPage({ "GET /api/categories": () => refuse(500, "Basis data sedang sibuk.") });
    expect(await screen.findByRole("alert")).toHaveTextContent("Basis data sedang sibuk.");
    expect(screen.getByRole("button", { name: id.common.retry })).toBeInTheDocument();
  });
});
