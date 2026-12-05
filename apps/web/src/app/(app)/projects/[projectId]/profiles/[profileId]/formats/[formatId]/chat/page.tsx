import type { Metadata } from "next";

import { FormatChat } from "@/features/formats/format-chat";

export const metadata: Metadata = { title: "Video agent" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string; formatId: string }>;
}) {
  return <FormatChat {...await params} />;
}
