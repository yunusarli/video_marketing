import type { Metadata } from "next";

import { ProfileSchedule } from "@/features/profiles/profile-schedule";

export const metadata: Metadata = { title: "Schedule" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string }>;
}) {
  return <ProfileSchedule {...await params} />;
}
