import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import {
  accountsOk,
  chatFor,
  finding,
  format,
  profileMetrics,
  project,
  report,
  schedule,
  socialProfile,
  video,
  voices,
} from "@/test/fixtures";
import { apiError, json, mockApi } from "@/test/mock-api";
import { setLocation } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { ProfileFormats } from "./profile-formats";
import { ProfileFrame } from "./profile-frame";
import { ProfileReports } from "./profile-reports";
import { ProfileResearch } from "./profile-research";
import { ProfileSchedule } from "./profile-schedule";
import { ProjectProfiles } from "./project-profiles";

const pid = socialProfile.id;
const profileBase = `/projects/${project.id}/profiles/${pid}`;
const PROFILES = `/api/projects/${project.id}/profiles`;
const PROFILE = `/api/profiles/${pid}`;
const FORMATS = `${PROFILE}/formats`;
const ids = { projectId: project.id, profileId: pid };

describe("ProjectProfiles", () => {
  it("lists the profiles with a link to each", async () => {
    mockApi({
      [`GET ${PROFILES}`]: [socialProfile, { ...socialProfile, id: "p2", name: "", paused: true }],
      "GET /api/voices": voices,
    });
    renderApp(<ProjectProfiles projectId={project.id} />);

    const link = await screen.findByRole("link", { name: /Amora US/ });
    expect(link).toHaveAttribute("href", profileBase);
    expect(within(link).getByText(/2 posts a day/)).toBeInTheDocument();
    // A profile without a name goes by its username.
    const unnamed = screen.getByRole("link", { name: /^amora_us/ });
    expect(within(unnamed).getByText("Paused")).toBeInTheDocument();
  });

  it("adds a profile with the typed username, name, country, posts per day and voice", async () => {
    const api = mockApi({
      [`GET ${PROFILES}`]: [],
      "GET /api/voices": voices,
      [`POST ${PROFILES}`]: () => json(socialProfile, 201),
    });
    const user = userEvent.setup();
    renderApp(<ProjectProfiles projectId={project.id} />);
    expect(await screen.findByText("No profiles yet")).toBeInTheDocument();

    await user.type(screen.getByLabelText("upload-post username"), "amora_us");
    await user.type(screen.getByLabelText(/^Name/), "Amora US");
    await user.clear(screen.getByLabelText("Country"));
    await user.type(screen.getByLabelText("Country"), "gb");
    await user.clear(screen.getByLabelText("Posts per day"));
    await user.type(screen.getByLabelText("Posts per day"), "2");
    await screen.findByRole("option", { name: "Adam" });
    await user.selectOptions(screen.getByLabelText(/^Voice/), "voice-2");
    api.set({ [`GET ${PROFILES}`]: [socialProfile] });
    await user.click(screen.getByRole("button", { name: "Add profile" }));

    expect(await screen.findByRole("link", { name: /Amora US/ })).toBeInTheDocument();
    expect(api.calls(`POST ${PROFILES}`)[0]?.body).toEqual({
      upload_post_username: "amora_us",
      name: "Amora US",
      country: "GB",
      posts_per_day: 2,
      voice_id: "voice-2",
      test_slot_share: 4,
    });
  });

  it.each([
    [
      422,
      'upload-post has no profile named "nope". Create it there and connect its accounts first.',
    ],
    [409, "That username is already a profile here"],
  ])("shows the API's message when the username is refused (%i)", async (status, message) => {
    mockApi({
      [`GET ${PROFILES}`]: [],
      "GET /api/voices": voices,
      [`POST ${PROFILES}`]: () => apiError(status, message),
    });
    const user = userEvent.setup();
    renderApp(<ProjectProfiles projectId={project.id} />);
    await user.type(await screen.findByLabelText("upload-post username"), "nope");
    await user.click(screen.getByRole("button", { name: "Add profile" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
  });

  it("asks for a username before calling the API, and works without the voice list", async () => {
    const api = mockApi({
      [`GET ${PROFILES}`]: [],
      "GET /api/voices": () => apiError(502, "ElevenLabs: no key"),
    });
    const user = userEvent.setup();
    renderApp(<ProjectProfiles projectId={project.id} />);
    await user.click(await screen.findByRole("button", { name: "Add profile" }));
    expect(screen.getByText("Type the profile's upload-post username.")).toBeInTheDocument();
    expect(api.calls(`POST ${PROFILES}`)).toHaveLength(0);
    expect(await screen.findByText(/voices could not be loaded/i)).toBeInTheDocument();
  });
});

describe("ProfileFrame", () => {
  it("shows the profile's name, where it posts and the section tabs", async () => {
    setLocation(`${profileBase}/schedule`, ids);
    mockApi({ [`GET ${PROFILE}`]: { ...socialProfile, paused: true } });
    renderApp(
      <ProfileFrame {...ids}>
        <p>section body</p>
      </ProfileFrame>,
    );
    expect(await screen.findByRole("heading", { name: "Amora US" })).toBeInTheDocument();
    expect(screen.getByText(/@amora_us/)).toBeInTheDocument();
    expect(screen.getByText("Paused")).toBeInTheDocument();
    expect(screen.getByText("section body")).toBeInTheDocument();
    const tabs = within(screen.getByRole("navigation", { name: "Profile sections" }));
    expect(tabs.getByRole("link", { name: "Schedule" })).toHaveAttribute("aria-current", "page");
    expect(tabs.getByRole("link", { name: "Formats" })).toHaveAttribute("href", profileBase);
    expect(tabs.getByRole("link", { name: "Weekly reports" })).toHaveAttribute(
      "href",
      `${profileBase}/reports`,
    );
  });

  it("says so when the profile does not exist", async () => {
    setLocation(profileBase, ids);
    mockApi({ [`GET ${PROFILE}`]: () => apiError(404, "Profile not found") });
    renderApp(
      <ProfileFrame {...ids}>
        <p>section body</p>
      </ProfileFrame>,
    );
    expect(await screen.findByText("Profile not found")).toBeInTheDocument();
    expect(screen.queryByText("section body")).not.toBeInTheDocument();
  });
});

describe("ProfileFormats", () => {
  const candidate = format({ id: "c1", name: "POV texts", status: "candidate", is_test: true });
  const routes = {
    [`GET ${PROFILE}`]: socialProfile,
    [`GET ${PROFILE}/accounts`]: accountsOk,
    [`GET ${FORMATS}`]: [format({ paused: true }), candidate],
    "GET /api/voices": voices,
  };

  it("lists the formats with status, test and paused badges and a link to each", async () => {
    mockApi(routes);
    renderApp(<ProfileFormats {...ids} />);

    const live = within(await screen.findByRole("listitem", { name: "Storytime" }));
    expect(live.getByRole("link", { name: "Storytime" })).toHaveAttribute(
      "href",
      `${profileBase}/formats/${format().id}`,
    );
    expect(live.getByText("Live")).toBeInTheDocument();
    expect(live.getByText("Paused")).toBeInTheDocument();
    expect(live.queryByText("Test")).not.toBeInTheDocument();
    expect(live.getByRole("button", { name: "Resume" })).toBeInTheDocument();
    expect(live.getByRole("button", { name: "Retire" })).toBeInTheDocument();

    const proposed = within(screen.getByRole("listitem", { name: "POV texts" }));
    expect(proposed.getByText("Candidate")).toBeInTheDocument();
    expect(proposed.getByText("Test")).toBeInTheDocument();
    expect(proposed.getByRole("button", { name: "Build" })).toBeInTheDocument();
    expect(proposed.getByRole("button", { name: "Reject" })).toBeInTheDocument();
  });

  it("shows the accounts, and warns when one needs reconnecting or is missing", async () => {
    const api = mockApi(routes);
    const { unmount } = renderApp(<ProfileFormats {...ids} />);
    const accounts = within(await screen.findByRole("region", { name: "Accounts" }));
    expect(await accounts.findByText("@amora.app")).toBeInTheDocument();
    expect(accounts.getAllByText("Connected")).toHaveLength(2);
    expect(accounts.queryByRole("alert")).not.toBeInTheDocument();
    unmount();

    api.set({
      [`GET ${PROFILE}/accounts`]: {
        username: "amora_us",
        ok: false,
        accounts: [
          { platform: "instagram", handle: "amora.app", connected: true, reauth_required: true },
          { platform: "tiktok", handle: "", connected: false, reauth_required: false },
        ],
      },
    });
    renderApp(<ProfileFormats {...ids} />);
    const broken = within(await screen.findByRole("region", { name: "Accounts" }));
    expect(await broken.findByRole("alert")).toHaveTextContent(/cannot post/i);
    expect(broken.getByText("Reconnect needed")).toBeInTheDocument();
    expect(broken.getByText("Not connected")).toBeInTheDocument();
  });

  it("shows upload-post's message when the accounts cannot be read", async () => {
    mockApi({
      ...routes,
      [`GET ${PROFILE}/accounts`]: () => apiError(502, "upload-post: timeout"),
    });
    renderApp(<ProfileFormats {...ids} />);
    const accounts = within(await screen.findByRole("region", { name: "Accounts" }));
    expect(await accounts.findByRole("alert")).toHaveTextContent("upload-post: timeout");
  });

  it("creates a format with name, description, call-to-action style and kind", async () => {
    const api = mockApi({
      ...routes,
      [`POST ${FORMATS}`]: ({ body }) => json(format({ ...(body as object), id: "n1" }), 201),
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const form = within(await screen.findByRole("region", { name: "New format" }));

    await user.type(form.getByLabelText("Name"), "Green flags");
    await user.type(form.getByLabelText(/Description/), "Three green flags in a chat.");
    await user.selectOptions(form.getByLabelText("Call to action"), "end_card");
    await user.click(form.getByLabelText(/Test format/));
    await user.click(form.getByRole("button", { name: "Create format" }));

    await waitFor(() => expect(api.calls(`POST ${FORMATS}`)).toHaveLength(1));
    expect(api.calls(`POST ${FORMATS}`)[0]?.body).toEqual({
      name: "Green flags",
      description: "Three green flags in a chat.",
      cta_style: "end_card",
      is_test: true,
    });
    // The list is asked for again.
    await waitFor(() => expect(api.calls(`GET ${FORMATS}`).length).toBeGreaterThan(1));
  });

  it("shows the API's message when an approval is refused", async () => {
    const waiting = format({ id: "w1", name: "Hot takes", status: "awaiting_approval" });
    const message =
      "This profile already has 2 live formats. Retire one first, or approve this one as a test format.";
    mockApi({
      ...routes,
      [`GET ${FORMATS}`]: [waiting],
      "POST /api/formats/w1/approve": () => apiError(409, message),
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const row = within(await screen.findByRole("listitem", { name: "Hot takes" }));
    await user.click(row.getByRole("button", { name: "Approve" }));
    expect(await row.findByRole("alert")).toHaveTextContent(message);
  });

  it.each([
    ["Build", "c1", "build"],
    ["Reject", "c1", "reject"],
    ["Resume", format().id, "resume"],
  ])("calls the API for %s and reloads the list", async (label, id, verb) => {
    const api = mockApi({
      ...routes,
      [`POST /api/formats/${id}/${verb}`]: format({ id }),
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const name = id === "c1" ? "POV texts" : "Storytime";
    const row = within(await screen.findByRole("listitem", { name }));
    await user.click(row.getByRole("button", { name: label }));
    await waitFor(() => expect(api.calls(`POST /api/formats/${id}/${verb}`)).toHaveLength(1));
    await waitFor(() => expect(api.calls(`GET ${FORMATS}`).length).toBeGreaterThan(1));
  });

  it("pauses a live format, and retires one only after a confirming click", async () => {
    const live = format();
    const api = mockApi({
      ...routes,
      [`GET ${FORMATS}`]: [live],
      [`POST /api/formats/${live.id}/pause`]: { ...live, paused: true },
      [`POST /api/formats/${live.id}/retire`]: { ...live, status: "retired" },
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const row = within(await screen.findByRole("listitem", { name: "Storytime" }));
    await user.click(row.getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(api.calls(`POST /api/formats/${live.id}/pause`)).toHaveLength(1));

    await user.click(row.getByRole("button", { name: "Retire" }));
    expect(api.calls(`POST /api/formats/${live.id}/retire`)).toHaveLength(0);
    await user.click(row.getByRole("button", { name: "Confirm retire" }));
    await waitFor(() => expect(api.calls(`POST /api/formats/${live.id}/retire`)).toHaveLength(1));
  });

  it("pauses and resumes the profile", async () => {
    const api = mockApi({
      ...routes,
      [`POST ${PROFILE}/pause`]: { ...socialProfile, paused: true },
      [`POST ${PROFILE}/resume`]: socialProfile,
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    await user.click(await screen.findByRole("button", { name: "Pause posting" }));
    expect(await screen.findByRole("button", { name: "Resume posting" })).toBeInTheDocument();
    expect(screen.getByText(/Posting is paused/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume posting" }));
    expect(await screen.findByRole("button", { name: "Pause posting" })).toBeInTheDocument();
    expect(api.calls(`POST ${PROFILE}/pause`)).toHaveLength(1);
    expect(api.calls(`POST ${PROFILE}/resume`)).toHaveLength(1);
  });

  it("saves only the settings that changed", async () => {
    const api = mockApi({
      ...routes,
      [`PATCH ${PROFILE}`]: ({ body }) => json({ ...socialProfile, ...(body as object) }),
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const form = within(await screen.findByRole("region", { name: "Posting settings" }));

    expect(form.getByLabelText("Post times")).toHaveValue("09:00, 18:00");
    expect(form.getByLabelText("Posts per day")).toHaveValue(2);
    await form.findByRole("option", { name: "Adam" });
    expect(form.getByLabelText(/^Voice/)).toHaveValue("voice-1");

    await user.clear(form.getByLabelText("Post times"));
    await user.type(form.getByLabelText("Post times"), "08:30, 12:00,20:15");
    await user.selectOptions(form.getByLabelText(/^Voice/), "voice-2");
    await user.clear(form.getByLabelText("Test slot share"));
    await user.type(form.getByLabelText("Test slot share"), "5");
    await user.click(form.getByRole("button", { name: "Save settings" }));

    expect(await form.findByText("Saved")).toBeInTheDocument();
    expect(api.calls(`PATCH ${PROFILE}`)[0]?.body).toEqual({
      post_times: ["08:30", "12:00", "20:15"],
      voice_id: "voice-2",
      test_slot_share: 5,
    });
  });

  it("shows the API's message when the settings are refused", async () => {
    mockApi({
      ...routes,
      [`PATCH ${PROFILE}`]: () => apiError(422, "posts_per_day must be between 1 and 6"),
    });
    const user = userEvent.setup();
    renderApp(<ProfileFormats {...ids} />);
    const form = within(await screen.findByRole("region", { name: "Posting settings" }));
    await user.clear(form.getByLabelText("Posts per day"));
    await user.type(form.getByLabelText("Posts per day"), "9");
    await user.click(form.getByRole("button", { name: "Save settings" }));
    expect(await form.findByRole("alert")).toHaveTextContent(
      "posts_per_day must be between 1 and 6",
    );
  });
});

describe("ProfileSchedule", () => {
  it("shows upcoming and past slots in the profile's local time", async () => {
    mockApi({ [`GET ${PROFILE}/schedule`]: schedule });
    renderApp(<ProfileSchedule {...ids} />);

    const upcoming = within(await screen.findByRole("region", { name: "Upcoming" }));
    // 23:00 UTC is 18:00 in New York, whatever zone the browser is in.
    const next = within(upcoming.getByRole("row", { name: /Dec 6, 18:00/ }));
    expect(next.getByRole("link", { name: "Storytime" })).toHaveAttribute(
      "href",
      `${profileBase}/formats/${format().id}`,
    );
    expect(next.getByText("Planned")).toBeInTheDocument();
    expect(screen.getByText(/America\/New_York/)).toBeInTheDocument();

    const past = within(screen.getByRole("region", { name: "Past" }));
    const posted = within(past.getByRole("row", { name: /Dec 6, 09:00/ }));
    expect(posted.getByText("Published")).toBeInTheDocument();
    expect(posted.getByRole("link", { name: "Open video" })).toHaveAttribute(
      "href",
      `${profileBase}/formats/${format().id}#video-${video().id}`,
    );
    const missed = within(past.getByRole("row", { name: /Dec 5, 18:00/ }));
    expect(missed.getByText("No video")).toBeInTheDocument();
    expect(missed.queryByRole("link")).not.toBeInTheDocument();
  });

  it("says that nothing is planned while the profile is paused", async () => {
    mockApi({ [`GET ${PROFILE}/schedule`]: { ...schedule, paused: true } });
    renderApp(<ProfileSchedule {...ids} />);
    expect(await screen.findByText(/Posting is paused/)).toBeInTheDocument();
  });
});

describe("ProfileResearch", () => {
  const candidate = format({
    id: "c1",
    name: "POV texts",
    status: "candidate",
    description: "Texts on screen, read aloud.",
    definition: {
      structure: ["Hook on screen", "Three texts"],
      examples: ["https://www.tiktok.com/@x/video/9"],
      why: "Short and cheap to make.",
    },
  });
  const chat = chatFor("format_research", { profile_id: pid });
  const routes = {
    "POST /api/chats": chat,
    [`GET ${PROFILE}/findings`]: [
      finding({ profile_id: pid, category: "format_ideas", title: "Text POVs are rising" }),
    ],
    [`GET ${FORMATS}`]: [format(), candidate],
  };

  it("opens the format research chat and shows the profile's findings", async () => {
    const api = mockApi(routes);
    renderApp(<ProfileResearch {...ids} />);
    const ideas = within(await screen.findByRole("group", { name: "Format ideas" }));
    expect(ideas.getByText("Text POVs are rising")).toBeInTheDocument();
    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
      role: "format_research",
      profile_id: pid,
    });
  });

  it("lists only candidate formats, with their definition, and builds or rejects them", async () => {
    const api = mockApi({
      ...routes,
      "POST /api/formats/c1/build": { ...candidate, status: "building" },
    });
    const user = userEvent.setup();
    renderApp(<ProfileResearch {...ids} />);
    const section = within(await screen.findByRole("region", { name: "Candidate formats" }));
    const row = within(await section.findByRole("listitem", { name: "POV texts" }));
    expect(section.queryByText("Storytime")).not.toBeInTheDocument();
    expect(row.getByText("Three texts")).toBeInTheDocument();
    expect(row.getByText("Short and cheap to make.")).toBeInTheDocument();
    expect(row.getByRole("link", { name: /tiktok\.com\/@x\/video\/9/ })).toBeInTheDocument();
    expect(row.getByRole("button", { name: "Reject" })).toBeInTheDocument();

    api.set({ [`GET ${FORMATS}`]: [format(), { ...candidate, status: "building" }] });
    await user.click(row.getByRole("button", { name: "Build" }));
    expect(await section.findByText("No candidates right now")).toBeInTheDocument();
    expect(api.calls("POST /api/formats/c1/build")).toHaveLength(1);
  });
});

describe("ProfileReports", () => {
  const chat = chatFor("analytics", { profile_id: pid });
  const older = {
    ...report,
    id: "r-old",
    week_start: "2026-11-23",
    summary: "A quiet week.",
    rankings: { formats: [], note: "No metrics are available for this week." },
    decisions: [],
  };
  const routes = {
    "POST /api/chats": chat,
    [`GET ${PROFILE}/reports`]: [older, report],
    [`GET ${PROFILE}/metrics`]: profileMetrics,
  };

  it("shows the current metrics: formats ranked, call-to-action comparison and hooks", async () => {
    const api = mockApi(routes);
    renderApp(<ProfileReports {...ids} />);
    const current = within(await screen.findByRole("region", { name: "Current metrics" }));

    const formats = within(await current.findByRole("table", { name: "Formats ranked" }));
    const row = within(formats.getByRole("row", { name: /Storytime/ }));
    expect(row.getByText("12,400")).toBeInTheDocument();
    expect(row.getByText("41%")).toBeInTheDocument();
    expect(row.getByRole("link", { name: "Storytime" })).toHaveAttribute(
      "href",
      `${profileBase}/formats/${format().id}`,
    );

    const cta = within(current.getByRole("table", { name: "Call-to-action styles" }));
    expect(within(cta.getByRole("row", { name: /In the caption/ })).getByText("85")).toBeVisible();

    const hooks = within(current.getByRole("table", { name: "Hooks of Storytime" }));
    expect(
      within(hooks.getByRole("row", { name: /He replied/ })).getByText("15,300"),
    ).toBeVisible();

    expect(api.calls("POST /api/chats")[0]?.body).toMatchObject({
      role: "analytics",
      profile_id: pid,
    });
  });

  it("shows the note when the week has no metrics", async () => {
    mockApi({
      ...routes,
      [`GET ${PROFILE}/metrics`]: {
        week_start: "2026-11-30",
        formats: [],
        cta_styles: [],
        note: "No metrics are available for this week.",
      },
    });
    renderApp(<ProfileReports {...ids} />);
    const current = within(await screen.findByRole("region", { name: "Current metrics" }));
    expect(await current.findByText("No metrics are available for this week.")).toBeVisible();
  });

  it("lists the weekly reports newest first with summary, rankings and decisions", async () => {
    mockApi(routes);
    renderApp(<ProfileReports {...ids} />);
    const reports = await screen.findAllByRole("article");
    expect(reports.map((item) => within(item).getByRole("heading").textContent)).toEqual([
      "Week of Nov 30, 2026",
      "Week of Nov 23, 2026",
    ]);

    const latest = within(reports[0]!);
    // The summary is markdown.
    expect(latest.getByText("Storytime", { selector: "strong" })).toBeInTheDocument();
    const table = within(latest.getByRole("table", { name: "Rankings" }));
    expect(table.getAllByRole("row")).toHaveLength(3);
    expect(within(table.getByRole("row", { name: /POV texts/ })).getByText("0.41")).toBeVisible();
    expect(
      latest.getByText('"POV texts" is clearly behind (1 week in a row). It is being watched.'),
    ).toBeInTheDocument();

    const quiet = within(reports[1]!);
    expect(quiet.getByText("No metrics are available for this week.")).toBeInTheDocument();
    expect(quiet.getByText("No decisions this week.")).toBeInTheDocument();
  });

  it("says so when there is no report yet", async () => {
    mockApi({ ...routes, [`GET ${PROFILE}/reports`]: [] });
    renderApp(<ProfileReports {...ids} />);
    expect(await screen.findByText("No weekly report yet")).toBeInTheDocument();
  });
});
