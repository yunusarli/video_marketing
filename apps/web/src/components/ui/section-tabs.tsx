"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { isSectionActive, sectionHref, type SectionDef } from "@/lib/navigation";
import { cn } from "@/lib/utils";

/**
 * Tab-style links for the sections of a project, profile or format. Each tab is a real page, so
 * the URL always says where you are. Sections marked "planned" are listed but disabled.
 */
export function SectionTabs({
  label,
  base,
  sections,
}: {
  /** Accessible name, for example "Project sections". */
  label: string;
  /** Path the sections hang off, for example /projects/123. */
  base: string;
  sections: SectionDef[];
}) {
  const pathname = usePathname();
  return (
    <nav aria-label={label} className="-mb-px overflow-x-auto">
      <ul className="flex min-w-max gap-1">
        {sections.map((section) => {
          const active = isSectionActive(pathname, base, section);
          const shape = "flex h-9 items-center gap-1.5 border-b-2 px-2.5 text-sm";
          if (section.status === "planned") {
            return (
              <li key={section.segment}>
                <span
                  aria-disabled
                  title="Not built yet"
                  className={cn(shape, "cursor-default border-transparent text-ink-3")}
                >
                  {section.label}
                  <span className="rounded bg-subtle px-1 text-2xs tracking-wide uppercase">
                    Soon
                  </span>
                </span>
              </li>
            );
          }
          return (
            <li key={section.segment}>
              <Link
                href={sectionHref(base, section)}
                aria-current={active ? "page" : undefined}
                className={cn(
                  shape,
                  "rounded-t-md focus-visible:-outline-offset-2",
                  active
                    ? "border-accent font-medium text-ink"
                    : "border-transparent text-ink-2 hover:border-line-strong hover:text-ink",
                )}
              >
                {section.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
