"use client";

import useSWR from "swr";

import { formatsApi, keys } from "@/lib/api";

/** One format, shared by every section of its page. */
export function useFormat(formatId: string) {
  return useSWR(keys.format(formatId), () => formatsApi.read(formatId));
}

export interface FormatIds {
  projectId: string;
  profileId: string;
  formatId: string;
}
