import type { Metadata } from "next";

import { ProjectAssets } from "@/features/projects/project-assets";

export const metadata: Metadata = { title: "Assets" };

export default async function Page({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  return <ProjectAssets projectId={projectId} />;
}
