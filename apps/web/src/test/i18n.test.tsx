import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider, LanguageSwitcher, useI18n } from "../lib/i18n";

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

  it("keeps authenticated demo dashboard labels translated", () => {
    function Labels() {
      const { t, setLanguage } = useI18n();
      return <><button onClick={() => setLanguage("fr")}>Français</button><span>{t("Dashboard")}</span><span>{t("Workspace overview")}</span><span>{t("delivered")}</span></>;
    }
    render(<I18nProvider><Labels /></I18nProvider>);
    fireEvent.click(screen.getByRole("button", { name: "Français" }));
    expect(screen.getByText("Tableau de bord")).toBeTruthy();
    expect(screen.getByText("Vue d’ensemble de l’espace")).toBeTruthy();
    expect(screen.getByText("Livrée")).toBeTruthy();
  });
});
