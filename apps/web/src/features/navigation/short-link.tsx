"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR from "swr";

import { buttonClass } from "@/components/ui/button";
import { EmptyState, Spinner } from "@/components/ui/feedback";
import { formatsApi, profilesApi, videosApi } from "@/lib/api";
import { formatPath, profilePath } from "@/lib/navigation";

type Kind = "profile" | "format" | "video";

async function resolve(kind: Kind, id: string, rest: string[]): Promise<string> {
  const tail = rest.length > 0 ? `/${rest.map(encodeURIComponent).join("/")}` : "";
  if (kind === "profile") {
    const profile = await profilesApi.read(id);
    return profilePath(profile.project_id, profile.id) + tail;
  }
  if (kind === "format") {
    const format = await formatsApi.read(id);
    return formatPath(format.project_id, format.profile_id, format.id) + tail;
  }
  const video = await videosApi.read(id);
  return `${formatPath(video.project_id, video.profile_id, video.format_id)}#video-${video.id}`;
}

/**
 * Not a page: a forwarder. The API's notifications link to `/profiles/{id}`, `/formats/{id}` and
 * `/videos/{id}`, while every page lives under Project → Profile → Format. This looks the thing
 * up and replaces the URL with the full path.
 */
export function ShortLink({ kind, id, rest = [] }: { kind: Kind; id: string; rest?: string[] }) {
  const router = useRouter();
  const { data: target, error } = useSWR(
    `short-link/${kind}/${id}/${rest.join("/")}`,
    () => resolve(kind, id, rest),
    { revalidateOnFocus: false, shouldRetryOnError: false },
  );

  useEffect(() => {
    if (target) router.replace(target);
  }, [router, target]);

  if (error) {
    return (
      <EmptyState
        title="This link leads nowhere"
        action={
          <Link href="/projects" className={buttonClass("secondary", "sm")}>
            All projects
          </Link>
        }
      >
        {error instanceof Error ? error.message : `The ${kind} could not be found.`}
      </EmptyState>
    );
  }
  return <Spinner label="Opening…" />;
}
