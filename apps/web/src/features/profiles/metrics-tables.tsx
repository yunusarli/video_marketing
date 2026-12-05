import Link from "next/link";

import { Badge } from "@/components/ui/feedback";
import { Table, Td, Th } from "@/components/ui/table";
import { ctaLabel } from "@/features/formats/format-status";
import type { CtaComparison, FormatRanking, HookRanking } from "@/lib/api-shapes";
import { formatPath } from "@/lib/navigation";
import { formatNumber, formatPercent, humanize } from "@/lib/utils";

const score = (value: number | null | undefined) =>
  typeof value === "number" ? value.toFixed(2) : "–";

/** Formats compared with each other for one week, best first. */
export function FormatRankingTable({
  label,
  rows,
  projectId,
  profileId,
}: {
  label: string;
  rows: FormatRanking[];
  projectId: string;
  profileId: string;
}) {
  return (
    <Table
      label={label}
      head={
        <>
          <Th numeric>#</Th>
          <Th>Format</Th>
          <Th numeric>Videos</Th>
          <Th numeric>Views per video</Th>
          <Th numeric title="TikTok: share of viewers who watched to the end">
            Completion
          </Th>
          <Th numeric title="Instagram: share of viewers who skipped">
            Skip rate
          </Th>
          <Th numeric>Profile visits per video</Th>
          <Th numeric title="Between 0 and 1, relative to the best format">
            Score
          </Th>
        </>
      }
    >
      {rows.map((row, index) => (
        <tr key={row.format_id}>
          <Td numeric>{row.rank ?? index + 1}</Td>
          <Td>
            <span className="flex flex-wrap items-center gap-1.5">
              <Link
                href={formatPath(projectId, profileId, row.format_id)}
                className="font-medium underline-offset-2 hover:underline"
              >
                {row.name}
              </Link>
              {row.is_test && <Badge tone="accent">Test</Badge>}
              {row.status !== "live" && <Badge>{humanize(row.status)}</Badge>}
            </span>
          </Td>
          <Td numeric>{formatNumber(row.videos)}</Td>
          <Td numeric>{formatNumber(row.views_per_video)}</Td>
          <Td numeric>{formatPercent(row.completion_rate)}</Td>
          <Td numeric>{formatPercent(row.skip_rate)}</Td>
          <Td numeric>{formatNumber(row.profile_views_per_video)}</Td>
          <Td numeric>{score(row.score)}</Td>
        </tr>
      ))}
    </Table>
  );
}

/** Profile visits per video for each call-to-action style. */
export function CtaTable({ rows }: { rows: CtaComparison[] }) {
  return (
    <Table
      label="Call-to-action styles"
      head={
        <>
          <Th>Call to action</Th>
          <Th>Formats</Th>
          <Th numeric>Profile visits per video</Th>
          <Th numeric>Views per video</Th>
        </>
      }
    >
      {rows.map((row) => (
        <tr key={row.cta_style}>
          <Td className="font-medium">{ctaLabel(row.cta_style)}</Td>
          <Td className="text-ink-2">{row.formats.join(", ")}</Td>
          <Td numeric>{formatNumber(row.profile_views_per_video)}</Td>
          <Td numeric>{formatNumber(row.views_per_video)}</Td>
        </tr>
      ))}
    </Table>
  );
}

/** The hooks of one format that have measured videos, best first. */
export function HookRankingTable({ label, hooks }: { label: string; hooks: HookRanking[] }) {
  return (
    <Table
      label={label}
      head={
        <>
          <Th>Hook</Th>
          <Th numeric>Videos</Th>
          <Th numeric>Views per video</Th>
          <Th numeric>Completion</Th>
          <Th numeric>Skip rate</Th>
          <Th numeric>Score</Th>
        </>
      }
    >
      {hooks.map((hook) => (
        <tr key={hook.hook_id}>
          <Td>
            {hook.text}
            {hook.status !== "active" && (
              <Badge className="ml-1.5 align-middle">{humanize(hook.status)}</Badge>
            )}
          </Td>
          <Td numeric>{formatNumber(hook.videos)}</Td>
          <Td numeric>{formatNumber(hook.views_per_video)}</Td>
          <Td numeric>{formatPercent(hook.completion_rate)}</Td>
          <Td numeric>{formatPercent(hook.skip_rate)}</Td>
          <Td numeric>{score(hook.score)}</Td>
        </tr>
      ))}
    </Table>
  );
}
