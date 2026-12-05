from pathlib import Path

import pytest

from tests.fakes import Call, FakeAgentRunner, Say
from vmp.agents.runner import AgentRequest, ToolSpec, check_tool_path, run_tool

pytestmark = pytest.mark.anyio


def spec(handler, name="echo") -> ToolSpec:
    return ToolSpec(
        name=name,
        description="Echo",
        schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
        handler=handler,
    )


async def test_run_tool_returns_the_handlers_text():
    async def echo(args):
        return f"got {args['text']}"

    request = AgentRequest(role="r", prompt="p", system_prompt="s", tools=[spec(echo)])
    assert await run_tool(request, "echo", {"text": "hi"}) == (False, "got hi")


async def test_run_tool_reports_missing_required_arguments():
    async def echo(args):
        return "never"

    request = AgentRequest(role="r", prompt="p", system_prompt="s", tools=[spec(echo)])
    is_error, text = await run_tool(request, "echo", {})
    assert is_error
    assert "text" in text


async def test_run_tool_turns_an_exception_into_an_error_result():
    async def broken(args):
        raise ValueError("bad value")

    request = AgentRequest(role="r", prompt="p", system_prompt="s", tools=[spec(broken)])
    is_error, text = await run_tool(request, "echo", {"text": "x"})
    assert is_error
    assert "bad value" in text


async def test_run_tool_reports_an_unknown_tool():
    request = AgentRequest(role="r", prompt="p", system_prompt="s")
    is_error, text = await run_tool(request, "nope", {})
    assert is_error


async def test_the_fake_runner_plays_a_script_and_calls_tools():
    seen = []

    async def echo(args):
        seen.append(args["text"])
        return "ok"

    runner = FakeAgentRunner().on("r", [Say("Hello"), Call("echo", {"text": "x"}), Say("Done")])
    request = AgentRequest(role="r", prompt="p", system_prompt="s", tools=[spec(echo)])
    events = [e async for e in runner.run(request)]

    assert [e.type for e in events] == [
        "session",
        "text",
        "tool_use",
        "tool_result",
        "text",
        "done",
    ]
    assert seen == ["x"]
    assert events[-1].text == "Hello\nDone"


def test_a_write_inside_the_workspace_is_allowed(tmp_path: Path):
    target = tmp_path / "template" / "index.tsx"
    assert check_tool_path("Write", {"file_path": str(target)}, [tmp_path]) is None


def test_a_write_outside_the_workspace_is_denied(tmp_path: Path):
    outside = tmp_path.parent / "elsewhere.txt"
    reason = check_tool_path("Write", {"file_path": str(outside)}, [tmp_path])
    assert reason is not None


def test_a_path_that_climbs_out_of_the_workspace_is_denied(tmp_path: Path):
    sneaky = tmp_path / "a" / ".." / ".." / "secret.env"
    assert check_tool_path("Read", {"file_path": str(sneaky)}, [tmp_path]) is not None


def test_a_relative_path_is_resolved_against_the_working_folder(tmp_path: Path):
    assert check_tool_path("Edit", {"file_path": "index.tsx"}, [tmp_path], cwd=tmp_path) is None
    assert check_tool_path("Edit", {"file_path": "../x"}, [tmp_path], cwd=tmp_path) is not None


def test_search_tools_are_confined_by_their_path_argument(tmp_path: Path):
    assert check_tool_path("Grep", {"pattern": "x", "path": str(tmp_path.parent)}, [tmp_path])
    assert check_tool_path("Glob", {"pattern": "*.tsx"}, [tmp_path], cwd=tmp_path) is None


def test_tools_without_paths_are_not_checked(tmp_path: Path):
    assert check_tool_path("WebSearch", {"query": "x"}, [tmp_path]) is None
