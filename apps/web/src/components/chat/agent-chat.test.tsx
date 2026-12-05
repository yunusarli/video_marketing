import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { emptyChat } from "@/test/fixtures";
import { apiError, json, mockApi, sse, sseControlled } from "@/test/mock-api";

import { AgentChat } from "./agent-chat";

const MESSAGES = `POST /api/chats/${emptyChat.id}/messages`;

function setup(props: Partial<Parameters<typeof AgentChat>[0]> = {}) {
  const user = userEvent.setup();
  render(<AgentChat role="intake" scope={{ projectId: "p1" }} title="Intake agent" {...props} />);
  return { user };
}

/** The message box, once the chat has opened (it is disabled until then). */
async function input() {
  const box = await screen.findByRole("textbox", { name: "Message to Intake agent" });
  await waitFor(() => expect(box).toBeEnabled());
  return box;
}

describe("AgentChat", () => {
  it("opens the chat for its role and scope and shows the stored history", async () => {
    const api = mockApi({
      "POST /api/chats": {
        ...emptyChat,
        messages: [
          { id: "m1", role: "user", content: "Describe my app", events: [], created_at: "" },
          {
            id: "m2",
            role: "assistant",
            content: "Here is the **profile**.",
            events: [{ tool: "save_project_profile", input: {}, result: "ok", is_error: false }],
            created_at: "",
          },
        ],
      },
    });
    setup();

    expect(await screen.findByText("Describe my app")).toBeInTheDocument();
    expect(screen.getByText("profile").tagName).toBe("STRONG"); // markdown is rendered
    expect(screen.getByText("Saved project profile")).toBeInTheDocument();
    expect(api.calls("POST /api/chats")[0]?.body).toEqual({
      role: "intake",
      project_id: "p1",
      profile_id: null,
      format_id: null,
    });
  });

  it("passes a profile or format scope through to the API", async () => {
    const api = mockApi({ "POST /api/chats": emptyChat });
    render(<AgentChat role="video" scope={{ formatId: "f9" }} />);
    await waitFor(() => expect(api.calls("POST /api/chats")).toHaveLength(1));
    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({ role: "video", format_id: "f9" });
  });

  it("renders the reply piece by piece while it streams, then reports the turn", async () => {
    const stream = sseControlled();
    const api = mockApi({ "POST /api/chats": emptyChat, [MESSAGES]: () => stream.response });
    const onTurnComplete = vi.fn();
    const { user } = setup({ onTurnComplete });

    await user.type(await input(), "Build the profile{Enter}");

    // The user's message shows at once and the chat is busy.
    expect(await screen.findByText("Build the profile")).toBeInTheDocument();
    expect(await screen.findByText("Intake agent is working…")).toBeInTheDocument();
    expect(screen.getByRole("log")).toHaveAttribute("aria-busy", "true");
    expect(api.calls(MESSAGES)[0]?.body).toEqual({ text: "Build the profile" });

    await act(async () => stream.send({ type: "text", text: "Reading the site." }));
    expect(await screen.findByText("Reading the site.")).toBeInTheDocument();
    expect(onTurnComplete).not.toHaveBeenCalled();

    await act(async () =>
      stream.send({ type: "tool_use", tool: "save_project_profile", input: { profile: { a: 1 } } }),
    );
    expect(await screen.findByText(/Saving project profile/)).toBeInTheDocument();

    await act(async () =>
      stream.send({
        type: "tool_result",
        tool: "save_project_profile",
        text: "Project profile saved.",
      }),
    );
    expect(await screen.findByText("Saved project profile")).toBeInTheDocument();

    await act(async () => {
      stream.send({ type: "text", text: "All done." });
      stream.send({ type: "done" });
      stream.close();
    });

    expect(await screen.findByText("All done.")).toBeInTheDocument();
    await waitFor(() => expect(onTurnComplete).toHaveBeenCalledTimes(1));
    expect(onTurnComplete).toHaveBeenCalledWith({ tools: ["save_project_profile"], failed: false });
    expect(screen.queryByText("Intake agent is working…")).not.toBeInTheDocument();
    expect(screen.getByRole("log")).toHaveAttribute("aria-busy", "false");
  });

  it("keeps tool details collapsed until the row is opened", async () => {
    mockApi({
      "POST /api/chats": emptyChat,
      [MESSAGES]: () =>
        sse([
          { type: "tool_use", tool: "WebFetch", input: { url: "https://amora.example" } },
          { type: "tool_result", tool: "WebFetch", text: "<html>…" },
          { type: "done" },
        ]),
    });
    const { user } = setup();
    await user.type(await input(), "Go{Enter}");

    const summary = await screen.findByText("Read page");
    const details = summary.closest("details")!;
    expect(details).not.toHaveAttribute("open");
    expect(within(details).getByText("https://amora.example")).toBeInTheDocument();
    await user.click(summary);
    expect(details).toHaveAttribute("open");
    expect(within(details).getByText("<html>…")).toBeInTheDocument();
  });

  it("shows notices and errors as distinct items and reports a failed turn", async () => {
    mockApi({
      "POST /api/chats": emptyChat,
      [MESSAGES]: () =>
        sse([
          { type: "notice", text: "The earlier conversation could not be resumed." },
          { type: "error", text: "Claude is not configured.", error_kind: "not_configured" },
          { type: "done", is_error: true, text: "Claude is not configured." },
        ]),
    });
    const onTurnComplete = vi.fn();
    const { user } = setup({ onTurnComplete });
    await user.type(await input(), "Hello{Enter}");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Claude is not configured.");
    expect(alert).toHaveAttribute("data-kind", "error");
    expect(screen.getAllByText("Claude is not configured.")).toHaveLength(1); // not repeated by `done`
    expect(
      screen.getByText("The earlier conversation could not be resumed.").closest("[data-kind]"),
    ).toHaveAttribute("data-kind", "notice");
    await waitFor(() => expect(onTurnComplete).toHaveBeenCalledWith({ tools: [], failed: true }));
  });

  it("sends on Enter, adds a line on Shift+Enter, and ignores an empty message", async () => {
    const api = mockApi({
      "POST /api/chats": emptyChat,
      [MESSAGES]: () => sse([{ type: "done" }]),
    });
    const { user } = setup();
    const box = await input();

    await user.type(box, "{Enter}");
    expect(api.calls(MESSAGES)).toHaveLength(0);
    expect(screen.getByRole("button", { name: "Send message" })).toBeDisabled();

    await user.type(box, "line one{Shift>}{Enter}{/Shift}line two");
    expect(box).toHaveValue("line one\nline two");
    expect(api.calls(MESSAGES)).toHaveLength(0);

    await user.type(box, "{Enter}");
    await waitFor(() => expect(api.calls(MESSAGES)).toHaveLength(1));
    expect(api.calls(MESSAGES)[0]?.body).toEqual({ text: "line one\nline two" });
    expect(box).toHaveValue("");
  });

  it("does not send a second message while a reply is streaming", async () => {
    const stream = sseControlled();
    const api = mockApi({ "POST /api/chats": emptyChat, [MESSAGES]: () => stream.response });
    const { user } = setup();
    const box = await input();

    await user.type(box, "first{Enter}");
    await screen.findByText("Intake agent is working…");
    await user.type(box, "second{Enter}");

    expect(api.calls(MESSAGES)).toHaveLength(1);
    expect(box).toHaveValue("second"); // kept for when the turn ends
    await act(async () => stream.close());
  });

  it("reports a dropped connection as an error in the conversation", async () => {
    const stream = sseControlled();
    mockApi({ "POST /api/chats": emptyChat, [MESSAGES]: () => stream.response });
    const onTurnComplete = vi.fn();
    const { user } = setup({ onTurnComplete });
    await user.type(await input(), "Hello{Enter}");
    await act(async () => stream.send({ type: "text", text: "Partial answer" }));
    await act(async () => stream.fail());

    expect(await screen.findByRole("alert")).toHaveTextContent(/connection was lost/i);
    expect(screen.getByText("Partial answer")).toBeInTheDocument();
    await waitFor(() => expect(onTurnComplete).toHaveBeenCalledWith({ tools: [], failed: true }));
  });

  it("shows the API's message when sending is refused", async () => {
    mockApi({
      "POST /api/chats": emptyChat,
      [MESSAGES]: () => apiError(422, "The message is empty"),
    });
    const { user } = setup();
    await user.type(await input(), "x{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("The message is empty");
  });

  it("offers a retry when the chat cannot be opened", async () => {
    const api = mockApi({
      "POST /api/chats": () => apiError(422, "The video agent needs a format_id"),
    });
    const { user } = setup();

    expect(await screen.findByText("The video agent needs a format_id")).toBeInTheDocument();
    expect(screen.getByRole("textbox")).toBeDisabled();

    api.set({ "POST /api/chats": () => json(emptyChat) });
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("textbox")).toBeEnabled());
  });

  it("sends a suggestion with one click while the chat is empty", async () => {
    const api = mockApi({
      "POST /api/chats": emptyChat,
      [MESSAGES]: () => sse([{ type: "text", text: "On it." }, { type: "done" }]),
    });
    const { user } = setup({ suggestions: ["Build the profile from the links."] });
    await user.click(
      await screen.findByRole("button", { name: "Build the profile from the links." }),
    );
    expect(await screen.findByText("On it.")).toBeInTheDocument();
    expect(api.calls(MESSAGES)[0]?.body).toEqual({ text: "Build the profile from the links." });
  });
});
