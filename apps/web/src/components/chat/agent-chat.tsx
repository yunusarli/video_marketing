"use client";

/**
 * A chat with one agent, for one scope. Generic on purpose: the same component serves every
 * agent role (intake, competitor, format research, hook research, video, analytics).
 *
 *   <AgentChat role="intake" scope={{ projectId }} onTurnComplete={refreshProject} />
 *   <AgentChat role="format_research" scope={{ profileId }} />
 *   <AgentChat role="video" scope={{ formatId }} />
 *
 * The chat is opened (or created) with POST /api/chats, history is shown, and each message is
 * sent with a streaming POST whose server-sent events are rendered as they arrive.
 */
import {
  ArrowUp,
  Check,
  ChevronRight,
  CircleAlert,
  Info,
  LoaderCircle,
  RotateCw,
  TriangleAlert,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useReducer,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactNode,
} from "react";

import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/feedback";
import { ApiError, chatsApi } from "@/lib/api";
import { readSseStream } from "@/lib/sse";
import { cn } from "@/lib/utils";

import {
  accumulateTurn,
  chatReducer,
  emptyTurn,
  initialChatState,
  type ChatItem,
  type TurnSummary,
} from "./chat-state";
import { Markdown } from "./markdown";
import { describeTool, type ToolLabels } from "./tool-labels";

/** What the chat is about. Give the id the agent's level needs; the API derives the rest. */
export interface AgentChatScope {
  projectId?: string;
  profileId?: string;
  formatId?: string;
}

export interface AgentChatProps {
  /** Agent role as the API names it: "intake", "competitor", "format_research", ... */
  role: string;
  scope: AgentChatScope;
  /** Heading of the panel, for example "Intake agent". */
  title?: string;
  /** One line under the heading saying what this agent does. */
  description?: string;
  placeholder?: string;
  /** Shown in place of the messages while the chat is empty. */
  emptyState?: ReactNode;
  /** One-click first messages, shown while the chat is empty. */
  suggestions?: string[];
  /** Extra or replacement wording for tool rows. */
  toolLabels?: ToolLabels;
  /**
   * Called when a turn has ended, successfully or not. `turn.tools` lists the tools the agent
   * called, so the page can reload the data those tools write.
   */
  onTurnComplete?: (turn: TurnSummary) => void;
  className?: string;
}

/** How close to the bottom (px) the reader must be for new content to keep scrolling into view. */
const STICK_DISTANCE = 96;

export function AgentChat({
  role,
  scope,
  title = "Agent",
  description,
  placeholder = "Write a message…",
  emptyState,
  suggestions = [],
  toolLabels,
  onTurnComplete,
  className,
}: AgentChatProps) {
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const [draft, setDraft] = useState("");
  const [attempt, setAttempt] = useState(0);
  const headingId = useId();
  const inputId = useId();
  const hintId = useId();

  const logRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const stickRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);
  const onTurnCompleteRef = useRef(onTurnComplete);
  useEffect(() => {
    onTurnCompleteRef.current = onTurnComplete;
  }, [onTurnComplete]);

  const { projectId, profileId, formatId } = scope;

  // Open the chat for this role and scope; reopen when either changes.
  useEffect(() => {
    let current = true;
    dispatch({ type: "reset" });
    chatsApi
      .open({
        role,
        project_id: projectId ?? null,
        profile_id: profileId ?? null,
        format_id: formatId ?? null,
      })
      .then(
        (chat) => current && dispatch({ type: "opened", chat }),
        (error: unknown) =>
          current &&
          dispatch({
            type: "openFailed",
            message: error instanceof ApiError ? error.message : "The chat could not be opened.",
          }),
      );
    return () => {
      current = false;
      abortRef.current?.abort();
    };
  }, [role, projectId, profileId, formatId, attempt]);

  // Keep the newest content in view unless the reader has scrolled up.
  useLayoutEffect(() => {
    const log = logRef.current;
    if (log && stickRef.current) log.scrollTop = log.scrollHeight;
  }, [state.items, state.status]);

  const onScroll = useCallback(() => {
    const log = logRef.current;
    if (!log) return;
    stickRef.current = log.scrollHeight - log.scrollTop - log.clientHeight < STICK_DISTANCE;
  }, []);

  // Grow the input with its content, up to a limit set in CSS.
  useLayoutEffect(() => {
    const input = inputRef.current;
    if (!input) return;
    input.style.height = "auto";
    input.style.height = `${input.scrollHeight + 2}px`;
  }, [draft]);

  const chatId = state.chatId;
  const ready = state.status === "ready";

  const send = useCallback(
    async (raw: string) => {
      const text = raw.trim();
      if (!text || !chatId || !ready) return;
      const abort = new AbortController();
      abortRef.current = abort;
      stickRef.current = true;
      setDraft("");
      dispatch({ type: "turnStarted", text });

      let turn = emptyTurn;
      let error: string | undefined;
      try {
        const body = await chatsApi.send(chatId, text, abort.signal);
        for await (const event of readSseStream(body)) {
          turn = accumulateTurn(turn, event);
          dispatch({ type: "event", event });
        }
      } catch (cause) {
        if (abort.signal.aborted) return; // the page was left; the server finishes the turn
        turn = { ...turn, failed: true };
        error =
          cause instanceof ApiError
            ? cause.message
            : "The connection was lost before the reply finished. The agent may still be working; reopen this page to see its answer.";
      }
      dispatch({ type: "turnEnded", error });
      onTurnCompleteRef.current?.(turn);
    },
    [chatId, ready],
  );

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter is a new line. Enter that confirms an IME composition is left alone.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    void send(draft);
  }

  const streaming = state.status === "streaming";
  const empty = ready && state.items.length === 0;

  return (
    <section
      aria-labelledby={headingId}
      className={cn(
        "flex min-h-0 flex-col overflow-hidden rounded-lg border border-line bg-surface shadow-card",
        className,
      )}
    >
      <header className="flex min-h-11 items-center justify-between gap-3 border-b border-line px-4 py-2">
        <div className="min-w-0">
          <h2 id={headingId} className="text-sm font-semibold text-ink">
            {title}
          </h2>
          {description && <p className="truncate text-xs text-ink-3">{description}</p>}
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 text-xs",
            streaming ? "text-accent-ink" : "text-ink-3",
          )}
        >
          <span
            aria-hidden
            className={cn(
              "size-1.5 rounded-full",
              streaming ? "animate-pulse bg-accent" : ready ? "bg-success" : "bg-line-strong",
            )}
          />
          {streaming
            ? "Working"
            : ready
              ? "Ready"
              : state.status === "failed"
                ? "Offline"
                : "Opening"}
        </span>
      </header>

      <div
        ref={logRef}
        onScroll={onScroll}
        role="log"
        aria-label={`Conversation with ${title}`}
        aria-live="polite"
        aria-busy={streaming}
        tabIndex={0}
        className="min-h-48 flex-1 overflow-y-auto px-4 py-4"
      >
        {state.status === "loading" && <Spinner label="Opening the chat" />}

        {state.status === "failed" && (
          <div role="alert" className="flex flex-col items-start gap-2 text-sm">
            <p className="flex items-center gap-2 font-medium text-danger">
              <CircleAlert aria-hidden className="size-4" />
              The chat could not be opened
            </p>
            <p className="text-ink-2">{state.loadError}</p>
            <Button size="sm" onClick={() => setAttempt((n) => n + 1)}>
              <RotateCw aria-hidden className="size-3.5" />
              Try again
            </Button>
          </div>
        )}

        {empty && (
          <div className="flex h-full flex-col items-start justify-end gap-3">
            <div className="text-sm text-ink-3">
              {emptyState ?? <p>No messages yet. Write the first one below.</p>}
            </div>
            {suggestions.length > 0 && (
              <ul className="flex flex-wrap gap-2" aria-label="Suggested messages">
                {suggestions.map((suggestion) => (
                  <li key={suggestion}>
                    <button
                      type="button"
                      onClick={() => void send(suggestion)}
                      className="rounded-full border border-line-strong px-3 py-1 text-left text-xs text-ink-2 hover:bg-subtle hover:text-ink"
                    >
                      {suggestion}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {state.items.length > 0 && (
          <ol className="flex flex-col gap-3">
            {state.items.map((item) => (
              <li key={item.id}>
                <ChatItemView item={item} toolLabels={toolLabels} />
              </li>
            ))}
          </ol>
        )}

        {state.busyElsewhere && ready && (
          <div className="mt-3 flex items-center gap-2 rounded-md bg-subtle px-3 py-2 text-xs text-ink-2">
            <Info aria-hidden className="size-3.5 shrink-0" />
            <span className="flex-1">
              This agent is still working on an earlier request. Its reply appears here once it is
              stored.
            </span>
            <Button size="sm" variant="ghost" onClick={() => setAttempt((n) => n + 1)}>
              Refresh
            </Button>
          </div>
        )}

        {streaming && (
          <p className="mt-3 flex items-center gap-2 text-xs text-ink-3">
            <span aria-hidden className="flex gap-1">
              {[0, 1, 2].map((dot) => (
                <span
                  key={dot}
                  className="size-1.5 rounded-full bg-ink-3"
                  style={{ animation: `chat-dot 1.2s ${dot * 0.15}s infinite ease-in-out` }}
                />
              ))}
            </span>
            {title} is working…
          </p>
        )}
      </div>

      <form
        className="border-t border-line p-3"
        onSubmit={(event) => {
          event.preventDefault();
          void send(draft);
        }}
      >
        <label htmlFor={inputId} className="sr-only">
          Message to {title}
        </label>
        <div className="flex items-end gap-2 rounded-md border border-line-strong bg-surface py-1.5 pr-1.5 pl-3 focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/25">
          <textarea
            id={inputId}
            ref={inputRef}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            placeholder={placeholder}
            aria-describedby={hintId}
            disabled={state.status === "loading" || state.status === "failed"}
            className="max-h-48 min-h-7 flex-1 resize-none bg-transparent py-1 text-sm leading-5 text-ink outline-none placeholder:text-ink-3 disabled:cursor-not-allowed"
          />
          <Button
            type="submit"
            variant="primary"
            size="sm"
            className="size-7 px-0"
            disabled={!ready || draft.trim() === ""}
            aria-label={streaming ? "Wait for the reply before sending" : "Send message"}
          >
            {streaming ? (
              <LoaderCircle aria-hidden className="size-4 animate-spin" />
            ) : (
              <ArrowUp aria-hidden className="size-4" />
            )}
          </Button>
        </div>
        <p id={hintId} className="mt-1.5 text-2xs text-ink-3">
          Enter to send · Shift+Enter for a new line
        </p>
      </form>
    </section>
  );
}

function ChatItemView({ item, toolLabels }: { item: ChatItem; toolLabels?: ToolLabels }) {
  switch (item.kind) {
    case "user":
      return (
        <div className="flex justify-end">
          <div className="max-w-[85%] rounded-lg rounded-br-sm bg-accent-soft px-3 py-2 text-sm break-words whitespace-pre-wrap text-ink">
            <span className="sr-only">You: </span>
            {item.text}
          </div>
        </div>
      );
    case "assistant":
      return (
        <div className="max-w-[92%] text-sm text-ink">
          <span className="sr-only">Agent: </span>
          <Markdown>{item.text}</Markdown>
        </div>
      );
    case "tool":
      return <ToolRow item={item} toolLabels={toolLabels} />;
    case "notice":
      return (
        <p
          data-kind="notice"
          className="flex items-start gap-2 rounded-md bg-subtle px-3 py-2 text-xs text-ink-2"
        >
          <Info aria-hidden className="mt-px size-3.5 shrink-0" />
          <span>{item.text}</span>
        </p>
      );
    case "error":
      return (
        <div
          role="alert"
          data-kind="error"
          className="flex items-start gap-2 rounded-md border border-danger/30 bg-danger-soft px-3 py-2 text-sm"
        >
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-danger" />
          <div className="min-w-0">
            <p className="font-medium text-danger">The agent could not finish</p>
            <p className="break-words whitespace-pre-wrap text-ink">{item.text}</p>
          </div>
        </div>
      );
  }
}

function ToolRow({
  item,
  toolLabels,
}: {
  item: Extract<ChatItem, { kind: "tool" }>;
  toolLabels?: ToolLabels;
}) {
  const { label, detail, problem } = describeTool(item.tool, item.status, item.input, toolLabels);
  const hasInput = Object.keys(item.input).length > 0;
  return (
    <details data-kind="tool" className="group rounded-md border border-line text-xs">
      <summary className="flex list-none items-center gap-2 rounded-md px-2.5 py-1.5 text-ink-2 hover:bg-subtle [&::-webkit-details-marker]:hidden">
        <ChevronRight
          aria-hidden
          className="size-3.5 shrink-0 text-ink-3 transition-transform group-open:rotate-90"
        />
        {item.status === "running" && (
          <LoaderCircle aria-hidden className="size-3.5 shrink-0 animate-spin text-accent" />
        )}
        {item.status === "done" && <Check aria-hidden className="size-3.5 shrink-0 text-success" />}
        {(item.status === "error" || item.status === "interrupted") && (
          <CircleAlert aria-hidden className="size-3.5 shrink-0 text-danger" />
        )}
        <span className="shrink-0 font-medium text-ink">
          {label}
          {item.status === "running" && "…"}
        </span>
        {detail && <span className="min-w-0 truncate text-ink-3">{detail}</span>}
        {problem && <span className="ml-auto shrink-0 font-medium text-danger">{problem}</span>}
      </summary>
      <div className="flex flex-col gap-2 border-t border-line px-2.5 py-2">
        <ToolBlock title="Tool">{item.tool || "unknown"}</ToolBlock>
        {hasInput && <ToolBlock title="Input">{JSON.stringify(item.input, null, 2)}</ToolBlock>}
        {item.result && <ToolBlock title="Result">{item.result}</ToolBlock>}
        {item.status === "interrupted" && (
          <p className="text-ink-3">The reply ended before this call reported a result.</p>
        )}
      </div>
    </details>
  );
}

function ToolBlock({ title, children }: { title: string; children: string }) {
  return (
    <div>
      <p className="mb-0.5 text-2xs font-medium tracking-wide text-ink-3 uppercase">{title}</p>
      <pre className="max-h-56 overflow-auto rounded bg-subtle px-2 py-1.5 font-mono text-xs break-words whitespace-pre-wrap text-ink-2">
        {children}
      </pre>
    </div>
  );
}
