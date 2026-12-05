import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { profile, project } from "@/test/fixtures";
import { apiError, json, mockApi } from "@/test/mock-api";
import { router } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { ProjectsPage } from "./projects-page";

describe("ProjectsPage", () => {
  it("lists the projects with a link to each and their intake state", async () => {
    mockApi({
      "GET /api/projects": [
        project,
        { ...project, id: "p2", name: "Lingo", category: "", profile },
      ],
    });
    renderApp(<ProjectsPage />);

    const amora = await screen.findByRole("link", { name: /Amora/ });
    expect(amora).toHaveAttribute("href", `/projects/${project.id}`);
    expect(within(amora).getByText("Needs intake")).toBeInTheDocument();
    const lingo = screen.getByRole("link", { name: /Lingo/ });
    expect(within(lingo).getByText("Profile ready")).toBeInTheDocument();
    expect(within(lingo).getByText(/No category/)).toBeInTheDocument();
  });

  it("shows an empty state when there are no projects", async () => {
    mockApi({ "GET /api/projects": [] });
    renderApp(<ProjectsPage />);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });

  it("shows the error when the list cannot be loaded", async () => {
    mockApi({ "GET /api/projects": () => apiError(500, "Database is down") });
    renderApp(<ProjectsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Database is down");
  });

  it("creates a project from the form and opens its intake chat", async () => {
    const created = { ...project, id: "new-id", name: "Lingo" };
    const api = mockApi({
      "GET /api/projects": [],
      "POST /api/projects": () => json(created, 201),
    });
    const user = userEvent.setup();
    renderApp(<ProjectsPage />);
    const form = within(await screen.findByRole("region", { name: "New project" }));

    await user.type(form.getByLabelText("Name"), "  Lingo ");
    await user.type(form.getByLabelText(/Category/), "Education");
    await user.type(form.getByLabelText(/Website/), "https://lingo.example");
    await user.type(form.getByLabelText(/Google Play link/), "https://play.google.com/x");
    await user.type(form.getByLabelText(/App Store link/), "https://apps.apple.com/x");
    await user.type(form.getByLabelText(/Notes/), "Language app");
    await user.click(form.getByRole("button", { name: "Create project" }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/projects/new-id/intake"));
    expect(api.calls("POST /api/projects")[0]?.body).toEqual({
      name: "Lingo",
      category: "Education",
      website_url: "https://lingo.example",
      play_store_url: "https://play.google.com/x",
      app_store_url: "https://apps.apple.com/x",
      notes: "Language app",
    });
    expect(api.calls("GET /api/projects").length).toBeGreaterThan(1); // the list was refreshed
  });

  it("asks for a name before sending anything", async () => {
    const api = mockApi({ "GET /api/projects": [] });
    const user = userEvent.setup();
    renderApp(<ProjectsPage />);
    await user.click(await screen.findByRole("button", { name: "Create project" }));

    expect(screen.getByText("Give the project a name.")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveAttribute("aria-invalid", "true");
    expect(api.calls("POST /api/projects")).toHaveLength(0);
  });

  it("shows the API's message when creating fails", async () => {
    mockApi({
      "GET /api/projects": [],
      "POST /api/projects": () => apiError(503, "Database is down"),
    });
    const user = userEvent.setup();
    renderApp(<ProjectsPage />);
    await user.type(await screen.findByLabelText("Name"), "Lingo");
    await user.click(screen.getByRole("button", { name: "Create project" }));
    expect(await screen.findByText("Database is down")).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
  });
});
