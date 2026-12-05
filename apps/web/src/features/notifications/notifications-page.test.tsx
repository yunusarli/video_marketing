import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { notification, project } from "@/test/fixtures";
import { mockApi, noContent } from "@/test/mock-api";
import { renderApp } from "@/test/render";

import { NotificationBell } from "./notification-bell";
import { NotificationsPage } from "./notifications-page";

const unread = notification();
const read = notification({
  id: "n2",
  severity: "warning",
  title: "A post was skipped",
  body: "",
  link: "/projects/p1",
  read_at: "2026-12-05T11:00:00Z",
});

describe("NotificationsPage", () => {
  it("lists notifications with severity, read state, project and link", async () => {
    mockApi({ "GET /api/notifications": [unread, read], "GET /api/projects": [project] });
    renderApp(<NotificationsPage />);

    const first = (await screen.findByText("The intake agent failed")).closest("li")!;
    expect(first).toHaveAttribute("data-unread", "true");
    expect(within(first).getByText("error")).toBeInTheDocument();
    expect(within(first).getByText("Claude is not configured.")).toBeInTheDocument();
    expect(within(first).getByText("(unread)")).toBeInTheDocument();
    expect(await within(first).findByText(/Amora/)).toBeInTheDocument();

    const second = screen.getByText("A post was skipped").closest("li")!;
    expect(second).toHaveAttribute("data-unread", "false");
    expect(within(second).getByText("warning")).toBeInTheDocument();
    expect(within(second).getByRole("link", { name: "Open" })).toHaveAttribute(
      "href",
      "/projects/p1",
    );
    expect(within(second).queryByRole("button", { name: /Mark/ })).not.toBeInTheDocument();

    expect(screen.getByText("1 unread of 2")).toBeInTheDocument();
  });

  it("marks everything read and refreshes the list and the badge", async () => {
    const api = mockApi({
      "GET /api/notifications": [unread, read],
      "GET /api/projects": [project],
      "GET /api/notifications/unread-count": { count: 1 },
      "POST /api/notifications/read-all": () => noContent(),
    });
    const user = userEvent.setup();
    renderApp(
      <>
        <NotificationBell />
        <NotificationsPage />
      </>,
    );
    expect(
      await screen.findByRole("link", { name: "Notifications, 1 unread" }),
    ).toBeInTheDocument();

    api.set({
      "GET /api/notifications": [{ ...unread, read_at: "2026-12-06T00:00:00Z" }, read],
      "GET /api/notifications/unread-count": { count: 0 },
    });
    await user.click(await screen.findByRole("button", { name: "Mark all read" }));

    expect(await screen.findByText("Everything is read.")).toBeInTheDocument();
    expect(api.calls("POST /api/notifications/read-all")).toHaveLength(1);
    expect(await screen.findByRole("link", { name: "Notifications" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mark all read" })).toBeDisabled();
  });

  it("marks one notification read", async () => {
    const api = mockApi({
      "GET /api/notifications": [unread],
      "GET /api/projects": [],
      "GET /api/notifications/unread-count": { count: 1 },
      [`POST /api/notifications/${unread.id}/read`]: () => noContent(),
    });
    const user = userEvent.setup();
    renderApp(<NotificationsPage />);
    await user.click(
      await screen.findByRole("button", { name: 'Mark "The intake agent failed" as read' }),
    );
    await waitFor(() =>
      expect(api.calls(`POST /api/notifications/${unread.id}/read`)).toHaveLength(1),
    );
  });

  it("shows an empty state", async () => {
    mockApi({ "GET /api/notifications": [], "GET /api/projects": [] });
    renderApp(<NotificationsPage />);
    expect(await screen.findByText("No notifications")).toBeInTheDocument();
  });
});

describe("NotificationBell", () => {
  it("polls the unread count and shows it as a badge", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const api = mockApi({ "GET /api/notifications/unread-count": { count: 2 } });
      renderApp(<NotificationBell />);
      expect(
        await screen.findByRole("link", { name: "Notifications, 2 unread" }),
      ).toBeInTheDocument();
      expect(screen.getByText("2")).toBeInTheDocument();

      api.set({ "GET /api/notifications/unread-count": { count: 5 } });
      await vi.advanceTimersByTimeAsync(31_000);
      expect(
        await screen.findByRole("link", { name: "Notifications, 5 unread" }),
      ).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows no badge at zero", async () => {
    const api = mockApi({ "GET /api/notifications/unread-count": { count: 0 } });
    renderApp(<NotificationBell />);
    await waitFor(() => expect(api.calls()).toHaveLength(1));
    expect(screen.getByRole("link", { name: "Notifications" })).toBeInTheDocument();
  });
});
