import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import * as apiModule from "@/lib/api";
import { project } from "@/test/fixtures";
import { mockApi, noContent } from "@/test/mock-api";
import { setLocation } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { AppShell } from "./app-shell";

const routes = {
  "GET /api/projects": [project, { ...project, id: "p2", name: "Lingo" }],
  "GET /api/auth/me": { email: "owner@example.com" },
  "GET /api/notifications/unread-count": { count: 3 },
};

describe("AppShell", () => {
  it("shows the projects in the sidebar, the breadcrumb, the bell and the page", async () => {
    setLocation(`/projects/${project.id}/assets`, { projectId: project.id });
    mockApi(routes);
    renderApp(
      <AppShell>
        <p>page body</p>
      </AppShell>,
    );

    expect(screen.getByRole("main")).toHaveTextContent("page body");

    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(await nav.findByRole("link", { name: /Lingo/ })).toHaveAttribute("href", "/projects/p2");
    // The open project lists its sections; the current one is marked.
    expect(nav.getByRole("link", { name: "Assets" })).toHaveAttribute("aria-current", "page");
    expect(nav.getByRole("link", { name: "Intake chat" })).toBeInTheDocument();
    // Approvals is built: it is a link now (it was a disabled marker).
    expect(nav.getByRole("link", { name: /Approvals/ })).toHaveAttribute("href", "/approvals");

    const crumbs = within(screen.getByRole("navigation", { name: "Breadcrumb" }));
    expect(crumbs.getByRole("link", { name: "Projects" })).toHaveAttribute("href", "/projects");
    expect(await crumbs.findByRole("link", { name: "Amora" })).toHaveAttribute(
      "href",
      `/projects/${project.id}`,
    );
    expect(crumbs.getByText("Assets")).toHaveAttribute("aria-current", "page");

    expect(
      await screen.findByRole("link", { name: "Notifications, 3 unread" }),
    ).toBeInTheDocument();
    expect(await screen.findByText("owner@example.com")).toBeInTheDocument();
  });

  it("opens the navigation as a drawer on small screens and closes it with Escape", async () => {
    setLocation("/projects");
    mockApi(routes);
    const user = userEvent.setup();
    renderApp(
      <AppShell>
        <p>page body</p>
      </AppShell>,
    );
    const open = screen.getByRole("button", { name: "Open navigation" });
    expect(open).toHaveAttribute("aria-expanded", "false");

    await user.click(open);
    expect(open).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Close navigation" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(open).toHaveAttribute("aria-expanded", "false");
  });

  it("logs out and returns to the login page", async () => {
    setLocation("/projects");
    const navigate = vi.spyOn(apiModule, "hardNavigate").mockImplementation(() => {});
    const api = mockApi({ ...routes, "POST /api/auth/logout": () => noContent() });
    const user = userEvent.setup();
    renderApp(
      <AppShell>
        <p>page body</p>
      </AppShell>,
    );
    await user.click(screen.getByRole("button", { name: "Log out" }));
    expect(api.calls("POST /api/auth/logout")).toHaveLength(1);
    expect(navigate).toHaveBeenCalledWith("/login");
  });
});
