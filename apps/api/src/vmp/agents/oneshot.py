"""Runs an agent once to completion, outside any chat (production, review, fixes)."""

from vmp.agents.chat import TurnResult
from vmp.agents.runner import AgentRequest, AgentRunner


async def run_request(runner: AgentRunner, request: AgentRequest) -> TurnResult:
    """Run the request and collect what the agent said and which tools it called.

    Never raises: a failure is returned as `is_error` with the error text.
    """
    result = TurnResult()
    texts: list[str] = []
    try:
        async for event in runner.run(request):
            if event.type == "text":
                texts.append(event.text)
            elif event.type == "tool_use":
                result.tool_calls.append({"tool": event.tool, "input": event.input})
            elif event.type == "tool_result":
                for call in reversed(result.tool_calls):
                    if call["tool"] == event.tool and "is_error" not in call:
                        call["is_error"] = event.is_error
                        call["result"] = event.text
                        break
            elif event.type == "error":
                result.is_error = True
                result.error = event.text
    except Exception as exc:
        result.is_error = True
        result.error = f"{type(exc).__name__}: {exc}"
    result.text = "\n\n".join(texts)
    return result
