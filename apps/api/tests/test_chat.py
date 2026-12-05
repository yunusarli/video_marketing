import json

import pytest

from tests.fakes import Call, Fail, FakeAgentRunner, Say
from vmp import models as m
from vmp.agents import chat

pytestmark = pytest.mark.anyio


async def collect(aiter):
    return [e async for e in aiter]


async def test_a_message_is_stored_answered_and_the_session_remembered(db, project):
    runner = FakeAgentRunner().on("intake", [Say("Tell me about the app.")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    events = await collect(chat.send(session.id, "Hi", runner))

    assert [e["type"] for e in events] == ["session", "text", "done"]
    db.expire_all()
    messages = chat.list_messages(db, session.id)
    assert [(x.role, x.content) for x in messages] == [
        ("user", "Hi"),
        ("assistant", "Tell me about the app."),
    ]
    assert db.get(m.AgentSession, session.id).sdk_session_id == "fake-session-1"
    assert db.get(m.AgentSession, session.id).status == "idle"


async def test_a_later_message_resumes_the_same_agent_session(db, project):
    runner = FakeAgentRunner().on("intake", [Say("One")], [Say("Two")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    await collect(chat.send(session.id, "first", runner))
    await collect(chat.send(session.id, "second", runner))

    assert runner.requests[0].resume is None
    assert runner.requests[1].resume == "fake-session-1"


async def test_get_or_create_returns_the_same_session_for_the_same_scope(db, project):
    other = m.Project(workspace_id=project.workspace_id, name="Other app")
    db.add(other)
    db.flush()
    a = chat.get_or_create_session(db, "intake", project_id=project.id)
    b = chat.get_or_create_session(db, "intake", project_id=project.id)
    c = chat.get_or_create_session(db, "intake", project_id=other.id)
    assert a.id == b.id
    assert a.id != c.id


async def test_the_intake_agent_saves_the_structured_profile(db, project):
    profile = {
        "summary": "AI dating coach",
        "audience": "Singles 20-35",
        "features": ["Chat tips", "Profile review"],
        "brand": {"colors": ["#ff3366"], "tone": "playful"},
    }
    runner = FakeAgentRunner().on(
        "intake", [Call("save_project_profile", {"profile": profile}), Say("Saved.")]
    )
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    await collect(chat.send(session.id, "Here is the app", runner))

    db.expire_all()
    saved = db.get(m.Project, project.id).profile
    assert saved["summary"] == "AI dating coach"
    assert saved["brand"]["colors"] == ["#ff3366"]
    stored = chat.list_messages(db, session.id)[-1]
    assert stored.events[0]["tool"] == "save_project_profile"


async def test_an_agent_failure_is_reported_and_notified_without_raising(db, project):
    runner = FakeAgentRunner().on("intake", [Fail("Invalid API key", kind="authentication_failed")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    events = await collect(chat.send(session.id, "Hi", runner))

    assert any(e["type"] == "error" for e in events)
    db.expire_all()
    assert db.get(m.AgentSession, session.id).status == "idle"
    notice = db.query(m.Notification).one()
    assert notice.severity == "error"
    assert "Invalid API key" in notice.body
    last = chat.list_messages(db, session.id)[-1]
    assert last.role == "system"


async def test_a_runner_that_crashes_is_reported_not_raised(db, project):
    class Crashing:
        async def run(self, request):
            raise RuntimeError("process died")
            yield  # pragma: no cover

    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()
    events = await collect(chat.send(session.id, "Hi", Crashing()))
    assert events[-1]["type"] == "error"
    assert "process died" in events[-1]["text"]


async def test_a_lost_agent_session_starts_a_new_one(db, project):
    runner = FakeAgentRunner().on(
        "intake",
        [Say("One")],
        [Fail("No conversation found with session ID", kind="session_not_found")],
        [Say("Fresh start")],
    )
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()
    await collect(chat.send(session.id, "first", runner))

    events = await collect(chat.send(session.id, "second", runner))

    assert runner.requests[1].resume == "fake-session-1"
    assert runner.requests[2].resume is None
    texts = [e["text"] for e in events if e["type"] == "text"]
    assert texts == ["Fresh start"]
    assert any(e["type"] == "notice" for e in events)


async def test_the_request_carries_project_context(db, project):
    runner = FakeAgentRunner().on("intake", [Say("ok")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()
    await collect(chat.send(session.id, "Hi", runner))
    request = runner.requests[0]
    assert "Amora" in request.system_prompt
    assert "save_project_profile" in [t.name for t in request.tools]
    assert "WebFetch" in request.builtin_tools


def test_chat_endpoint_streams_events_and_lists_messages(client, app, project):
    from vmp.api.chats import get_runner

    runner = FakeAgentRunner().on("intake", [Say("Hello owner")])
    app.dependency_overrides[get_runner] = lambda: runner

    opened = client.post("/api/chats", json={"role": "intake", "project_id": str(project.id)})
    assert opened.status_code == 200, opened.text
    session_id = opened.json()["id"]

    with client.stream(
        "POST", f"/api/chats/{session_id}/messages", json={"text": "Hi"}
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    events = [json.loads(line[6:]) for line in lines]
    assert [e["type"] for e in events] == ["session", "text", "done"]

    history = client.get(f"/api/chats/{session_id}").json()
    assert [x["content"] for x in history["messages"]] == ["Hi", "Hello owner"]


def test_chat_endpoint_refuses_an_unknown_role(client, project):
    r = client.post("/api/chats", json={"role": "wizard", "project_id": str(project.id)})
    assert r.status_code == 422


def test_chat_without_claude_credentials_says_so(client, project):
    opened = client.post("/api/chats", json={"role": "intake", "project_id": str(project.id)})
    session_id = opened.json()["id"]
    with client.stream(
        "POST", f"/api/chats/{session_id}/messages", json={"text": "Hi"}
    ) as response:
        body = "".join(response.iter_text())
    assert "not configured" in body


async def test_messages_saved_in_the_same_instant_keep_their_order(db, project, monkeypatch):
    from datetime import UTC, datetime

    instant = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(m, "now", lambda: instant)
    monkeypatch.setattr(m.Message.__table__.c.created_at.default, "arg", lambda context: instant)
    runner = FakeAgentRunner().on("intake", [Say("Answer")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    for number in range(6):
        await collect(chat.send(session.id, f"Question {number}", runner))

    db.expire_all()
    roles = [x.role for x in chat.list_messages(db, session.id)]
    assert roles == ["user", "assistant"] * 6
