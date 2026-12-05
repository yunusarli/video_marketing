"use client";

import { Bell } from "lucide-react";
import Link from "next/link";
import useSWR from "swr";

import { keys, notificationsApi } from "@/lib/api";

/** How often the unread count is asked for, in milliseconds. */
export const UNREAD_POLL_MS = 30_000;

export function useUnreadCount(): number {
  const { data } = useSWR(keys.unreadCount, notificationsApi.unreadCount, {
    refreshInterval: UNREAD_POLL_MS,
  });
  return data ?? 0;
}

/** Small count pill; renders nothing at zero. */
export function UnreadBadge({ count, className = "" }: { count: number; className?: string }) {
  if (count <= 0) return null;
  return (
    <span
      aria-hidden
      className={`inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-accent px-1 text-2xs leading-none font-semibold text-on-accent ${className}`}
    >
      {count > 99 ? "99+" : count}
    </span>
  );
}

export function NotificationBell() {
  const count = useUnreadCount();
  const label = count === 0 ? "Notifications" : `Notifications, ${count} unread`;
  return (
    <Link
      href="/notifications"
      aria-label={label}
      title={label}
      className="relative inline-flex size-9 items-center justify-center rounded-md text-ink-2 hover:bg-subtle hover:text-ink"
    >
      <Bell aria-hidden className="size-[18px]" />
      <UnreadBadge count={count} className="absolute top-0.5 right-0.5" />
    </Link>
  );
}
