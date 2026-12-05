"use client";

import { Bell, CircleCheckBig, FolderKanban, LogOut, Plus } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import useSWR from "swr";

import { useDashboard } from "@/features/dashboard/dashboard-summary";
import { UnreadBadge, useUnreadCount } from "@/features/notifications/notification-bell";
import { authApi, hardNavigate, keys, projectsApi } from "@/lib/api";
import {
  isSectionActive,
  primaryNav,
  projectPath,
  projectSections,
  sectionHref,
  type PrimaryNavItem,
} from "@/lib/navigation";
import { cn } from "@/lib/utils";

const icons: Record<PrimaryNavItem["icon"], typeof Bell> = {
  projects: FolderKanban,
  notifications: Bell,
  approvals: CircleCheckBig,
};

const rowClass =
  "flex h-8 items-center gap-2 rounded-md px-2 text-sm text-ink-2 hover:bg-subtle hover:text-ink";
const activeClass =
  "bg-accent-soft font-medium text-accent-ink hover:bg-accent-soft hover:text-accent-ink";

function Soon() {
  return <span className="ml-auto text-2xs tracking-wide text-ink-3 uppercase">Soon</span>;
}

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  const { data: projects, error } = useSWR(keys.projects, projectsApi.list);
  const { data: user } = useSWR(keys.me, authApi.me);
  const unread = useUnreadCount();
  const waiting = useDashboard().data?.approvals_waiting ?? 0;

  async function logout() {
    try {
      await authApi.logout();
    } finally {
      hardNavigate("/login");
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-12 shrink-0 items-center gap-2 border-b border-line px-4">
        <span
          aria-hidden
          className="flex size-6 items-center justify-center rounded-md bg-accent text-xs font-bold text-on-accent"
        >
          V
        </span>
        <span className="text-sm font-semibold tracking-tight text-ink">Video Marketing</span>
      </div>

      <nav aria-label="Main" className="flex-1 overflow-y-auto px-2 py-3">
        <ul className="flex flex-col gap-0.5">
          {primaryNav.map((item) => {
            const Icon = icons[item.icon];
            if (item.status === "planned") {
              return (
                <li key={item.href}>
                  <span
                    aria-disabled
                    className={cn(
                      rowClass,
                      "cursor-default text-ink-3 hover:bg-transparent hover:text-ink-3",
                    )}
                  >
                    <Icon aria-hidden className="size-4 shrink-0" />
                    {item.label}
                    <Soon />
                  </span>
                </li>
              );
            }
            const active =
              item.href === "/projects" ? pathname === "/projects" : pathname.startsWith(item.href);
            return (
              <li key={item.href}>
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  aria-label={
                    item.icon === "approvals" && waiting > 0
                      ? `${item.label}, ${waiting} waiting`
                      : undefined
                  }
                  className={cn(rowClass, active && activeClass)}
                >
                  <Icon aria-hidden className="size-4 shrink-0" />
                  {item.label}
                  {item.icon === "notifications" && (
                    <UnreadBadge count={unread} className="ml-auto" />
                  )}
                  {item.icon === "approvals" && <UnreadBadge count={waiting} className="ml-auto" />}
                </Link>
              </li>
            );
          })}
        </ul>

        <div className="mt-5 mb-1 flex items-center justify-between px-2">
          <h2 className="text-2xs font-semibold tracking-wider text-ink-3 uppercase">Projects</h2>
          <Link
            href="/projects#new-project"
            onClick={onNavigate}
            aria-label="New project"
            title="New project"
            className="flex size-5 items-center justify-center rounded text-ink-3 hover:bg-subtle hover:text-ink"
          >
            <Plus aria-hidden className="size-3.5" />
          </Link>
        </div>
        {error && <p className="px-2 text-xs text-danger">Projects could not be loaded.</p>}
        {projects?.length === 0 && <p className="px-2 text-xs text-ink-3">No projects yet.</p>}
        <ul className="flex flex-col gap-0.5">
          {projects?.map((project) => {
            const base = projectPath(project.id);
            const open = pathname === base || pathname.startsWith(`${base}/`);
            return (
              <li key={project.id}>
                <Link
                  href={base}
                  onClick={onNavigate}
                  aria-current={pathname === base ? "page" : undefined}
                  className={cn(rowClass, open && "font-medium text-ink")}
                >
                  <span
                    aria-hidden
                    className={cn(
                      "flex size-4 shrink-0 items-center justify-center rounded-sm text-2xs font-semibold uppercase",
                      open ? "bg-accent text-on-accent" : "bg-subtle text-ink-2",
                    )}
                  >
                    {project.name.charAt(0)}
                  </span>
                  <span className="truncate">{project.name}</span>
                </Link>
                {open && (
                  <ul className="mt-0.5 mb-1 ml-4 flex flex-col gap-0.5 border-l border-line pl-2">
                    {projectSections.map((section) =>
                      section.status === "planned" ? (
                        <li key={section.segment}>
                          <span
                            aria-disabled
                            className={cn(
                              rowClass,
                              "h-7 cursor-default text-ink-3 hover:bg-transparent hover:text-ink-3",
                            )}
                          >
                            {section.label}
                            <Soon />
                          </span>
                        </li>
                      ) : (
                        <li key={section.segment}>
                          <Link
                            href={sectionHref(base, section)}
                            onClick={onNavigate}
                            aria-current={
                              isSectionActive(pathname, base, section) ? "page" : undefined
                            }
                            className={cn(
                              rowClass,
                              "h-7",
                              isSectionActive(pathname, base, section) && activeClass,
                            )}
                          >
                            {section.label}
                          </Link>
                        </li>
                      ),
                    )}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="flex shrink-0 items-center gap-2 border-t border-line px-3 py-2">
        <div className="min-w-0 flex-1">
          <p className="text-2xs text-ink-3">Signed in as</p>
          <p className="truncate text-xs font-medium text-ink">{user?.email ?? "…"}</p>
        </div>
        <button
          type="button"
          onClick={logout}
          aria-label="Log out"
          title="Log out"
          className="flex size-8 items-center justify-center rounded-md text-ink-2 hover:bg-subtle hover:text-ink"
        >
          <LogOut aria-hidden className="size-4" />
        </button>
      </div>
    </div>
  );
}
