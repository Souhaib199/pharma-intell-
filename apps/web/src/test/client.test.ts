import { describe, expect, it, vi } from "vitest";

import { getPharmacies } from "../api/admin";
import { ApiClientError, apiRequest, getCsrfToken } from "../api/client";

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

  it("does not add CSRF to the login request when no CSRF cookie exists", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/api/v1/auth/login", { method: "POST", body: "{}" });
    expect(fetchMock.mock.calls[0][1].headers.get("X-CSRF-Token")).toBeNull();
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
});
