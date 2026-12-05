import type { Metadata } from "next";

import { FormatTemplate } from "@/features/formats/format-template";

export const metadata: Metadata = { title: "Template" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string; formatId: string }>;
}) {
  return <FormatTemplate {...await params} />;
}
