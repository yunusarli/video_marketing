import { vi } from "vitest";

/**
 * Stand-in for `next/navigation`, installed for every test in vitest.setup.ts.
 * Tests set the current location with `setLocation` and assert on `router`.
 */
export const router = {
  push: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(),
  back: vi.fn(),
  forward: vi.fn(),
  prefetch: vi.fn(),
};

const location = { pathname: "/", params: {} as Record<string, string> };

export function setLocation(pathname: string, params: Record<string, string> = {}) {
  location.pathname = pathname;
  location.params = params;
}

export function resetNavigation() {
  setLocation("/");
  Object.values(router).forEach((fn) => fn.mockReset());
}

export const navigationMock = {
  useRouter: () => router,
  usePathname: () => location.pathname,
  useParams: () => location.params,
  useSearchParams: () => new URLSearchParams(),
  redirect: vi.fn(),
  notFound: vi.fn(),
};
