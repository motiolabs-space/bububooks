import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { id } from "../i18n/id";
import { makeStrategy, TEMPLATES } from "../test/fixtures";
import { StrategyEditor } from "./StrategyEditor";

function setup() {
  const onSave = vi.fn();
  render(<StrategyEditor strategy={makeStrategy()} templates={TEMPLATES} onSave={onSave} />);
  const user = userEvent.setup();
  const save = screen.getByRole("button", { name: id.strategi.save });
  const percent = (name: string) => screen.getByLabelText(id.strategi.percentOf(name));
  async function setPercent(name: string, value: string) {
    await user.clear(percent(name));
    await user.type(percent(name), value);
  }
  return { onSave, user, save, percent, setPercent };
}

describe("StrategyEditor: row layout", () => {
  it("lays a Pos Dana row out by the width of the editor, not of the window", () => {
    setup();
    // Review H1: with a viewport breakpoint the name input shrank to 17px in a
    // half-width card. The one-line row now needs a 520px list and keeps 140px for
    // the name; below that the checkbox and the remove button go to a second line.
    expect(screen.getByTestId("fund-rows")).toHaveClass("@container");
    for (const row of screen.getAllByTestId("fund-row")) {
      expect(row).toHaveClass("grid-cols-[34px_minmax(0,1fr)_78px]");
      expect(row).toHaveClass("@min-[520px]:grid-cols-[34px_minmax(140px,1fr)_78px_auto_auto]");
      expect(row.className).not.toMatch(/(^|\s)(xs|md|xl):grid-cols/);
      expect(row.querySelector("label.check")).toHaveClass("col-span-2");
    }
  });
});

describe("StrategyEditor: the 100% rule", () => {
  it("starts from the active strategy at exactly 100% and can be saved", () => {
    const { save, percent } = setup();
    expect(percent("Uang Emas")).toHaveValue("10");
    expect(percent("Uang Merah")).toHaveValue("60");
    expect(screen.getByTestId("strategy-total")).toHaveTextContent(id.strategi.total("100%"));
    expect(screen.getByText(new RegExp(id.strategi.totalOk))).toBeInTheDocument();
    expect(save).toBeEnabled();
  });

  it("blocks saving below 100% and says how much is missing", async () => {
    const { save, setPercent, onSave, user } = setup();
    await setPercent("Uang Merah", "50");
    expect(screen.getByTestId("strategy-total")).toHaveTextContent(id.strategi.total("90%"));
    expect(screen.getByText(new RegExp(id.strategi.totalUnder("10%")))).toBeInTheDocument();
    expect(save).toBeDisabled();
    await user.click(save);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("blocks saving above 100%", async () => {
    const { save, setPercent } = setup();
    await setPercent("Uang Biru", "25");
    expect(screen.getByTestId("strategy-total")).toHaveTextContent(id.strategi.total("105%"));
    expect(screen.getByText(new RegExp(id.strategi.totalOver("5%")))).toBeInTheDocument();
    expect(save).toBeDisabled();
  });

  it("blocks a total that is off by a hundredth of a percent", async () => {
    const { save, setPercent } = setup();
    await setPercent("Uang Merah", "59,99");
    expect(screen.getByTestId("strategy-total")).toHaveTextContent(id.strategi.total("99,99%"));
    expect(save).toBeDisabled();
    await setPercent("Uang Biru", "20,01");
    expect(save).toBeEnabled();
  });

  it("blocks a percent that is not a number", async () => {
    const { save, setPercent } = setup();
    await setPercent("Uang Merah", "abc");
    expect(screen.getByText(new RegExp(id.strategi.percentInvalid))).toBeInTheDocument();
    expect(save).toBeDisabled();
  });

  it("saves basis points once the total is exactly 100% again", async () => {
    const { save, setPercent, onSave, user } = setup();
    await setPercent("Uang Merah", "50");
    await setPercent("Uang Biru", "30");
    expect(save).toBeEnabled();
    await user.click(save);
    expect(onSave).toHaveBeenCalledTimes(1);
    const data = onSave.mock.calls[0]?.[0];
    expect(data.template_key).toBe("tiga_warna_uang");
    expect(
      data.funds.map((fund: { key: string; percent: number }) => [fund.key, fund.percent]),
    ).toEqual([
      ["emas", 1000],
      ["merah", 5000],
      ["biru", 3000],
      ["hijau", 1000],
    ]);
    expect(data.effective_from).toMatch(/^\d{4}-\d{2}-01$/);
    expect(data).not.toHaveProperty("category_fund_map");
  });

  it("needs a name for a new Pos Dana and a home for a removed one", async () => {
    const { save, setPercent, onSave, user } = setup();
    await user.click(screen.getByRole("button", { name: id.strategi.addFund }));
    expect(screen.getAllByTestId("fund-row")).toHaveLength(5);
    await setPercent("Uang Merah", "50");
    await setPercent(id.strategi.fundNameOf(5), "10");
    // 100% but the new fund has no name yet.
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText(id.strategi.fundNameOf(5)), "Liburan");
    expect(save).toBeEnabled();

    await user.click(screen.getByRole("button", { name: id.strategi.removeOf("Uang Hijau") }));
    expect(save).toBeDisabled();
    await setPercent("Liburan", "20");
    await user.selectOptions(screen.getByLabelText(id.strategi.moveTo("Uang Hijau")), "biru");
    await user.click(save);
    const data = onSave.mock.calls[0]?.[0];
    expect(data.funds).toHaveLength(4);
    expect(data.funds[3]).toMatchObject({ name: "Liburan", percent: 2000 });
    expect(data.funds[3]).not.toHaveProperty("key");
    expect(data.category_fund_map).toEqual({ hijau: "biru" });
  });

  it("keeps between 2 and 8 Pos Dana", async () => {
    const { user } = setup();
    const add = screen.getByRole("button", { name: id.strategi.addFund });
    for (let count = 4; count < 8; count += 1) await user.click(add);
    expect(screen.getAllByTestId("fund-row")).toHaveLength(8);
    expect(add).toBeDisabled();
    expect(screen.getByText(id.strategi.maxFunds)).toBeInTheDocument();
  });

  it("loads a template and switches to a custom strategy", async () => {
    const { save, onSave, user } = setup();
    await user.click(screen.getByRole("button", { name: /Sederhana/ }));
    expect(screen.getAllByTestId("fund-row")).toHaveLength(3);
    expect(screen.getByLabelText(id.strategi.percentOf("Dana Lain"))).toHaveValue("20");
    expect(save).toBeEnabled();

    await user.click(screen.getByRole("button", { name: id.strategi.templateCustom }));
    await user.click(save);
    expect(onSave.mock.calls[0]?.[0].template_key).toBeNull();
  });
});

describe("StrategyEditor: templates", () => {
  it("prints a template's percentages with a decimal comma", () => {
    const thirds = {
      key: "tiga_rata",
      name: "Tiga Rata",
      is_default: false,
      funds: [
        { key: "a", name: "Satu", percent: 3334, color: "#da7b70", icon: "1" },
        { key: "b", name: "Dua", percent: 3333, color: "#79afc4", icon: "2" },
        { key: "c", name: "Tiga", percent: 3333, color: "#4b9f70", icon: "3" },
      ],
    };
    render(
      <StrategyEditor
        strategy={makeStrategy()}
        templates={[...TEMPLATES, thirds]}
        onSave={vi.fn()}
      />,
    );
    const chip = screen.getByRole("button", { name: /Tiga Rata/ });
    expect(chip).toHaveTextContent("33,34 / 33,33 / 33,33");
    expect(chip).not.toHaveTextContent("33.33");
    expect(screen.getByRole("button", { name: /^3 Warna Uang/ })).toHaveTextContent(
      "10 / 60 / 20 / 10",
    );
  });
});
