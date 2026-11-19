import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { id } from "../i18n/id";
import { AmountInput } from "./ui";

function Harness({
  initial,
  onValue,
}: {
  initial: number | null;
  onValue?: (value: number | null) => void;
}) {
  const [value, setValue] = useState<number | null>(initial);
  return (
    <>
      <button type="button">lain</button>
      <AmountInput
        aria-label="nominal"
        value={value}
        onChange={(next) => {
          setValue(next);
          onValue?.(next);
        }}
      />
      <output data-testid="value">{value === null ? "null" : String(value)}</output>
    </>
  );
}

function field(): HTMLInputElement {
  return screen.getByLabelText("nominal");
}

describe("AmountInput", () => {
  it("groups thousands while typing and understands the short forms", async () => {
    const user = userEvent.setup();
    render(<Harness initial={null} />);
    await user.type(field(), "1250000");
    expect(field()).toHaveValue("1.250.000");
    expect(screen.getByTestId("value")).toHaveTextContent("1250000");

    await user.clear(field());
    await user.type(field(), "25rb");
    expect(screen.getByTestId("value")).toHaveTextContent("25000");
    await user.clear(field());
    await user.type(field(), "1,5jt");
    expect(screen.getByTestId("value")).toHaveTextContent("1500000");
    await user.clear(field());
    await user.type(field(), "25.000");
    expect(field()).toHaveValue("25.000");
    expect(screen.getByTestId("value")).toHaveTextContent("25000");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("selects a pre-filled value on focus, so typing replaces it", async () => {
    const user = userEvent.setup();
    render(<Harness initial={750_000} />);
    expect(field()).toHaveValue("750.000");
    await user.tab(); // the button
    await user.tab(); // the amount
    expect(field()).toHaveFocus();
    expect(field().selectionStart).toBe(0);
    expect(field().selectionEnd).toBe("750.000".length);
    await user.keyboard("3000000");
    expect(field()).toHaveValue("3.000.000");
    expect(screen.getByTestId("value")).toHaveTextContent("3000000");
  });

  it("keeps the whole value selected after the click that gives focus", async () => {
    const user = userEvent.setup();
    render(<Harness initial={750_000} />);
    await user.click(field());
    await waitFor(() => {
      expect(field().selectionStart).toBe(0);
      expect(field().selectionEnd).toBe("750.000".length);
    });
    await user.keyboard("3.000.000");
    expect(field()).toHaveValue("3.000.000");
    expect(screen.getByTestId("value")).toHaveTextContent("3000000");
  });

  it("never reads misplaced separators as a number", () => {
    const onValue = vi.fn();
    render(<Harness initial={750_000} onValue={onValue} />);
    // What the old field turned into Rp7.500.003.000.000 without a word.
    fireEvent.change(field(), { target: { value: "750.0003.000.000" } });
    expect(field()).toHaveValue("750.0003.000.000");
    expect(onValue).toHaveBeenLastCalledWith(null);
    expect(screen.getByTestId("value")).toHaveTextContent("null");
    expect(screen.getByRole("alert")).toHaveTextContent(id.common.amountUnreadable);
    expect(field()).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(field(), { target: { value: "3.000.000" } });
    expect(screen.getByTestId("value")).toHaveTextContent("3000000");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps dots the user types and waits with the message while they can still fit", async () => {
    const user = userEvent.setup();
    render(<Harness initial={null} />);
    await user.type(field(), "1.");
    expect(field()).toHaveValue("1.");
    expect(screen.getByTestId("value")).toHaveTextContent("null");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.keyboard("250");
    expect(field()).toHaveValue("1.250");
    expect(screen.getByTestId("value")).toHaveTextContent("1250");
    // One more digit continues the number the field grouped: 12.500.
    await user.keyboard("0");
    expect(field()).toHaveValue("12.500");
  });

  it("says so when the field is left with something that is not an amount", async () => {
    const user = userEvent.setup();
    render(<Harness initial={null} />);
    await user.type(field(), "1.5");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.tab({ shift: true });
    expect(screen.getByRole("alert")).toHaveTextContent(id.common.amountUnreadable);
    expect(screen.getByTestId("value")).toHaveTextContent("null");
  });
});
