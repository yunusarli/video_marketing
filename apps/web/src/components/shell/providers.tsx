"use client";

import type { ReactNode } from "react";
import { SWRConfig } from "swr";

import { ApiError } from "@/lib/api";

/** Data-fetching defaults for the signed-in part of the app. */
export function Providers({ children }: { children: ReactNode }) {
  return (
    <SWRConfig
      value={{
        revalidateOnFocus: true,
        dedupingInterval: 2000,
        // A missing or forbidden resource will not appear by asking again.
        shouldRetryOnError: (error: unknown) =>
          !(error instanceof ApiError && error.status >= 400 && error.status < 500),
        errorRetryCount: 3,
      }}
    >
      {children}
    </SWRConfig>
  );
}
