import { screen, waitFor } from "@testing-library/react";

import { format, project, socialProfile, video } from "@/test/fixtures";
import { apiError, mockApi } from "@/test/mock-api";
import { router } from "@/test/navigation";
import { renderApp } from "@/test/render";

import { ShortLink } from "./short-link";

const profileHref = `/projects/${project.id}/profiles/${socialProfile.id}`;
const formatHref = `${profileHref}/formats/${format().id}`;

/** Notifications link to /profiles/{id}, /formats/{id} and /videos/{id}; pages live deeper. */
describe("ShortLink", () => {
  it("sends a profile link to the profile's page, keeping the section", async () => {
    mockApi({ [`GET /api/profiles/${socialProfile.id}`]: socialProfile });
    renderApp(<ShortLink kind="profile" id={socialProfile.id} rest={["reports"]} />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(`${profileHref}/reports`));
  });

  it("sends a format link to the format's page", async () => {
    mockApi({ [`GET /api/formats/${format().id}`]: format() });
    renderApp(<ShortLink kind="format" id={format().id} />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith(formatHref));
  });

  it("sends a video link to the video on its format's page", async () => {
    mockApi({ [`GET /api/videos/${video().id}`]: video() });
    renderApp(<ShortLink kind="video" id={video().id} />);
    await waitFor(() =>
      expect(router.replace).toHaveBeenCalledWith(`${formatHref}#video-${video().id}`),
    );
  });

  it("says so when the thing no longer exists", async () => {
    mockApi({ [`GET /api/videos/${video().id}`]: () => apiError(404, "Video not found") });
    renderApp(<ShortLink kind="video" id={video().id} />);
    expect(await screen.findByText("This link leads nowhere")).toBeInTheDocument();
    expect(screen.getByText("Video not found")).toBeInTheDocument();
    expect(router.replace).not.toHaveBeenCalled();
  });
});
