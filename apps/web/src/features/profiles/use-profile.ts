"use client";

import useSWR from "swr";

import { formatsApi, keys, profilesApi, voicesApi } from "@/lib/api";

/** One profile, shared by every section of its page. */
export function useProfile(profileId: string) {
  return useSWR(keys.profile(profileId), () => profilesApi.read(profileId));
}

/** The formats of one profile, in the order they were created. */
export function useFormats(profileId: string) {
  return useSWR(keys.formats(profileId), () => formatsApi.list(profileId));
}

/** The voices that can be chosen. They change rarely, so they are not asked for again on focus. */
export function useVoices() {
  return useSWR(keys.voices, voicesApi.list, {
    revalidateOnFocus: false,
    shouldRetryOnError: false,
  });
}
