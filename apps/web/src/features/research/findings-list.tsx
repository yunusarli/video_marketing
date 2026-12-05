"use client";

import { Trash2 } from "lucide-react";

import { Markdown } from "@/components/chat/markdown";
import { ConfirmButton } from "@/components/ui/confirm-button";
import { Alert, EmptyState, Spinner } from "@/components/ui/feedback";
import { findingsApi, type Finding } from "@/lib/api";
import { useAction } from "@/lib/use-action";
import { formatRelative, humanize, isHttpUrl } from "@/lib/utils";

/** Findings in the order they came, gathered under their category. */
export function groupByCategory(findings: Finding[]): [string, Finding[]][] {
  const groups = new Map<string, Finding[]>();
  for (const finding of findings) {
    const key = finding.category || "other";
    groups.set(key, [...(groups.get(key) ?? []), finding]);
  }
  return [...groups.entries()];
}

export function SourceList({ sources }: { sources: unknown[] }) {
  const items = sources.filter((source) => typeof source === "string" && source.trim() !== "");
  if (items.length === 0) return null;
  return (
    <ul className="flex flex-col gap-0.5 text-xs">
      {(items as string[]).map((source, index) => (
        <li key={`${index}:${source}`} className="break-all text-ink-3">
          {isHttpUrl(source) ? (
            <a
              href={source.trim()}
              target="_blank"
              rel="noopener noreferrer"
              className="text-accent-ink underline underline-offset-2"
            >
              {source.trim()}
            </a>
          ) : (
            source
          )}
        </li>
      ))}
    </ul>
  );
}

function FindingCard({ finding, onDeleted }: { finding: Finding; onDeleted: () => unknown }) {
  const action = useAction("The finding could not be deleted.");
  return (
    <li className="flex flex-col gap-1.5 rounded-md border border-line p-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-ink">{finding.title}</p>
          <p className="text-2xs text-ink-3">{formatRelative(finding.created_at)}</p>
        </div>
        <ConfirmButton
          confirmLabel="Confirm delete"
          aria-label={`Delete ${finding.title}`}
          busy={action.busy === "delete"}
          onConfirm={() =>
            action.run("delete", async () => {
              await findingsApi.remove(finding.id);
              await onDeleted();
            })
          }
        >
          <Trash2 aria-hidden className="size-3.5" />
          Delete
        </ConfirmButton>
      </div>
      {finding.body && <Markdown className="text-sm text-ink-2">{finding.body}</Markdown>}
      <SourceList sources={finding.sources} />
      {action.error && <Alert tone="danger">{action.error}</Alert>}
    </li>
  );
}

/**
 * What the research agents saved, grouped by category. Used for a project's competitor findings
 * and for a profile's own findings.
 */
export function FindingsList({
  findings,
  error,
  onChanged,
  emptyHint,
}: {
  findings: Finding[] | undefined;
  error?: unknown;
  /** Called after a finding was deleted; reload the list here. */
  onChanged: () => unknown;
  /** One sentence for the empty state, saying how findings get here. */
  emptyHint: string;
}) {
  if (error && !findings) {
    return (
      <Alert tone="danger">
        {error instanceof Error ? error.message : "The findings could not be loaded."}
      </Alert>
    );
  }
  if (!findings) return <Spinner label="Loading findings" />;
  if (findings.length === 0) return <EmptyState title="No findings yet">{emptyHint}</EmptyState>;

  return (
    <div className="flex flex-col gap-5">
      {groupByCategory(findings).map(([category, items]) => (
        <div key={category} role="group" aria-label={humanize(category)}>
          <h3 className="mb-2 text-2xs font-semibold tracking-wider text-ink-3 uppercase">
            {humanize(category)} <span className="font-normal">· {items.length}</span>
          </h3>
          <ul className="flex flex-col gap-2">
            {items.map((finding) => (
              <FindingCard key={finding.id} finding={finding} onDeleted={onChanged} />
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
