import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { project } from "@/test/fixtures";
import { apiError, json, mockApi } from "@/test/mock-api";
import { renderApp } from "@/test/render";

import { ProjectRepository } from "./project-repository";

const base = `/api/projects/${project.id}`;
const fetched = {
  ...project,
  repo_url: "https://github.com/acme/app",
  repo_branch: "main",
  repo_state: "fetched",
  repo_commit: "0123456789abcdef0123456789abcdef01234567",
  repo_fetched_at: "2026-12-06T08:30:00Z",
};

async function section() {
  return within(await screen.findByRole("region", { name: "Repository" }));
}

describe("ProjectRepository", () => {
  it("saves the address and the branch, and shows that the copy is being fetched", async () => {
    const api = mockApi({
      [`GET ${base}`]: project,
      "GET /api/projects": [project],
      [`PATCH ${base}`]: ({ body }) =>
        json({ ...project, ...(body as object), repo_state: "fetching" }),
    });
    const user = userEvent.setup();
    renderApp(<ProjectRepository projectId={project.id} />);
    const repo = await section();

    expect(repo.getByText(/No repository yet/)).toBeInTheDocument();
    expect(repo.queryByRole("button", { name: "Fetch again" })).not.toBeInTheDocument();
    await user.type(repo.getByLabelText(/GitHub address/), "https://github.com/acme/app");
    await user.type(repo.getByLabelText(/Branch/), "main");
    await user.click(repo.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(api.calls(`PATCH ${base}`)).toHaveLength(1));
    expect(api.calls(`PATCH ${base}`)[0]?.body).toEqual({
      repo_url: "https://github.com/acme/app",
      repo_branch: "main",
    });
    // The section is drawn again for the saved address, so look it up afresh.
    await waitFor(async () =>
      expect((await section()).getByText(/Fetching the repository/)).toBeInTheDocument(),
    );
  });

  it("shows the commit and the time of the copy, and fetches again on request", async () => {
    const api = mockApi({
      [`GET ${base}`]: fetched,
      [`POST ${base}/repository/fetch`]: { ...fetched, repo_state: "fetching" },
    });
    const user = userEvent.setup();
    renderApp(<ProjectRepository projectId={project.id} />);
    const repo = await section();

    expect(repo.getByLabelText(/GitHub address/)).toHaveValue("https://github.com/acme/app");
    expect(repo.getByLabelText(/Branch/)).toHaveValue("main");
    expect(repo.getByText(/Fetched/)).toHaveTextContent("commit 0123456");
    await user.click(repo.getByRole("button", { name: "Fetch again" }));

    await waitFor(() => expect(api.calls(`POST ${base}/repository/fetch`)).toHaveLength(1));
    // The section is drawn again for the saved address, so look it up afresh.
    await waitFor(async () =>
      expect((await section()).getByText(/Fetching the repository/)).toBeInTheDocument(),
    );
  });

  it("shows why a fetch failed", async () => {
    mockApi({
      [`GET ${base}`]: {
        ...fetched,
        repo_state: "failed",
        repo_error: "fatal: Remote branch beta not found",
      },
    });
    renderApp(<ProjectRepository projectId={project.id} />);
    const repo = await section();

    expect(repo.getByRole("alert")).toHaveTextContent("fatal: Remote branch beta not found");
    expect(repo.getByRole("alert")).toHaveTextContent(/previous copy/);
    expect(repo.getByRole("button", { name: "Fetch again" })).toBeInTheDocument();
  });

  it("says that an address was never fetched", async () => {
    mockApi({ [`GET ${base}`]: { ...fetched, repo_state: "never", repo_commit: "" } });
    renderApp(<ProjectRepository projectId={project.id} />);
    expect((await section()).getByText(/Not fetched yet/)).toBeInTheDocument();
  });

  it("shows the reason when the address is refused", async () => {
    mockApi({
      [`GET ${base}`]: project,
      [`PATCH ${base}`]: () => apiError(422, "'x' is not a GitHub repository address"),
    });
    const user = userEvent.setup();
    renderApp(<ProjectRepository projectId={project.id} />);
    const repo = await section();

    await user.type(repo.getByLabelText(/GitHub address/), "x");
    await user.click(repo.getByRole("button", { name: "Save" }));

    expect(await repo.findByRole("alert")).toHaveTextContent("not a GitHub repository address");
  });

  it("removes the repository when the address is cleared", async () => {
    const api = mockApi({
      [`GET ${base}`]: fetched,
      "GET /api/projects": [project],
      [`PATCH ${base}`]: project,
    });
    const user = userEvent.setup();
    renderApp(<ProjectRepository projectId={project.id} />);
    const repo = await section();

    await user.clear(repo.getByLabelText(/GitHub address/));
    await user.click(repo.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(api.calls(`PATCH ${base}`)).toHaveLength(1));
    expect(api.calls(`PATCH ${base}`)[0]?.body).toEqual({ repo_url: "", repo_branch: "main" });
    await waitFor(async () =>
      expect((await section()).getByText(/No repository yet/)).toBeInTheDocument(),
    );
  });
});
