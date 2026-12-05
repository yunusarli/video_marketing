"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { buttonClass } from "@/components/ui/button";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { SectionTabs } from "@/components/ui/section-tabs";
import { ApiError } from "@/lib/api";
import { profilePath, profileSections, projectPath } from "@/lib/navigation";

import { profileTitle } from "./project-profiles";
import { useProfile } from "./use-profile";

/**
 * Header and section tabs shared by every page of one profile. On a format's pages the format's
 * own frame takes over, so this one only passes its children through there.
 */
export function ProfileFrame({
  projectId,
  profileId,
  children,
}: {
  projectId: string;
  profileId: string;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const base = profilePath(projectId, profileId);
  const { data: profile, error, isLoading } = useProfile(profileId);

  if (error instanceof ApiError && error.status === 404) {
    return (
      <EmptyState
        title="Profile not found"
        action={
          <Link
            href={`${projectPath(projectId)}/profiles`}
            className={buttonClass("secondary", "sm")}
          >
            All profiles
          </Link>
        }
      >
        It may have been deleted, or the link is wrong.
      </EmptyState>
    );
  }

  if (pathname.startsWith(`${base}/formats/`)) return <>{children}</>;

  return (
    <div className="flex flex-col gap-5">
      <div className="border-b border-line">
        <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 pb-3">
          <div className="min-w-0">
            <p className="text-2xs font-semibold tracking-wider text-ink-3 uppercase">Profile</p>
            <div className="flex items-center gap-2">
              <h1 className="truncate text-xl font-semibold tracking-tight text-ink">
                {profile ? profileTitle(profile) : isLoading ? "Loading…" : "Profile"}
              </h1>
              {profile?.paused && <Badge tone="warning">Paused</Badge>}
            </div>
            {profile && (
              <p className="text-sm text-ink-3">
                @{profile.upload_post_username} · {profile.country} · {profile.timezone} ·{" "}
                {profile.platforms.join(", ")}
              </p>
            )}
          </div>
        </div>
        <SectionTabs label="Profile sections" base={base} sections={profileSections} />
      </div>

      {error && !profile && (
        <Alert tone="danger">
          {error instanceof Error ? error.message : "The profile could not be loaded."}
        </Alert>
      )}
      {isLoading && !profile && <Spinner label="Loading profile" />}
      {profile && children}
    </div>
  );
}
