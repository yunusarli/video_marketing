import type { Metadata } from "next";

import { ProjectProfiles } from "@/features/profiles/project-profiles";

export const metadata: Metadata = { title: "Profiles" };

export default async function Page({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  return <ProjectProfiles projectId={projectId} />;
}
