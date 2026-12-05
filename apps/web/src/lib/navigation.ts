/**
 * The dashboard's navigation, as data.
 *
 * Every page sits under Project → Profile → Format and its URL shows that path:
 *
 *   /projects/[projectId]/<section>
 *   /projects/[projectId]/profiles/[profileId]/<section>
 *   /projects/[projectId]/profiles/[profileId]/formats/[formatId]/<section>
 *
 * To add a page: create the route under `src/app/(app)/...` and add (or flip to "ready") one
 * entry below. The sidebar, the section tabs and the breadcrumb all read from here.
 */

export interface SectionDef {
  /** URL segment after the scope's base path. "" is the scope's index page. */
  segment: string;
  label: string;
  /** "planned" sections are shown disabled, as a marker of what comes next. */
  status: "ready" | "planned";
}

export interface RouteParams {
  projectId: string;
  profileId?: string;
  formatId?: string;
}

export const projectSections: SectionDef[] = [
  { segment: "", label: "Overview", status: "ready" },
  { segment: "assets", label: "Assets", status: "ready" },
  { segment: "intake", label: "Intake chat", status: "ready" },
  // ---- Second pass: build the route, then set status to "ready". ----
  { segment: "competitors", label: "Competitors", status: "planned" },
  { segment: "profiles", label: "Profiles", status: "planned" },
];

/** Sections of /projects/[projectId]/profiles/[profileId]. None are built yet. */
export const profileSections: SectionDef[] = [
  { segment: "", label: "Formats", status: "planned" },
  { segment: "schedule", label: "Schedule", status: "planned" },
  { segment: "research", label: "Format research", status: "planned" },
  { segment: "reports", label: "Weekly reports", status: "planned" },
];

/** Sections of .../formats/[formatId]. None are built yet. */
export const formatSections: SectionDef[] = [
  { segment: "", label: "Videos", status: "planned" },
  { segment: "hooks", label: "Hooks", status: "planned" },
  { segment: "template", label: "Template", status: "planned" },
  { segment: "chat", label: "Video agent", status: "planned" },
];

export interface PrimaryNavItem {
  href: string;
  label: string;
  icon: "projects" | "notifications" | "approvals";
  status: "ready" | "planned";
}

/** Top-level destinations in the sidebar. */
export const primaryNav: PrimaryNavItem[] = [
  { href: "/projects", label: "Projects", icon: "projects", status: "ready" },
  { href: "/notifications", label: "Notifications", icon: "notifications", status: "ready" },
  // ---- Second pass ----
  { href: "/approvals", label: "Approvals", icon: "approvals", status: "planned" },
];

export const projectPath = (projectId: string) => `/projects/${projectId}`;
export const profilePath = (projectId: string, profileId: string) =>
  `${projectPath(projectId)}/profiles/${profileId}`;
export const formatPath = (projectId: string, profileId: string, formatId: string) =>
  `${profilePath(projectId, profileId)}/formats/${formatId}`;

export function sectionHref(base: string, section: SectionDef): string {
  return section.segment ? `${base}/${section.segment}` : base;
}

/** True when `pathname` is the section's page or a page below it. */
export function isSectionActive(pathname: string, base: string, section: SectionDef): boolean {
  if (section.segment === "") return pathname === base;
  const href = sectionHref(base, section);
  return pathname === href || pathname.startsWith(`${href}/`);
}

export interface Crumb {
  label: string;
  /** Absent on the current page. */
  href?: string;
}

/** Display names for the ids in the URL. A missing name falls back to a generic word. */
export interface CrumbNames {
  project?: string;
  profile?: string;
  format?: string;
}

function sectionLabel(sections: SectionDef[], segment: string): string {
  const known = sections.find((section) => section.segment === segment);
  if (known) return known.label;
  const words = decodeURIComponent(segment).replace(/[-_]+/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/**
 * Breadcrumb for a pathname: Projects → Project → Profile → Format → section.
 * The last crumb is the current page and has no link.
 */
export function buildBreadcrumbs(pathname: string, names: CrumbNames = {}): Crumb[] {
  const parts = pathname.split("/").filter(Boolean);
  const crumbs: Crumb[] = [];
  const [root, projectId, ...afterProject] = parts;

  if (root !== "projects") {
    const top = primaryNav.find((item) => item.href === `/${root ?? ""}`);
    if (root) crumbs.push({ label: top?.label ?? sectionLabel([], root), href: `/${root}` });
  } else {
    crumbs.push({ label: "Projects", href: "/projects" });
    if (projectId) {
      const projectBase = projectPath(projectId);
      crumbs.push({ label: names.project ?? "Project", href: projectBase });
      const [section, profileId, ...afterProfile] = afterProject;
      if (section === "profiles" && profileId) {
        const profileBase = profilePath(projectId, profileId);
        crumbs.push({ label: names.profile ?? "Profile", href: profileBase });
        const [profileSection, formatId, formatSection] = afterProfile;
        if (profileSection === "formats" && formatId) {
          const formatBase = formatPath(projectId, profileId, formatId);
          crumbs.push({ label: names.format ?? "Format", href: formatBase });
          if (formatSection) {
            crumbs.push({
              label: sectionLabel(formatSections, formatSection),
              href: `${formatBase}/${formatSection}`,
            });
          }
        } else if (profileSection) {
          crumbs.push({
            label: sectionLabel(profileSections, profileSection),
            href: `${profileBase}/${profileSection}`,
          });
        }
      } else if (section) {
        crumbs.push({
          label: sectionLabel(projectSections, section),
          href: `${projectBase}/${section}`,
        });
      }
    }
  }

  const last = crumbs.at(-1);
  if (last) delete last.href;
  return crumbs;
}
