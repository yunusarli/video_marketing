"use client";

import Link from "next/link";
import useSWR from "swr";

import { Section } from "@/components/ui/card";
import { Alert, Spinner } from "@/components/ui/feedback";
import { Table, Td, Th } from "@/components/ui/table";
import { VideoStatusBadge } from "@/features/formats/format-status";
import { keys, profilesApi } from "@/lib/api";
import type { ScheduleSlot } from "@/lib/api-shapes";
import { formatPath } from "@/lib/navigation";
import { formatInZone } from "@/lib/utils";

interface Ids {
  projectId: string;
  profileId: string;
}

/** How often the schedule is asked for again, in milliseconds. */
const SCHEDULE_POLL_MS = 60_000;

function Slots({
  label,
  slots,
  timezone,
  ids,
}: {
  label: string;
  slots: ScheduleSlot[];
  timezone: string;
  ids: Ids;
}) {
  return (
    <Table
      label={label}
      head={
        <>
          <Th>Time</Th>
          <Th>Format</Th>
          <Th>Video</Th>
          <Th />
        </>
      }
    >
      {slots.map((slot) => {
        const formatHref = slot.format_id
          ? formatPath(ids.projectId, ids.profileId, slot.format_id)
          : null;
        return (
          <tr key={slot.slot_at}>
            <Td className="whitespace-nowrap tabular-nums">
              <time dateTime={slot.slot_at}>{formatInZone(slot.slot_at, timezone)}</time>
            </Td>
            <Td>
              {formatHref ? (
                <Link href={formatHref} className="underline-offset-2 hover:underline">
                  {slot.format_name || "Format"}
                </Link>
              ) : (
                <span className="text-ink-3">–</span>
              )}
            </Td>
            <Td>
              <VideoStatusBadge status={slot.status} />
            </Td>
            <Td numeric>
              {formatHref && slot.video_id && (
                <Link
                  href={`${formatHref}#video-${slot.video_id}`}
                  className="text-accent-ink underline underline-offset-2"
                >
                  Open video
                </Link>
              )}
            </Td>
          </tr>
        );
      })}
    </Table>
  );
}

/** Upcoming and past posting slots of a profile, on the profile's own clock. */
export function ProfileSchedule({ projectId, profileId }: Ids) {
  const { data, error, isLoading } = useSWR(
    keys.schedule(profileId),
    () => profilesApi.schedule(profileId),
    { refreshInterval: SCHEDULE_POLL_MS },
  );

  if (error && !data) {
    return (
      <Alert tone="danger">
        {error instanceof Error ? error.message : "The schedule could not be loaded."}
      </Alert>
    );
  }
  if (isLoading || !data) return <Spinner label="Loading schedule" />;

  const ids = { projectId, profileId };
  return (
    <div className="flex flex-col gap-5">
      <p className="text-sm text-ink-3">
        The next and the last 7 days. All times are in the profile&apos;s time zone, {data.timezone}
        .
      </p>
      {data.paused && (
        <Alert tone="warning" title="Posting is paused">
          Nothing is planned for the slots below until the profile is resumed.
        </Alert>
      )}
      <Section title="Upcoming" bodyClassName="p-0">
        {data.upcoming.length === 0 ? (
          <p className="p-4 text-sm text-ink-3">No slots in the next 7 days.</p>
        ) : (
          <Slots label="Upcoming slots" slots={data.upcoming} timezone={data.timezone} ids={ids} />
        )}
      </Section>
      <Section title="Past" description="Newest first." bodyClassName="p-0">
        {data.past.length === 0 ? (
          <p className="p-4 text-sm text-ink-3">No slots in the last 7 days.</p>
        ) : (
          <Slots label="Past slots" slots={data.past} timezone={data.timezone} ids={ids} />
        )}
      </Section>
    </div>
  );
}
