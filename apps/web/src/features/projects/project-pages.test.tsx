import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { asset, emptyChat, profile, project } from "@/test/fixtures";
import { apiError, json, mockApi, noContent, sse } from "@/test/mock-api";
import { setLocation } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { ProjectAssets } from "./project-assets";
import { ProjectFrame } from "./project-frame";
import { ProjectIntake } from "./project-intake";
import { ProjectOverview } from "./project-overview";

const base = `/api/projects/${project.id}`;
const GET_PROJECT = `GET ${base}`;

/** The chat's message box, once the chat has opened (it is disabled until then). */
async function chatInput() {
  const box = await screen.findByRole("textbox", { name: /Message to/ });
  await waitFor(() => expect(box).toBeEnabled());
  return box;
}

describe("ProjectFrame", () => {
  it("shows the project's name, its links and the section tabs", async () => {
    setLocation(`/projects/${project.id}/assets`);
    mockApi({ [GET_PROJECT]: project });
    renderApp(
      <ProjectFrame projectId={project.id}>
        <p>section body</p>
      </ProjectFrame>,
    );

    expect(await screen.findByRole("heading", { level: 1, name: "Amora" })).toBeInTheDocument();
    expect(screen.getByText("section body")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Website/ })).toHaveAttribute(
      "href",
      "https://amora.example",
    );
    expect(screen.queryByRole("link", { name: /App Store/ })).not.toBeInTheDocument(); // empty link

    const tabs = within(screen.getByRole("navigation", { name: "Project sections" }));
    expect(tabs.getByRole("link", { name: "Assets" })).toHaveAttribute("aria-current", "page");
    expect(tabs.getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current");
    expect(tabs.getByRole("link", { name: "Intake chat" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/intake`,
    );
    // The second-pass sections are built: they are links now (they were disabled markers).
    expect(tabs.getByRole("link", { name: "Competitors" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/competitors`,
    );
    expect(tabs.getByRole("link", { name: "Profiles" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/profiles`,
    );
  });

  it("says so when the project does not exist", async () => {
    mockApi({ [GET_PROJECT]: () => apiError(404, "Project not found") });
    renderApp(
      <ProjectFrame projectId={project.id}>
        <p>section body</p>
      </ProjectFrame>,
    );
    expect(await screen.findByText("Project not found")).toBeInTheDocument();
    expect(screen.queryByText("section body")).not.toBeInTheDocument();
  });
});

describe("ProjectOverview", () => {
  it("renders the structured profile readably, with brand colors as swatches", async () => {
    mockApi({ [GET_PROJECT]: { ...project, profile } });
    renderApp(<ProjectOverview projectId={project.id} />);

    const section = within(await screen.findByRole("region", { name: "Project profile" }));
    expect(section.getByText(profile.summary)).toBeInTheDocument();
    expect(section.getByText("Selling points")).toBeInTheDocument();
    expect(section.getByText("Reply suggestions")).toBeInTheDocument();
    const swatches = section.getAllByTestId("swatch");
    expect(swatches).toHaveLength(2);
    expect(swatches[0]).toHaveStyle({ backgroundColor: "#FF6B6B" });
    expect(swatches[1]).toHaveStyle({ backgroundColor: "#1B1F3B" });
    expect(section.getByText("Deep navy (#1B1F3B)")).toBeInTheDocument();
    // A key the UI has never heard of still shows.
    expect(section.getByText("Launch markets")).toBeInTheDocument();
    expect(section.getByText("UK")).toBeInTheDocument();
  });

  it("points to the intake chat while there is no profile", async () => {
    mockApi({ [GET_PROJECT]: project });
    renderApp(<ProjectOverview projectId={project.id} />);
    expect(await screen.findByText("No profile yet")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start the intake chat" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/intake`,
    );
  });

  it("saves edited app info with only the editable fields", async () => {
    const api = mockApi({
      [GET_PROJECT]: { ...project, profile },
      "GET /api/projects": [project],
      [`PATCH ${base}`]: ({ body }) => json({ ...project, profile, ...(body as object) }),
    });
    const user = userEvent.setup();
    renderApp(<ProjectOverview projectId={project.id} />);
    const form = within(await screen.findByRole("region", { name: "App info" }));

    expect(form.getByLabelText("Name")).toHaveValue("Amora");
    const category = form.getByLabelText(/Category/);
    await user.clear(category);
    await user.type(category, "Lifestyle");
    await user.click(form.getByRole("button", { name: "Save changes" }));

    expect(await form.findByText("Saved")).toBeInTheDocument();
    expect(api.calls(`PATCH ${base}`)[0]?.body).toEqual({
      name: "Amora",
      category: "Lifestyle",
      website_url: project.website_url,
      play_store_url: project.play_store_url,
      app_store_url: "",
      notes: project.notes,
    });
  });
});

describe("ProjectAssets", () => {
  it("shows the uploaded files in a grid", async () => {
    mockApi({ [`GET ${base}/assets`]: [asset] });
    renderApp(<ProjectAssets projectId={project.id} />);
    const image = await screen.findByRole("img", { name: "Chat screen" });
    expect(image).toHaveAttribute("src", asset.url);
    expect(screen.getByText(/chat\.png · 200 KB/)).toBeInTheDocument();
  });

  it("uploads each chosen file with the kind and caption, then reloads the grid", async () => {
    const api = mockApi({
      [`GET ${base}/assets`]: [],
      [`POST ${base}/assets`]: () => json(asset, 201),
    });
    const user = userEvent.setup();
    renderApp(<ProjectAssets projectId={project.id} />);
    expect(await screen.findByText("No screenshots yet")).toBeInTheDocument();

    const files = [
      new File(["a"], "one.png", { type: "image/png" }),
      new File(["b"], "two.png", { type: "image/png" }),
    ];
    await user.upload(screen.getByLabelText("Images"), files);
    await user.type(screen.getByLabelText(/Caption/), "Onboarding");
    api.set({ [`GET ${base}/assets`]: [asset] });
    await user.click(screen.getByRole("button", { name: "Upload" }));

    expect(await screen.findByText("Uploaded 2 files.")).toBeInTheDocument();
    const uploads = api.calls(`POST ${base}/assets`);
    expect(uploads).toHaveLength(2);
    const form = uploads[0]?.body as FormData;
    await expect((form.get("file") as File).text()).resolves.toBe("a");
    await expect(((uploads[1]?.body as FormData).get("file") as File).text()).resolves.toBe("b");
    expect(form.get("kind")).toBe("screenshot");
    expect(form.get("caption")).toBe("Onboarding");
    expect(await screen.findByRole("img", { name: "Chat screen" })).toBeInTheDocument();
  });

  it("reports a refused file by name", async () => {
    mockApi({
      [`GET ${base}/assets`]: [],
      [`POST ${base}/assets`]: () => apiError(415, "Only PNG, JPEG and WebP images are accepted"),
    });
    const user = userEvent.setup({ applyAccept: false });
    renderApp(<ProjectAssets projectId={project.id} />);
    await user.upload(
      await screen.findByLabelText("Images"),
      new File(["x"], "notes.txt", { type: "text/plain" }),
    );
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "notes.txt: Only PNG, JPEG and WebP images are accepted",
    );
  });

  it("deletes a file only after a second, confirming click", async () => {
    const api = mockApi({
      [`GET ${base}/assets`]: [asset],
      [`DELETE ${base}/assets/${asset.id}`]: () => noContent(),
    });
    const user = userEvent.setup();
    renderApp(<ProjectAssets projectId={project.id} />);

    await user.click(await screen.findByRole("button", { name: "Delete Chat screen" }));
    expect(api.calls(`DELETE ${base}/assets/${asset.id}`)).toHaveLength(0);
    api.set({ [`GET ${base}/assets`]: [] });
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));

    expect(await screen.findByText("No screenshots yet")).toBeInTheDocument();
    expect(api.calls(`DELETE ${base}/assets/${asset.id}`)).toHaveLength(1);
  });
});

describe("ProjectIntake", () => {
  it("reloads the project after a turn in which the agent called a tool", async () => {
    const api = mockApi({
      [GET_PROJECT]: project,
      "GET /api/projects": [project],
      "POST /api/chats": emptyChat,
      [`POST /api/chats/${emptyChat.id}/messages`]: () =>
        sse([
          { type: "tool_use", tool: "save_project_profile", input: { profile } },
          { type: "tool_result", tool: "save_project_profile", text: "Project profile saved." },
          { type: "text", text: "Saved the profile." },
          { type: "done" },
        ]),
    });
    const user = userEvent.setup();
    renderApp(<ProjectIntake projectId={project.id} />);

    expect(await screen.findByText(/Nothing saved yet/)).toBeInTheDocument();
    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
      role: "intake",
      project_id: project.id,
    });

    api.set({ [GET_PROJECT]: { ...project, profile } });
    await user.type(await chatInput(), "Build it{Enter}");

    expect(await screen.findByText("Saved the profile.")).toBeInTheDocument();
    // The profile panel next to the chat now shows what the tool saved.
    expect(await screen.findByText(profile.summary)).toBeInTheDocument();
  });

  it("does not reload the project after a turn without tool calls", async () => {
    const api = mockApi({
      [GET_PROJECT]: project,
      "POST /api/chats": emptyChat,
      [`POST /api/chats/${emptyChat.id}/messages`]: () =>
        sse([{ type: "text", text: "Tell me more." }, { type: "done" }]),
    });
    const user = userEvent.setup();
    renderApp(<ProjectIntake projectId={project.id} />);
    await user.type(await chatInput(), "Hi{Enter}");
    expect(await screen.findByText("Tell me more.")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("log")).toHaveAttribute("aria-busy", "false"));
    expect(api.calls(GET_PROJECT)).toHaveLength(1);
    expect(api.unhandled).toEqual([]);
  });
});
