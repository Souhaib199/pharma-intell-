import { describe, expect, it, vi } from "vitest";

import { createOrder, getInventory, getPharmacies, getProducts, getQualityBatches, getSuppliers } from "../api/admin";
import { ApiClientError, apiRequest, getCsrfToken } from "../api/client";
import { getRecallCases } from "../api/recalls";

describe("API client", () => {
  it("reads the CSRF cookie without exposing session cookies", () => {
    document.cookie = "pharma_csrf=csrf-value; path=/";
    document.cookie = "pharma_session=session-value; path=/";
    expect(getCsrfToken()).toBe("csrf-value");
  });

  it("sends credentials and CSRF on mutations and maps safe API errors", async () => {
    document.cookie = "pharma_csrf=csrf-value; path=/";
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "forbidden" } }), { status: 403 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/api/v1/admin/tenant", { method: "PATCH", body: "{}" })).rejects.toMatchObject({ status: 403, code: "forbidden", message: "You do not have permission to perform this action." } satisfies Partial<ApiClientError>);
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/api/v1/admin/tenant"), expect.objectContaining({ credentials: "include", headers: expect.any(Headers) }));
    expect(fetchMock.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe("csrf-value");
  });

  it("maps blocked deletion to the safe history message", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: { code: "delete_blocked" } }), { status: 409 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest("/api/v1/products/product-1", { method: "DELETE" })).rejects.toMatchObject({
      status: 409,
      code: "delete_blocked",
      message: expect.stringContaining("referenced by business history"),
    });
  });

  it("does not add CSRF to the login request when no CSRF cookie exists", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/api/v1/auth/login", { method: "POST", body: "{}" });
    expect(fetchMock.mock.calls[0][1].headers.get("X-CSRF-Token")).toBeNull();
  });

  it("accepts empty successful responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiRequest<void>("/api/v1/portal/password/reset/confirm", { method: "POST" })).resolves.toBeUndefined();
  });

  it("encodes bounded pharmacy search and filters in one typed request", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], page: 2, page_size: 25, total: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await getPharmacies(2, 25, { search: "El Bahja", status: "active", region: "16", locality: "Bab Ezzouar" });

    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("page=2");
    expect(url).toContain("page_size=25");
    expect(url).toContain("search=El+Bahja");
    expect(url).toContain("status=active");
    expect(url).toContain("region=16");
    expect(url).toContain("locality=Bab+Ezzouar");
  });

  it("encodes catalog filters through the typed product and supplier clients", async () => {
    const page = JSON.stringify({ items: [], page: 1, page_size: 25, total: 0 });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(page, { status: 200 }))
      .mockResolvedValueOnce(new Response(page, { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await getProducts(1, 25, { search: "Amox 500", status: "active", category: "medicine", storage_class: "ambient" });
    await getSuppliers(2, 25, { search: "Atlas", status: "inactive" });

    expect(String(fetchMock.mock.calls[0][0])).toContain("category=medicine");
    expect(String(fetchMock.mock.calls[0][0])).toContain("storage_class=ambient");
    expect(String(fetchMock.mock.calls[1][0])).toContain("page=2");
    expect(String(fetchMock.mock.calls[1][0])).toContain("status=inactive");
  });

  it("encodes tenant inventory filters through the typed stock client", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], page: 1, page_size: 25, total: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await getInventory(2, 25, { search: "Amox 500", warehouse_id: "warehouse-1", status: "near_expiry" });

    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("page=2");
    expect(url).toContain("search=Amox+500");
    expect(url).toContain("warehouse_id=warehouse-1");
    expect(url).toContain("status=near_expiry");
  });

  it("encodes quality queue filters through the typed quality client", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], page: 1, page_size: 100, total: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await getQualityBatches(1, 100, { quality_status: "quarantined", search: "Amox 500" });

    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("quality_status=quarantined");
    expect(url).toContain("search=Amox+500");
  });

  it("uses the tenant-scoped recall route and bounded pagination", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], page: 1, page_size: 25, total: 0 }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await getRecallCases(1, 25, "batch 42");

    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("/api/v1/quality/recalls");
    expect(url).toContain("search=batch+42");
  });

  it("sends order quantities only and leaves price authority on the server", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ id: "order-1" }), { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);

    await createOrder({ pharmacy_id: "pharmacy-1", lines: [{ product_id: "product-1", quantity: 3 }] });

    const body = JSON.parse(String(fetchMock.mock.calls[0][1].body));
    expect(body).toEqual({ pharmacy_id: "pharmacy-1", lines: [{ product_id: "product-1", quantity: 3 }] });
    expect(body.lines[0].unit_price).toBeUndefined();
  });
});
