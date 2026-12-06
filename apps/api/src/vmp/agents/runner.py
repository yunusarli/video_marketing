"""The boundary around the Claude Agent SDK (ADR-0013).

Features build an `AgentRequest` and iterate `AgentRunner.run(request)`. The real runner
talks to the SDK; tests use a scripted fake. Agents return structured results by calling
tools, which are plain async functions.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from vmp.settings import get_settings

MCP_SERVER = "vmp"
PATH_TOOLS = {"Read", "Write", "Edit", "NotebookEdit", "Glob", "Grep"}


class ToolError(Exception):
    """Raised by a tool handler to tell the agent what was wrong with its call."""


@dataclass
class ToolSpec:
    name: str
    description: str
    schema: dict[str, Any]  # JSON Schema of the arguments
    handler: Callable[[dict[str, Any]], Awaitable[str]]


@dataclass
class AgentRequest:
    role: str
    prompt: str
    system_prompt: str
    builtin_tools: list[str] = field(default_factory=list)
    tools: list[ToolSpec] = field(default_factory=list)
    cwd: Path | None = None
    # Folders the agent's file tools may touch.
    allowed_roots: list[Path] = field(default_factory=list)
    # Folders the agent may read but never change (the app's repository, ADR-0017).
    read_only_roots: list[Path] = field(default_factory=list)
    resume: str | None = None
    max_turns: int | None = None


@dataclass
class AgentEvent:
    # session, text, tool_use, tool_result, error, done
    type: str
    text: str = ""
    session_id: str = ""
    tool: str = ""
    input: dict[str, Any] = field(default_factory=dict)
    is_error: bool = False
    error_kind: str = ""

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.type}
        if self.text:
            data["text"] = self.text
        if self.session_id:
            data["session_id"] = self.session_id
        if self.tool:
            data["tool"] = self.tool
        if self.input:
            data["input"] = self.input
        if self.is_error:
            data["is_error"] = True
        if self.error_kind:
            data["error_kind"] = self.error_kind
        return data


class AgentRunner(Protocol):
    def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]: ...


async def run_tool(request: AgentRequest, name: str, args: dict[str, Any]) -> tuple[bool, str]:
    """Run one of the request's tools. Returns (is_error, text) and never raises."""
    spec = next((t for t in request.tools if t.name == name), None)
    if spec is None:
        return True, f"Unknown tool: {name}"
    missing = [key for key in spec.schema.get("required", []) if key not in args]
    if missing:
        return True, f"Missing required argument(s): {', '.join(missing)}"
    try:
        return False, await spec.handler(args)
    except ToolError as exc:
        return True, str(exc)
    except Exception as exc:  # the agent gets the error and can correct itself
        return True, f"{type(exc).__name__}: {exc}"


READ_TOOLS = {"Read", "Glob", "Grep"}


def _inside(path: Path, roots: list[Path]) -> bool:
    for root in roots:
        root = root.resolve()
        if path == root or root in path.parents:
            return True
    return False


def check_tool_path(
    tool: str,
    tool_input: dict[str, Any],
    roots: list[Path],
    cwd: Path | None = None,
    read_only: list[Path] | None = None,
) -> str | None:
    """Return why a file tool call must be denied, or None when it stays inside `roots`.

    Inside a `read_only` folder the reading tools are allowed and the writing ones are not.
    """
    if tool not in PATH_TOOLS:
        return None
    # A file pattern must not climb out of, or start outside, the folder it is applied to.
    patterns = [tool_input.get("glob")] if tool == "Grep" else []
    if tool == "Glob":
        patterns.append(tool_input.get("pattern"))
    for pattern in patterns:
        if not isinstance(pattern, str) or not pattern:
            continue
        normal = pattern.replace("\\", "/")
        if ".." in normal.split("/") or normal.startswith(("/", "~")) or ":" in normal[:3]:
            return f"{tool} patterns must stay inside this agent's workspace folder"
    raw = tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path")
    if not raw:
        if tool in {"Glob", "Grep"} and cwd is not None:
            raw = str(cwd)
        else:
            return None
    path = Path(raw)
    if not path.is_absolute():
        path = (cwd or Path.cwd()) / path
    resolved = path.resolve()
    if _inside(resolved, read_only or []):
        if tool in READ_TOOLS:
            return None
        return (
            f"{tool} is not allowed at {raw}: the app's repository is read-only. Copy the "
            "file into your own folder with copy_repo_file and change the copy."
        )
    if _inside(resolved, roots):
        return None
    reason = f"{tool} is only allowed inside this agent's workspace folder, not at {raw}"
    if read_only and tool in READ_TOOLS:
        reason += f". The app's repository copy is at {read_only[0]}: give a path inside it."
    return reason


class NotConfiguredRunner:
    """Used when no Claude credentials are set: every run reports that, clearly."""

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        message = (
            "Claude is not configured. Set CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`) "
            "or ANTHROPIC_API_KEY in .env."
        )
        yield AgentEvent("error", text=message, error_kind="not_configured")
        yield AgentEvent("done", is_error=True, text=message)


class SdkAgentRunner:
    """Runs agents with the Claude Agent SDK."""

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        from claude_agent_sdk import (
            AssistantMessage,
            ClaudeAgentOptions,
            ClaudeSDKClient,
            HookMatcher,
            ResultMessage,
            SystemMessage,
            TextBlock,
            ToolResultBlock,
            ToolUseBlock,
            UserMessage,
            create_sdk_mcp_server,
            tool,
        )

        settings = get_settings()

        def make_tool(spec: ToolSpec):
            @tool(spec.name, spec.description, spec.schema)
            async def call(args: dict[str, Any]) -> dict[str, Any]:
                is_error, text = await run_tool(request, spec.name, args)
                return {"content": [{"type": "text", "text": text}], "is_error": is_error}

            return call

        async def confine(input_data: Any, tool_use_id: Any, context: Any) -> Any:
            reason = check_tool_path(
                input_data.get("tool_name", ""),
                input_data.get("tool_input", {}) or {},
                request.allowed_roots,
                request.cwd,
                request.read_only_roots,
            )
            if reason is None:
                return {}
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }

        mcp_servers: dict[str, Any] = {}
        allowed = list(request.builtin_tools)
        if request.tools:
            mcp_servers[MCP_SERVER] = create_sdk_mcp_server(
                name=MCP_SERVER, version="1.0.0", tools=[make_tool(t) for t in request.tools]
            )
            allowed += [f"mcp__{MCP_SERVER}__{t.name}" for t in request.tools]

        env = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", **settings.claude_env()}
        extra: dict[str, Any] = {"model": settings.claude_model} if settings.claude_model else {}
        options = ClaudeAgentOptions(
            system_prompt=request.system_prompt,
            tools=list(request.builtin_tools),
            allowed_tools=allowed,
            permission_mode="dontAsk",
            cwd=str(request.cwd) if request.cwd else None,
            max_turns=request.max_turns or settings.agent_max_turns,
            mcp_servers=mcp_servers,
            setting_sources=[],
            env=env,
            resume=request.resume,
            max_buffer_size=64 * 1024 * 1024,
            hooks={
                "PreToolUse": [HookMatcher(matcher="|".join(sorted(PATH_TOOLS)), hooks=[confine])]
            },
            **extra,
        )

        prefix = f"mcp__{MCP_SERVER}__"
        tool_names: dict[str, str] = {}
        session_id = ""
        finished = False
        try:
            async with ClaudeSDKClient(options=options) as client:
                await client.query(request.prompt)
                async for message in client.receive_response():
                    if isinstance(message, SystemMessage):
                        sid = (message.data or {}).get("session_id")
                        if message.subtype == "init" and sid:
                            session_id = sid
                            yield AgentEvent("session", session_id=sid)
                    elif isinstance(message, AssistantMessage):
                        for block in message.content:
                            if isinstance(block, TextBlock) and block.text:
                                yield AgentEvent("text", text=block.text)
                            elif isinstance(block, ToolUseBlock):
                                name = block.name.removeprefix(prefix)
                                tool_names[block.id] = name
                                yield AgentEvent("tool_use", tool=name, input=block.input or {})
                        error = getattr(message, "error", None)
                        if error:
                            yield AgentEvent(
                                "error", text=f"Claude API error: {error}", error_kind=str(error)
                            )
                    elif isinstance(message, UserMessage) and isinstance(message.content, list):
                        for block in message.content:
                            if isinstance(block, ToolResultBlock):
                                yield AgentEvent(
                                    "tool_result",
                                    tool=tool_names.get(block.tool_use_id, ""),
                                    is_error=bool(block.is_error),
                                    text=_result_text(block.content)[:2000],
                                )
                    elif isinstance(message, ResultMessage):
                        finished = True
                        session_id = message.session_id or session_id
                        text = message.result or ""
                        if message.is_error:
                            yield AgentEvent(
                                "error",
                                text=text or f"Agent run ended with {message.subtype}",
                                error_kind=_error_kind(text, message.subtype),
                            )
                        yield AgentEvent(
                            "done", session_id=session_id, is_error=message.is_error, text=text
                        )
        except Exception as exc:
            text = f"{type(exc).__name__}: {exc}"
            stderr = getattr(exc, "stderr", None)
            if stderr:
                text += f"\n{stderr}"
            yield AgentEvent("error", text=text, error_kind=_error_kind(text, "exception"))
            finished = False
        if not finished:
            yield AgentEvent("done", session_id=session_id, is_error=True)


def _result_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, dict):
                parts.append(f"[{item.get('type', 'content')}]")
        return "\n".join(parts)
    return "" if content is None else str(content)


def _error_kind(text: str, fallback: str) -> str:
    if "No conversation found" in text:
        return "session_not_found"
    return fallback


@lru_cache
def get_default_runner() -> AgentRunner:
    settings = get_settings()
    if settings.claude_configured:
        return SdkAgentRunner()
    return NotConfiguredRunner()
