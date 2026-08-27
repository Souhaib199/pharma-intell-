import { describe, expect, it, vi } from "vitest";

import {
  createPurchaseOrder,
  receivePurchaseOrder,
} from "../api/admin";

describe("purchasing API contracts", () => {
  it("sends decimal cost snapshots without sales-price fields", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "po-1" }), { status: 201 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createPurchaseOrder({
      supplier_id: "supplier-1",
      lines: [{ product_id: "product-1", quantity: 3, unit_cost: "12.34" }],
    });

    const body = JSON.parse(String(fetchMock.mock.calls[0][1].body));
    expect(body.lines[0]).toEqual({ product_id: "product-1", quantity: 3, unit_cost: "12.34" });
    expect(body.lines[0].unit_price).toBeUndefined();
  });

  it("posts receiving with the order line and idempotency key", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "receipt-1" }), { status: 201 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await receivePurchaseOrder("po-1", {
      purchase_order_line_id: "line-1",
      warehouse_id: "warehouse-1",
      location_id: "location-1",
      quantity: 4,
      batch_number: "BATCH-1",
      expiry_date: "2028-01-01",
      idempotency_key: "receipt-key-1",
    });

    expect(fetchMock.mock.calls[0][0]).toContain("/api/v1/purchase-orders/po-1/receive");
    expect(JSON.parse(String(fetchMock.mock.calls[0][1].body)).idempotency_key).toBe(
      "receipt-key-1",
    );
  });
});
