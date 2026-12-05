"use client";

import useSWR, { useSWRConfig } from "swr";

import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { formatsApi, keys } from "@/lib/api";
import { useAction } from "@/lib/use-action";
import { formatDateTime } from "@/lib/utils";

import type { FormatIds } from "./use-format";

/** The saved versions of a format's video template, newest first, with a way back to each. */
export function FormatTemplate({ formatId }: FormatIds) {
  const { mutate } = useSWRConfig();
  const {
    data: versions,
    error,
    mutate: reload,
  } = useSWR(keys.versions(formatId), () => formatsApi.versions(formatId));
  const action = useAction("The version could not be restored.");

  const restore = (number: number) =>
    action.run(`restore-${number}`, async () => {
      const updated = await formatsApi.restoreVersion(formatId, number);
      await mutate(keys.format(formatId), updated, { revalidate: false });
      await reload();
    });

  return (
    <Section
      title="Template versions"
      description="A version is saved before each sample, on approval and when the video agent changes the template. Videos made from now on use the current one."
      bodyClassName="p-0"
    >
      {action.error && (
        <Alert tone="danger" className="m-4">
          {action.error}
        </Alert>
      )}
      {error && !versions && (
        <Alert tone="danger" className="m-4">
          {error instanceof Error ? error.message : "The versions could not be loaded."}
        </Alert>
      )}
      {!versions && !error && <Spinner label="Loading versions" className="p-4" />}
      {versions?.length === 0 && (
        <EmptyState title="No template yet" className="m-4">
          The template is created when the format is built. Shape it with the video agent.
        </EmptyState>
      )}
      {versions && versions.length > 0 && (
        <ul className="divide-y divide-line">
          {versions.map((version) => (
            <li
              key={version.number}
              aria-label={`Version ${version.number}`}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3"
            >
              <span className="text-sm font-medium text-ink tabular-nums">
                Version {version.number}
              </span>
              {version.current && <Badge tone="success">Current</Badge>}
              <span className="min-w-0 flex-1 text-sm text-ink-2">{version.note}</span>
              <span className="text-xs text-ink-3">{formatDateTime(version.created_at)}</span>
              {!version.current && (
                <Button
                  size="sm"
                  aria-label={`Restore version ${version.number}`}
                  busy={action.busy === `restore-${version.number}`}
                  disabled={action.busy !== null}
                  onClick={() => restore(version.number)}
                >
                  Restore
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
