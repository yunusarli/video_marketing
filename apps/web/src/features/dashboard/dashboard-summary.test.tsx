import { screen, within } from "@testing-library/react";

import { Sidebar } from "@/components/shell/sidebar";
import { ProjectsPage } from "@/features/projects/projects-page";
import { dashboard, project, socialProfile } from "@/test/fixtures";
import { apiError, mockApi } from "@/test/mock-api";
import { setLocation } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { DashboardSummary } from "./dashboard-summary";

const profileHref = `/projects/${project.id}/profiles/${socialProfile.id}`;

describe("DashboardSummary", () => {
  it("shows live formats, next slot, videos by status and the paused state per profile", async () => {
    mockApi({
      "GET /api/dashboard": {
        approvals_waiting: 2,
        profiles: [
          dashboard.profiles[0],
          {
            ...dashboard.profiles[0],
            profile_id: "p2",
            profile_name: "Amora UK",
            paused: true,
            live_formats: 0,
            test_formats: 0,
            next_slot: null,
            videos_by_status: {},
          },
        ],
      },
    });
    renderApp(<DashboardSummary />);

    const us = within(await screen.findByRole("row", { name: /Amora US/ }));
    expect(us.getByRole("link", { name: "Amora US" })).toHaveAttribute("href", profileHref);
    expect(us.getByText("2 live, 1 test")).toBeInTheDocument();
    expect(us.getByText("14 published, 1 failed")).toBeInTheDocument();
    expect(us.getByRole("link", { name: /Dec/ })).toHaveAttribute(
      "href",
      `${profileHref}/schedule`,
    );
    expect(us.queryByText("Paused")).not.toBeInTheDocument();

    const uk = within(screen.getByRole("row", { name: /Amora UK/ }));
    expect(uk.getByText("Paused")).toBeInTheDocument();
    expect(uk.getByText("No live format")).toBeInTheDocument();
    expect(uk.getByText("No videos yet")).toBeInTheDocument();

    expect(screen.getByRole("link", { name: "2 formats wait for you" })).toHaveAttribute(
      "href",
      "/approvals",
    );
  });

  it("points to a project when there are no profiles yet", async () => {
    mockApi({ "GET /api/dashboard": { profiles: [], approvals_waiting: 0 } });
    renderApp(<DashboardSummary />);
    expect(await screen.findByText(/No profiles yet/)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /wait for you/ })).not.toBeInTheDocument();
  });

  it("says so, quietly, when the summary cannot be loaded", async () => {
    mockApi({ "GET /api/dashboard": () => apiError(500, "Database is down") });
    renderApp(<DashboardSummary />);
    expect(await screen.findByText(/summary could not be loaded/i)).toBeInTheDocument();
  });

  it("is part of the projects page", async () => {
    mockApi({ "GET /api/projects": [project], "GET /api/dashboard": dashboard });
    renderApp(<ProjectsPage />);
    const section = within(await screen.findByRole("region", { name: "Profiles at a glance" }));
    expect(await section.findByRole("link", { name: "Amora US" })).toBeInTheDocument();
  });
});

describe("Sidebar approvals entry", () => {
  const routes = {
    "GET /api/projects": [project],
    "GET /api/auth/me": { email: "owner@example.com" },
    "GET /api/notifications/unread-count": { count: 0 },
  };

  it("links to the approvals page and shows how many formats wait", async () => {
    setLocation("/approvals");
    mockApi({ ...routes, "GET /api/dashboard": dashboard });
    renderApp(<Sidebar />);
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    const link = await nav.findByRole("link", { name: "Approvals, 2 waiting" });
    expect(link).toHaveAttribute("href", "/approvals");
    expect(link).toHaveAttribute("aria-current", "page");
  });

  it("shows no count when nothing waits", async () => {
    setLocation("/projects");
    mockApi({ ...routes, "GET /api/dashboard": { profiles: [], approvals_waiting: 0 } });
    renderApp(<Sidebar />);
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(await nav.findByRole("link", { name: "Approvals" })).not.toHaveAttribute("aria-current");
  });

  it("lists the open project's profiles section as a link", async () => {
    setLocation(`/projects/${project.id}/profiles/${socialProfile.id}/schedule`);
    mockApi({ ...routes, "GET /api/dashboard": dashboard });
    renderApp(<Sidebar />);
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(await nav.findByRole("link", { name: "Profiles" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(nav.getByRole("link", { name: "Competitors" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/competitors`,
    );
  });
});
