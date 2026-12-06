"use client";

import useSWR from "swr";

import { keys, projectsApi } from "@/lib/api";

/** One project, shared by every section of its page. */
export function useProject(projectId: string) {
  return useSWR(keys.project(projectId), () => projectsApi.read(projectId), {
    // While the repository is being fetched, look again until it is there.
    refreshInterval: (project) => (project?.repo_state === "fetching" ? 3000 : 0),
  });
}
