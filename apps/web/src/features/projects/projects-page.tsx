"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import useSWR, { useSWRConfig } from "swr";

import { Section } from "@/components/ui/card";
import { Alert, Badge, EmptyState, PageHeader, Spinner } from "@/components/ui/feedback";
import { DashboardSummary } from "@/features/dashboard/dashboard-summary";
import { keys, projectsApi, type Project, type ProjectInput } from "@/lib/api";
import { projectPath } from "@/lib/navigation";
import { formatRelative } from "@/lib/utils";

import { ProjectForm } from "./project-form";

function hasProfile(project: Project): boolean {
  return Object.keys(project.profile).length > 0;
}

export function ProjectsPage() {
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { data: projects, error, isLoading } = useSWR(keys.projects, projectsApi.list);

  async function create(values: ProjectInput) {
    const project = await projectsApi.create(values);
    await mutate(keys.projects);
    // Straight to the intake chat: structuring the profile is the next step.
    router.push(`${projectPath(project.id)}/intake`);
  }

  return (
    <div className="flex flex-col gap-5">
      <PageHeader
        title="Projects"
        description="One project per app. Everything else hangs off a project."
      />

      <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_26rem]">
        <Section
          title="All projects"
          description={projects ? `${projects.length} in this workspace` : undefined}
          bodyClassName="p-0"
        >
          {isLoading && <Spinner label="Loading projects" className="p-4" />}
          {error && (
            <Alert tone="danger" className="m-4">
              {error instanceof Error ? error.message : "Projects could not be loaded."}
            </Alert>
          )}
          {projects?.length === 0 && (
            <EmptyState title="No projects yet" className="m-4">
              Create the first one with the form on this page. You only need a name to start.
            </EmptyState>
          )}
          {projects && projects.length > 0 && (
            <ul className="divide-y divide-line">
              {projects.map((project) => (
                <li key={project.id}>
                  <Link
                    href={projectPath(project.id)}
                    className="group flex items-center gap-3 px-4 py-3 hover:bg-subtle focus-visible:-outline-offset-2"
                  >
                    <span
                      aria-hidden
                      className="flex size-8 shrink-0 items-center justify-center rounded-md bg-accent-soft text-sm font-semibold text-accent-ink uppercase"
                    >
                      {project.name.charAt(0)}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium text-ink">
                        {project.name}
                      </span>
                      <span className="block truncate text-xs text-ink-3">
                        {project.category || "No category"} · updated{" "}
                        {formatRelative(project.updated_at)}
                      </span>
                    </span>
                    {hasProfile(project) ? (
                      <Badge tone="success">Profile ready</Badge>
                    ) : (
                      <Badge tone="warning">Needs intake</Badge>
                    )}
                    <ArrowRight
                      aria-hidden
                      className="size-4 shrink-0 text-ink-3 transition-transform group-hover:translate-x-0.5"
                    />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <div id="new-project" className="scroll-mt-16">
          <Section
            title="New project"
            description="The intake agent reads the links and builds the profile."
          >
            <ProjectForm submitLabel="Create project" resetOnSuccess onSubmit={create} />
          </Section>
        </div>
      </div>

      <DashboardSummary />
    </div>
  );
}
