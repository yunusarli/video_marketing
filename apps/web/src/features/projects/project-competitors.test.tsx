import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { chatFor, finding, project } from "@/test/fixtures";
import { apiError, mockApi, noContent, sse } from "@/test/mock-api";
import { renderApp } from "@/test/render";

import { ProjectCompetitors } from "./project-competitors";

const FINDINGS = `GET /api/projects/${project.id}/findings`;
const chat = chatFor("competitor");
const pricing = finding({
  id: "f-2",
  category: "pricing_notes",
  title: "Rizz costs $9.99 a week",
  body: "Weekly plan only.",
  sources: ["App Store listing"],
});

describe("ProjectCompetitors", () => {
  it("shows the findings grouped by category, with their sources as links", async () => {
    const api = mockApi({ [FINDINGS]: [finding(), pricing], "POST /api/chats": chat });
    renderApp(<ProjectCompetitors projectId={project.id} />);

    const competitors = within(await screen.findByRole("group", { name: "Competitors" }));
    expect(competitors.getByText("Rizz posts storytime videos daily")).toBeInTheDocument();
    expect(competitors.getByText(/open with a screenshot/)).toBeInTheDocument();
    expect(competitors.getByRole("link", { name: /tiktok\.com\/@rizz\/video\/1/ })).toHaveAttribute(
      "href",
      "https://www.tiktok.com/@rizz/video/1",
    );

    const notes = within(screen.getByRole("group", { name: "Pricing notes" }));
    expect(notes.getByText("Rizz costs $9.99 a week")).toBeInTheDocument();
    // A source that is not a web address is shown as text.
    expect(notes.getByText("App Store listing")).toBeInTheDocument();
    expect(notes.queryByRole("link")).not.toBeInTheDocument();

    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
      role: "competitor",
      project_id: project.id,
    });
  });

  it("says so when there are no findings yet", async () => {
    mockApi({ [FINDINGS]: [], "POST /api/chats": chat });
    renderApp(<ProjectCompetitors projectId={project.id} />);
    expect(await screen.findByText("No findings yet")).toBeInTheDocument();
  });

  it("deletes a finding after a confirming click", async () => {
    const api = mockApi({
      [FINDINGS]: [finding()],
      "POST /api/chats": chat,
      [`DELETE /api/findings/${finding().id}`]: () => noContent(),
    });
    const user = userEvent.setup();
    renderApp(<ProjectCompetitors projectId={project.id} />);

    await user.click(
      await screen.findByRole("button", { name: "Delete Rizz posts storytime videos daily" }),
    );
    expect(api.calls(`DELETE /api/findings/${finding().id}`)).toHaveLength(0);
    api.set({ [FINDINGS]: [] });
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));

    expect(await screen.findByText("No findings yet")).toBeInTheDocument();
    expect(api.calls(`DELETE /api/findings/${finding().id}`)).toHaveLength(1);
  });

  it("shows why a finding could not be deleted", async () => {
    mockApi({
      [FINDINGS]: [finding()],
      "POST /api/chats": chat,
      [`DELETE /api/findings/${finding().id}`]: () => apiError(404, "Finding not found"),
    });
    const user = userEvent.setup();
    renderApp(<ProjectCompetitors projectId={project.id} />);
    await user.click(await screen.findByRole("button", { name: /^Delete Rizz/ }));
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Finding not found");
  });

  it("reloads the findings after a turn in which the agent saved something", async () => {
    const api = mockApi({
      [FINDINGS]: [],
      "POST /api/chats": chat,
      [`POST /api/chats/${chat.id}/messages`]: () =>
        sse([
          { type: "tool_use", tool: "save_finding", input: {} },
          { type: "tool_result", tool: "save_finding", text: "Saved." },
          { type: "text", text: "I saved one finding." },
          { type: "done" },
        ]),
    });
    const user = userEvent.setup();
    renderApp(<ProjectCompetitors projectId={project.id} />);
    const box = await screen.findByRole("textbox", { name: /Message to/ });
    await vi.waitFor(() => expect(box).toBeEnabled());

    api.set({ [FINDINGS]: [finding()] });
    await user.type(box, "Find competitors{Enter}");
    expect(await screen.findByText("Rizz posts storytime videos daily")).toBeInTheDocument();
  });
});
