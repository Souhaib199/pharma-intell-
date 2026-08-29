import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { getOrders } from "../api/admin";
import { I18nProvider, LanguageSwitcher } from "../lib/i18n";
import { OrdersPage } from "../features/orders/OrdersPage";
import type { Order } from "../types/api";

vi.mock("../auth/AuthContext", () => ({
  useAuth: () => ({ hasPermission: (permission: string) => permission === "orders.read" || permission === "orders.manage" }),
}));
vi.mock("../api/admin", () => ({ getOrders: vi.fn() }));

const order = {
  id: "order-1", tenant_id: "tenant-1", pharmacy_id: "pharmacy-1", pharmacy_code: "PHA-001", pharmacy_name: "Pharmacie El Amal", order_number: "ORD-0001", status: "submitted", allocation_status: "unallocated", currency_code: "DZD", subtotal: "1200", grand_total: "1200", customer_reference: null, notes: null, created_by: "user-1", created_at: "2026-08-28T09:00:00Z", updated_at: "2026-08-28T09:00:00Z", submitted_at: "2026-08-28T09:05:00Z", confirmed_at: null, cancelled_at: null, lines: [], reservations: [],
} as Order;

describe("orders experience", () => {
  beforeEach(() => {
    vi.mocked(getOrders).mockResolvedValue({ items: [order], page: 1, page_size: 50, total: 1 });
    vi.stubGlobal("localStorage", { getItem: vi.fn(() => null), setItem: vi.fn() });
  });

  it("renders the order register and localizes the touched controls", async () => {
    render(<MemoryRouter><I18nProvider><LanguageSwitcher /><OrdersPage /></I18nProvider></MemoryRouter>);
    await waitFor(() => expect(screen.getAllByText("ORD-0001")).not.toHaveLength(0));
    expect(screen.getByRole("columnheader", { name: "Customer" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Fulfillment" })).toBeTruthy();
    fireEvent.change(screen.getByRole("combobox", { name: "Language" }), { target: { value: "fr" } });
    expect(await screen.findByRole("columnheader", { name: "Client" })).toBeTruthy();
    expect(screen.getAllByText("Pharmacie El Amal")).not.toHaveLength(0);
  });
});
