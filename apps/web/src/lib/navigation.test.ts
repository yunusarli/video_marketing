import {
  buildBreadcrumbs,
  formatSections,
  isSectionActive,
  primaryNav,
  profileSections,
  projectSections,
  sectionHref,
} from "./navigation";

describe("buildBreadcrumbs", () => {
  it("shows a top-level page as a single crumb without a link", () => {
    expect(buildBreadcrumbs("/projects")).toEqual([{ label: "Projects" }]);
    expect(buildBreadcrumbs("/notifications")).toEqual([{ label: "Notifications" }]);
  });

  it("uses the project's name and links every crumb but the last", () => {
    expect(buildBreadcrumbs("/projects/p1/assets", { project: "Amora" })).toEqual([
      { label: "Projects", href: "/projects" },
      { label: "Amora", href: "/projects/p1" },
      { label: "Assets" },
    ]);
  });

  it("ends on the project when the page is its overview", () => {
    expect(buildBreadcrumbs("/projects/p1", { project: "Amora" })).toEqual([
      { label: "Projects", href: "/projects" },
      { label: "Amora" },
    ]);
  });

  it("follows Project → Profile → Format → section", () => {
    const crumbs = buildBreadcrumbs("/projects/p1/profiles/f1/formats/x1/hooks", {
      project: "Amora",
      profile: "amora_us",
      format: "Storytime",
    });
    expect(crumbs).toEqual([
      { label: "Projects", href: "/projects" },
      { label: "Amora", href: "/projects/p1" },
      { label: "amora_us", href: "/projects/p1/profiles/f1" },
      { label: "Storytime", href: "/projects/p1/profiles/f1/formats/x1" },
      { label: "Hooks" },
    ]);
  });

  it("falls back to generic words while names are unknown", () => {
    expect(
      buildBreadcrumbs("/projects/p1/profiles/f1/schedule").map((crumb) => crumb.label),
    ).toEqual(["Projects", "Project", "Profile", "Schedule"]);
  });

  it("lists the profiles index as a project section", () => {
    expect(buildBreadcrumbs("/projects/p1/profiles").at(-1)).toEqual({ label: "Profiles" });
  });
});

describe("sections", () => {
  const overview = projectSections[0]!;
  const assets = projectSections.find((section) => section.segment === "assets")!;

  it("builds hrefs from the scope's base path", () => {
    expect(sectionHref("/projects/p1", overview)).toBe("/projects/p1");
    expect(sectionHref("/projects/p1", assets)).toBe("/projects/p1/assets");
  });

  it("marks only the matching section active", () => {
    expect(isSectionActive("/projects/p1", "/projects/p1", overview)).toBe(true);
    expect(isSectionActive("/projects/p1/assets", "/projects/p1", overview)).toBe(false);
    expect(isSectionActive("/projects/p1/assets", "/projects/p1", assets)).toBe(true);
    expect(isSectionActive("/projects/p1/assets/a1", "/projects/p1", assets)).toBe(true);
  });
});

describe("second pass", () => {
  it("leaves no section or sidebar entry marked as planned", () => {
    const all = [...projectSections, ...profileSections, ...formatSections, ...primaryNav];
    expect(all.filter((entry) => entry.status !== "ready")).toEqual([]);
  });
});
