import type { Metadata } from "next";

import { ProfileFormats } from "@/features/profiles/profile-formats";

export const metadata: Metadata = { title: "Formats" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string }>;
}) {
  return <ProfileFormats {...await params} />;
}
