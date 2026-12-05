"use client";

import { Menu, X } from "lucide-react";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { NotificationBell } from "@/features/notifications/notification-bell";

import { Breadcrumbs } from "./breadcrumbs";
import { Sidebar } from "./sidebar";

/**
 * The frame around every signed-in page: sidebar, top bar with breadcrumb and notifications,
 * and the page itself. Below the `lg` breakpoint the sidebar becomes a drawer.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [drawer, setDrawer] = useState<string | null>(null);
  // The drawer remembers the page it was opened on, so navigating closes it.
  const drawerOpen = drawer === pathname;

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === "Escape" && setDrawer(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  return (
    <div className="min-h-dvh lg:pl-60">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:shadow-pop"
      >
        Skip to content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-line bg-surface lg:block">
        <Sidebar />
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div aria-hidden className="absolute inset-0 bg-ink/30" onClick={() => setDrawer(null)} />
          <aside
            id="app-drawer"
            aria-label="Navigation"
            className="absolute inset-y-0 left-0 w-64 max-w-[85vw] border-r border-line bg-surface shadow-pop"
          >
            <button
              type="button"
              onClick={() => setDrawer(null)}
              aria-label="Close navigation"
              className="absolute top-2 right-2 flex size-8 items-center justify-center rounded-md text-ink-2 hover:bg-subtle"
            >
              <X aria-hidden className="size-4" />
            </button>
            <Sidebar onNavigate={() => setDrawer(null)} />
          </aside>
        </div>
      )}

      <header className="sticky top-0 z-20 flex h-12 items-center gap-2 border-b border-line bg-surface/90 px-3 backdrop-blur sm:px-5">
        <button
          type="button"
          onClick={() => setDrawer(pathname)}
          aria-label="Open navigation"
          aria-expanded={drawerOpen}
          aria-controls="app-drawer"
          className="flex size-9 items-center justify-center rounded-md text-ink-2 hover:bg-subtle lg:hidden"
        >
          <Menu aria-hidden className="size-[18px]" />
        </button>
        <div className="min-w-0 flex-1">
          <Breadcrumbs />
        </div>
        <NotificationBell />
      </header>

      <main
        id="main"
        tabIndex={-1}
        className="mx-auto w-full max-w-7xl px-3 py-5 outline-none sm:px-5"
      >
        {children}
      </main>
    </div>
  );
}
