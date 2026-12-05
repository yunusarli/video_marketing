"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import useSWR from "swr";

import { keys, projectsApi } from "@/lib/api";
import { buildBreadcrumbs, type CrumbNames } from "@/lib/navigation";

/**
 * Names for the ids in the URL. The project's name comes from the list the sidebar already
 * loaded.
 *
 * Second pass: look up the profile's and the format's name here (for example with
 * `useSWR(profileId ? keys.profile(profileId) : null, ...)`) and return them as `profile` and
 * `format`. Until then those crumbs read "Profile" and "Format".
 */
function useCrumbNames(): CrumbNames {
  const params = useParams<{ projectId?: string; profileId?: string; formatId?: string }>();
  const { data: projects } = useSWR(params.projectId ? keys.projects : null, projectsApi.list);
  return {
    project: projects?.find((project) => project.id === params.projectId)?.name,
  };
}

export function Breadcrumbs() {
  const pathname = usePathname();
  const crumbs = buildBreadcrumbs(pathname, useCrumbNames());
  if (crumbs.length === 0) return null;
  return (
    <nav aria-label="Breadcrumb" className="min-w-0">
      <ol className="flex min-w-0 items-center gap-1 text-sm">
        {crumbs.map((crumb, index) => (
          <li key={`${index}:${crumb.label}`} className="flex min-w-0 items-center gap-1">
            {index > 0 && <ChevronRight aria-hidden className="size-3.5 shrink-0 text-ink-3" />}
            {crumb.href ? (
              <Link
                href={crumb.href}
                className="truncate rounded-sm text-ink-3 hover:text-ink hover:underline"
              >
                {crumb.label}
              </Link>
            ) : (
              <span aria-current="page" className="truncate font-medium text-ink">
                {crumb.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
