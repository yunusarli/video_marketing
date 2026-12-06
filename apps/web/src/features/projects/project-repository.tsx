"use client";

import { useState, type FormEvent } from "react";
import { useSWRConfig } from "swr";

import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Alert } from "@/components/ui/feedback";
import { TextField } from "@/components/ui/field";
import { ApiError, keys, projectsApi, type Project } from "@/lib/api";
import { formatDateTime } from "@/lib/utils";

import { useProject } from "./use-project";

/** The app's GitHub repository: its address, the state of the agents' copy, fetch again. */
export function ProjectRepository({ projectId }: { projectId: string }) {
  const { data: project } = useProject(projectId);
  if (!project) return null;
  // Keyed by the saved address, so the fields follow a change made elsewhere.
  return <RepositoryForm key={`${project.repo_url}|${project.repo_branch}`} project={project} />;
}

function RepositoryForm({ project }: { project: Project }) {
  const { mutate } = useSWRConfig();
  const [url, setUrl] = useState(project.repo_url);
  const [branch, setBranch] = useState(project.repo_branch);
  const [busy, setBusy] = useState<"" | "save" | "fetch">("");
  const [error, setError] = useState("");

  async function run(kind: "save" | "fetch", action: () => Promise<Project>) {
    setError("");
    setBusy(kind);
    try {
      const updated = await action();
      await mutate(keys.project(project.id), updated, { revalidate: false });
      if (kind === "save") void mutate(keys.projects);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "That did not work. Try again.");
    } finally {
      setBusy("");
    }
  }

  function save(event: FormEvent) {
    event.preventDefault();
    void run("save", () =>
      projectsApi.update(project.id, { repo_url: url.trim(), repo_branch: branch.trim() }),
    );
  }

  const state = project.repo_state;
  return (
    <Section
      title="Repository"
      description="The agents read a copy of the app's code, texts and images. They cannot change it."
      actions={
        project.repo_url &&
        state !== "fetching" && (
          <Button
            size="sm"
            busy={busy === "fetch"}
            onClick={() => run("fetch", () => projectsApi.fetchRepository(project.id))}
          >
            Fetch again
          </Button>
        )
      }
    >
      <form onSubmit={save} className="grid gap-4" noValidate>
        <TextField
          label="GitHub address"
          optional
          type="url"
          inputMode="url"
          placeholder="https://github.com/owner/repository"
          name="repo_url"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
        />
        <TextField
          label="Branch"
          optional
          placeholder="The repository's default branch"
          name="repo_branch"
          value={branch}
          onChange={(event) => setBranch(event.target.value)}
        />
        {error && <Alert tone="danger">{error}</Alert>}
        {!error && state === "failed" && (
          <Alert tone="warning" title="The last fetch failed">
            {project.repo_error} The agents keep reading the previous copy. It is tried again
            tomorrow, or with Fetch again.
          </Alert>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="primary" busy={busy === "save"}>
            Save
          </Button>
          <p role="status" className="text-xs text-ink-3">
            {state === "none" && "No repository yet."}
            {state === "never" && "Not fetched yet."}
            {state === "fetching" && "Fetching the repository…"}
            {(state === "fetched" || state === "failed") && project.repo_commit && (
              <>
                Fetched {project.repo_fetched_at ? formatDateTime(project.repo_fetched_at) : ""},
                commit {project.repo_commit.slice(0, 7)}. Refreshed every day.
              </>
            )}
          </p>
        </div>
      </form>
    </Section>
  );
}
