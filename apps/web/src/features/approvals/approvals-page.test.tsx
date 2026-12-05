import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { useDashboard } from "@/features/dashboard/dashboard-summary";
import { approval, dashboard, format, project, socialProfile, video } from "@/test/fixtures";
import { apiError, mockApi } from "@/test/mock-api";
import { renderApp } from "@/test/render";

import { ApprovalsPage } from "./approvals-page";

/** Stands in for the sidebar, which shows the waiting count from the dashboard summary. */
function WaitingCount() {
  return <p>waiting: {useDashboard().data?.approvals_waiting}</p>;
}

const profileHref = `/projects/${project.id}/profiles/${socialProfile.id}`;
const waiting = approval();
const candidate = approval({
  format: format({
    id: "c1",
    name: "POV texts",
    status: "candidate",
    description: "Texts on screen, read aloud.",
    definition: {
      structure: ["Hook on screen", "Three texts"],
      examples: ["https://www.tiktok.com/@x/video/9"],
      why: "Short and cheap to make.",
    },
  }),
  hooks: 0,
  samples: [],
});
const building = approval({
  format: format({ id: "b1", name: "Green flags", status: "building" }),
  samples: [],
});

describe("ApprovalsPage", () => {
  it("shows a candidate with project, profile, description and definition", async () => {
    mockApi({ "GET /api/approvals": [candidate], "GET /api/dashboard": dashboard });
    renderApp(<ApprovalsPage pollMs={0} />);

    const item = within(await screen.findByRole("article", { name: "POV texts" }));
    expect(item.getByRole("link", { name: "Amora" })).toHaveAttribute(
      "href",
      `/projects/${project.id}`,
    );
    expect(item.getByRole("link", { name: "Amora US" })).toHaveAttribute("href", profileHref);
    expect(item.getByRole("link", { name: "POV texts" })).toHaveAttribute(
      "href",
      `${profileHref}/formats/c1`,
    );
    expect(item.getByText("Candidate")).toBeInTheDocument();
    expect(item.getByText("Texts on screen, read aloud.")).toBeInTheDocument();
    expect(item.getByText("Hook on screen")).toBeInTheDocument();
    expect(item.getByText("Short and cheap to make.")).toBeInTheDocument();
    expect(item.getByRole("link", { name: /tiktok\.com\/@x\/video\/9/ })).toHaveAttribute(
      "href",
      "https://www.tiktok.com/@x/video/9",
    );
    expect(item.getByRole("button", { name: "Build" })).toBeInTheDocument();
    expect(item.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(item.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("says that a building format is being built, without decision buttons", async () => {
    mockApi({ "GET /api/approvals": [building], "GET /api/dashboard": dashboard });
    renderApp(<ApprovalsPage pollMs={0} />);
    const item = within(await screen.findByRole("article", { name: "Green flags" }));
    expect(item.getByText(/being built/i)).toBeInTheDocument();
    expect(item.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows the sample videos of a format that waits for approval, and approves it", async () => {
    const api = mockApi({
      "GET /api/approvals": [waiting, candidate],
      "GET /api/dashboard": dashboard,
      [`POST /api/formats/${waiting.format.id}/approve`]: format(),
    });
    const user = userEvent.setup();
    renderApp(
      <>
        <WaitingCount />
        <ApprovalsPage pollMs={0} />
      </>,
    );
    expect(await screen.findByText("waiting: 2")).toBeInTheDocument();

    const item = within(await screen.findByRole("article", { name: "Storytime" }));
    expect(item.getByText("Awaiting approval")).toBeInTheDocument();
    expect(item.getByText(/12 hooks/)).toBeInTheDocument();
    expect(item.getByLabelText("Video: The three-day reply")).toHaveAttribute("src", video().url);
    expect(item.getByText("Review passed")).toBeInTheDocument();

    api.set({
      "GET /api/approvals": [candidate],
      "GET /api/dashboard": { ...dashboard, approvals_waiting: 1 },
    });
    await user.click(item.getByRole("button", { name: "Approve" }));
    await waitFor(() =>
      expect(screen.queryByRole("article", { name: "Storytime" })).not.toBeInTheDocument(),
    );
    expect(api.calls(`POST /api/formats/${waiting.format.id}/approve`)).toHaveLength(1);
    // The waiting count shown in the sidebar is refreshed as well.
    expect(await screen.findByText("waiting: 1")).toBeInTheDocument();
  });

  it("shows the API's message when the approval is refused, and keeps the item", async () => {
    const message =
      "This profile already has 2 live formats. Retire one first, or approve this one as a test format.";
    mockApi({
      "GET /api/approvals": [waiting],
      "GET /api/dashboard": dashboard,
      [`POST /api/formats/${waiting.format.id}/approve`]: () => apiError(409, message),
    });
    const user = userEvent.setup();
    renderApp(<ApprovalsPage pollMs={0} />);
    const item = within(await screen.findByRole("article", { name: "Storytime" }));
    await user.click(item.getByRole("button", { name: "Approve" }));
    expect(await item.findByRole("alert")).toHaveTextContent(message);
  });

  it("rejects a format", async () => {
    const api = mockApi({
      "GET /api/approvals": [waiting],
      "GET /api/dashboard": dashboard,
      [`POST /api/formats/${waiting.format.id}/reject`]: format({ status: "rejected" }),
    });
    const user = userEvent.setup();
    renderApp(<ApprovalsPage pollMs={0} />);
    const item = within(await screen.findByRole("article", { name: "Storytime" }));
    api.set({ "GET /api/approvals": [] });
    await user.click(item.getByRole("button", { name: "Reject" }));
    expect(await screen.findByText("Nothing is waiting for you")).toBeInTheDocument();
    expect(api.calls(`POST /api/formats/${waiting.format.id}/reject`)).toHaveLength(1);
  });

  it("keeps asking while a format is being built", async () => {
    const api = mockApi({ "GET /api/approvals": [building], "GET /api/dashboard": dashboard });
    renderApp(<ApprovalsPage pollMs={25} />);
    await screen.findByRole("article", { name: "Green flags" });
    api.set({
      "GET /api/approvals": [
        approval({
          format: format({ id: "b1", name: "Green flags", status: "awaiting_approval" }),
        }),
      ],
    });
    const item = within(await screen.findByRole("article", { name: "Green flags" }));
    expect(await item.findByRole("button", { name: "Approve" })).toBeInTheDocument();
  });

  it("shows the error when the list cannot be loaded", async () => {
    mockApi({
      "GET /api/approvals": () => apiError(500, "Database is down"),
      "GET /api/dashboard": dashboard,
    });
    renderApp(<ApprovalsPage pollMs={0} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Database is down");
  });
});
