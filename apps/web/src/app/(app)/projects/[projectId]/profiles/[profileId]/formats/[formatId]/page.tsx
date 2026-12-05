import type { Metadata } from "next";

import { FormatVideos } from "@/features/formats/format-videos";

export const metadata: Metadata = { title: "Videos" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string; formatId: string }>;
}) {
  return <FormatVideos {...await params} />;
}
