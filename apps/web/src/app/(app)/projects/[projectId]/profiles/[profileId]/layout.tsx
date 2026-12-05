import type { Metadata } from "next";
import type { ReactNode } from "react";

import { ProfileFrame } from "@/features/profiles/profile-frame";

export const metadata: Metadata = { title: "Profile" };

export default async function ProfileLayout({
  params,
  children,
}: {
  params: Promise<{ projectId: string; profileId: string }>;
  children: ReactNode;
}) {
  return <ProfileFrame {...await params}>{children}</ProfileFrame>;
}
