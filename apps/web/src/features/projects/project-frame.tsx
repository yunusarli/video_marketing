"use client";

import { ExternalLink } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { buttonClass } from "@/components/ui/button";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { SectionTabs } from "@/components/ui/section-tabs";
import { ApiError, type Project } from "@/lib/api";
import { projectPath, projectSections } from "@/lib/navigation";

import { useProject } from "./use-project";

function storeLinks(project: Project) {
  return [
    { label: "Website", href: project.website_url },
    { label: "Google Play", href: project.play_store_url },
    { label: "App Store", href: project.app_store_url },
  ].filter((link) => /^https?:\/\//i.test(link.href));
}

/** Header and section tabs shared by every page of one project. */
export function ProjectFrame({ projectId, children }: { projectId: string; children: ReactNode }) {
  const pathname = usePathname();
  const { data: project, error, isLoading } = useProject(projectId);

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        title="Project not found"
        action={
          <Link href="/projects" className={buttonClass("secondary", "sm")}>
            All projects
          </Link>
        }
      >
        It may have been deleted, or the link is wrong.
      </EmptyState>
    );
  }

  // On a profile's or a format's pages their own frame takes over; the breadcrumb leads back.
  if (pathname.startsWith(`${projectPath(projectId)}/profiles/`)) return <>{children}</>;

  return (
    <div className="flex flex-col gap-5">
      <div className="border-b border-line">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 pb-3">
          <div className="min-w-0">
            <p className="text-2xs font-semibold tracking-wider text-ink-3 uppercase">Project</p>
            <h1 className="truncate text-xl font-semibold tracking-tight text-ink">
              {project?.name ?? (isLoading ? "Loading…" : "Project")}
            </h1>
            {project?.category && <p className="text-sm text-ink-3">{project.category}</p>}
          </div>
          {project && storeLinks(project).length > 0 && (
            <ul className="flex flex-wrap gap-2" aria-label="App links">
              {storeLinks(project).map((link) => (
                <li key={link.label}>
                  <a
                    href={link.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    className={buttonClass("secondary", "sm")}
                  >
                    {link.label}
                    <ExternalLink aria-hidden className="size-3" />
                    <span className="sr-only">(opens in a new tab)</span>
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
        <SectionTabs
          label="Project sections"
          base={projectPath(projectId)}
          sections={projectSections}
        />
      </div>

      {error && !project && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "The project could not be loaded."}
        </Alert>
      )}
      {isLoading && !project && <Spinner label="Loading project" />}
      {project && children}
    </div>
  );
}
