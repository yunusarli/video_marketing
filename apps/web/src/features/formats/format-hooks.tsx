"use client";

import { useCallback, useState, type FormEvent } from "react";
import useSWR from "swr";

import { AgentChat } from "@/components/chat/agent-chat";
import { ChatLayout, chatPanelClass } from "@/components/chat/chat-layout";
import type { TurnSummary } from "@/components/chat/chat-state";
import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { ConfirmButton } from "@/components/ui/confirm-button";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { TextAreaField, controlClass } from "@/components/ui/field";
import { Table, Td, Th } from "@/components/ui/table";
import { formatsApi, hooksApi, keys, type Hook } from "@/lib/api";
import type { HookRanking } from "@/lib/api-shapes";
import { useAction } from "@/lib/use-action";
import { formatNumber, humanize } from "@/lib/utils";

import type { FormatIds } from "./use-format";

function HookRow({
  hook,
  ranking,
  onChanged,
}: {
  hook: Hook;
  /** The hook's numbers; absent while none of its videos has been measured. */
  ranking: HookRanking | undefined;
  onChanged: () => unknown;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const action = useAction();
  const retired = hook.status === "retired";

  const run = (name: string, call: () => Promise<unknown>) =>
    action.run(name, async () => {
      await call();
      await onChanged();
    });

  async function save() {
    const text = (draft ?? "").trim();
    if (!text || text === hook.text) {
      setDraft(null);
      return;
    }
    if (await run("save", () => hooksApi.update(hook.id, { text }))) setDraft(null);
  }

  return (
    <tr className={retired ? "text-ink-3" : undefined}>
      <Td className="min-w-56">
        {draft === null ? (
          <span className={retired ? "text-ink-3" : undefined}>{hook.text}</span>
        ) : (
          <textarea
            aria-label="Hook text"
            rows={2}
            autoFocus
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            className={`${controlClass} min-h-14 resize-y py-1.5 leading-5`}
          />
        )}
        {hook.notes && <p className="mt-0.5 text-xs text-ink-3">{hook.notes}</p>}
        {action.error && (
          <Alert tone="danger" className="mt-2">
            {action.error}
          </Alert>
        )}
      </Td>
      <Td className="whitespace-nowrap text-ink-2">{humanize(hook.source)}</Td>
      <Td>
        <Badge tone={retired ? "neutral" : "success"}>{humanize(hook.status)}</Badge>
      </Td>
      <Td numeric>{formatNumber(hook.use_count)}</Td>
      <Td numeric>{formatNumber(ranking?.videos)}</Td>
      <Td numeric>{formatNumber(ranking?.views_per_video)}</Td>
      <Td>
        <div className="flex flex-wrap justify-end gap-1">
          {draft === null ? (
            <>
              <Button size="sm" variant="ghost" onClick={() => setDraft(hook.text)}>
                Edit
              </Button>
              <Button
                size="sm"
                variant="ghost"
                busy={action.busy === "status"}
                onClick={() =>
                  run("status", () =>
                    hooksApi.update(hook.id, { status: retired ? "active" : "retired" }),
                  )
                }
              >
                {retired ? "Reactivate" : "Retire"}
              </Button>
              <ConfirmButton
                confirmLabel="Confirm delete"
                busy={action.busy === "delete"}
                onConfirm={() => run("delete", () => hooksApi.remove(hook.id))}
              >
                Delete
              </ConfirmButton>
            </>
          ) : (
            <>
              <Button size="sm" variant="primary" busy={action.busy === "save"} onClick={save}>
                Save
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setDraft(null)}>
                Cancel
              </Button>
            </>
          )}
        </div>
      </Td>
    </tr>
  );
}

function AddHookForm({ formatId, onAdded }: { formatId: string; onAdded: () => unknown }) {
  const [text, setText] = useState("");
  const [empty, setEmpty] = useState(false);
  const action = useAction("The hook could not be added.");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = text.trim();
    setEmpty(!trimmed);
    if (!trimmed) return;
    await action.run("add", async () => {
      await hooksApi.create(formatId, { text: trimmed, notes: "" });
      setText("");
      await onAdded();
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3 border-t border-line p-4" noValidate>
      <TextAreaField
        label="New hook"
        name="text"
        rows={2}
        placeholder="The first line of a video, as it is spoken or shown."
        error={empty ? "Write the hook first." : undefined}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      {action.error && <Alert tone="danger">{action.error}</Alert>}
      <div>
        <Button type="submit" busy={action.busy === "add"}>
          Add hook
        </Button>
      </div>
    </form>
  );
}

/** The hooks of one format with their numbers, and the hook research agent that finds more. */
export function FormatHooks({ formatId }: FormatIds) {
  const {
    data: hooks,
    error,
    mutate,
  } = useSWR(keys.hooks(formatId), () => hooksApi.list(formatId));
  // The numbers are an extra: the list works without them.
  const { data: metrics } = useSWR(keys.formatMetrics(formatId), () =>
    formatsApi.metrics(formatId),
  );
  const rankings = new Map(metrics?.hooks.map((row) => [row.hook_id, row]));

  const onTurnComplete = useCallback(
    (turn: TurnSummary) => {
      if (turn.tools.length > 0) void mutate();
    },
    [mutate],
  );

  return (
    <ChatLayout
      chat={
        <AgentChat
          role="hook_research"
          scope={{ formatId }}
          title="Hook research agent"
          description="Finds opening lines that work for this format and adds them to the list."
          placeholder="Ask for more hooks, or say what kind you want…"
          emptyState={<p>Ask the agent to find hooks for this format. It saves them here.</p>}
          suggestions={["Find ten new hooks for this format.", "Which hooks are worn out?"]}
          onTurnComplete={onTurnComplete}
          className={chatPanelClass}
        />
      }
    >
      <Section
        title="Hooks"
        description={
          hooks
            ? `${hooks.filter((hook) => hook.status === "active").length} active of ${hooks.length}. Each video uses one active hook.`
            : undefined
        }
        bodyClassName="p-0"
      >
        {error && !hooks && (
          <Alert tone="danger" className="m-4">
            {error instanceof Error ? error.message : "The hooks could not be loaded."}
          </Alert>
        )}
        {!hooks && !error && <Spinner label="Loading hooks" className="p-4" />}
        {hooks?.length === 0 && (
          <EmptyState title="No hooks yet" className="m-4">
            Add one below, or ask the hook research agent.
          </EmptyState>
        )}
        {hooks && hooks.length > 0 && (
          <Table
            label="Hooks"
            head={
              <>
                <Th>Hook</Th>
                <Th>Source</Th>
                <Th>Status</Th>
                <Th numeric>Times used</Th>
                <Th numeric title="Published videos with numbers">
                  Videos measured
                </Th>
                <Th numeric>Views per video</Th>
                <Th />
              </>
            }
          >
            {hooks.map((hook) => (
              <HookRow
                key={hook.id}
                hook={hook}
                ranking={rankings.get(hook.id)}
                onChanged={() => mutate()}
              />
            ))}
          </Table>
        )}
        <AddHookForm formatId={formatId} onAdded={() => mutate()} />
      </Section>
    </ChatLayout>
  );
}
