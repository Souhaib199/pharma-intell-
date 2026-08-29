import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider, LanguageSwitcher } from "../lib/i18n";

describe("language preference", () => {
  const storage = { getItem: vi.fn(() => null), setItem: vi.fn() };
  beforeEach(() => {
    storage.getItem.mockReturnValue(null);
    storage.setItem.mockClear();
    vi.stubGlobal("localStorage", storage);
  });

  it("switches to French and persists the UI preference", () => {
    render(<I18nProvider><LanguageSwitcher /></I18nProvider>);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "fr" } });
    expect(screen.getByText("Langue")).toBeTruthy();
    expect(storage.setItem).toHaveBeenCalledWith("pharma-language", "fr");
  });
});
