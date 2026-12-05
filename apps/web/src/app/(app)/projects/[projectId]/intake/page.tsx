import type { Metadata } from "next";

import { ProjectIntake } from "@/features/projects/project-intake";

export const metadata: Metadata = { title: "Intake chat" };

export default async function Page({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  return <ProjectIntake projectId={projectId} />;
}
