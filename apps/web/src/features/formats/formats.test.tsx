import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  chatFor,
  format,
  formatMetrics,
  hook,
  project,
  socialProfile,
  video,
} from "@/test/fixtures";
import { apiError, json, mockApi, noContent, sse } from "@/test/mock-api";
import { setLocation } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { FormatChat } from "./format-chat";
import { FormatFrame } from "./format-frame";
import { FormatHooks } from "./format-hooks";
import { FormatTemplate } from "./format-template";
import { FormatVideos } from "./format-videos";

const fid = format().id;
const formatBase = `/projects/${project.id}/profiles/${socialProfile.id}/formats/${fid}`;
const FORMAT = `/api/formats/${fid}`;
const VIDEOS = `GET ${FORMAT}/videos`;
const HOOKS = `${FORMAT}/hooks`;
const ids = { projectId: project.id, profileId: socialProfile.id, formatId: fid };

describe("FormatFrame", () => {
  it("shows the format's name, status and section tabs, and its life-cycle buttons", async () => {
    setLocation(`${formatBase}/hooks`, ids);
    const api = mockApi({
      [`GET ${FORMAT}`]: format({ is_test: true }),
      [`POST ${FORMAT}/pause`]: format({ is_test: true, paused: true }),
    });
    const user = userEvent.setup();
    renderApp(
      <FormatFrame {...ids}>
        <p>section body</p>
      </FormatFrame>,
    );
    expect(await screen.findByRole("heading", { name: "Storytime" })).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();
    expect(screen.getByText("Test")).toBeInTheDocument();
    expect(screen.getByText(/first-person dating story/)).toBeInTheDocument();
    expect(screen.getByText("section body")).toBeInTheDocument();

    const tabs = within(screen.getByRole("navigation", { name: "Format sections" }));
    expect(tabs.getByRole("link", { name: "Hooks" })).toHaveAttribute("aria-current", "page");
    expect(tabs.getByRole("link", { name: "Videos" })).toHaveAttribute("href", formatBase);
    expect(tabs.getByRole("link", { name: "Video agent" })).toHaveAttribute(
      "href",
      `${formatBase}/chat`,
    );
    expect(screen.getByRole("link", { name: "Back to the profile" })).toHaveAttribute(
      "href",
      `/projects/${project.id}/profiles/${socialProfile.id}`,
    );

    await user.click(screen.getByRole("button", { name: "Pause" }));
    expect(await screen.findByRole("button", { name: "Resume" })).toBeInTheDocument();
    expect(api.calls(`POST ${FORMAT}/pause`)).toHaveLength(1);
  });

  it("says so when the format does not exist", async () => {
    setLocation(formatBase, ids);
    mockApi({ [`GET ${FORMAT}`]: () => apiError(404, "Format not found") });
    renderApp(
      <FormatFrame {...ids}>
        <p>section body</p>
      </FormatFrame>,
    );
    expect(await screen.findByText("Format not found")).toBeInTheDocument();
    expect(screen.queryByText("section body")).not.toBeInTheDocument();
  });
});

describe("FormatVideos", () => {
  const posted = video({
    id: "v-posted",
    status: "published",
    is_sample: false,
    idea: "Ghosted twice",
    views: 5400,
    posts: [
      {
        platform: "tiktok",
        status: "published",
        post_url: "https://www.tiktok.com/@amora/video/7",
        scheduled_at: null,
        published_at: "2026-12-05T18:00:00Z",
        error: "",
        views: 5400,
        likes: 310,
        comments: 12,
        shares: 4,
        completion_rate: 0.38,
        skip_rate: null,
      },
      {
        platform: "instagram",
        status: "failed",
        post_url: "",
        scheduled_at: null,
        published_at: null,
        error: "Account needs reconnecting",
        views: null,
        likes: null,
        comments: null,
        shares: null,
        completion_rate: null,
        skip_rate: null,
      },
    ],
  });
  const failed = video({
    id: "v-failed",
    status: "failed",
    idea: "Broken one",
    url: "",
    error: "Rendering failed: missing asset",
    review: { passed: false, problems: ["Text is cut off", "Audio is silent"], notes: "" },
  });

  it("shows each video with player, script, caption, review, error and posts", async () => {
    mockApi({ [VIDEOS]: [video(), posted, failed] });
    renderApp(<FormatVideos {...ids} />);

    const sample = within(await screen.findByRole("article", { name: "The three-day reply" }));
    expect(sample.getByText("Reviewed")).toBeInTheDocument();
    expect(sample.getByText("Sample")).toBeInTheDocument();
    expect(sample.getByLabelText("Video: The three-day reply")).toHaveAttribute("src", video().url);
    expect(sample.getByText("He left me on read for three days.")).toBeInTheDocument();
    expect(sample.getByText(/Would you reply\? #dating/)).toBeInTheDocument();
    expect(sample.getByText("Review passed")).toBeInTheDocument();
    expect(sample.getByText("Clean.")).toBeInTheDocument();

    const live = within(screen.getByRole("article", { name: "Ghosted twice" }));
    expect(live.getByText("Published", { selector: "header *" })).toBeInTheDocument();
    const tiktok = within(live.getByRole("row", { name: /TikTok/ }));
    expect(tiktok.getByRole("link", { name: "Open post" })).toHaveAttribute(
      "href",
      "https://www.tiktok.com/@amora/video/7",
    );
    expect(tiktok.getByText("5,400")).toBeInTheDocument();
    expect(tiktok.getByText("310")).toBeInTheDocument();
    expect(tiktok.getByText("38%")).toBeInTheDocument();
    const instagram = within(live.getByRole("row", { name: /Instagram/ }));
    expect(instagram.getByText("Account needs reconnecting")).toBeInTheDocument();
    expect(instagram.queryByRole("link")).not.toBeInTheDocument();
    // A posted video cannot be deleted or posted again.
    expect(live.queryByRole("button", { name: /Delete/ })).not.toBeInTheDocument();
    expect(live.queryByRole("button", { name: "Publish now" })).not.toBeInTheDocument();

    const broken = within(screen.getByRole("article", { name: "Broken one" }));
    expect(broken.getByText("Review failed")).toBeInTheDocument();
    expect(broken.getByText("Text is cut off")).toBeInTheDocument();
    expect(broken.getByText("Audio is silent")).toBeInTheDocument();
    expect(broken.getByRole("alert")).toHaveTextContent("Rendering failed: missing asset");
    expect(broken.getByText(/no file/i)).toBeInTheDocument();
    expect(broken.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("orders a sample video and shows it in the list", async () => {
    const ordered = video({ id: "v-new", status: "planned", idea: "", url: "", review: {} });
    const api = mockApi({
      [VIDEOS]: [],
      [`POST ${FORMAT}/videos/sample`]: ordered,
    });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);
    expect(await screen.findByText("No videos yet")).toBeInTheDocument();

    api.set({ [VIDEOS]: [ordered] });
    await user.click(screen.getByRole("button", { name: "Produce a sample" }));
    const card = within(await screen.findByRole("article", { name: "Untitled video" }));
    expect(card.getByText("Planned")).toBeInTheDocument();
    expect(card.getByText(/being produced/i)).toBeInTheDocument();
    expect(api.calls(`POST ${FORMAT}/videos/sample`)).toHaveLength(1);
  });

  it("keeps asking while a video is being produced, and stops when all are final", async () => {
    const api = mockApi({ [VIDEOS]: [video({ status: "voiced", url: "" })] });
    renderApp(<FormatVideos {...ids} pollMs={25} />);
    expect(await screen.findByText("Voiced")).toBeInTheDocument();

    api.set({ [VIDEOS]: [video()] });
    expect(await screen.findByText("Reviewed")).toBeInTheDocument();
    const asked = api.calls(VIDEOS).length;
    expect(asked).toBeGreaterThan(1);
    await new Promise((resolve) => setTimeout(resolve, 120));
    expect(api.calls(VIDEOS)).toHaveLength(asked);
  });

  it("publishes only after a confirmation that names the real accounts", async () => {
    const api = mockApi({
      [VIDEOS]: [video()],
      [`POST /api/videos/${video().id}/publish`]: video({ status: "scheduled" }),
    });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);

    await user.click(await screen.findByRole("button", { name: "Publish now" }));
    expect(screen.getByText(/posts to the real accounts/i)).toBeInTheDocument();
    expect(api.calls(`POST /api/videos/${video().id}/publish`)).toHaveLength(0);

    api.set({ [VIDEOS]: [video({ status: "scheduled" })] });
    await user.click(screen.getByRole("button", { name: "Yes, publish" }));
    expect(await screen.findByText("Scheduled")).toBeInTheDocument();
    expect(api.calls(`POST /api/videos/${video().id}/publish`)).toHaveLength(1);
  });

  it("can back out of publishing", async () => {
    const api = mockApi({ [VIDEOS]: [video()] });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);
    await user.click(await screen.findByRole("button", { name: "Publish now" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("button", { name: "Publish now" })).toBeInTheDocument();
    expect(api.unhandled).toEqual([]);
  });

  it("shows the API's message when publishing is refused", async () => {
    mockApi({
      [VIDEOS]: [video()],
      [`POST /api/videos/${video().id}/publish`]: () =>
        apiError(409, "The instagram account needs reconnecting"),
    });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);
    await user.click(await screen.findByRole("button", { name: "Publish now" }));
    await user.click(screen.getByRole("button", { name: "Yes, publish" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The instagram account needs reconnecting",
    );
  });

  it("retries a failed video", async () => {
    const broken = video({ status: "failed", url: "", error: "Boom" });
    const api = mockApi({
      [VIDEOS]: [broken],
      [`POST /api/videos/${broken.id}/retry`]: { ...broken, status: "planned", error: "" },
    });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);
    const retry = await screen.findByRole("button", { name: "Retry" });
    api.set({ [VIDEOS]: [{ ...broken, status: "planned", error: "" }] });
    await user.click(retry);
    expect(await screen.findByText("Planned")).toBeInTheDocument();
    expect(api.calls(`POST /api/videos/${broken.id}/retry`)).toHaveLength(1);
  });

  it("deletes a video after a confirming click", async () => {
    const api = mockApi({
      [VIDEOS]: [video()],
      [`DELETE /api/videos/${video().id}`]: () => noContent(),
    });
    const user = userEvent.setup();
    renderApp(<FormatVideos {...ids} pollMs={0} />);
    await user.click(await screen.findByRole("button", { name: "Delete The three-day reply" }));
    expect(api.calls(`DELETE /api/videos/${video().id}`)).toHaveLength(0);
    api.set({ [VIDEOS]: [] });
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    expect(await screen.findByText("No videos yet")).toBeInTheDocument();
  });
});

describe("FormatHooks", () => {
  const manual = hook({ id: "h2", text: "Never used", source: "manual", use_count: 0 });
  const chat = chatFor("hook_research", { format_id: fid });
  const routes = {
    "POST /api/chats": chat,
    [`GET ${HOOKS}`]: [hook(), manual],
    [`GET ${FORMAT}/metrics`]: formatMetrics,
  };

  it("lists hooks with source, status, times used and views per video", async () => {
    const api = mockApi(routes);
    renderApp(<FormatHooks {...ids} />);
    const table = within(await screen.findByRole("table", { name: "Hooks" }));

    const used = within(await table.findByRole("row", { name: /He replied after three days/ }));
    expect(used.getByText("Research")).toBeInTheDocument();
    expect(used.getByText("Active")).toBeInTheDocument();
    expect(used.getByRole("cell", { name: "4" })).toBeInTheDocument();
    expect(await used.findByText("15,300")).toBeInTheDocument();

    const fresh = within(table.getByRole("row", { name: /Never used/ }));
    expect(fresh.getByText("Manual")).toBeInTheDocument();
    expect(fresh.getByRole("cell", { name: "0" })).toBeInTheDocument();
    expect(fresh.getAllByRole("cell", { name: "–" })).toHaveLength(2); // nothing measured yet

    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
      role: "hook_research",
      format_id: fid,
    });
  });

  it("adds a hook", async () => {
    const api = mockApi({
      ...routes,
      [`POST ${HOOKS}`]: ({ body }) => json(hook({ id: "h3", ...(body as object) }), 201),
    });
    const user = userEvent.setup();
    renderApp(<FormatHooks {...ids} />);
    await user.type(await screen.findByLabelText("New hook"), "  I tested this for a week  ");
    await user.click(screen.getByRole("button", { name: "Add hook" }));
    await waitFor(() => expect(api.calls(`POST ${HOOKS}`)).toHaveLength(1));
    expect(api.calls(`POST ${HOOKS}`)[0]?.body).toEqual({
      text: "I tested this for a week",
      notes: "",
    });
    await waitFor(() => expect(screen.getByLabelText("New hook")).toHaveValue(""));
    expect(api.calls(`GET ${HOOKS}`).length).toBeGreaterThan(1);
  });

  it("edits a hook's text", async () => {
    const api = mockApi({
      ...routes,
      "PATCH /api/hooks/h2": ({ body }) => json({ ...manual, ...(body as object) }),
    });
    const user = userEvent.setup();
    renderApp(<FormatHooks {...ids} />);
    const row = within(await screen.findByRole("row", { name: /Never used/ }));
    await user.click(row.getByRole("button", { name: "Edit" }));
    const box = row.getByLabelText("Hook text");
    await user.clear(box);
    await user.type(box, "Used at last");
    api.set({ [`GET ${HOOKS}`]: [hook(), { ...manual, text: "Used at last" }] });
    await user.click(row.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("row", { name: /Used at last/ })).toBeInTheDocument();
    expect(api.calls("PATCH /api/hooks/h2")[0]?.body).toEqual({ text: "Used at last" });
  });

  it("retires and reactivates a hook", async () => {
    const api = mockApi({
      ...routes,
      "PATCH /api/hooks/h2": ({ body }) => json({ ...manual, ...(body as object) }),
    });
    const user = userEvent.setup();
    renderApp(<FormatHooks {...ids} />);
    const row = within(await screen.findByRole("row", { name: /Never used/ }));
    api.set({ [`GET ${HOOKS}`]: [hook(), { ...manual, status: "retired" }] });
    await user.click(row.getByRole("button", { name: "Retire" }));
    expect(await row.findByText("Retired")).toBeInTheDocument();
    expect(api.calls("PATCH /api/hooks/h2")[0]?.body).toEqual({ status: "retired" });

    await user.click(row.getByRole("button", { name: "Reactivate" }));
    await waitFor(() => expect(api.calls("PATCH /api/hooks/h2")).toHaveLength(2));
    expect(api.calls("PATCH /api/hooks/h2")[1]?.body).toEqual({ status: "active" });
  });

  it("deletes a hook after a confirming click", async () => {
    const api = mockApi({ ...routes, "DELETE /api/hooks/h2": () => noContent() });
    const user = userEvent.setup();
    renderApp(<FormatHooks {...ids} />);
    const row = within(await screen.findByRole("row", { name: /Never used/ }));
    await user.click(row.getByRole("button", { name: "Delete" }));
    expect(api.calls("DELETE /api/hooks/h2")).toHaveLength(0);
    api.set({ [`GET ${HOOKS}`]: [hook()] });
    await user.click(row.getByRole("button", { name: "Confirm delete" }));
    await waitFor(() =>
      expect(screen.queryByRole("row", { name: /Never used/ })).not.toBeInTheDocument(),
    );
  });

  it("reloads the hooks after the hook research agent saved some", async () => {
    const api = mockApi({
      ...routes,
      [`GET ${HOOKS}`]: [],
      [`POST /api/chats/${chat.id}/messages`]: () =>
        sse([
          { type: "tool_use", tool: "save_hooks", input: {} },
          { type: "tool_result", tool: "save_hooks", text: "Saved." },
          { type: "done" },
        ]),
    });
    const user = userEvent.setup();
    renderApp(<FormatHooks {...ids} />);
    expect(await screen.findByText("No hooks yet")).toBeInTheDocument();
    const box = await screen.findByRole("textbox", { name: /Message to/ });
    await waitFor(() => expect(box).toBeEnabled());
    api.set({ [`GET ${HOOKS}`]: [hook()] });
    await user.type(box, "Find hooks{Enter}");
    expect(await screen.findByRole("row", { name: /He replied/ })).toBeInTheDocument();
  });
});

describe("FormatTemplate", () => {
  const versions = [
    { number: 3, note: "Before a sample video", created_at: "2026-12-05T09:00:00Z", current: true },
    { number: 2, note: "Approved", created_at: "2026-12-03T10:00:00Z", current: false },
  ];

  it("lists the template versions and restores an earlier one", async () => {
    const api = mockApi({
      [`GET ${FORMAT}/versions`]: versions,
      [`POST ${FORMAT}/versions/2/restore`]: format({ current_template_version: 2 }),
    });
    const user = userEvent.setup();
    renderApp(<FormatTemplate {...ids} />);

    const current = within(await screen.findByRole("listitem", { name: "Version 3" }));
    expect(current.getByText("Current")).toBeInTheDocument();
    expect(current.getByText("Before a sample video")).toBeInTheDocument();
    expect(current.queryByRole("button", { name: /Restore/ })).not.toBeInTheDocument();

    api.set({
      [`GET ${FORMAT}/versions`]: versions.map((v) => ({ ...v, current: v.number === 2 })),
    });
    const earlier = within(screen.getByRole("listitem", { name: "Version 2" }));
    await user.click(earlier.getByRole("button", { name: "Restore version 2" }));
    expect(await earlier.findByText("Current")).toBeInTheDocument();
    expect(api.calls(`POST ${FORMAT}/versions/2/restore`)).toHaveLength(1);
  });

  it("shows the API's message when a version cannot be restored", async () => {
    mockApi({
      [`GET ${FORMAT}/versions`]: versions,
      [`POST ${FORMAT}/versions/2/restore`]: () => apiError(404, "Template version not found"),
    });
    const user = userEvent.setup();
    renderApp(<FormatTemplate {...ids} />);
    await user.click(await screen.findByRole("button", { name: "Restore version 2" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Template version not found");
  });

  it("says so when there is no version yet", async () => {
    mockApi({ [`GET ${FORMAT}/versions`]: [] });
    renderApp(<FormatTemplate {...ids} />);
    expect(await screen.findByText("No template yet")).toBeInTheDocument();
  });
});

describe("FormatChat", () => {
  it("opens the video agent's chat for the format", async () => {
    const api = mockApi({ "POST /api/chats": chatFor("video", { format_id: fid }) });
    renderApp(<FormatChat {...ids} />);
    expect(await screen.findByRole("heading", { name: "Video agent" })).toBeInTheDocument();
    await waitFor(() =>
      expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
        role: "video",
        format_id: fid,
      }),
    );
  });
});
