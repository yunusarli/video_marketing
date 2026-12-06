"""Tests for behavior that a mutation run showed no test was guarding."""

import pytest

from tests.fakes import Call, Fail, FakeAgentRunner, Say
from vmp import models as m
from vmp.agents import chat
from vmp.agents.roles import Scope, build_request
from vmp.agents.runner import run_tool
from vmp.video import agents as video_agents
from vmp.video import pipeline
from vmp.video.review import review_video

pytestmark = pytest.mark.anyio


def add_video(db, fmt, **values):
    video = m.Video(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, **values
    )
    db.add(video)
    db.commit()
    return video


def test_every_third_video_is_varied_but_a_sample_never_is(db, fmt, settings, monkeypatch):
    monkeypatch.setattr(settings, "variation_every", 3)
    videos = [add_video(db, fmt) for _ in range(3)]
    sample = add_video(db, fmt, is_sample=True)

    assert pipeline.should_vary(db, videos[-1]) is True
    assert pipeline.should_vary(db, sample) is False


def test_no_video_is_varied_when_variation_is_switched_off(db, fmt, settings, monkeypatch):
    monkeypatch.setattr(settings, "variation_every", 0)
    video = add_video(db, fmt)
    assert pipeline.should_vary(db, video) is False


async def test_a_rendered_file_that_cannot_be_read_fails_the_review(db, fmt, services, tmp_path):
    video = add_video(db, fmt)
    result = await review_video(video.id, tmp_path, tmp_path / "missing.mp4", 10.0, services)
    assert result.passed is False
    assert result.kind == "technical"
    assert "cannot be read" in result.problems[0]


def test_earlier_videos_are_listed_by_idea_or_else_by_script(db, fmt):
    add_video(db, fmt, idea="The gym story", script="Long script one")
    add_video(db, fmt, idea="", script="Only a script here")
    lines = video_agents.recent_scripts(db, fmt)
    assert sorted(lines) == ["- Only a script here", "- The gym story"]


async def test_the_intake_agent_fills_an_empty_category_but_keeps_a_set_one(db, workspace):
    named = m.Project(workspace_id=workspace.id, name="Amora", category="Dating")
    blank = m.Project(workspace_id=workspace.id, name="Other", category="")
    db.add_all([named, blank])
    db.commit()
    for project in (named, blank):
        request = build_request(db, "intake", Scope(project.id), "hi")
        is_error, text = await run_tool(
            request, "save_project_profile", {"profile": {"category": "Games"}}
        )
        assert not is_error, text
    db.expire_all()
    assert db.get(m.Project, named.id).category == "Dating"
    assert db.get(m.Project, blank.id).category == "Games"


async def test_a_background_turn_matches_each_tool_result_to_its_call(db, project):
    runner = FakeAgentRunner().on(
        "intake",
        [
            Call("save_project_profile", {"profile": {}}),  # refused: empty
            Call("save_project_profile", {"profile": {"audience": "students"}}),
            Say("Done"),
        ],
    )
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    result = await chat.run_turn(session.id, "go", runner)

    assert [c["is_error"] for c in result.tool_calls] == [True, False]
    assert result.called("save_project_profile")


def test_profile_videos_can_be_filtered_by_status(client, db, fmt):
    add_video(db, fmt, status="published")
    add_video(db, fmt, status="skipped")
    url = f"/api/profiles/{fmt.profile_id}/videos"
    assert len(client.get(url).json()) == 2
    only = client.get(url, params={"video_status": "skipped"}).json()
    assert [v["status"] for v in only] == ["skipped"]


def test_a_videos_posts_are_listed_tiktok_first(client, db, fmt):
    video = add_video(db, fmt, status="published")
    for platform in ("instagram", "tiktok"):
        db.add(
            m.Post(
                project_id=fmt.project_id,
                profile_id=fmt.profile_id,
                video_id=video.id,
                platform=platform,
                status="published",
            )
        )
    db.commit()
    body = client.get(f"/api/videos/{video.id}").json()
    assert [p["platform"] for p in body["posts"]] == ["tiktok", "instagram"]


async def test_a_resumed_turn_runs_the_agent_once(db, project):
    runner = FakeAgentRunner().on("intake", [Say("One")], [Say("Two")])
    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()

    await chat.run_turn(session.id, "first", runner)
    await chat.run_turn(session.id, "second", runner)

    assert len(runner.requests) == 2
    assert [x.content for x in chat.list_messages(db, session.id) if x.role == "assistant"] == [
        "One",
        "Two",
    ]


async def test_the_session_id_is_kept_when_only_the_last_event_carries_it(db, project):
    from vmp.agents.runner import AgentEvent

    class LateSessionRunner:
        async def run(self, request):
            yield AgentEvent("text", text="Hello")
            yield AgentEvent("done", session_id="late-session", text="Hello")

    session = chat.get_or_create_session(db, "intake", project_id=project.id)
    db.commit()
    await chat.run_turn(session.id, "hi", LateSessionRunner())
    db.expire_all()
    assert db.get(m.AgentSession, session.id).sdk_session_id == "late-session"


@pytest.mark.parametrize(
    ("script", "expected"),
    [
        ([Fail("rate limited")], "rate limited"),
        ([Say("It looks fine to me.")], "did not submit a review"),
    ],
)
async def test_a_review_that_was_never_submitted_says_why(
    db, fmt, services, tmp_path, script, expected
):
    from tests.fakes import make_test_video
    from vmp.video.review import ReviewUnavailable

    video = add_video(db, fmt)
    out = make_test_video(tmp_path / "out.mp4", seconds=4)
    services.runner.on("reviewer", script)
    with pytest.raises(ReviewUnavailable, match=expected):
        await review_video(video.id, tmp_path, out, 3.8, services)


def test_a_job_cut_off_by_a_restart_is_picked_up_again_within_minutes(db):
    from datetime import timedelta

    from vmp.jobs import queue, scheduler

    queue.enqueue(db, "produce_slot", {})
    db.commit()
    job = queue.claim(db, "worker-before-the-restart")
    job.locked_at = m.now() - timedelta(minutes=6)  # its heartbeat stopped six minutes ago
    db.commit()

    scheduler.tick(db)

    db.expire_all()
    assert db.get(m.Job, job.id).status == "queued"


# --- gaps found by sampling mutations ----------------------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    "tool, args",
    [
        ("get_metrics", {"week_start": "2026-11-30"}),
        ("save_weekly_report", {"week_start": "2026-11-30", "summary": "A good week."}),
    ],
)
async def test_the_analytics_agent_is_told_when_its_profile_is_gone(
    db, project, profile, services, tool, args
):
    request = build_request(db, "analytics", Scope(project.id, profile.id), "hi")
    db.delete(profile)
    db.commit()

    is_error, text = await run_tool(request, tool, args)

    assert is_error is True
    assert text == "The profile no longer exists"
    assert db.query(m.WeeklyReport).count() == 0


def test_changing_one_field_of_a_format_leaves_the_others(client, db, fmt):
    before = (fmt.name, fmt.cta_style, fmt.is_test, dict(fmt.definition))

    response = client.patch(f"/api/formats/{fmt.id}", json={"description": "Sharper."})

    assert response.status_code == 200
    db.expire_all()
    assert fmt.description == "Sharper."
    assert (fmt.name, fmt.cta_style, fmt.is_test, dict(fmt.definition)) == before


def test_an_empty_value_does_not_wipe_a_format_field(client, db, fmt):
    name = fmt.name

    response = client.patch(f"/api/formats/{fmt.id}", json={"name": None, "definition": None})

    assert response.status_code == 200
    db.expire_all()
    assert fmt.name == name
    assert fmt.definition is not None


# --- the agents see what the owner uploaded ---------------------------------------------


def _upload(db, project, filename, data, kind="screenshot", caption=""):
    import uuid

    from vmp.storage import get_storage

    asset = m.ProjectAsset(
        project_id=project.id,
        kind=kind,
        filename=filename,
        storage_key=f"projects/{project.id}/assets/{uuid.uuid4()}.png",
        content_type="image/png",
        size=len(data),
        caption=caption,
    )
    get_storage().save(asset.storage_key, data, "image/png")
    db.add(asset)
    db.commit()
    return asset


def test_the_intake_agent_can_open_the_uploaded_assets(db, project):
    _upload(db, project, "home screen.png", b"first", caption="The home screen")
    _upload(db, project, "logo.png", b"second", kind="logo")

    request = build_request(db, "intake", Scope(project.id), "I uploaded them")

    assert {"Read", "Glob"} <= set(request.builtin_tools)
    assert request.cwd is not None and request.cwd in request.allowed_roots
    files = {p.name: p.read_bytes() for p in request.cwd.iterdir()}
    assert sorted(files.values()) == [b"first", b"second"]
    for name in files:
        assert name in request.system_prompt
    assert "The home screen" in request.system_prompt
    assert "logo" in request.system_prompt


def test_two_uploads_with_the_same_name_are_both_there(db, project):
    _upload(db, project, "shot.png", b"one")
    _upload(db, project, "shot.png", b"two")

    request = build_request(db, "intake", Scope(project.id), "hi")

    assert request.cwd is not None
    assert sorted(p.read_bytes() for p in request.cwd.iterdir()) == [b"one", b"two"]


def test_a_deleted_asset_leaves_the_agents_folder(db, project):
    asset = _upload(db, project, "old.png", b"old")
    first = build_request(db, "intake", Scope(project.id), "hi")
    assert first.cwd is not None and len(list(first.cwd.iterdir())) == 1

    db.delete(asset)
    db.commit()
    request = build_request(db, "intake", Scope(project.id), "hi")

    assert request.cwd is not None and list(request.cwd.iterdir()) == []
    assert "old.png" not in request.system_prompt
    assert "No files uploaded yet" in request.system_prompt


def test_the_other_agents_know_what_was_uploaded(db, project):
    _upload(db, project, "pricing.png", b"x", caption="Pricing page")

    request = build_request(db, "competitor", Scope(project.id), "hi")

    assert "pricing.png" in request.system_prompt
    assert "Pricing page" in request.system_prompt
