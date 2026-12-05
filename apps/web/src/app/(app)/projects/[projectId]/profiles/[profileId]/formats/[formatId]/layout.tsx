import type { Metadata } from "next";
import type { ReactNode } from "react";

import { FormatFrame } from "@/features/formats/format-frame";

export const metadata: Metadata = { title: "Format" };

export default async function FormatLayout({
  params,
  children,
}: {
  params: Promise<{ projectId: string; profileId: string; formatId: string }>;
  children: ReactNode;
}) {
  return <FormatFrame {...await params}>{children}</FormatFrame>;
}
