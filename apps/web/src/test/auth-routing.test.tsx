import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

import { AppRouter } from "../app/router/AppRouter";
import { AuthProvider } from "../auth/AuthContext";
import { ToastProvider } from "../components/ui/ToastContext";
import { useAuth } from "../auth/AuthContext";

describe("authenticated routing", () => {
  it("redirects a protected route to the real login screen without a session", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "unauthenticated" } }), { status: 401 })));
    render(<MemoryRouter initialEntries={["/app/admin"]}><AuthProvider><ToastProvider><AppRouter /></ToastProvider></AuthProvider></MemoryRouter>);
    await waitFor(() => expect(screen.getByRole("heading", { name: "Welcome back" })).toBeTruthy());
  });

  it("restores, logs in, and logs out through the cookie session API", async () => {
    const user = { id: "user-1", tenant_id: "tenant-1", email: "admin@example.com", first_name: "Amine", last_name: "Bensaid", is_active: true, permissions: ["users.read"] };
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ error: { code: "unauthenticated" } }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({}), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(user), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ status: "ok" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<MemoryRouter><AuthProvider><ToastProvider><AuthProbe /></ToastProvider></AuthProvider></MemoryRouter>);
    await waitFor(() => expect(screen.getByText("unauthenticated")).toBeTruthy());
    await screen.getByRole("button", { name: "Login" }).click();
    await waitFor(() => expect(screen.getByText("authenticated")).toBeTruthy());
    await screen.getByRole("button", { name: "Logout" }).click();
    await waitFor(() => expect(screen.getByText("unauthenticated")).toBeTruthy());
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });
});

function AuthProbe() {
  const { status, login, logout } = useAuth();
  return <div><span>{status}</span><button onClick={() => void login("admin@example.com", "password")}>Login</button><button onClick={() => void logout()}>Logout</button></div>;
}
