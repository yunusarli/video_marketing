import type { Metadata } from "next";

import { ProfileReports } from "@/features/profiles/profile-reports";

export const metadata: Metadata = { title: "Weekly reports" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string }>;
}) {
  return <ProfileReports {...await params} />;
}
