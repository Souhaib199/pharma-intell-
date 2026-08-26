import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { AppRouter } from "../app/router/AppRouter";
import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ui/ToastContext";

const tenant = { id: "tenant-1", legal_name: "Pharma Intelligence SARL", display_name: "Pharma Intelligence", slug: "pharma-intelligence", status: "active", country_code: "DZ", default_currency_code: "DZD", default_timezone: "Africa/Algiers", created_at: "2026-08-27T08:00:00Z", updated_at: "2026-08-27T08:00:00Z" };
const pharmacy = { id: "pharmacy-1", tenant_id: "tenant-1", legal_name: "Pharmacie El Bahja", trade_name: "El Bahja", customer_code: "PHA-000001", status: "active", country_code: "DZ", region_code: "16", region_name: "Alger", locality: "Bab Ezzouar", postal_address: "Business district", latitude: null, longitude: null, business_phone: "0550123456", business_email: "contact@elbahja.example", created_at: "2026-08-27T08:00:00Z", updated_at: "2026-08-27T08:00:00Z" };

function response(body: unknown, status = 200) { return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }); }
function setupFetch(canManage = true) {
  const user = { id: "user-1", tenant_id: "tenant-1", email: "admin@example.com", first_name: "Demo", last_name: "Administrator", is_active: true, permissions: canManage ? ["pharmacies.read", "pharmacies.manage"] : ["pharmacies.read"] };
  const created = { ...pharmacy, id: "pharmacy-2", legal_name: "Pharmacie Nouvelle", customer_code: "PHA-000002" };
  const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    if (url.includes("/auth/me")) return Promise.resolve(response(user));
    if (url.includes("/admin/tenant")) return Promise.resolve(response(tenant));
    if (url.endsWith("/pharmacies") || url.includes("/pharmacies?")) return Promise.resolve(init?.method === "POST" ? response(created, 201) : response({ items: [pharmacy], page: 1, page_size: 25, total: 1 }));
    return Promise.resolve(response({ items: [], page: 1, page_size: 25, total: 0 }));
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderPharmacies() {
  return render(<MemoryRouter initialEntries={["/app/pharmacies"]}><AuthProvider><ToastProvider><AppRouter /></ToastProvider></AuthProvider></MemoryRouter>);
}

describe("pharmacy workspace", () => {
  it("loads real pharmacy data and keeps create controls permission-aware", async () => {
    setupFetch(true);
    renderPharmacies();

    await waitFor(() => expect(screen.getByRole("heading", { name: "Pharmacies" })).toBeTruthy());
    await waitFor(() => expect(screen.getByText("Pharmacie El Bahja")).toBeTruthy());
    expect(screen.getAllByText("PHA-000001")).not.toHaveLength(0);
    expect(screen.getAllByText("El Bahja")).not.toHaveLength(0);
    expect(screen.getByRole("button", { name: "Add pharmacy" })).toBeTruthy();
  });

  it("does not show create when the session only has read permission", async () => {
    setupFetch(false);
    renderPharmacies();

    await waitFor(() => expect(screen.getByRole("heading", { name: "Pharmacies" })).toBeTruthy());
    expect(screen.queryByRole("button", { name: "Add pharmacy" })).toBeNull();
  });

  it("submits a pharmacy create form once and shows the saved record", async () => {
    const fetchMock = setupFetch(true);
    renderPharmacies();
    await waitFor(() => screen.getByRole("button", { name: "Add pharmacy" }));
    fireEvent.click(screen.getByRole("button", { name: "Add pharmacy" }));
    fireEvent.change(screen.getByLabelText("Legal name"), { target: { value: "Pharmacie Nouvelle" } });
    fireEvent.change(screen.getByPlaceholderText("PHA-000001"), { target: { value: "PHA-000002" } });
    fireEvent.click(screen.getByRole("button", { name: "Create pharmacy" }));

    await waitFor(() => expect(screen.getByText("Pharmacy created.")).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/api/v1/pharmacies"), expect.objectContaining({ method: "POST" }));
  });
});
