import type { Metadata } from "next";

import { FormatHooks } from "@/features/formats/format-hooks";

export const metadata: Metadata = { title: "Hooks" };

export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string; profileId: string; formatId: string }>;
}) {
  return <FormatHooks {...await params} />;
}
