"use client";

import { Button } from "@/components/ui/button";
import { ConfirmButton } from "@/components/ui/confirm-button";
import { Alert } from "@/components/ui/feedback";
import { formatsApi, type Format } from "@/lib/api";
import { useAction } from "@/lib/use-action";

type Verb = "build" | "approve" | "reject" | "pause" | "resume" | "retire";

/** What the owner can do with a format in each status (the API enforces the same rules). */
export function verbsFor(format: Pick<Format, "status" | "paused">): Verb[] {
  switch (format.status) {
    case "candidate":
      return ["build", "reject"];
    case "building":
      return ["build", "approve", "reject"];
    case "awaiting_approval":
      return ["approve", "reject"];
    case "live":
      return [format.paused ? "resume" : "pause", "retire"];
    default:
      return [];
  }
}

const labels: Record<Verb, string> = {
  build: "Build",
  approve: "Approve",
  reject: "Reject",
  pause: "Pause",
  resume: "Resume",
  retire: "Retire",
};

const titles: Record<Verb, string> = {
  build: "Make hooks, a template and sample videos in the background",
  approve: "Make the format live: it posts on its own from the next slot",
  reject: "Turn the format down",
  pause: "Stop posting this format until it is resumed",
  resume: "Post this format again",
  retire: "Stop this format for good",
};

/**
 * The buttons for a format's life cycle. A refusal from the API (for example "This profile
 * already has 2 live formats") is shown under the buttons.
 */
export function FormatActions({
  format,
  only,
  onChanged,
}: {
  format: Format;
  /** Show just these, of the ones the status allows. */
  only?: Verb[];
  /** Called with the updated format after an action succeeded; reload lists here. */
  onChanged: (updated: Format) => unknown;
}) {
  const action = useAction();
  const verbs = verbsFor(format).filter((verb) => !only || only.includes(verb));
  if (verbs.length === 0 && !action.error) return null;

  const run = (verb: Verb) =>
    action.run(verb, async () => {
      await onChanged(await formatsApi[verb](format.id));
    });

  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {verbs.map((verb) =>
          verb === "retire" ? (
            <ConfirmButton
              key={verb}
              confirmLabel="Confirm retire"
              title={titles[verb]}
              busy={action.busy === verb}
              onConfirm={() => run(verb)}
            >
              {labels[verb]}
            </ConfirmButton>
          ) : (
            <Button
              key={verb}
              size="sm"
              variant={verb === "approve" || verb === "build" ? "primary" : "secondary"}
              title={titles[verb]}
              busy={action.busy === verb}
              disabled={action.busy !== null}
              onClick={() => run(verb)}
            >
              {labels[verb]}
            </Button>
          ),
        )}
      </div>
      {action.error && <Alert tone="danger">{action.error}</Alert>}
    </div>
  );
}
