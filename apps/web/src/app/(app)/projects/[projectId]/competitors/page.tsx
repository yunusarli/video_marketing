import type { Metadata } from "next";

import { ProjectCompetitors } from "@/features/projects/project-competitors";

export const metadata: Metadata = { title: "Competitors" };

export default async function Page({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  return <ProjectCompetitors projectId={projectId} />;
}
