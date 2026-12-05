"use client";

import Link from "next/link";
import { useSWRConfig } from "swr";

import { buttonClass } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback";
import { keys, projectsApi, type ProjectInput } from "@/lib/api";
import { projectPath } from "@/lib/navigation";
import { formatDateTime } from "@/lib/utils";

import { ProfileView, isProfileEmpty } from "./profile-view";
import { ProjectForm } from "./project-form";
import { useProject } from "./use-project";

/** Overview of one project: the structured profile and the editable app info. */
export function ProjectOverview({ projectId }: { projectId: string }) {
  const { mutate } = useSWRConfig();
  const { data: project } = useProject(projectId);
  if (!project) return null;

  const intakeHref = `${projectPath(projectId)}/intake`;

  async function save(values: ProjectInput) {
    const updated = await projectsApi.update(projectId, values);
    await Promise.all([
      mutate(keys.project(projectId), updated, { revalidate: false }),
      mutate(keys.projects),
    ]);
  }

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_26rem]">
      <div className="flex min-w-0 flex-col gap-5">
        <Section
          title="Project profile"
          description="Written by the intake agent. Correct it by talking to the agent."
          actions={
            <Link href={intakeHref} className={buttonClass("secondary", "sm")}>
              Open intake chat
            </Link>
          }
        >
          {isProfileEmpty(project.profile) ? (
            <EmptyState
              title="No profile yet"
              action={
                <Link href={intakeHref} className={buttonClass("primary", "sm")}>
                  Start the intake chat
                </Link>
              }
            >
              The intake agent reads the website and store listings and turns them into a profile:
              summary, audience, features, selling points and brand.
            </EmptyState>
          ) : (
            <ProfileView profile={project.profile} />
          )}
        </Section>

        {/*
          ---- Second pass: further overview sections go here, one <Section> each. ----
          Planned: competitor findings by category, and the list of profiles.
          Their full pages are declared in `projectSections` (src/lib/navigation.ts).
        */}
      </div>

      <Section title="App info" description={`Last updated ${formatDateTime(project.updated_at)}`}>
        <ProjectForm
          initial={project}
          submitLabel="Save changes"
          savedMessage="Saved"
          onSubmit={save}
        />
      </Section>
    </div>
  );
}
