import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LoginPage } from "../features/auth/LoginPage";
import { MarketRegisterPage } from "../features/market/MarketPages";
import { I18nProvider } from "../lib/i18n";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ login: vi.fn() }),
}));

vi.mock("../auth/MarketAuthContext", () => ({
  useMarketAuth: () => ({ login: vi.fn(), register: vi.fn() }),
}));

describe("authentication presentation", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
  });

  it("uses the full wordmark once per responsive login presentation", () => {
    render(<MemoryRouter><I18nProvider><LoginPage /></I18nProvider></MemoryRouter>);

    const logos = screen.getAllByRole("img", { name: "MedixOS" });
    expect(logos).toHaveLength(2);
    expect(logos.every((logo) => logo.getAttribute("src") === "/medixos-logo-light.png")).toBe(true);
    expect(screen.queryAllByText("MedixOS")).toHaveLength(0);

    fireEvent.change(screen.getByRole("combobox", { name: "Language" }), { target: { value: "fr" } });
    expect(screen.getByText("Se connecter")).toBeTruthy();
  });

  it("identifies signup as a consumer marketplace account", () => {
    render(<MemoryRouter><I18nProvider><MarketRegisterPage /></I18nProvider></MemoryRouter>);

    expect(screen.getByText(/MedixOS consumer \/ medicine marketplace account/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" }).getAttribute("href")).toBe("/market/login");
  });

  it("keeps the MedixOS icon asset available to the auth presentation", () => {
    render(<MemoryRouter><I18nProvider><LoginPage /></I18nProvider></MemoryRouter>);
    expect(screen.getAllByRole("img", { name: "MedixOS" })[0].getAttribute("src")).toBe("/medixos-logo-light.png");
  });
});
