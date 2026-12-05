"use client";

import { CheckCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";

import { Button, buttonClass } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Alert, Badge, EmptyState, PageHeader, Spinner, type Tone } from "@/components/ui/feedback";
import { ApiError, keys, notificationsApi, projectsApi, type Notification } from "@/lib/api";
import { cn, formatDateTime, formatRelative } from "@/lib/utils";

const severityTone: Record<string, Tone> = {
  error: "danger",
  critical: "danger",
  warning: "warning",
  success: "success",
  info: "accent",
};

export function NotificationsPage() {
  const { mutate } = useSWRConfig();
  const {
    data: notifications,
    error,
    isLoading,
  } = useSWR(keys.notifications, notificationsApi.list, { refreshInterval: 60_000 });
  const { data: projects } = useSWR(keys.projects, projectsApi.list);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const unread = notifications?.filter((item) => item.read_at === null).length ?? 0;
  const projectName = (id: string | null) => projects?.find((project) => project.id === id)?.name;

  async function run(action: () => Promise<unknown>) {
    setActionError("");
    try {
      await action();
    } catch (cause) {
      setActionError(cause instanceof ApiError ? cause.message : "That did not work. Try again.");
    }
    await Promise.all([mutate(keys.notifications), mutate(keys.unreadCount)]);
  }

  async function markAll() {
    setBusy(true);
    await run(notificationsApi.readAll);
    setBusy(false);
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Notifications"
        description={
          notifications
            ? unread === 0
              ? "Everything is read."
              : `${unread} unread of ${notifications.length}`
            : "Failures, skipped posts, expired tokens and approvals that are waiting."
        }
        actions={
          <Button onClick={markAll} busy={busy} disabled={unread === 0}>
            {!busy && <CheckCheck aria-hidden className="size-4" />}
            Mark all read
          </Button>
        }
      />

      {actionError && <Alert tone="danger">{actionError}</Alert>}
      {isLoading && <Spinner label="Loading notifications" />}
      {error && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "Notifications could not be loaded."}
        </Alert>
      )}
      {notifications?.length === 0 && (
        <EmptyState title="No notifications">
          Problems that need you, and approvals that are waiting, will show up here.
        </EmptyState>
      )}

      {notifications && notifications.length > 0 && (
        <Card>
          <ul className="divide-y divide-line">
            {notifications.map((item) => (
              <NotificationRow
                key={item.id}
                item={item}
                projectName={projectName(item.project_id)}
                onRead={() => run(() => notificationsApi.readOne(item.id))}
              />
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

function NotificationRow({
  item,
  projectName,
  onRead,
}: {
  item: Notification;
  projectName?: string;
  onRead: () => unknown;
}) {
  const isUnread = item.read_at === null;
  const internal = item.link.startsWith("/") && !item.link.startsWith("//");
  return (
    <li
      data-unread={isUnread}
      className={cn("flex gap-3 px-4 py-3", isUnread && "bg-accent-soft/40")}
    >
      <span
        aria-hidden
        className={cn(
          "mt-1.5 size-2 shrink-0 rounded-full",
          isUnread ? "bg-accent" : "bg-transparent",
        )}
      />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <Badge tone={severityTone[item.severity] ?? "neutral"}>{item.severity}</Badge>
          <h2 className={cn("text-sm text-ink", isUnread ? "font-semibold" : "font-medium")}>
            {item.title}
          </h2>
          <span className="sr-only">{isUnread ? "(unread)" : "(read)"}</span>
          {item.resolved_at && <Badge tone="success">Resolved</Badge>}
        </div>
        {item.body && (
          <p className="mt-1 text-sm break-words whitespace-pre-wrap text-ink-2">{item.body}</p>
        )}
        <p className="mt-1 text-xs text-ink-3">
          {projectName && <>{projectName} · </>}
          <time dateTime={item.created_at} title={formatDateTime(item.created_at)}>
            {formatRelative(item.created_at)}
          </time>
        </p>
      </div>
      <div className="flex shrink-0 items-start gap-1.5">
        {item.link &&
          (internal ? (
            <Link href={item.link} className={buttonClass("secondary", "sm")}>
              Open
            </Link>
          ) : (
            /^https?:\/\//i.test(item.link) && (
              <a
                href={item.link}
                target="_blank"
                rel="noopener noreferrer"
                className={buttonClass("secondary", "sm")}
              >
                Open
              </a>
            )
          ))}
        {isUnread && (
          <Button
            size="sm"
            variant="ghost"
            onClick={onRead}
            aria-label={`Mark "${item.title}" as read`}
          >
            Mark read
          </Button>
        )}
      </div>
    </li>
  );
}
