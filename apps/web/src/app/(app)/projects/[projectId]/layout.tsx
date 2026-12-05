import type { Metadata } from "next";
import type { ReactNode } from "react";

import { ProjectFrame } from "@/features/projects/project-frame";

export const metadata: Metadata = { title: "Project" };

export default async function ProjectLayout({
  params,
  children,
}: {
  params: Promise<{ projectId: string }>;
  children: ReactNode;
}) {
  const { projectId } = await params;
  return <ProjectFrame projectId={projectId}>{children}</ProjectFrame>;
}
