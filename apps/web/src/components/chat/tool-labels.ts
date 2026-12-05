/**
 * Human wording for the tools agents call, shown as one compact row per call.
 *
 * A tool without an entry still renders, with its name made readable. Add an entry when a new
 * agent tool ships, or pass `toolLabels` to <AgentChat> for wording that only one page needs.
 */
import { humanize } from "@/lib/utils";

import type { ToolStatus } from "./chat-state";

export interface ToolLabel {
  /** While the call runs: "Saving project profile". */
  running: string;
  /** Once it has finished: "Saved project profile". */
  done: string;
  /** Picks a short detail out of the call's input, such as a URL or a title. */
  detail?: (input: Record<string, unknown>) => unknown;
}

export type ToolLabels = Record<string, ToolLabel>;

const field = (name: string) => (input: Record<string, unknown>) => input[name];

export const defaultToolLabels: ToolLabels = {
  // Our own tools (apps/api/src/vmp/agents/tools.py)
  save_project_profile: { running: "Saving project profile", done: "Saved project profile" },
  save_finding: { running: "Saving finding", done: "Saved finding", detail: field("title") },
  list_project_formats: {
    running: "Checking other profiles' formats",
    done: "Checked other profiles' formats",
  },
  propose_format: { running: "Proposing format", done: "Proposed format", detail: field("name") },
  save_hook: { running: "Saving hook", done: "Saved hook", detail: field("text") },
  render_preview: { running: "Rendering preview", done: "Rendered preview" },
  submit_script: { running: "Submitting script", done: "Submitted script" },
  save_template_version: { running: "Saving template version", done: "Saved template version" },
  submit_review: { running: "Submitting review", done: "Submitted review" },
  get_metrics: { running: "Reading metrics", done: "Read metrics" },
  save_weekly_report: { running: "Saving weekly report", done: "Saved weekly report" },
  // Built-in tools of the Claude Agent SDK
  WebFetch: { running: "Reading page", done: "Read page", detail: field("url") },
  WebSearch: { running: "Searching the web", done: "Searched the web", detail: field("query") },
  Read: { running: "Reading file", done: "Read file", detail: field("file_path") },
  Write: { running: "Writing file", done: "Wrote file", detail: field("file_path") },
  Edit: { running: "Editing file", done: "Edited file", detail: field("file_path") },
  Glob: { running: "Looking for files", done: "Looked for files", detail: field("pattern") },
  Grep: { running: "Searching files", done: "Searched files", detail: field("pattern") },
  Bash: { running: "Running command", done: "Ran command", detail: field("description") },
};

export interface ToolDescription {
  label: string;
  detail: string;
  /** "failed" or "interrupted", shown as a tag after the label. */
  problem: string;
}

/** `mcp__vmp__save_hook` → `save_hook`. */
function bareName(tool: string): string {
  const parts = tool.split("__");
  return tool.startsWith("mcp__") && parts.length >= 3 ? parts.slice(2).join("__") : tool;
}

export function describeTool(
  tool: string,
  status: ToolStatus,
  input: Record<string, unknown>,
  overrides: ToolLabels = {},
): ToolDescription {
  const name = bareName(tool);
  const known = overrides[name] ?? defaultToolLabels[name];
  const fallback = humanize(name) || "Tool call";
  const label = status === "done" ? (known?.done ?? fallback) : (known?.running ?? fallback);
  const raw = known?.detail?.(input);
  const detail = typeof raw === "string" ? raw.trim().replace(/\s+/g, " ") : "";
  const problem = status === "error" ? "failed" : status === "interrupted" ? "interrupted" : "";
  return { label, detail, problem };
}
