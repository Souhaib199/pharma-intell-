import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Users } from "lucide-react";
import type { ReactNode } from "react";

import { LandingPage, LoginGatewayPage } from "../features/public/PublicPages";
import { PanelHeading } from "../features/intelligence/IntelligencePage";
import { I18nProvider } from "../lib/i18n";

function renderPublic(element: ReactNode) {
  return render(<MemoryRouter><I18nProvider>{element}</I18nProvider></MemoryRouter>);
}

describe("public product surfaces", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
  });

  it("exposes the public landing page and workspace access routes", () => {
    renderPublic(<LandingPage />);
    expect(screen.getByRole("heading", { name: "Healthcare operations, made clear." })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "Sign in" })[0].getAttribute("href")).toBe("/login");
    expect(screen.getByRole("link", { name: "Explore marketplace" }).getAttribute("href")).toBe("/market");
  });

  it("keeps login as a chooser without adding privileged signup", () => {
    renderPublic(<LoginGatewayPage />);
    expect(screen.getByRole("heading", { name: "Choose the workspace that fits your role." })).toBeTruthy();
    expect(screen.getByRole("link", { name: /Distribution team/ }).getAttribute("href")).toBe("/app/login");
    expect(screen.getByRole("link", { name: /Marketplace consumer/ }).getAttribute("href")).toBe("/market/login");
    expect(screen.queryByText(/Create company account/i)).toBeNull();
  });

  it("uses client-side navigation for the Top pharmacies destination", () => {
    renderPublic(<PanelHeading icon={<Users size={17} />} title="Top pharmacies" link="/app/pharmacies" />);
    expect(screen.getByRole("link", { name: /Open/ }).getAttribute("href")).toBe("/app/pharmacies");
  });
});
