"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { useSWRConfig } from "swr";

import { buttonClass } from "@/components/ui/button";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { SectionTabs } from "@/components/ui/section-tabs";
import { ApiError, keys, type Format } from "@/lib/api";
import { formatPath, formatSections, profilePath } from "@/lib/navigation";

import { FormatActions } from "./format-actions";
import { FormatBadges, ctaLabel } from "./format-status";
import { useFormat, type FormatIds } from "./use-format";

/** Header, life-cycle buttons and section tabs shared by every page of one format. */
export function FormatFrame({
  projectId,
  profileId,
  formatId,
  children,
}: FormatIds & { children: ReactNode }) {
  const { mutate } = useSWRConfig();
  const { data: format, error, isLoading } = useFormat(formatId);
  const profileHref = profilePath(projectId, profileId);

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        title="Format not found"
        action={
          <Link href={profileHref} className={buttonClass("secondary", "sm")}>
            All formats of the profile
          </Link>
        }
      >
        It may have been deleted, or the link is wrong.
      </EmptyState>
    );
  }

  const changed = async (updated: Format) => {
    await mutate(keys.format(formatId), updated, { revalidate: false });
    void mutate(keys.formats(profileId));
    void mutate(keys.approvals);
    void mutate(keys.dashboard);
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="border-b border-line">
        <Link
          href={profileHref}
          className="mb-2 inline-flex items-center gap-1 text-xs text-ink-3 hover:text-ink hover:underline"
        >
          <ArrowLeft aria-hidden className="size-3" />
          Back to the profile
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 pb-3">
          <div className="min-w-0">
            <p className="text-2xs font-semibold tracking-wider text-ink-3 uppercase">Format</p>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="truncate text-xl font-semibold tracking-tight text-ink">
                {format?.name ?? (isLoading ? "Loading…" : "Format")}
              </h1>
              {format && <FormatBadges format={format} />}
            </div>
            {format?.description && (
              <p className="mt-0.5 max-w-3xl text-sm text-ink-2">{format.description}</p>
            )}
            {format && (
              <p className="mt-0.5 text-xs text-ink-3">
                Call to action: {ctaLabel(format.cta_style)}
                {format.current_template_version !== null &&
                  ` · template version ${format.current_template_version}`}
              </p>
            )}
          </div>
          {format && <FormatActions format={format} onChanged={changed} />}
        </div>
        <SectionTabs
          label="Format sections"
          base={formatPath(projectId, profileId, formatId)}
          sections={formatSections}
        />
      </div>

      {error && !format && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "The format could not be loaded."}
        </Alert>
      )}
      {isLoading && !format && <Spinner label="Loading format" />}
      {format && children}
    </div>
  );
}
