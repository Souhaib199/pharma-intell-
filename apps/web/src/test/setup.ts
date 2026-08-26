import { afterEach, vi } from "vitest";

afterEach(() => {
  document.cookie = "pharma_csrf=; Max-Age=0; path=/";
  vi.unstubAllGlobals();
});
