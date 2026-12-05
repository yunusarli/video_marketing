"""Fakes for the external boundaries: the Claude agent, ElevenLabs, upload-post, the renderer."""

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Any

from vmp.agents.runner import AgentEvent, AgentRequest, run_tool


@dataclass
class Say:
    text: str


@dataclass
class Call:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class Fail:
    message: str = "boom"
    kind: str = "error"


Step = Say | Call | Fail
Script = list[Step] | Callable[[AgentRequest], list[Step]]


class FakeAgentRunner:
    """Plays a script for each run. A script is a list of steps, or a function of the request.

    Scripts are matched by role: `runner.on("intake", [...])`. Several scripts for a role
    are played in order; the last one repeats.
    """

    def __init__(self) -> None:
        self.scripts: dict[str, list[Script]] = {}
        self.requests: list[AgentRequest] = []
        self.tool_results: list[tuple[str, bool, str]] = []
        self._session_counter = 0

    def on(self, role: str, *scripts: Script) -> "FakeAgentRunner":
        self.scripts.setdefault(role, []).extend(scripts)
        return self

    def requests_for(self, role: str) -> list[AgentRequest]:
        return [r for r in self.requests if r.role == role]

    async def run(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        self.requests.append(request)
        queue = self.scripts.get(request.role, [])
        script: Script = (queue.pop(0) if len(queue) > 1 else queue[0]) if queue else []
        steps = script(request) if callable(script) else script
        if request.resume:
            session_id = request.resume
        else:
            self._session_counter += 1
            session_id = f"fake-session-{self._session_counter}"
        yield AgentEvent("session", session_id=session_id)
        texts: list[str] = []
        for step in steps:
            if isinstance(step, Say):
                texts.append(step.text)
                yield AgentEvent("text", text=step.text)
            elif isinstance(step, Call):
                yield AgentEvent("tool_use", tool=step.tool, input=step.args)
                is_error, text = await run_tool(request, step.tool, step.args)
                self.tool_results.append((step.tool, is_error, text))
                yield AgentEvent("tool_result", tool=step.tool, is_error=is_error, text=text)
            elif isinstance(step, Fail):
                yield AgentEvent("error", text=step.message, error_kind=step.kind)
                yield AgentEvent("done", session_id=session_id, is_error=True, text=step.message)
                return
        yield AgentEvent("done", session_id=session_id, is_error=False, text="\n".join(texts))
