import type { Metadata } from "next";

import { ProfileResearch } from "@/features/profiles/profile-research";

export const metadata: Metadata = { title: "Format research" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string }>;
}) {
  return <ProfileResearch {...await params} />;
}
